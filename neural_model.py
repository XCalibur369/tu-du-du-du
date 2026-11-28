"""Temporal, setup, track and set encoders for human few-shot personalization."""
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from full_setup import SETUP_DIM, setup_vector
from learning_data import RUN_DIM, CONDITION_DIM, conditions_vector, auxiliary_targets
from track_features import track_vector

ARCHITECTURE_VERSION = 1


class TemporalBlock(nn.Module):
    def __init__(self, inputs, outputs, dilation):
        super().__init__()
        self.conv = nn.Conv1d(inputs, outputs, 5, padding=2*dilation, dilation=dilation)
        self.skip = nn.Conv1d(inputs, outputs, 1) if inputs != outputs else nn.Identity()
        self.norm = nn.GroupNorm(8, outputs)

    def forward(self, x):
        return F.relu(self.norm(self.conv(x)) + self.skip(x))


class RunEncoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.blocks = nn.Sequential(TemporalBlock(RUN_DIM, 32, 1), TemporalBlock(32, 64, 2), TemporalBlock(64, 64, 4))
        self.project = nn.Linear(4 * 64, 64)

    def forward(self, trace):
        # Final two input channels are ordered progress and elapsed sample step.
        progress = trace[:, -2, :]
        x = self.blocks(trace)
        bins = []
        for i in range(4):
            mask = ((progress >= i/4) & (progress < (i+1)/4 + (1e-5 if i == 3 else 0))).unsqueeze(1)
            bins.append((x * mask).sum(-1) / mask.sum(-1).clamp_min(1))
        return F.relu(self.project(torch.cat(bins, -1)))


class SetupEncoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(SETUP_DIM, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU())

    def forward(self, setup):
        return self.net(setup)


class TrackEncoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Conv1d(10, 32, 5, padding=2), nn.ReLU(),
                                 nn.Conv1d(32, 32, 5, padding=4, dilation=2), nn.ReLU(),
                                 nn.AdaptiveAvgPool1d(4), nn.Flatten(), nn.Linear(128, 32), nn.ReLU())

    def forward(self, geometry):
        return self.net(geometry)


class HistoryEncoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.per_run = nn.Sequential(nn.Linear(64 + 32 + 32 + CONDITION_DIM + 1, 64), nn.ReLU())
        self.aggregate = nn.Sequential(nn.Linear(129, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU())

    def forward(self, entries, mask):
        x = self.per_run(entries)
        mask = mask.unsqueeze(-1)
        count = mask.sum(1).clamp_min(1)
        mean = (x*mask).sum(1) / count
        variance = ((x - mean[:, None])**2 * mask).sum(1) / count
        return self.aggregate(torch.cat([mean, torch.sqrt(variance + 1e-6), torch.log1p(count)], -1))


class PerformancePredictor(nn.Module):
    def __init__(self):
        super().__init__()
        self.run = RunEncoder()
        self.setup = SetupEncoder()
        self.track = TrackEncoder()
        self.history = HistoryEncoder()
        self.fuse = nn.Sequential(nn.Linear(32 + 32 + 32 + CONDITION_DIM + 1, 128), nn.ReLU(),
                                  nn.Linear(128, 64), nn.ReLU())
        self.time = nn.Linear(64, 3)
        self.aux = nn.Linear(64, 9)

    def encode_history(self, batch):
        b, s, c, t = batch["runs"].shape
        runs = self.run(batch["runs"].reshape(b*s, c, t)).reshape(b, s, 64)
        setups = self.setup(batch["support_setup"])
        tracks = self.track(batch["support_track"].reshape(b*s, 10, 128)).reshape(b, s, 32)
        entries = torch.cat([runs, setups, tracks, batch["support_conditions"], batch["support_time"].unsqueeze(-1)], -1)
        personal = self.history(entries, batch["support_mask"])
        reference = (batch["support_time"]*batch["support_mask"]).sum(1) / batch["support_mask"].sum(1).clamp_min(1)
        return personal, reference

    def predict(self, personal, reference, setup, track, conditions):
        fused = self.fuse(torch.cat([personal, self.setup(setup), self.track(track), conditions, reference[:, None]], -1))
        time = self.time(fused)
        median = reference + time[:, 0] * .1
        # Ordered quantiles by construction, in log seconds.
        quantiles = torch.stack([median - F.softplus(time[:, 1])*.05,
                                 median, median + F.softplus(time[:, 2])*.05], -1)
        return quantiles, self.aux(fused)

    def forward(self, batch):
        personal, reference = self.encode_history(batch)
        return self.predict(personal, reference, batch["query_setup"], batch["query_track"], batch["query_conditions"])


def prepared_record(record, normalizer):
    aux, aux_mask = auxiliary_targets(record)
    return {"run": normalizer.run(record), "setup": np.array(setup_vector(record["setup"]), dtype=np.float32),
            "track": track_vector(record["geometry"]), "conditions": conditions_vector(record["conditions"]),
            "time": np.float32(np.log(record["seconds"])), "aux": aux, "aux_mask": aux_mask}


def make_batch(episodes, cache):
    count = max(len(s) for s, q in episodes)
    output = {k: [] for k in ("runs", "support_setup", "support_track", "support_conditions", "support_time", "support_mask",
                              "query_setup", "query_track", "query_conditions", "target_time", "target_aux", "aux_mask")}
    for support, query in episodes:
        rows = [cache[r["id"]] for r in support]
        for dst, src in (("runs", "run"), ("support_setup", "setup"), ("support_track", "track"),
                         ("support_conditions", "conditions"), ("support_time", "time")):
            values = [r[src] for r in rows]
            output[dst].append(np.stack(values + [np.zeros_like(values[0])]*(count-len(values))))
        output["support_mask"].append([1.]*len(rows) + [0.]*(count-len(rows)))
        q = cache[query["id"]]
        # No q['run'] or auxiliary targets are passed into model.forward.
        for dst, src in (("query_setup", "setup"), ("query_track", "track"), ("query_conditions", "conditions"),
                         ("target_time", "time"), ("target_aux", "aux"), ("aux_mask", "aux_mask")):
            output[dst].append(q[src])
    return {k: torch.from_numpy(np.asarray(v, dtype=np.float32)) for k, v in output.items()}


def objective(predictions, batch):
    quantiles, aux = predictions
    error = batch["target_time"][:, None] - quantiles
    tau = quantiles.new_tensor([.1, .5, .9])
    pinball = torch.maximum(tau*error, (tau-1)*error).mean()
    masked = F.huber_loss(aux, batch["target_aux"], reduction="none", delta=.1)*batch["aux_mask"]
    return pinball + .1 * masked.sum() / batch["aux_mask"].sum().clamp_min(1)
