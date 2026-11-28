"""Telemetry timing and Windows mapping tests independent of a running game."""

import mmap
import math
import os
import struct
import unittest
import uuid
from dataclasses import replace
from unittest.mock import patch

from telemetry import DragRecorder, FINISH_X, GRID_X, PRACTICE_SPAWN_X, PHYSICS_SIZE, _Pages, _Pass, _Sample, gearing_mismatch


def sample(t, distance, speed):
    return _Sample(t, GRID_X + distance, -5.27748, speed, 7800, 2, 1, 0, 0.3)


def stage(timer):
    for n in range(26):
        timer.sample(sample(n * 0.02, 0, 0))


class TimingTests(unittest.TestCase):
    def test_interpolated_crossings(self):
        timer = _Pass()
        stage(timer)
        # Accelerate at 8 m/s² to 80 m/s, then maintain that speed.
        for frame in range(1, 1000):
            t = frame * 0.02
            x = 4 * min(t, 10) ** 2 + max(0, t - 10) * 80
            frame_sample = sample(0.5 + t, x, min(8 * t, 80) * 3.6)
            # A single neutral frame between first and second tests whether
            # the downsampling preserves short gear transitions.
            frame_sample = replace(frame_sample, gear=2 if frame < 151 else (1 if frame == 151 else 3),
                                   drs=frame > 600, clutch=0.95)
            status = timer.sample(frame_sample)
            if "result" in status:
                break
        result = status["result"]
        rollout = 1 / (8 * 3.6)
        self.assertAlmostEqual(result["seconds"], 10 + (FINISH_X - GRID_X - 400) / 80 - rollout, places=3)
        self.assertAlmostEqual(result["splits"]["100"], 5 - rollout, places=3)
        self.assertEqual(result["finish_kmh"], 288)
        self.assertEqual(result["launch_throttle_pct"], 100)
        trace = result["trace"]
        self.assertTrue(all(a["t"] < b["t"] for a, b in zip(trace, trace[1:])))
        self.assertGreater(len(trace), 250)
        self.assertLess(len(trace), 500)
        self.assertEqual(trace[0]["t"], 0.0)
        self.assertAlmostEqual(trace[-1]["t"], result["seconds"], delta=0.0005)
        self.assertAlmostEqual(trace[-1]["distance_m"], FINISH_X - GRID_X, places=3)
        self.assertEqual(trace[-1]["speed_kmh"], result["finish_kmh"])
        self.assertEqual([r["gear"] for r in trace if 2.96 < r["t"] < 3.02], [1, 0, 2])
        self.assertEqual(trace[-1]["throttle"], 1)
        self.assertTrue(trace[-1]["drs"])
        self.assertEqual(trace[-1]["clutch"], 0.95)
        self.assertNotIn("result", timer.sample(sample(20, 1010, 288)))

    def test_setup_mismatch_uses_steady_rear_wheel_speed(self):
        expected = {"gear_4_ratio": 1.3, "final_drive_ratio": 4.0}
        trace = [{"t": i * 0.05, "speed_kmh": 175.0, "throttle": 1.0, "rpm": 7000 + 10 * i,
                  "rear_wheel_rad_s": (7000 + 10 * i) * math.tau / (60 * 1.3 * 4),
                  "gear": 4} for i in range(45)]
        self.assertIsNone(gearing_mismatch(trace, expected))
        wrong = {"gear_4_ratio": 1.3, "final_drive_ratio": 4.8}
        self.assertIn("gear 4", gearing_mismatch(trace, wrong))
        self.assertIsNone(gearing_mismatch(trace[:10], wrong))
        for row in trace:
            row.pop("rear_wheel_rad_s")
        self.assertIsNone(gearing_mismatch(trace, wrong))

    def test_restart_or_pause_discards_active_run(self):
        for invalid in [sample(0.54, 400, 10), sample(3, 2, 10)]:
            timer = _Pass()
            stage(timer)
            self.assertEqual(timer.sample(sample(0.52, 0.02, 2))["status"], "running")
            self.assertEqual(timer.sample(invalid)["status"], "waiting")
            self.assertIsNone(timer.start)

    def test_flying_start_rejected(self):
        timer = _Pass()
        for n in range(80):
            status = timer.sample(sample(n * 0.02, n * 0.2, 36))
            self.assertNotIn(status["status"], {"armed", "running", "complete"})

@unittest.skipUnless(os.name == "nt", "Windows named mappings")
class WindowsRecorderTests(unittest.TestCase):
    def setUp(self):
        prefix = "LotusCoachTest_" + uuid.uuid4().hex + "_"
        with self.assertRaises(OSError):
            _Pages(prefix)
        sizes = {"static": 590, "graphics": 284, "physics": PHYSICS_SIZE}
        self.maps = {}
        for name, size in sizes.items():
            self.maps[name] = mmap.mmap(-1, size, tagname=prefix + name)
            self.addCleanup(self.maps[name].close)
        self.recorder = DragRecorder()
        self.recorder._pages = _Pages(prefix)
        self.addCleanup(self.recorder.close)
        self.identity("lotus_exos_125_s1", "ks_drag", "drag1000")
        clock_patch = patch("telemetry.time.monotonic")
        self.clock = clock_patch.start()
        self.addCleanup(clock_patch.stop)
        self.frame = 0

    def identity(self, car, track, layout):
        for offset, value in [(68, car), (134, track), (524, layout)]:
            self.maps["static"][offset:offset + 66] = value.encode("utf-16-le").ljust(66, b"\x00")

    def tick(self, session, distance=0.0, speed=0.0, pit=False):
        self.frame += 1
        self.clock.return_value = 100 + 0.02 * self.frame
        graphics = self.maps["graphics"]
        struct.pack_into("<3i", graphics, 0, self.frame, 2, session)
        struct.pack_into("<i", graphics, 160, int(pit))
        struct.pack_into("<3f", graphics, 252, GRID_X + distance, 0, -5.27748)
        struct.pack_into("<f", self.maps["physics"], 28, speed)
        return self.recorder.poll()

    def test_windows_memory_reads_and_identity_check(self):
        status = self.tick(6)
        self.assertEqual(status["status"], "waiting")
        self.assertEqual(status["session_mode"], "Drag")
        self.assertEqual((status["layout"], status["car"]), ("drag1000", "lotus_exos_125_s1"))
        physics = self.maps["physics"]
        for offset, value in ((4, 0.875), (8, 0.125), (112, 121), (116, 123), (200, 1), (364, 0.75)):
            struct.pack_into("<f", physics, offset, value)
        self.tick(6)
        observed = self.recorder._timer.previous
        self.assertEqual((observed.gas, observed.brake, observed.rear_wheel_rad_s,
                          observed.drs, observed.clutch), (0.875, 0.125, 122, True, 0.75))
        struct.pack_into("<i", physics, 416, 1)
        self.assertIn("player control", self.tick(6)["message"])
        struct.pack_into("<i", physics, 416, 0)
        self.assertEqual(self.tick(2)["status"], "wrong_session")  # race
        for car, track, layout in (("lotus_49", "ks_drag", "drag1000"),
                                   ("lotus_exos_125_s1", "ks_drag", "drag400"),
                                   ("lotus_exos_125_s1", "trento-bondone", ""),
                                   ("lotus_exos_125_s1", "ks_nordschleife", "touristenfahrten")):
            with self.subTest(car=car, track=track, layout=layout):
                self.identity(car, track, layout)
                self.assertEqual(self.tick(0)["status"], "wrong_session")

    def test_paused_circuit_reports_connection_even_with_a_frozen_frame(self):
        self.identity("lotus_exos_125_s1", "ks_highlands", "layout_short")
        self.tick(0)
        graphics = self.maps["graphics"]
        struct.pack_into("<i", graphics, 4, 3)
        paused = self.recorder.poll()
        self.assertEqual(paused["status"], "paused")
        self.assertIn("Game paused", paused["message"])
        self.clock.return_value += 3
        self.assertEqual(self.recorder.poll()["status"], "paused")
        self.assertIsNone(self.recorder._pages)
        self.clock.return_value += .1
        with patch("telemetry._Pages", side_effect=OSError("game closed")):
            self.assertEqual(self.recorder.poll()["status"], "offline")

    def test_full_practice_pass_from_pits_to_finish(self):
        for _ in range(25):
            state = self.tick(0, distance=-25, pit=True)
        self.assertEqual(state["status"], "waiting")
        self.assertTrue(state["connected"])
        self.assertEqual(state["session_mode"], "Practice")
        for _ in range(25):
            state = self.tick(0)
        self.assertEqual(state["status"], "armed")
        for n in range(1, 1500):
            t = n * .02
            distance = 4 * min(t, 10) ** 2 + max(t - 10, 0) * 80
            state = self.tick(0, distance, 3.6 * min(8 * t, 80))
            if "result" in state:
                break
        result = state["result"]
        self.assertEqual(result["session_mode"], "Practice")
        self.assertEqual(result["start_reference"], "marked_grid")
        self.assertAlmostEqual(result["seconds"], 10 + (FINISH_X - GRID_X - 400) / 80 - 1 / 28.8, places=3)
        self.assertEqual(sorted(result["splits"]), ["100", "400", "800"])
        self.assertAlmostEqual(result["trace"][-1]["distance_m"], FINISH_X - GRID_X, places=3)
        self.assertNotIn("result", self.recorder.poll())

    def test_launch_at_practice_spawn_times_1000m_from_launch(self):
        start = PRACTICE_SPAWN_X - GRID_X
        for _ in range(25):
            state = self.tick(0, distance=start, pit=True)
        self.assertEqual(state["status"], "armed")
        for n in range(1, 1500):
            t = n * .02
            distance = 4 * min(t, 10) ** 2 + max(t - 10, 0) * 80
            state = self.tick(0, start + distance, 3.6 * min(8 * t, 80), pit=distance < 6)
            if "result" in state:
                break
        result = state["result"]
        self.assertEqual(result["timing_kind"], "drag_1000")
        self.assertEqual(result["conditions"]["start_reference"], "practice_spawn")
        self.assertAlmostEqual(result["trace"][-1]["distance_m"], 1000)
        self.assertAlmostEqual(result["seconds"], 17.5 - 1 / 28.8, delta=.001)
        self.assertLess(start + distance + GRID_X, FINISH_X)

    def test_taxi_from_spawn_can_stage_a_new_grid_launch(self):
        start = PRACTICE_SPAWN_X - GRID_X
        for _ in range(25):
            self.tick(0, start, pit=True)
        for n in range(1, 216):
            self.tick(0, start + .1 * n, speed=18, pit=n < 10)
        for _ in range(25):
            state = self.tick(0, 0, 0)
        self.assertEqual(state["status"], "armed")
        self.assertEqual(self.tick(0, .02, 2)["status"], "running")
        self.assertEqual(self.recorder._timer.start_reference, "marked_grid")
        self.assertEqual(self.recorder._timer.trace[0]["t"], 0)

    def test_spawn_exception_is_local_and_practice_only(self):
        start = PRACTICE_SPAWN_X - GRID_X
        for _ in range(25):
            state = self.tick(6, start, pit=True)
        self.assertEqual(state["status"], "waiting")
        for _ in range(25):
            state = self.tick(0, start, pit=True)
        self.assertEqual(state["status"], "armed")
        self.assertEqual(self.tick(0, start + .01, 2, pit=True)["status"], "running")
        self.assertEqual(self.tick(0, 8, 20, pit=True)["status"], "waiting")
        self.assertIsNone(self.recorder._timer.start)

    def test_full_fresh_circuit_laps_and_exactly_once_delivery(self):
        self.identity("lotus_exos_125_s1", "spa", "")
        graphics = self.maps["graphics"]
        def circuit_tick(n, in_pits=False):
            # Ten-second laps with a 20 ms host timestep; lap clock is AC ms.
            lap, frame = divmod(n, 500)
            norm = frame / 500
            struct.pack_into("<i", graphics, 132, lap)
            struct.pack_into("<2i", graphics, 140, 20 * frame, 10000 if lap else 0)
            struct.pack_into("<f", graphics, 248, norm)
            return self.tick(0, 50*math.sin(2*math.pi*norm), 113, in_pits)
        self.assertIn("pits", circuit_tick(200, True)["message"])
        results = []
        for n in range(201, 1518):
            state = circuit_tick(n)
            self.assertEqual(state["timing_kind"], "circuit_lap")
            if n < 500:
                self.assertNotEqual(state["status"], "running")
            if "result" in state:
                self.assertGreaterEqual(n, 1000)
                self.assertNotIn("result", self.recorder.poll())
                results.append(state["result"])
        self.assertEqual([r["seconds"] for r in results], [10., 10.])
        self.assertEqual([(r["track"],r["timing_kind"],r["session_mode"]) for r in results],
                         [("spa","circuit_lap","Practice")] * 2)

    def test_switch_from_practice_to_drag_requires_fresh_standing_start(self):
        for _ in range(25):
            state = self.tick(0)
        self.assertEqual(state["status"], "armed")
        self.assertEqual(self.tick(0, 0.02, 2)["status"], "running")
        self.assertEqual(self.tick(6, 0.05, 4)["status"], "waiting")
        self.assertIsNone(self.recorder._timer.start)
        for _ in range(25):
            state = self.tick(6)
        self.assertEqual(state["status"], "armed")
        self.assertEqual(self.tick(6, 0.02, 2)["status"], "running")


if __name__ == "__main__":
    unittest.main()
