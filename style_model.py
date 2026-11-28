"""Personalize a shift policy on repeated drives of one unchanged Lotus setup.

The prior for the neural shift policy comes from wheel torque at an upshift
in the installed Lotus. Personalization sees observed shift events only.
The independent longitudinal model evaluates legal setups with that policy.
"""
from copy import deepcopy
from functools import lru_cache
from math import isfinite, sqrt, tanh
from random import Random
from statistics import median

from catalog import build_personal_catalog
from drag_model import LIMITER_RPM, ideal_shift_rpm, pass_issue, predict_times, validate_trace
from telemetry import gearing_mismatch

MIN_PASSES = 3
MAX_PASSES = 5
RPM_SCALE = 2000.0


def _inputs(gear, gap):
    # gap = next transmission ratio / current transmission ratio
    # Wheel-torque crossovers appear close to the limiter with narrow steps.
    return [(gear - 3) / 2, (gap - 0.75) * 4, max(0., (gap - 0.90) * 10)]


def _forward(weights, inputs):
    layers = [inputs]
    for index, layer in enumerate(weights):
        z = [row[-1] + sum(w * x for w, x in zip(row, layers[-1])) for row in layer]
        layers.append(z if index == len(weights) - 1 else [tanh(v) for v in z])
    return layers


def _train(weights, examples, epochs, rate, anchor=None):
    """Full-batch backpropagation, with a bounded loss gradient and optional prior."""
    for _ in range(epochs):
        gradients = [[[0.0] * len(row) for row in layer] for layer in weights]
        for x, expected in examples:
            layers = _forward(weights, x)
            delta = [max(-1.0, min(1.0, layers[-1][0] - expected))]
            for i in reversed(range(len(weights))):
                for row, error in zip(gradients[i], delta):
                    for j, val in enumerate(layers[i]):
                        row[j] += error * val
                    row[-1] += error
                if i:
                    delta = [(1 - value * value) * sum(row[j] * d for row, d in zip(weights[i], delta))
                             for j, value in enumerate(layers[i])]
        for i, block in enumerate(weights):
            for j, row in enumerate(block):
                for k, weight in enumerate(row):
                    penalty = 0 if anchor is None else 0.04 * (weight - anchor[i][j][k])
                    row[k] -= rate * (gradients[i][j][k] / len(examples) + penalty)
    return weights


@lru_cache(maxsize=1)
def _physical_prior():
    """Distill the torque-crossover curve over legal gear spacings before seeing a driver."""
    rng = Random(125)
    dims = (3, 6, 4, 1)
    weights = [[[rng.uniform(-1, 1) / sqrt(a) for _ in range(a)] + [0.0]
                for _ in range(b)] for a, b in zip(dims, dims[1:])]
    # Include close-ratio shifts, where the crossover occurs below the limiter.
    # Mirrored gear inputs prevent encoding a driver-specific habit in this set.
    samples = []
    for gap in (0.45, 0.55, 0.65, 0.75, 0.80, 0.85, 0.88, 0.91, 0.93, 0.95, 0.97, 0.99):
        target = (ideal_shift_rpm(1.0, gap) - LIMITER_RPM) / RPM_SCALE
        samples.extend((_inputs(gear, gap), target) for gear in (1, 3, 5))
    return _train(weights, samples, epochs=450, rate=0.20)


def _events(trace):
    """Pre-cut RPM for each adjacent upshift. Keep skipped gears out of the fit."""
    events = []
    last_gear = None
    recent = []
    neutral_start = None
    for row in trace:
        gear, now = row["gear"], row["t"]
        if gear == 0:
            if neutral_start is None:
                neutral_start = now
            continue
        if gear != last_gear:
            if recent and last_gear is not None and gear == last_gear + 1 and now - recent[-1][0] <= 0.60:
                before = [rpm for t, rpm in recent if recent[-1][0] - t <= 0.14]
                rpm = max(before)
                if 3000 <= rpm <= 1.03 * LIMITER_RPM:
                    neutral_time = now - neutral_start if neutral_start is not None else None
                    events.append((last_gear, min(LIMITER_RPM, rpm), neutral_time))
            recent = []
        last_gear = gear
        neutral_start = None
        recent = [(t, r) for t, r in recent if now - t <= 0.20]
        recent.append((now, row["rpm"]))
    return events


def _irregular_gears(trace):
    """Detect sustained skipped gears or downshifts that this straight-line model cannot replay."""
    gear = None
    entered = None
    sequence = []
    for row in trace:
        current = row["gear"]
        if current != gear:
            gear, entered = current, row["t"]
        if gear and row["t"] - entered >= 0.10 and (not sequence or sequence[-1] != gear):
            sequence.append(gear)
    return any(b != a + 1 for a, b in zip(sequence, sequence[1:]))


def _ratios(candidate):
    return [candidate["features"][f"gear_{i}_ratio"] for i in range(1, 7)]


def _personal_policy(candidates, observations):
    base_ratios = _ratios(candidates[0])
    features = [_inputs(i, b / a) for i, (a, b) in enumerate(zip(base_ratios, base_ratios[1:]), 1)]
    prior = _physical_prior()
    prior_out = [LIMITER_RPM + RPM_SCALE * _forward(prior, x)[-1][0] for x in features]
    offset = median(rpm - prior_out[g - 1] for g, rpm, _ in observations)
    # Start at the driver's usual shift RPM. Learn how their departures from it
    # vary along the gearbox. Pool by gear so alternate counts of a shift in
    # noisy/slow passes do not overrepresent that gear.
    by_gear = {g: [rpm for gear, rpm, _ in observations if gear == g] for g in range(1, 6)}
    targets = [(features[g - 1], (median(values) - offset - LIMITER_RPM) / RPM_SCALE)
               for g, values in by_gear.items() if values]
    weights = _train(deepcopy(prior), targets, epochs=80, rate=0.13, anchor=prior)

    def threshold(g, gap):
        y = _forward(weights, _inputs(g, gap))[-1][0]
        return min(LIMITER_RPM, max(3000, LIMITER_RPM + offset + RPM_SCALE * y))

    def thresholds(candidate):
        ratios = _ratios(candidate)
        output = []
        for gear, (a, b) in enumerate(zip(ratios, ratios[1:]), 1):
            measured = by_gear[gear]
            if measured:
                # Preserve the gear's observed tach habit on other setups. For
                # unobserved gears the neural prior can use the new ratio gap.
                prediction = threshold(gear, base_ratios[gear] / base_ratios[gear - 1])
                weight = len(measured) / (1 + len(measured))
                output.append(weight * median(measured) + (1 - weight) * prediction)
            else:
                output.append(threshold(gear, b / a))
        return output

    # Gap duration with sparse samples is noisy. Shrink observable neutral
    # pauses toward the car's 70 ms upshift cutoff. No observed neutral gap
    # is common in this paddle-shift car.
    pauses = [pause for _, _, pause in observations if pause is not None and 0.04 <= pause <= 0.5]
    delay = median([0.07, 0.07] + pauses)
    return {"shift_rpms": thresholds(candidates[0]), "shift_delay_s": delay,
            "shift_rpms_for": {candidate["id"]: thresholds(candidate) for candidate in candidates}}


def compatible_conditions(a, b):
    """Compare captured launch conditions before pooling or verifying runs.

    These local tolerances group materially similar runs and allow normal
    small differences in sensors and staging. Missing and present observations
    stay separate. Assists absent from AC telemetry must be held by the player.
    """
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    if a.get("start_reference", "marked_grid") != b.get("start_reference", "marked_grid"):
        return False
    for key in ("auto_shift", "tyre_compound", "traction_control", "abs", "auto_clutch"):
        if a.get(key) != b.get(key):
            return False
    limits = {"fuel_l": 1.0, "surface_grip": .01, "air_c": 3., "road_c": 3., "air_density": .03}
    for key, tolerance in limits.items():
        va, vb = a.get(key), b.get(key)
        if va is None and vb is None:
            continue
        if not all(isinstance(v, (float, int)) and isfinite(v) for v in (va, vb)):
            return False
        if abs(va - vb) > tolerance + 1e-8:
            return False
    return True


def _baseline_evidence(packet, features):
    if not validate_trace(packet):
        return [], "A saved pass has insufficient drive telemetry."
    mismatch = gearing_mismatch(packet["trace"], features)
    if mismatch:
        return [], mismatch
    issue = pass_issue(packet, features)
    if issue:
        return [], issue
    if _irregular_gears(packet["trace"]):
        return [], ("This pass includes a sustained skipped gear or downshift. "
                    "The current straight-line model can replay sequential upshifts.")
    shifts = _events(packet["trace"])
    return shifts, "" if shifts else "A pass needs at least one recorded, adjacent upshift to identify your shift RPM."


def inspect_saved_drag_run(run, normal_bytes):
    """Explain a saved run using its original setup snapshot, including older records."""
    details = run.get("details") or {}
    if run.get("method", "live") != "live" or details.get("timing_kind", "drag_1000") != "drag_1000":
        return None
    if details.get("validation_issue"):
        return str(details["validation_issue"])
    if not normal_bytes:
        return None
    try:
        candidates = build_personal_catalog(normal_bytes)
    except (ValueError, OSError):
        return None
    candidate = next((item for item in candidates if item["id"] == run.get("candidate_id")), None)
    if candidate is None:
        return None
    if candidate["id"] == candidates[0]["id"]:
        packet = {**details, "seconds": run.get("seconds")}
        _, issue = _baseline_evidence(packet, candidate["features"])
        return issue or None
    return gearing_mismatch(details.get("trace") or [], candidate["features"])


def _usable(candidates, runs):
    usable = []
    rejected = ""
    for run in runs:
        if run.get("candidate_id") != candidates[0]["id"] or run.get("method", "live") != "live":
            continue
        details = run.get("details") or {}
        if details.get("timing_kind", "drag_1000") != "drag_1000":
            continue
        if details.get("validation_issue"):
            rejected = str(details["validation_issue"])
            continue
        packet = {**details, "seconds": run.get("seconds")}
        shifts, issue = _baseline_evidence(packet, candidates[0]["features"])
        if issue:
            rejected = issue
            continue
        usable.append((packet, shifts))
    return usable, rejected


def recommend_personal(candidates, runs):
    """Fit on the latest eligible normal-setup runs, compare the same drivers' paired scenarios."""
    reply = {"candidate_id": None, "count": 0, "phase": "capture", "style": "", "estimated_gain": None,
             "gain_range": None, "reference_seconds": None, "proposed_seconds": None, "verified": False}
    if not candidates:
        return {**reply, "reason": "Select your normal Lotus setup to start."}
    usable, rejected = _usable(candidates, runs)
    if usable:
        newest = usable[-1][0].get("conditions", {})
        compatible = [row for row in usable if compatible_conditions(row[0].get("conditions", {}), newest)]
        n_outside = len(usable) - len(compatible)
        if n_outside:
            rejected = (f"{n_outside} earlier pass{'es have' if n_outside != 1 else ' has'} "
                        f"different launch conditions. {rejected}").strip()
        usable = compatible
        reply["reference_conditions"] = newest
    reply["excluded_note"] = rejected
    reply["count"] = len(usable)
    if len(usable) < MIN_PASSES:
        remaining = MIN_PASSES - len(usable)
        reason = f"Drive {remaining} more timed pass{'es' if remaining != 1 else ''} on your normal setup."
        return {**reply, "reason": f"{reason} {rejected}".strip()}
    recent = usable[-MAX_PASSES:]
    observations = [event for _, events in recent for event in events]
    style = _personal_policy(candidates, observations)
    normal = candidates[0]["id"]
    scenarios = [predict_times(candidates, packet, style) for packet, _ in recent]
    if any(normal not in scores or not isfinite(scores[normal]) for scores in scenarios):
        return {**reply, "phase": "insufficient", "reason": "The car model could not reconstruct all recent reference passes. Check the loaded setup and record a fresh pass."}
    med_time = median(packet["seconds"] for packet, _ in recent)
    run_mad = median(abs(packet["seconds"] - med_time) for packet, _ in recent)
    # Practical resolution floor plus observed within-driver spread. The
    # scenario range is a sensitivity check, not a statistical interval.
    floor = max(0.08, 0.005 * med_time, run_mad)
    eligible = set.intersection(*(set(scores) for scores in scenarios))
    selected = candidates[0]
    selected_gains = [0.0] * len(recent)
    best_score = 0.0
    for candidate in candidates[1:]:
        key = candidate["id"]
        if key not in eligible:
            continue
        gains = [scores[normal] - scores[key] for scores in scenarios]
        if not all(isfinite(g) for g in gains):
            continue
        lower = min(gains)
        if lower > floor and lower > best_score:
            selected, selected_gains, best_score = candidate, gains, lower
    shift_mid = round(median(rpm for _, rpm, _ in observations))
    style_text = f"Median upshift {shift_mid:,} RPM across {len(observations)} shifts in {len(recent)} passes."
    launches = [packet.get("launch_rpm") for packet, _ in recent]
    if all(isinstance(value, (float, int)) and isfinite(value) and value > 0 for value in launches):
        style_text += f" Median launch {round(median(launches)):,} RPM."
    gain = median(selected_gains)
    if eligible == {normal}:
        return {**reply, "phase": "insufficient", "style": style_text, "reference_seconds": med_time,
                "passes_used": len(recent), "reason": "The reconstructed runs or grip/DRS limits leave no "
                "comparable change across these passes. Check the loaded setup and capture another pass."}
    if selected["id"] == normal:
        reason = ("Keep your normal setup. The projected changes did not consistently clear "
                  f"the {floor:.2f} s comparison margin on your recorded drives.")
    else:
        reason = (f"The car model projects a {gain:.2f} s median improvement over your normal setup "
                  f"with your shift pattern. An in-game pass can check the estimate.")
    return {**reply, "candidate_id": selected["id"], "phase": "ready", "style": style_text,
            "reason": f"{reason} {rejected}".strip(), "reference_seconds": med_time, "proposed_seconds": med_time - gain,
            "estimated_gain": gain, "gain_range": (min(selected_gains), max(selected_gains)),
            "shift_rpms": style["shift_rpms"], "shift_delay_s": style["shift_delay_s"],
            "margin_seconds": floor, "passes_used": len(recent)}
