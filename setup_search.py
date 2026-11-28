"""Legal mixed-variable search, uncertainty reporting, and manual A/B checks."""
import hashlib
import json
import math
import random
from datetime import datetime

import numpy as np
import torch

from full_setup import FIELDS, setup_vector, validate_candidate, SCHEMA
from learning_data import context_key, record_issues, conditions_vector
from neural_model import prepared_record, make_batch
from train_model import load_bundle, check_cancel
from track_features import track_vector

DEFAULT_LOCKS = {"FUEL", "FF_FEEDBACK", "FF_DAMPER", "ABS", "TRACTION_CONTROL"}


def _condition_distance(a, b):
    # Require identical aid settings and close measured environmental conditions.
    exact = ("auto_shift", "auto_clutch", "auto_blip", "stability", "fuel_rate", "tyre_rate", "damage_rate", "tyre_blankets")
    if any(a.get(k) != b.get(k) for k in exact):
        return math.inf
    limits = {"air_c": 5., "road_c": 8., "surface_grip": .015, "air_density": .08, "fuel_l": 3.}
    distances = []
    for k, tolerance in limits.items():
        if k not in a or k not in b:
            return math.inf
        distances.append(abs(a[k]-b[k])/tolerance)
    return max(distances, default=0)


class Predictor:
    def __init__(self, bundle, support):
        self.manifest, self.normalizer, self.models = load_bundle(bundle)
        if not support or len({r["driver"] for r in support}) != 1:
            raise ValueError("Personalization needs recorded runs from one driver")
        self.support = support[-5:]
        for r in self.support:
            issues = record_issues(r)
            if issues:
                raise ValueError("Reference run is not eligible: " + "; ".join(issues))
        query = self.support[-1]
        self.context = context_key(query)
        if any(context_key(r) != self.context for r in self.support):
            raise ValueError("Reference runs must use the same track, layout and timing definition")
        context = self.manifest["contexts"].get(self.context)
        if not context:
            raise ValueError("The trained prior has no evidence for this car/track/timing combination")
        if context["geometry_hash"] != query["geometry"]["hash"]:
            raise ValueError("The track geometry differs from the training data")
        self.conditions = query["conditions"]
        if any(_condition_distance(self.conditions, r["conditions"]) > 1 for r in self.support):
            raise ValueError("Reference runs have incompatible fuel, assists or environmental conditions")
        if not any(_condition_distance(self.conditions, c) <= 1 for c in context["conditions"]):
            raise ValueError("Current conditions are outside the prior model's recorded range")
        self.observed = context["setups"]
        cache = {r["id"]: prepared_record(r, self.normalizer) for r in self.support}
        batch = make_batch([(self.support, query)], cache)
        self.track = torch.from_numpy(track_vector(query["geometry"])).unsqueeze(0)
        self.conditions_tensor = torch.from_numpy(conditions_vector(self.conditions)).unsqueeze(0)
        with torch.inference_mode():
            self.history = [m.encode_history(batch) for m in self.models]

    def predict(self, candidates):
        setup = torch.tensor([setup_vector(c) for c in candidates], dtype=torch.float32)
        n = len(candidates)
        with torch.inference_mode():
            output = [m.predict(personal.expand(n, -1), ref.expand(n), setup,
                                self.track.expand(n, -1, -1), self.conditions_tensor.expand(n, -1))[0].numpy()
                      for m, (personal, ref) in zip(self.models, self.history)]
        q = np.asarray(output)
        if not np.isfinite(q).all():
            raise ValueError("Model returned invalid predictions")
        radius = self.manifest["log_interval_radius"]
        return [{"median_seconds": float(np.exp(np.median(q[:, i, 1]))),
                 "low_seconds": float(np.exp(q[:, i, 0].min()-radius)),
                 "high_seconds": float(np.exp(q[:, i, 2].max()+radius)),
                 "ensemble_spread_seconds": float(np.std(np.exp(q[:, i, 1])))} for i in range(n)]


def search(bundle, support, baseline, *, locked=None, population=64, generations=20, seed=42,
           progress=lambda x: None, cancel=None):
    """Optimize elapsed time within observed settings and user-selected locks.

    A search output is a proposal. Intervals calibrated on human queries are
    not guaranteed after adaptive candidate selection; human A/B remains required.
    """
    validate_candidate(baseline)
    if not support or any(r["setup"] != baseline for r in support):
        raise ValueError("Use your normal-setup runs as the personalization reference")
    if not 8 <= population <= 512 or not 1 <= generations <= 200:
        raise ValueError("Search size is outside supported limits")
    predictor = Predictor(bundle, support)
    locked = DEFAULT_LOCKS if locked is None else set(locked) | DEFAULT_LOCKS
    choices, held = {}, {}
    for key, field in FIELDS.items():
        observed = sorted({r[key] for r in predictor.observed if key in r and r[key] in field["raw"]})
        if key not in baseline:
            held[key] = "Missing in reference setup"
        elif key in locked or not field["search"]:
            held[key] = "Driver constraint / context setting"
        elif len(observed) < 2:
            held[key] = "No observed variation in training data"
        elif baseline[key] not in observed:
            held[key] = "Reference value outside observed training values"
        else:
            choices[key] = observed
    if not choices:
        raise ValueError("No setup parameters have both permission and training evidence for search")
    # Preserve context controls. Require nearby complete configurations, not just
    # separately legal scalar values that can combine into unsupported extremes.
    def supported(c):
        try:
            validate_candidate(c)
        except ValueError:
            return False
        relevant = [k for k in baseline if FIELDS.get(k, {}).get("search")]
        for seen in predictor.observed:
            if any(k not in seen for k in relevant):
                continue
            differences = sum(c[k] != seen[k] for k in relevant)
            if differences <= 2:
                return True
        return False

    if not supported(baseline):
        raise ValueError("Your reference setup is too far from the prior model's complete configurations")
    rng = random.Random(seed)
    pool = [dict(baseline)]
    for observed in predictor.observed:
        c = dict(baseline)
        c.update({k: observed[k] for k in choices if k in observed})
        if supported(c):
            pool.append(c)
    cache = {}
    key_of = lambda c: json.dumps(c, sort_keys=True, separators=(",", ":"))
    for generation in range(generations):
        check_cancel(cancel)
        attempts = 0
        while len(pool) < population and attempts < population*30:
            attempts += 1
            child = dict(rng.choice(pool))
            if len(pool) > 1 and rng.random() < .35:
                other = rng.choice(pool)
                for k in choices:
                    if rng.random() < .5:
                        child[k] = other[k]
            for k in rng.sample(list(choices), k=rng.randint(1, min(3, len(choices)))):
                child[k] = rng.choice(choices[k])
            if supported(child) and child not in pool:
                pool.append(child)
        fresh = [c for c in pool if key_of(c) not in cache]
        if fresh:
            for c, prediction in zip(fresh, predictor.predict(fresh)):
                cache[key_of(c)] = prediction
        pool.sort(key=lambda c: cache[key_of(c)]["high_seconds"])
        progress(f"Searching generation {generation+1}/{generations} · {len(cache)} distinct legal setups scored")
        if generation < generations-1:
            pool = pool[:max(4, population//4)]
    winner = pool[0]
    result = cache[key_of(winner)]
    times = np.array([r["seconds"] for r in support])
    reference = float(np.median(times))
    noise = max(.02, float(np.median(abs(times-reference))))
    changes = {k: v for k, v in winner.items() if baseline[k] != v}
    convincing = bool(changes) and result["high_seconds"] < reference-noise
    return {"status": "proposal" if convincing else "abstain", "setup": winner, "changes": changes if convincing else {},
            "prediction": result, "reference_seconds": reference, "scored": len(cache), "held": held,
            "searched": list(choices), "support_ids": [r["id"] for r in support],
            "context": predictor.context, "conditions": predictor.conditions,
            "reason": ("Candidate merits a human comparison. It has not been proven faster." if convincing else
                       "The model cannot separate a setup improvement from uncertainty. Keep the reference and collect a controlled comparison."),
            "interval_note": "80% calibration target on held-out human queries; no coverage guarantee after adaptive setup search"}


def compare_runs(reference, candidate, *, seed=42):
    """Paired consecutive A/B runs in the same session, with a bootstrap CI."""
    if not reference or not candidate:
        return {"status": "waiting", "reason": "Record A (normal), B (proposal), then alternate A/B in the same session."}
    rows = sorted([(r, "A") for r in reference] + [(r, "B") for r in candidate], key=lambda x: (x[0]["timestamp"], x[0]["id"]))
    pairs, previous = [], None
    for record, label in rows:
        if record_issues(record):
            continue
        if previous:
            old, old_label = previous
            gap = (datetime.fromisoformat(record["timestamp"]) - datetime.fromisoformat(old["timestamp"])).total_seconds()
            if (old_label != label and old["driver"] == record["driver"] and old["session"] == record["session"]
                    and 0 <= gap <= 1800 and context_key(old) == context_key(record)
                    and _condition_distance(old["conditions"], record["conditions"]) <= 1):
                a, b = (old, record) if old_label == "A" else (record, old)
                pairs.append(a["seconds"]-b["seconds"]); previous = None; continue
        previous = (record, label)
    if len(pairs) < 3:
        return {"status": "waiting", "pairs": len(pairs), "reason": "At least three matched A/B pairs are required before reporting a measured improvement."}
    rng = np.random.default_rng(seed)
    boot = np.median(rng.choice(pairs, size=(2000, len(pairs)), replace=True), axis=1)
    low, high = np.quantile(boot, [.025, .975])
    return {"status": "measured_faster" if low > 0 else "inconclusive", "pairs": len(pairs),
            "median_gain_seconds": float(np.median(pairs)), "low_gain_seconds": float(low), "high_gain_seconds": float(high),
            "reason": "Positive gain means the proposed setup was faster. Small-sample bootstrap interval; learning and session drift can still affect the comparison."}
