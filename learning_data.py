"""Portable human-only records, audits, and leakage-resistant training episodes."""
import hashlib
import json
import math
import random
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime

import numpy as np

from capture_channels import read_channels
from full_setup import CAR, SCHEMA, SCHEMA_HASH, read_setup, audit_setup, setup_vector
from track_features import track_geometry, track_vector

DATA_VERSION = 1
TRACE_STEPS = 256
CHANNELS = tuple(sorted(set(read_channels(bytes(580), bytes(284))) |
                        {"speed_kmh", "rpm", "throttle", "brake", "rear_slip", "rear_wheel_rad_s"}))
CONDITION_KEYS = ("air_density", "air_c", "road_c", "surface_grip", "fuel_l", "ballast_kg",
                  "fuel_rate", "tyre_rate", "damage_rate", "stability", "auto_shift", "auto_clutch",
                  "auto_blip", "tyre_blankets")
CONDITION_SCALE = np.array([1.3, 40, 50, 1, 100, 100, 1, 1, 1, 1, 1, 1, 1, 1], dtype=np.float32)
CONDITION_DIM = 2 * len(CONDITION_KEYS)
RUN_DIM = 2 * len(CHANNELS) + 9 + 2
AUX_NAMES = ("time_25_fraction", "time_50_fraction", "time_75_fraction", "speed_25_kmh", "speed_50_kmh",
             "speed_75_kmh", "top_speed_kmh", "rear_slip_p95", "shift_rpm_mean")
AUX_SCALE = np.array([1, 1, 1, 300, 300, 300, 300, 5, 15000], dtype=np.float32)


def finite(v):
    return isinstance(v, (int, float)) and math.isfinite(v)


def context_key(record):
    return "|".join(str(record.get(k, "")) for k in ("car", "track", "layout", "kind")) + "|" + str(record["conditions"].get("start_reference", "line"))


def local_dataset(history):
    identity = history.preference("dataset_id", "")
    if not identity:
        identity = str(uuid.uuid4())
        history.remember("dataset_id", identity)
    records = []
    snapshots = {r["digest"]: bytes(r["content"]) for r in history.db.execute("SELECT * FROM setup_snapshots")}
    normal = {(r["profile"], r["digest"]): bytes(r["content"]) for r in history.db.execute("SELECT * FROM normal_setups")}
    for run in history.all_runs():
        d = run["details"]
        content = snapshots.get(d.get("setup_digest"))
        if content is None and run["candidate_id"] == "baseline":
            content = normal.get((run["profile"], run["baseline"].removeprefix("normal/")))
        record = {"id": identity + "/" + run["event"], "driver": identity + "/" + str(run["profile"]),
                  "session": d.get("capture_session", "legacy/" + run["timestamp"][:10]),
                  "timestamp": run["timestamp"], "seconds": run["seconds"],
                  "car": d.get("car", CAR), "car_hash": d.get("car_data_hash", "unknown"),
                  "track": d.get("track", ""), "layout": d.get("layout", ""),
                  "kind": d.get("timing_kind", "drag_1000" if run["method"] == "live" else "circuit_lap"),
                  "conditions": d.get("conditions", {}), "trace": d.get("trace", []),
                  "setup_confirmed": d.get("setup_confirmed", False), "human": d.get("human_controlled", False),
                  "validation_issue": d.get("validation_issue"), "source": "human_game_capture",
                  "setup": read_setup(content) if content else {},
                  "setup_sha256": hashlib.sha256(content).hexdigest() if content else None,
                  "geometry": d.get("track_geometry")}
        records.append(record)
    return {"version": DATA_VERSION, "schema_hash": SCHEMA_HASH, "dataset_id": identity, "records": records}


def record_issues(r):
    issues = []
    required = ("id", "driver", "session", "track", "kind", "setup", "conditions", "trace", "seconds")
    if any(k not in r for k in required):
        return ["Missing record fields"]
    if r.get("source") != "human_game_capture" or r.get("human") is not True:
        issues.append("Human game capture is not confirmed")
    if r.get("setup_confirmed") is not True:
        issues.append("Loaded setup has not been confirmed by the driver")
    if r.get("car") != CAR or r.get("car_hash") != SCHEMA["car_data_sha256"]:
        issues.append("Car physics version is missing or different")
    if r.get("validation_issue"):
        issues.append(str(r["validation_issue"]))
    try:
        if datetime.fromisoformat(r.get("timestamp", "")).tzinfo is None:
            issues.append("Recording timestamp needs a timezone")
    except (ValueError, TypeError):
        issues.append("Missing or invalid recording timestamp")
    for key in ("air_density", "air_c", "road_c", "surface_grip", "fuel_l"):
        if not finite(r["conditions"].get(key)):
            issues.append(f"Starting condition {key} is missing")
    if not finite(r["seconds"]) or not 0 < r["seconds"] < 3600:
        issues.append("Invalid elapsed time")
    issues.extend(audit_setup(r["setup"]))
    if not r["track"] or r["kind"] not in ("drag_1000", "circuit_lap"):
        issues.append("Missing or unsupported timing definition")
    trace = r["trace"]
    if not isinstance(trace, list) or len(trace) < 30:
        issues.append("A complete telemetry trace is required")
    else:
        times = [p.get("t") for p in trace]
        if not all(finite(t) for t in times) or any(b <= a for a, b in zip(times, times[1:])):
            issues.append("Telemetry times are invalid or not increasing")
        elif finite(r["seconds"]):
            if times[0] > .85 or times[-1] < r["seconds"] - 1.8 or times[-1] > r["seconds"] + .1:
                issues.append("Trace does not span the complete measured run")
            if max(np.diff(times)) > 1.05:
                issues.append("Telemetry has a gap longer than one second")
        if any(p.get("ai_controlled", 0) for p in trace):
            issues.append("Trace includes AI control")
        for key in ("speed_kmh", "rpm", "throttle", "brake", "gear"):
            if sum(finite(p.get(key)) for p in trace) < .95 * len(trace):
                issues.append(f"Insufficient {key} samples")
        if any(p.get("tyres_out", 0) >= 4 for p in trace):
            issues.append("Trace includes four wheels off the circuit")
        if any(p.get(f"damage_{i}", 0) > .001 for p in trace for i in range(5)):
            issues.append("Trace includes vehicle damage")
    if not r.get("geometry"):
        issues.append("Track geometry/length was not captured")
    else:
        try:
            track_vector(r["geometry"])
            length = r["geometry"]["length_m"]
            if not finite(length) or not 50 <= length <= 100000:
                raise ValueError("Invalid length")
        except (ValueError, KeyError, TypeError):
            issues.append("Invalid track feature data")
    if len(trace) >= 30:
        if r["kind"] == "drag_1000":
            distance = [p.get("distance_m") for p in trace]
            length = (r.get("geometry") or {}).get("length_m", 0)
            if not all(finite(v) for v in distance) or distance[0] > 3 or abs(distance[-1]-length) > 2:
                issues.append("Drag trace does not cover its declared distance")
        elif r["kind"] == "circuit_lap":
            positions = [p.get("progress") for p in trace]
            if not all(finite(v) and 0 <= v <= 1 for v in positions):
                issues.append("Circuit trace is missing ordered progress")
            else:
                unwrapped = np.unwrap(np.array(positions)*2*np.pi)/(2*np.pi)
                if not .90 <= unwrapped[-1]-unwrapped[0] <= 1.05:
                    issues.append("Circuit trace does not span a complete lap")
    # A settled ratio mismatch is a hard exclusion, including imported records.
    if r["setup"] and trace:
        try:
            from catalog import _features
            from telemetry import gearing_mismatch
            issue = gearing_mismatch(trace, _features(r["setup"]))
            if issue:
                issues.append(issue)
        except (KeyError, ValueError, IndexError):
            pass
    return issues


def audit_dataset(data):
    if data.get("version") != DATA_VERSION or data.get("schema_hash") != SCHEMA_HASH:
        raise ValueError("Dataset format or parameter schema is incompatible")
    good, excluded, ids = [], [], set()
    fingerprints, by_fingerprint = {}, defaultdict(set)
    for i, r in enumerate(data.get("records", [])):
        payload = {k: r.get(k) for k in ("car", "track", "layout", "kind", "setup", "conditions", "trace", "seconds")}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        fingerprints[i] = digest
        by_fingerprint[digest].add(r.get("driver"))
    for i, record in enumerate(data.get("records", [])):
        issues = record_issues(record)
        if len(by_fingerprint[fingerprints[i]]) > 1:
            issues.append("Identical telemetry is attributed to different drivers")
        if record.get("id") in ids:
            issues.append("Duplicate record identifier")
        ids.add(record.get("id"))
        (excluded if issues else good).append({"id": record.get("id"), "reasons": issues} if issues else record)
    return {"total": len(data.get("records", [])), "usable": len(good),
            "drivers": len({r["driver"] for r in good}),
            "setups": len({json.dumps(r["setup"], sort_keys=True) for r in good}),
            "contexts": sorted({context_key(r) for r in good}), "excluded": excluded}, good


def load_dataset(path):
    path = Path(path)
    if path.stat().st_size > 1024 * 1024 * 1024:
        raise ValueError("Dataset exceeds 1 GiB. Split it into smaller files.")
    data = json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda s: (_ for _ in ()).throw(ValueError("Non-finite JSON")))
    audit_dataset(data)
    return data


def merge_datasets(*datasets):
    merged = {}
    for data in datasets:
        audit_dataset(data)
        for r in data["records"]:
            if r["id"] in merged and merged[r["id"]] != r:
                raise ValueError("Conflicting records with the same ID")
            merged[r["id"]] = r
    return {"version": DATA_VERSION, "schema_hash": SCHEMA_HASH, "records": list(merged.values())}


def write_json(path, value):
    from tempfile import NamedTemporaryFile
    import os
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(value, f, allow_nan=False, separators=(",", ":"))
        except BaseException:
            f.close(); temp.unlink(missing_ok=True); raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _sample_trace(record):
    trace = record["trace"]
    t = np.array([r["t"] for r in trace], dtype=float)
    axis = np.linspace(t[0], t[-1], TRACE_STEPS)
    v = np.zeros((TRACE_STEPS, len(CHANNELS)), dtype=np.float32)
    mask = np.zeros_like(v)
    for i, name in enumerate(CHANNELS):
        idx = [j for j, row in enumerate(trace) if finite(row.get(name))]
        if len(idx) < 2:
            continue
        tx = t[idx]
        v[:, i] = np.interp(axis, tx, [trace[j][name] for j in idx])
        right = np.searchsorted(tx, axis, side="left").clip(0, len(tx)-1)
        left = (right-1).clip(0, len(tx)-1)
        mask[:, i] = (axis >= tx[0]) & (axis <= tx[-1]) & ((tx[right]-tx[left]) <= 1.05)
    near = np.searchsorted(t, axis).clip(0, len(t)-1)
    gears = np.array([int(trace[i].get("gear", 0)) for i in near]).clip(0, 8)
    gear = np.eye(9, dtype=np.float32)[gears]
    if record["kind"] == "drag_1000" and all(finite(p.get("distance_m")) for p in trace):
        progress = np.interp(axis, t, [p["distance_m"] for p in trace]) / record["geometry"]["length_m"]
    elif all(finite(p.get("progress")) for p in trace):
        p = np.unwrap(np.array([p["progress"] for p in trace]) * 2 * np.pi) / (2 * np.pi)
        progress = np.interp(axis, t, p - p[0])
    else:
        raise ValueError("Trace requires distance or ordered circuit progress")
    position = np.column_stack([progress, np.full(TRACE_STEPS, (axis[-1]-axis[0])/(TRACE_STEPS-1))]).astype(np.float32)
    return v, mask, gear, position


class Normalizer:
    def __init__(self, mean=None, std=None):
        self.mean = np.zeros(len(CHANNELS), dtype=np.float32) if mean is None else np.array(mean, dtype=np.float32)
        self.std = np.ones(len(CHANNELS), dtype=np.float32) if std is None else np.array(std, dtype=np.float32)
        if self.mean.shape != (len(CHANNELS),) or self.std.shape != self.mean.shape or not np.isfinite(self.mean).all() or not np.isfinite(self.std).all() or np.any(self.std <= 0):
            raise ValueError("Invalid training normalization statistics")

    @classmethod
    def fit(cls, train_records):
        total = np.zeros(len(CHANNELS)); total2 = total.copy(); count = total.copy()
        for r in train_records:
            v, m, _, _ = _sample_trace(r)
            total += (v*m).sum(0); total2 += (v*v*m).sum(0); count += m.sum(0)
        mean = total / np.maximum(count, 1)
        std = np.sqrt(np.maximum(total2 / np.maximum(count, 1) - mean**2, 1e-4))
        return cls(mean, std)

    def serial(self):
        return {"mean": self.mean.tolist(), "std": self.std.tolist()}

    def run(self, record):
        v, mask, gear, position = _sample_trace(record)
        # Clipping is an explicit numerical guard, not a missing-value fill.
        v = np.clip((v - self.mean) / self.std, -12, 12) * mask
        return np.concatenate([v, mask, gear, position], -1).T.astype(np.float32)


def conditions_vector(conditions):
    mask = np.array([finite(conditions.get(k)) for k in CONDITION_KEYS], dtype=np.float32)
    values = np.array([conditions[k] if mask[i] else 0 for i, k in enumerate(CONDITION_KEYS)], dtype=np.float32)
    return np.concatenate([values / CONDITION_SCALE, mask])


def auxiliary_targets(record):
    _, _, _, pos = _sample_trace(record)
    trace = record["trace"]
    times = np.linspace(trace[0]["t"], trace[-1]["t"], TRACE_STEPS)
    speed = np.interp(times, [p["t"] for p in trace], [p["speed_kmh"] for p in trace])
    progress = np.maximum.accumulate(pos[:, 0])
    vals = [np.interp(p, progress, times)/record["seconds"] for p in (.25, .5, .75)]
    vals += [np.interp(p, progress, speed) for p in (.25, .5, .75)] + [max(speed)]
    slips = [p["rear_slip"] for p in trace if finite(p.get("rear_slip"))]
    if not slips:
        slips = [max(abs(p.get("slip_lr", 0)), abs(p.get("slip_rr", 0))) for p in trace if "slip_lr" in p and "slip_rr" in p]
    shifts = [a["rpm"] for a, b in zip(trace, trace[1:]) if b.get("gear", 0) > a.get("gear", 0) > 0]
    vals += [float(np.percentile(slips, 95)) if slips else 0, float(np.mean(shifts)) if shifts else 0]
    mask = [float(progress[-1] >= .75)] * 6 + [1., float(bool(slips)), float(bool(shifts))]
    return np.array(vals, dtype=np.float32)/AUX_SCALE, np.array(mask, dtype=np.float32)


def split_drivers(records, seed=42):
    drivers = sorted({r["driver"] for r in records})
    if len(drivers) < 20:
        raise ValueError(f"Prior-model training needs at least 20 independent driver profiles for the train/validation/calibration/test split; found {len(drivers)}. This is a minimum pipeline check, not a promise of sufficient data.")
    random.Random(seed).shuffle(drivers)
    n = len(drivers); a, b, c = int(.5*n), int(.7*n), int(.9*n)
    sets = dict(train=set(drivers[:a]), validation=set(drivers[a:b]), calibration=set(drivers[b:c]), test=set(drivers[c:]))
    return {k: [r for r in records if r["driver"] in group] for k, group in sets.items()}


def episodes(records, seed=42, max_support=5):
    """Support precedes the query; query telemetry is never an input."""
    groups = defaultdict(list)
    for r in records:
        groups[r["driver"], context_key(r)].append(r)
    rng = random.Random(seed); result = []
    for rows in groups.values():
        rows.sort(key=lambda r: (r.get("timestamp", ""), r["id"]))
        for i, query in enumerate(rows):
            prior = [r for r in rows[:i] if r["setup"] != query["setup"]]
            if not prior:
                continue
            # Reference runs share a setup; they need not span several setups.
            reference = rng.choice(prior)["setup"]
            support = [r for r in prior if r["setup"] == reference]
            support = support[-rng.randint(1, min(max_support, len(support))):]
            result.append((support, query))
    return result
