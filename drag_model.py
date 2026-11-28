"""Longitudinal approximation for the stock Lotus Exos 125 S1 on Drag 1000m.

The torque, aero coefficients, wing areas/positions, inertias, masses and
gearbox timings below come from the installed car archive identified in
catalog.CAR_DATA_SHA256. The integration is an approximation of the straight,
not a second implementation of Assetto Corsa's tyre or aerodynamic solver.
"""
import math
import statistics
from dataclasses import dataclass


LIMITER_RPM = 18000
RPM_PER_RAD_S = 60 / (2 * math.pi)
# power.lut, Nm at intervals of 1000 rpm
TORQUE_NM = (100, 145, 160, 170, 188, 196, 203, 219, 224, 241, 273,
             292, 288, 290, 293, 293, 288, 275, 258, 228, 0)
# wing_{front,rear}_AOA_CD/CL.lut at the 0..30 garage angles.
FRONT_CD = (.0276, .0314, .0352, .039, .0428, .0466, .0504, .0542, .058, .0618,
            .0656, .0694, .0732, .077, .0808, .0846, .0922, .096, .1036, .1112,
            .1188, .1264, .1302, .137, .140, .143, .146, .149, .149, .149, .149)
REAR_CD = (.0183, .0331, .0379, .0427, .0475, .0523, .0571, .0619, .0667, .0715,
           .0763, .0811, .0859, .0907, .0955, .1003, .1051, .1099, .1147, .1195,
           .1243, .1291, .1339, .1387, .1435, .1483, .1531, .1579, .1627, .1675, .17)
FRONT_CL = (.08, .09, .1, .123, .146, .169, .192, .215, .238, .261, .284, .307,
            .33, .353, .376, .399, .422, .445, .468, .491, .514, .537, .56, .583,
            .606, .629, .652, .65, .65, .65, .65, .65)
# The source has two entries at 2 degrees. Use their mean there and linear
# interpolation at 3 degrees. This coefficient only affects the tractive cap.
REAR_CL = (.025, .108, .120, .126, .132, .14, .148, .156, .164, .172, .18, .188,
           .196, .204, .212, .22, .228, .236, .244, .252, .26, .268, .276, .284,
           .292, .3, .318, .326, .334, .352, .352)
_DEVELOPED = {"wing_front", "wing_rear", "final_drive_ratio",
              *(f"gear_{i}_ratio" for i in range(1, 7))}
_SETUP_KEYS = {"WING_1", "WING_2", "FINAL_RATIO", *(f"INTERNAL_GEAR_{i}" for i in range(2, 8))}


def _clip(value, low, high):
    return max(low, min(high, value))


def _torque(rpm):
    index = _clip(rpm / 1000, 0, len(TORQUE_NM) - 1.00001)
    n = int(index)
    return TORQUE_NM[n] + (index - n) * (TORQUE_NM[n + 1] - TORQUE_NM[n])


def ideal_shift_rpm(ratio_current, ratio_next):
    """First high-RPM crossover of the old and new gear's wheel torque."""
    if not 0 < ratio_next < ratio_current:
        raise ValueError("Forward gear reductions must decrease between upshifts.")
    spacing = ratio_next / ratio_current

    def difference(rpm):
        return _torque(rpm) - spacing * _torque(rpm * spacing)

    previous = difference(14000)
    for rpm in range(14025, LIMITER_RPM + 1, 25):
        current = difference(rpm)
        if current <= 0 < previous:
            return rpm - 25 + 25 * previous / (previous - current)
        previous = current
    return LIMITER_RPM


def validate_trace(run):
    """Check units, endpoint coverage and timing continuity for crash-safe reuse."""
    if not isinstance(run, dict):
        return False
    trace = run.get("trace")
    if not isinstance(trace, list) or len(trace) < 30:
        return False
    last_t = last_x = None
    try:
        for row in trace:
            t, x, v, rpm, gear, throttle, brake = (
                row["t"], row["distance_m"], row["speed_kmh"], row["rpm"],
                row["gear"], row["throttle"], row.get("brake", 0))
            if not all(isinstance(n, (float, int)) and math.isfinite(n)
                       for n in (t, x, v, rpm, gear, throttle, brake)):
                return False
            if not (0 <= v <= 500 and 0 <= rpm <= 24000 and type(gear) is int and gear in range(7)
                    and 0 <= throttle <= 1.01 and 0 <= brake <= 1.01):
                return False
            if last_t is not None and (not 0 < t - last_t <= .41 or x < last_x - .6):
                return False
            last_t, last_x = t, x
        seconds = run["seconds"]
        return (8 < seconds <= 120 and abs(last_t - seconds) < .5
                and abs(trace[0]["distance_m"]) < 5 and abs(trace[0]["t"]) < .5
                and 995 <= last_x <= 1030)
    except (TypeError, ValueError, KeyError):
        return False


def _ratios(features):
    return tuple(features[f"gear_{g}_ratio"] * features["final_drive_ratio"] for g in range(1, 7))


def _areas(front, rear):
    # Body 1.3 m² × CD .60, rear diffuser 1.5 m² × .05 at nominal height.
    # The 1.5 m² wings act 2.50 m ahead / 1.80 m behind the center of mass,
    # with 3.20 m wheelbase and 46% static front weight.
    cda = .855 + 1.5 * (FRONT_CD[front] + REAR_CD[rear])
    # Front and rear diffusers at one degree contribute to rear normal load.
    # Unit height multipliers and level pitch throughout this flat-strip model.
    rear_cla = 1.06 + 1.5 * ((.54 - 2.50 / 3.20) * FRONT_CL[front]
                             + (.54 + 1.80 / 3.20) * REAR_CL[rear])
    return cda, rear_cla


def _controls_by_distance(trace):
    """Driver throttle/brake schedule with brief gear change interruptions removed."""
    changes = [b["t"] for a, b in zip(trace, trace[1:]) if a["gear"] != b["gear"]]
    groups = [[] for _ in range(40)]
    for row in trace:
        if row["gear"] and all(abs(row["t"] - t) > .15 for t in changes):
            index = int(_clip(row["distance_m"] // 25, 0, len(groups) - 1))
            groups[index].append((row["throttle"], row.get("brake", 0)))
    controls = []
    for group in groups:
        if group:
            controls.append((statistics.median(v[0] for v in group), statistics.median(v[1] for v in group)))
        else:
            controls.append(controls[-1] if controls else (1., 0.))
    return controls


@dataclass
class _TrackPass:
    x: float
    v: float
    elapsed: float
    mass: float
    radius: float
    density: float
    efficiency: float
    controls: list
    slips: bool
    drs: bool


def _from_pass(run, normal):
    trace = run["trace"]
    ratios = _ratios(normal)
    settled = [row for row in trace if row["speed_kmh"] >= 120 and row["gear"] >= 2 and row["rpm"] > 4000]
    if len(settled) < 10:
        raise ValueError("Too little sustained forward-gear telemetry for this pass.")
    radius = statistics.median(row["speed_kmh"] / 3.6 * ratios[row["gear"] - 1] * RPM_PER_RAD_S / row["rpm"]
                               for row in settled)
    # 325 mm unloaded nominal rear radius across stock dry compounds.
    if not .275 < radius < .365:
        raise ValueError("The observed speed and RPM are inconsistent with the selected setup.")
    # Use matched first gearing and the observed start until the first sustained
    # first-gear acceleration. This retains clutch release and initial wheelspin.
    first = next((row for row in trace if row["gear"] == 1 and 45 <= row["speed_kmh"] < 120), None)
    if not first:
        raise ValueError("No usable first-gear launch section in this pass.")
    conditions = run.get("conditions") or {}
    fuel = conditions.get("fuel_l", 20)
    mass = 735 + .74 * _clip(fuel if isinstance(fuel, (float, int)) and math.isfinite(fuel) else 20, 0, 200)
    density = conditions.get("air_density", 1.225)
    density = _clip(density if isinstance(density, (float, int)) and math.isfinite(density) else 1.225, .85, 1.40)
    base_cda, _ = _areas(int(normal["wing_front"]), int(normal["wing_rear"]))
    efficiencies = []
    for i, row in enumerate(trace):
        if i < 4 or row["gear"] < 2 or row["speed_kmh"] < 125:
            continue
        old = trace[i - 4]
        if (old["gear"] != row["gear"] or old["throttle"] < .88 or row["throttle"] < .88
                or max(old.get("brake", 0), row.get("brake", 0)) > .02
                or max(old["rpm"], row["rpm"]) > LIMITER_RPM - 450):
            continue
        dt = row["t"] - old["t"]
        if not .12 <= dt <= .65:
            continue
        speed = (old["speed_kmh"] + row["speed_kmh"]) / 7.2
        accel = (row["speed_kmh"] - old["speed_kmh"]) / (3.6 * dt)
        ratio = ratios[row["gear"] - 1]
        effective_mass = mass + 50 + .06 * (ratio / radius) ** 2
        resist = .5 * density * base_cda * speed ** 2 + .012 * mass * 9.81
        thrust = _torque((old["rpm"] + row["rpm"]) / 2) * ratio / radius
        measured = (effective_mass * accel + resist) / (thrust * (old["throttle"] + row["throttle"]) / 2)
        if .35 < measured < 1.6:
            efficiencies.append(measured)
    efficiency = _clip(statistics.median(efficiencies), .65, 1.12) if len(efficiencies) > 8 else .94
    spin_seconds = 0.
    for a, b in zip(trace, trace[1:]):
        if 30 <= b["speed_kmh"] < 120 and b["distance_m"] < 120 and b["gear"] >= 1:
            wheel = b.get("rear_wheel_rad_s")
            if isinstance(wheel, (int, float)) and wheel > 0:
                road_speed = wheel * radius
            else:
                road_speed = b["rpm"] * radius / (ratios[b["gear"] - 1] * RPM_PER_RAD_S)
            if road_speed > b["speed_kmh"] / 3.6 * 1.18:
                spin_seconds += b["t"] - a["t"]
    return _TrackPass(first["distance_m"], first["speed_kmh"] / 3.6, first["t"], mass,
                      radius, density, efficiency, _controls_by_distance(trace),
                      spin_seconds > .45, any(row.get("drs", False) for row in trace))


def _simulate(vehicle, features, shifts, interruption):
    ratios = _ratios(features)
    cda, rear_cla = _areas(int(features["wing_front"]), int(features["wing_rear"]))
    radius, mass = vehicle.radius, vehicle.mass
    threshold = [(_clip(rpm, 4000, LIMITER_RPM) / RPM_PER_RAD_S) * radius / ratio
                 for rpm, ratio in zip(shifts[:5], ratios)]
    top_speed = LIMITER_RPM / RPM_PER_RAD_S * radius / ratios[-1]
    eq_masses = [mass + 50 + .06 * (ratio / radius) ** 2 for ratio in ratios]
    x, v, elapsed, gear, cut = vehicle.x, vehicle.v, vehicle.elapsed, 0, 0.
    while x < 1000 - 1e-7:
        if gear < 5 and not cut and v >= threshold[gear] - 1e-7:
            gear += 1
            cut = interruption
        ratio = ratios[gear]
        q = .5 * vehicle.density * v * v
        drag = q * cda + .012 * mass * 9.81
        gas, brake = vehicle.controls[min(39, int(x // 25))]
        wheel = _torque(v * ratio / radius * RPM_PER_RAD_S) * vehicle.efficiency * ratio / radius * gas
        # RWD rear axle static load, wing/diffuser load, and longitudinal
        # weight transfer. Effective mu and CG height are approximations.
        traction = 1.45 * (.54 * mass * 9.81 + q * rear_cla) / (1 - 1.45 * .32 / 3.2)
        accel = ((0 if cut else min(wheel, traction)) - drag) / eq_masses[gear] - 12 * brake
        if gear == 5 and v >= top_speed:
            accel = min(accel, 0.)
        distance = min(3., 1000 - x)
        if cut:
            distance = min(distance, max(1e-7, v * cut + .5 * accel * cut ** 2))
        elif gear < 5 and accel > 0 and v < threshold[gear]:
            to_shift = (threshold[gear] ** 2 - v ** 2) / (2 * accel)
            distance = min(distance, max(1e-7, to_shift))
        new_v = math.sqrt(max(1., v * v + 2 * accel * distance))
        if gear == 5:
            new_v = min(new_v, max(top_speed, v))
        dt = 2 * distance / (v + new_v)
        cut = max(0., cut - dt) if cut > dt + 1e-7 else 0.
        x, v, elapsed = x + distance, new_v, elapsed + dt
        if elapsed > 120:
            return math.inf
    return elapsed


def pass_issue(run, normal_features):
    """Explain missing or unusable telemetry while the driver is still collecting runs."""
    if not validate_trace(run):
        return "Incomplete speed, RPM or timing coverage for the full 1,000 m."
    try:
        _from_pass(run, normal_features)
    except ValueError as exc:
        return str(exc)
    return None


def predict_times(candidates, run, style):
    """Paired model estimates anchored to this run's measured elapsed time.

    Exclude unrelated adjustments, changed first overall gearing, rear wing
    changes with DRS active, and aero changes on a spin-heavy launch. Refuse
    extrapolation when the normal setup's simulated pass misses grossly.
    """
    if not candidates or not validate_trace(run):
        return {}
    normal = candidates[0]
    base = normal["features"]
    try:
        vehicle = _from_pass(run, base)
    except ValueError:
        return {}
    expected = run["seconds"]
    normal_id = normal["id"]
    predicted = {normal_id: expected}
    baseline_gearing = _ratios(base)
    fallback = [ideal_shift_rpm(r, n) if n < r else LIMITER_RPM
                for r, n in zip(baseline_gearing, baseline_gearing[1:])]
    by_candidate = style.get("shift_rpms_for", {})
    shifts = style.get("shift_rpms", fallback)
    interruption = _clip(style.get("shift_delay_s", .07), .05, .7)
    normal_sim = _simulate(vehicle, base, by_candidate.get(normal_id, shifts), interruption)
    if abs(normal_sim - expected) > max(1.4, .10 * expected):
        return predicted
    for candidate in candidates[1:]:
        features = candidate["features"]
        changed = {key for key in base if base[key] != features.get(key)}
        if changed - _DEVELOPED or set(candidate.get("changes", {})) - _SETUP_KEYS:
            continue
        if not math.isclose(_ratios(features)[0], baseline_gearing[0], rel_tol=1e-5):
            continue
        if vehicle.slips and changed & {"wing_front", "wing_rear"}:
            continue
        if vehicle.drs and "wing_rear" in changed:
            continue
        key = candidate["id"]
        alternative = _simulate(vehicle, features, by_candidate.get(key, shifts), interruption)
        if math.isfinite(alternative):
            predicted[key] = expected + (alternative - normal_sim)
    return predicted
