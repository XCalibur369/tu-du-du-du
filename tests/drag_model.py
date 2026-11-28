"""Tests and synthetic pass fixtures for the drag physics estimator."""
import copy
import math
import unittest

from catalog import build_personal_catalog
from drag_model import LIMITER_RPM, RPM_PER_RAD_S, ideal_shift_rpm, predict_times, validate_trace
from storage import BASELINE


def synthetic_pass(features, shift_rpm=16100):
    """Independent fixed-time reference fixture with simplified drag and grip."""
    gear, x, v, t, cut = 1, 0., 1 / 3.6, 0., 0.
    radius, dt = .32, .05
    ratios = [features[f"gear_{g}_ratio"] * features["final_drive_ratio"] for g in range(1, 7)]
    trace = []
    while x < 1000:
        rpm = v * ratios[gear - 1] * RPM_PER_RAD_S / radius
        trace.append(dict(t=t, distance_m=x, speed_kmh=v * 3.6, rpm=max(3500, round(rpm)),
                          gear=gear, throttle=1., brake=0., rear_wheel_rad_s=v / radius))
        if rpm >= shift_rpm and gear < 6:
            gear += 1
            cut = .07
        nm = 267 + 20 * math.cos((rpm - 13500) / 3000)
        wheel = 0 if cut > 0 else min(8200 + v*v*.85, .94 * nm * ratios[gear - 1] / radius)
        accel = (wheel - .76 * v*v - 95) / (805 + .055 * (ratios[gear - 1] / radius)**2)
        new_v = v + dt * accel
        x += .5 * (new_v + v) * dt
        v, t, cut = new_v, t + dt, max(0, cut - dt)
    trace.append(dict(t=t, distance_m=x, speed_kmh=v * 3.6, rpm=int(v * ratios[gear - 1] * RPM_PER_RAD_S / radius),
                      gear=gear, throttle=1., rear_wheel_rad_s=v/radius))
    return {"seconds": t, "trace": trace}


class PhysicsTests(unittest.TestCase):
    def setUp(self):
        self.catalog = build_personal_catalog(BASELINE)
        self.reference = self.catalog[0]
        self.data = synthetic_pass(self.reference["features"])
        self.style = {"shift_rpms": [16100] * 5, "shift_delay_s": .07}

    def _candidate(self, name, **changes):
        return {"id": name, "features": {**self.reference["features"], **changes}}

    def test_calibrated_counterfactual_scope(self):
        pool = [self.reference, self._candidate("low", wing_front=0, wing_rear=0),
                self._candidate("identical"), self._candidate("pressure", pressure_front_psi=12),
                self._candidate("first", gear_1_ratio=1.5), self._candidate("final", final_drive_ratio=4)]
        scores = predict_times(pool, self.data, self.style)
        self.assertEqual(set(scores), {"baseline", "identical", "low"})
        self.assertEqual(scores["baseline"], self.data["seconds"])
        self.assertAlmostEqual(scores["baseline"], scores["identical"])
        self.assertGreater(scores["baseline"] - scores["low"], .08)

    def test_physical_prior_and_driver_shift_behavior(self):
        close = ideal_shift_rpm(1, .96)
        self.assertLess(close, LIMITER_RPM)
        self.assertEqual(ideal_shift_rpm(1, .75), LIMITER_RPM)
        pool = [self.reference, self._candidate("long_fifth", gear_5_ratio=.9696)]
        early = predict_times(pool, self.data, self.style)
        late = predict_times(pool, self.data, {"shift_rpms": [17500] * 5})
        self.assertIn("long_fifth", late)
        self.assertGreater(abs(early["long_fifth"] - late["long_fifth"]), .005)

    def test_protects_launch_and_suppresses_unsupported_aero_estimate(self):
        pool = [self.reference, self._candidate("less_rear", wing_rear=0),
                self._candidate("less_front", wing_front=0)]
        trace = self.data["trace"]
        trace[len(trace)//2]["drs"] = True
        scores = predict_times(pool, self.data, self.style)
        self.assertEqual(set(scores), {"baseline", "less_front"})
        for row in trace:
            if row["distance_m"] < 100:
                row["rear_wheel_rad_s"] *= 1.35
        self.assertEqual(set(predict_times(pool, self.data, self.style)), {"baseline"})

    def test_invalid_traces_and_large_baseline_misfit(self):
        self.assertTrue(validate_trace(self.data))
        bad_speed = copy.deepcopy(self.data)
        bad_speed["trace"][35]["speed_kmh"] = float("nan")
        self.assertFalse(validate_trace(bad_speed))
        self.assertFalse(validate_trace({"seconds": 17.5}))
        bad_clock = copy.deepcopy(self.data)
        for point in bad_clock["trace"]:
            point["t"] *= 1.4
        bad_clock["seconds"] *= 1.4
        scores = predict_times(self.catalog[:3], bad_clock, self.style)
        self.assertEqual(set(scores), {"baseline"})

    def test_three_normal_passes_can_produce_different_setups_by_driver(self):
        from style_model import recommend_personal

        selected = []
        for shift in (13000, 17800):
            packets = [synthetic_pass(self.reference["features"], shift + delta)
                       for delta in (-80, 0, 80)]
            runs = [{"method": "live", "seconds": p["seconds"], "candidate_id": "baseline",
                     "details": p} for p in packets]
            result = recommend_personal(self.catalog, runs)
            self.assertEqual(result["phase"], "ready")
            self.assertFalse(result["verified"])
            selected.append(result["candidate_id"])
        self.assertNotEqual(selected[0], selected[1])
