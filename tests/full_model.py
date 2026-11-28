"""Synthetic engineering fixtures only. Nothing here is a human training prior."""
import copy
import json
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

from full_setup import (FIELDS, SCHEMA, SCHEMA_HASH, SETUP_DIM, read_setup, audit_setup,
                        render_full_setup, setup_vector, decoded, validate_candidate)
from capture_channels import read_channels, read_conditions
from learning_data import (CHANNELS, RUN_DIM, Normalizer, audit_dataset, record_issues,
                           episodes, split_drivers, context_key, merge_datasets)
from track_features import track_geometry
from neural_model import PerformancePredictor, prepared_record, make_batch, objective
from train_model import train, load_bundle, Cancelled, conformal_radius
from setup_search import search, compare_runs
from storage import BASELINE


def fixture_setup():
    # Clamp only the isolated fixture. Production explicitly refuses silent fixes.
    values = read_setup(BASELINE)
    for k, v in list(values.items()):
        options = FIELDS[k]["raw"]
        if options and v not in options:
            values[k] = min(options, key=lambda x: abs(x-v))
    return values


def fixture_record(driver=0, run=0, wing=21):
    settings = fixture_setup() | {"WING_1": wing}
    seconds = 16 + driver*.008 + (wing-21)*.025
    times = np.linspace(0, seconds, 81)
    conditions = dict(air_c=20., road_c=27., air_density=1.2, surface_grip=1., fuel_l=24.,
                      ballast_kg=0., auto_shift=0, auto_clutch=0, auto_blip=0, stability=0,
                      tyre_blankets=1, fuel_rate=1., tyre_rate=1., damage_rate=1., start_reference="marked_grid")
    geo = track_geometry("ks_drag", "drag1000", "drag_1000", conditions)
    trace = [dict(t=float(t), distance_m=float(t/seconds*geo["length_m"]), speed_kmh=float(320*t/seconds),
                  rpm=float(9000+3000*t/seconds), throttle=.95, brake=0., gear=min(6, 1+int(t/3)),
                  rear_slip=.1, steering=0., ai_controlled=0) for t in times]
    return {"id": f"fixture/{driver}/{run}", "driver": f"fixture/{driver}", "session": f"fixture-session/{driver}",
            "timestamp": f"2026-01-01T00:{run:02d}:00+00:00", "seconds": seconds,
            "car": SCHEMA["car"], "car_hash": SCHEMA["car_data_sha256"], "track": "ks_drag", "layout": "drag1000",
            "kind": "drag_1000", "conditions": conditions, "trace": trace, "setup": settings,
            "setup_confirmed": True, "human": True, "validation_issue": None,
            "source": "human_game_capture", "geometry": geo}


def fixture_dataset():
    return {"version": 1, "schema_hash": SCHEMA_HASH,
            "records": [fixture_record(d, i, 21 if i < 3 else 10+(i % 8)) for d in range(20) for i in range(14)]}


class FullSetupTests(unittest.TestCase):
    def test_all_sample_fields_captured_and_raw_clicks_decoded(self):
        sample = read_setup(BASELINE)
        self.assertEqual(len(sample), 62)
        self.assertTrue(set(sample) <= set(FIELDS))
        self.assertAlmostEqual(decoded("CAMBER_LF", -49), -4.9)
        self.assertEqual(decoded("ARB_FRONT", 0), 30000)
        self.assertEqual(decoded("DAMP_BUMP_LF", 10), 10000)
        self.assertEqual(decoded("ROD_LENGTH_LF", 25), 150)
        self.assertTrue(any("DAMP_FAST" in issue for issue in audit_setup(sample)))
        self.assertEqual(len(setup_vector(fixture_setup())), SETUP_DIM)

    def test_export_all_fields_preserves_comments_and_unknown_text(self):
        original = b"; keep this exact comment\r\n" + b"".join(f"[{k}]\r\nVALUE={v} ; retained\r\n\r\n".encode() for k, v in fixture_setup().items())
        edited = render_full_setup(original, {"CAMBER_LF": -40, "PRESSURE_RF": 16, "SPRING_RATE_LR": 75, "DIFF_COAST": 50})
        self.assertEqual(read_setup(edited)["CAMBER_LF"], -40)
        self.assertEqual(original.count(b"; retained"), edited.count(b"; retained"))
        self.assertTrue(edited.startswith(b"; keep this exact comment\r\n"))
        with self.assertRaises(ValueError): render_full_setup(BASELINE, {"FUEL": 10})
        with self.assertRaises(ValueError): render_full_setup(original, {"FF_FEEDBACK": 90})
        with self.assertRaises(ValueError): render_full_setup(original, {"PRESSURE_LF": 99})

    def test_gear_order_and_unknown_parameter_are_rejected(self):
        with self.assertRaises(ValueError): validate_candidate(fixture_setup() | {"INTERNAL_GEAR_2": 6, "INTERNAL_GEAR_3": 0})
        self.assertTrue(audit_setup(fixture_setup() | {"UNKNOWN_PHYSICS": 1}))


class CaptureAndDataTests(unittest.TestCase):
    def test_extended_offsets_and_optional_fields(self):
        p, g, s = bytearray(580), bytearray(284), bytearray(590)
        struct.pack_into("<f", p, 88, 17.)
        struct.pack_into("<f", p, 368, 85.)
        struct.pack_into("<f", p, 564, .6)
        struct.pack_into("<f", s, 468, 1.)
        struct.pack_into("<i", s, 488, 1)
        struct.pack_into("<f", s, 520, 5000.)
        channels = read_channels(p, g)
        self.assertEqual(channels["pressure_psi_lf"], 17.)
        self.assertEqual(channels["inner_c_lf"], 85.)
        self.assertAlmostEqual(channels["brake_bias"], .6)
        self.assertNotIn("brake_bias", read_channels(p[:420], g))
        c = read_conditions(p, g, s)
        self.assertEqual(c["auto_clutch"], 1)
        self.assertEqual(c["fuel_rate"], 1)
        self.assertEqual(c["track_length_m"], 5000.)

    def test_circuit_trace_is_complete_and_not_next_lap_telemetry(self):
        from tests.circuit_timer import Drive
        d = Drive()
        d.sample(99, 0, 0)
        d.sample(0, 0, 0, conditions={"fuel_l": 20}, channels={"pressure_psi_lf": 17})
        for n in range(1, 100):
            d.sample(n, 0, 0, channels={"pressure_psi_lf": 17})
        result = d.sample(0, 1, 10000, channels={"pressure_psi_lf": 99})["result"]
        self.assertEqual(result["conditions"]["fuel_l"], 20)
        self.assertEqual(len(result["trace"]), 100)
        self.assertEqual(result["trace"][-1]["t"], 9.9)
        self.assertEqual(result["trace"][-1]["pressure_psi_lf"], 17)

    def test_practice_distance_does_not_become_1021_metres(self):
        geo = track_geometry("ks_drag", "drag1000", "drag_1000", {"start_reference": "practice_spawn"})
        self.assertEqual(geo["length_m"], 1000.)

    def test_audit_missing_provenance_incomplete_trace_and_duplicate_import(self):
        r = fixture_record()
        self.assertEqual(record_issues(r), [])
        for key in ("setup_confirmed", "human", "geometry"):
            broken = dict(r); broken.pop(key)
            self.assertTrue(record_issues(broken))
        bad = copy.deepcopy(r); bad["trace"][20]["t"] = 0
        self.assertTrue(record_issues(bad))
        ds = {"version": 1, "schema_hash": SCHEMA_HASH, "records": [r]}
        self.assertEqual(len(merge_datasets(ds, ds)["records"]), 1)
        ds2 = copy.deepcopy(ds); ds2["records"][0]["seconds"] += 1
        with self.assertRaises(ValueError): merge_datasets(ds, ds2)

    def test_missing_channel_masks_differ_from_measured_zero(self):
        r = fixture_record(); norm = Normalizer.fit([r]); x = norm.run(r)
        steering = CHANNELS.index("steering"); pressure = CHANNELS.index("pressure_psi_lf")
        self.assertTrue(np.all(x[len(CHANNELS)+steering] == 1))
        self.assertTrue(np.all(x[len(CHANNELS)+pressure] == 0))

    def test_copied_telemetry_cannot_impersonate_independent_drivers(self):
        a = fixture_record(); b = copy.deepcopy(a)
        b["id"], b["driver"] = "copy", "other-driver"
        report, good = audit_dataset({"version": 1, "schema_hash": SCHEMA_HASH, "records": [a, b]})
        self.assertEqual(good, [])
        self.assertTrue(all("Identical telemetry" in e["reasons"][0] for e in report["excluded"]))

    def test_incomplete_distance_or_vehicle_damage_excludes_run(self):
        r = fixture_record(); r["trace"][-1]["distance_m"] = 500
        self.assertTrue(any("declared distance" in s for s in record_issues(r)))
        r = fixture_record(); r["trace"][30]["damage_0"] = 20
        self.assertTrue(any("damage" in s for s in record_issues(r)))


class NeuralTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)

    def test_query_telemetry_cannot_change_model_inputs(self):
        a, b = fixture_record(), fixture_record(run=1, wing=10)
        norm = Normalizer.fit([a])
        cache = {r["id"]: prepared_record(r, norm) for r in (a, b)}
        batch = make_batch([([a], b)], cache)
        changed = copy.deepcopy(b)
        for p in changed["trace"]: p["speed_kmh"] *= 2; p["rpm"] += 3000
        cache[b["id"]] = prepared_record(changed, norm)
        other = make_batch([([a], changed)], cache)
        model = PerformancePredictor().eval()
        with torch.inference_mode():
            before, after = model(batch), model(other)
        self.assertTrue(torch.equal(before[0], after[0]))
        self.assertTrue(torch.equal(before[1], after[1]))
        self.assertFalse(torch.equal(batch["target_aux"], other["target_aux"]))
        self.assertTrue(torch.all(before[0][:, 0] <= before[0][:, 1]))
        self.assertTrue(torch.all(before[0][:, 1] <= before[0][:, 2]))

    def test_history_aggregation_is_order_invariant_and_masked(self):
        records = [fixture_record(run=i) for i in range(3)] + [fixture_record(run=3, wing=12)]
        norm = Normalizer.fit(records[:3]); cache = {r["id"]: prepared_record(r, norm) for r in records}
        model = PerformancePredictor().eval()
        a = make_batch([(records[:3], records[3])], cache)
        b = make_batch([(list(reversed(records[:3])), records[3])], cache)
        with torch.inference_mode():
            self.assertTrue(torch.allclose(model(a)[0], model(b)[0], atol=1e-6))
        loss = objective(model(a), a); loss.backward()
        self.assertTrue(all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None))

    def test_driver_splits_and_earlier_support(self):
        data = fixture_dataset(); split = split_drivers(data["records"])
        groups = [{r["driver"] for r in rows} for rows in split.values()]
        for i, group in enumerate(groups):
            for other in groups[i+1:]: self.assertFalse(group & other)
        for support, query in episodes(data["records"]):
            self.assertTrue(all(r["timestamp"] < query["timestamp"] for r in support))
            self.assertTrue(all(r["setup"] != query["setup"] for r in support))
            self.assertEqual(len({r["driver"] for r in support} | {query["driver"]}), 1)

    def test_real_training_serialization_calibration_and_checksum_in_temp(self):
        data = fixture_dataset()
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)/"fixture-model"
            manifest = train(data, folder, epochs=1)
            loaded, normalizer, models = load_bundle(folder, require_deployable=False)
            self.assertEqual(len(models), 5)
            self.assertEqual(loaded["splits"], manifest["splits"])
            train_ids = set(manifest["splits"]["train"]["runs"])
            expected = Normalizer.fit([r for r in data["records"] if r["id"] in train_ids])
            np.testing.assert_allclose(expected.mean, normalizer.mean)
            self.assertGreaterEqual(manifest["calibration_drivers"], 4)
            self.assertGreaterEqual(manifest["test"]["queries"], 10)
            weight = folder/"member_0.safetensors"
            weight.write_bytes(weight.read_bytes()+b"tampered")
            with self.assertRaises(ValueError): load_bundle(folder, require_deployable=False)

    def test_three_runs_cannot_create_a_prior_or_incomplete_model(self):
        data = {"version": 1, "schema_hash": SCHEMA_HASH, "records": [fixture_record(run=i) for i in range(3)]}
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)/"blocked"
            with self.assertRaises(ValueError): train(data, target, epochs=1)
            self.assertFalse(target.exists())

    def test_cancel_does_not_publish_a_model(self):
        event = threading.Event(); event.set()
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)/"cancelled"
            with self.assertRaises(Cancelled): train(fixture_dataset(), target, epochs=1, cancel=event)
            self.assertFalse((target/"manifest.json").exists())
            self.assertTrue((target/"incomplete.json").exists())

    def test_cached_personal_inference_matches_forward_pass(self):
        from setup_search import Predictor
        a, b, q = fixture_record(), fixture_record(run=1), fixture_record(run=2, wing=10)
        norm = Normalizer.fit([a, b]); models = [PerformancePredictor().eval() for _ in range(5)]
        manifest = {"log_interval_radius": 0., "contexts": {context_key(a): {
            "geometry_hash": a["geometry"]["hash"], "setups": [a["setup"], q["setup"]], "conditions": [a["conditions"]]}}}
        with patch("setup_search.load_bundle", return_value=(manifest, norm, models)):
            predictor = Predictor("test-only", [a, b]); prediction = predictor.predict([q["setup"]])[0]
        cache = {r["id"]: prepared_record(r, norm) for r in (a, b, q)}
        batch = make_batch([([a, b], q)], cache)
        with torch.inference_mode():
            expected = np.exp(np.median([m(batch)[0][0, 1].item() for m in models]))
        self.assertAlmostEqual(prediction["median_seconds"], expected, places=4)
        self.assertLessEqual(prediction["low_seconds"], prediction["median_seconds"])
        self.assertGreaterEqual(prediction["high_seconds"], prediction["median_seconds"])

    def test_calibration_requires_independent_drivers(self):
        a, q = fixture_record(), fixture_record(run=1, wing=10)
        with self.assertRaises(ValueError): conformal_radius(np.ones((5, 10, 3)), [([a], q)]*10)


class SearchAndVerificationTests(unittest.TestCase):
    def test_search_respects_locks_and_outputs_only_catalog_values(self):
        baseline = fixture_setup()
        r = fixture_record()
        class FakePredictor:
            def __init__(self, bundle, support):
                self.observed = [baseline, baseline | {"WING_1": 10, "FUEL": 10}]
                self.context = context_key(r); self.conditions = r["conditions"]
            def predict(self, candidates):
                return [dict(median_seconds=14+c["WING_1"]*.05, low_seconds=13.9+c["WING_1"]*.05,
                             high_seconds=14.1+c["WING_1"]*.05, ensemble_spread_seconds=.01) for c in candidates]
        with patch("setup_search.Predictor", FakePredictor):
            result = search("unused", [r], baseline, population=8, generations=2)
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(result["setup"]["FUEL"], baseline["FUEL"])
        self.assertEqual(result["setup"]["WING_1"], 10)
        validate_candidate(result["setup"])

    def test_weak_prediction_abstains(self):
        baseline = fixture_setup(); r = fixture_record()
        class Weak:
            def __init__(self, bundle, support):
                self.observed = [baseline, baseline | {"WING_1": 10}]
                self.context = context_key(r); self.conditions = r["conditions"]
            def predict(self, candidates):
                return [dict(median_seconds=16, low_seconds=14, high_seconds=18, ensemble_spread_seconds=1) for _ in candidates]
        with patch("setup_search.Predictor", Weak):
            result = search("unused", [r], baseline, population=8, generations=1)
        self.assertEqual(result["status"], "abstain")
        self.assertEqual(result["changes"], {})

    def test_manual_verification_needs_matched_pairs(self):
        a = [fixture_record(run=i) for i in (0, 2, 4)]
        b = [fixture_record(run=i, wing=10) for i in (1, 3, 5)]
        self.assertEqual(compare_runs(a[:2], b[:2])["status"], "waiting")
        result = compare_runs(a, b)
        self.assertEqual(result["status"], "measured_faster")
        self.assertGreater(result["low_gain_seconds"], 0)
        for r in b: r["conditions"]["surface_grip"] = .8
        self.assertEqual(compare_runs(a, b)["status"], "waiting")


class DesktopModelTests(unittest.TestCase):
    def test_confirmed_capture_saves_exact_comparison_snapshot(self):
        import time
        import tkinter as tk
        from coach import Coach
        from learning_data import local_dataset
        with tempfile.TemporaryDirectory() as temp, patch("coach.SessionPresence") as presence:
            presence.return_value.poll.return_value = {"status": "offline"}
            root = tk.Tk(); root.withdraw()
            app = Coach(root, setup_root=Path(temp)/"setups", directory=Path(temp)/"history")
            try:
                original = b"".join(f"[{k}]\nVALUE={v}\n\n".encode() for k, v in fixture_setup().items())
                path = Path(temp)/"normal.ini"; path.write_bytes(original)
                app.select_normal(path)
                deadline = time.monotonic()+5
                while app.future and time.monotonic() < deadline: root.update(); time.sleep(.01)
                comparison = render_full_setup(original, {"WING_1": 10})
                app.model_panel.select(comparison, "comparison.ini")
                app.model_panel.record()
                self.assertIsNone(app.reader)  # no implicit loaded-setup confirmation
                app.model_panel.confirmed.set(True)
                r = fixture_record(wing=10)
                class OnePass:
                    def poll(self):
                        result = {k: r[k] for k in ("seconds", "trace", "conditions", "car", "track", "layout")}
                        result["timing_kind"] = "drag_1000"
                        return {"status": "complete", "result": result, "timing_kind": "drag_1000"}
                    def close(self): pass
                with patch("coach.DragRecorder", OnePass), patch("model_ui.require_installed_schema"), patch("coach.installed_car_hash", return_value=SCHEMA["car_data_sha256"]):
                    app.model_panel.record()
                    deadline = time.monotonic()+5
                    while (app.reader or app.future) and time.monotonic() < deadline: root.update(); time.sleep(.01)
                data = local_dataset(app.history)
                self.assertEqual(len(data["records"]), 1)
                saved = data["records"][0]
                self.assertTrue(saved["setup_confirmed"])
                self.assertEqual(saved["setup"]["WING_1"], 10)
                self.assertEqual(record_issues(saved), [])
                digest = saved["setup_sha256"]
                actual = app.history.db.execute("SELECT content FROM setup_snapshots WHERE digest=?", (digest,)).fetchone()[0]
                self.assertEqual(actual, comparison)
            finally:
                app.stop_capture(); app.close()


if __name__ == "__main__":
    unittest.main()
