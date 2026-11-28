import unittest
from unittest.mock import patch

from style_model import _events, _irregular_gears, _personal_policy, compatible_conditions, inspect_saved_drag_run, recommend_personal


def candidates():
    gears = [2.5, 1.89, 1.52, 1.31, 1.13, 1.0]
    features = {f"gear_{gear}_ratio": value for gear, value in enumerate(gears, 1)}
    return [{"id": name, "features": dict(features)} for name in ("baseline", "short", "long")]


def run(seconds=16.0, rpm=15000):
    trace = [{"t": i / 20, "gear": gear, "rpm": speed}
             for i, (gear, speed) in enumerate(((1, rpm-200), (1, rpm), (0, rpm-300),
                                                (2, rpm-2500), (2, rpm), (3, rpm-2500)))]
    return {"method": "live", "candidate_id": "baseline", "seconds": seconds, "details": {"trace": trace}}


class PersonalTests(unittest.TestCase):
    def test_saved_run_diagnosis_uses_its_bound_snapshot(self):
        from catalog import build_personal_catalog, render_setup
        from storage import BASELINE
        from tests.drag_model import synthetic_pass
        content = BASELINE.read_bytes()
        packet = synthetic_pass(build_personal_catalog(content)[0]["features"])
        row = {"candidate_id": "baseline", "method": "live", "seconds": packet["seconds"], "details": packet}
        self.assertIsNone(inspect_saved_drag_run(row, content))
        mismatch = inspect_saved_drag_run(row, render_setup(content, {"FINAL_RATIO": 5}))
        self.assertIn("gearing differs", mismatch)
        self.assertIsNone(inspect_saved_drag_run({**row, "method": "circuit"}, content))
        self.assertIsNone(inspect_saved_drag_run(row, None))

    def test_previous_grid_passes_match_grid_verification_only(self):
        self.assertTrue(compatible_conditions({}, {"start_reference": "marked_grid"}))
        self.assertFalse(compatible_conditions({}, {"start_reference": "practice_spawn"}))

    def test_shift_events_preserve_outgoing_gear_through_neutral(self):
        observed = _events(run()["details"]["trace"])
        self.assertEqual([(g, r) for g, r, _ in observed], [(1, 15000), (2, 15000)])
        self.assertAlmostEqual(observed[0][2], 0.05)
        self.assertIsNone(observed[1][2])

    def test_irregular_shift_pattern(self):
        seq = lambda gears: [{"t": i / 20, "gear": g} for i, g in enumerate(gears)]
        self.assertFalse(_irregular_gears(seq([1]*5 + [0] + [2]*5 + [3]*8)))
        self.assertTrue(_irregular_gears(seq([1]*5 + [3]*5 + [4]*6)))
        self.assertTrue(_irregular_gears(seq([1]*5 + [2]*6 + [1]*5)))

    def test_policy_retains_personal_gear_habits_and_generalizes(self):
        pool = candidates()
        low = [(1, 11500, None), (2, 13000, 0.07), (3, 14000, None)] * 3
        high = [(1, 14700, None), (2, 16200, 0.07), (3, 17200, None)] * 3
        low_fit = _personal_policy(pool, low)
        high_fit = _personal_policy(pool, high)
        self.assertGreater(high_fit["shift_rpms"][4] - low_fit["shift_rpms"][4], 2000)
        self.assertGreater(low_fit["shift_rpms"][2] - low_fit["shift_rpms"][0], 1800)
        self.assertAlmostEqual(low_fit["shift_rpms"][1], 13000, delta=250)
        self.assertAlmostEqual(low_fit["shift_delay_s"], 0.07)

    @patch("style_model.pass_issue", return_value=None)
    @patch("style_model.validate_trace", side_effect=lambda packet: bool(packet.get("trace")))
    def test_requires_live_traces_from_same_setup(self, *_):
        data = [run(), {**run(), "candidate_id": "long"}, {**run(), "method": "game"},
                {**run(), "details": {}}, run()]
        result = recommend_personal(candidates(), data)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["phase"], "capture")
        self.assertIsNone(result["candidate_id"])

    @patch("style_model.validate_trace", return_value=True)
    @patch("style_model.pass_issue", return_value=None)
    @patch("style_model.predict_times")
    def test_uses_personal_paired_predictions_and_rejects_marginal_gains(self, score, *_):
        def scores(pool, packet, policy):
            base = packet["seconds"]
            margin = 0.6 if policy["shift_rpms"][0] < 14000 else -0.6
            return {"baseline": base, "short": base - margin, "long": base + margin}
        score.side_effect = scores
        pool = candidates()
        for shift, expected in ((12500, "short"), (17000, "long")):
            result = recommend_personal(pool, [run(t, shift) for t in (15.9, 16.0, 16.1)])
            self.assertEqual(result["candidate_id"], expected)
            self.assertFalse(result["verified"])
            self.assertAlmostEqual(result["estimated_gain"], 0.6)
            self.assertEqual(result["reference_seconds"], 16.0)
        score.side_effect = lambda pool, packet, policy: {"baseline": 16.0, "short": 15.99}
        result = recommend_personal(pool, [run()] * 3)
        self.assertEqual(result["candidate_id"], "baseline")
        self.assertEqual(result["estimated_gain"], 0)
        score.side_effect = lambda pool, packet, policy: {"baseline": 16.0}
        result = recommend_personal(pool, [run()] * 3)
        self.assertEqual(result["phase"], "insufficient")
        self.assertIsNone(result["candidate_id"])

    @patch("style_model.pass_issue", return_value=None)
    @patch("style_model.validate_trace", return_value=True)
    def test_conditions_pool_against_latest_valid_pass(self, *_):
        slow = {"tyre_compound": "hard", "air_c": 20, "surface_grip": 0.98}
        fast = {"tyre_compound": "soft", "air_c": 20, "surface_grip": 0.98}
        self.assertTrue(compatible_conditions(slow, {**slow, "air_c": 21.0}))
        self.assertFalse(compatible_conditions(slow, fast))
        self.assertFalse(compatible_conditions(fast, {**fast, "fuel_l": 2}))
        self.assertFalse(compatible_conditions(fast, {**fast, "surface_grip": 0.95}))
        rows = [run() for _ in range(4)]
        for row, conditions in zip(rows, [slow, slow, slow, fast]):
            row["details"]["conditions"] = conditions
        result = recommend_personal(candidates(), rows)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["reference_conditions"], fast)
        self.assertIn("different launch conditions", result["reason"])

    def test_end_to_end_same_setup_traces(self):
        from catalog import build_personal_catalog
        from storage import BASELINE
        from tests.drag_model import synthetic_pass
        pool = build_personal_catalog(BASELINE)
        proposals = []
        for shift in (12500, 17700):
            packets = [synthetic_pass(pool[0]["features"], shift_rpm=shift+delta) for delta in (0, 35, -35)]
            runs = [{"candidate_id": pool[0]["id"], "method": "live", "seconds": p["seconds"], "details": p}
                    for p in packets]
            result = recommend_personal(pool, runs)
            self.assertEqual(result["phase"], "ready")
            self.assertIn(result["candidate_id"], {c["id"] for c in pool})
            self.assertEqual(result["passes_used"], 3)
            self.assertFalse(result["verified"])
            proposals.append(result["candidate_id"])
        self.assertNotEqual(proposals[0], proposals[1])
