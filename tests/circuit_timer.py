"""Tests for fresh-lap timing and interrupted circuit recordings."""
import unittest

from circuit_timer import CircuitTimer


class Drive:
    """100 equal position steps per 10-second synthetic circuit lap."""

    def __init__(self):
        self.timer = CircuitTimer()
        self.t = 0.0

    def sample(self, n, lap, last, *, current=None, step=0.1, **extra):
        self.t += step
        data = dict(t=self.t, position=n / 100, laps=lap, current_ms=n * 100 if current is None else current,
                    last_ms=last, speed_kmh=120, gear=2 if n < 40 else 3, rpm=12000, gas=.75, brake=.1)
        return self.timer.update(**(data | extra))

    def circuit(self, lap, last, start=1):
        for n in range(start, 100):
            yield self.sample(n, lap, last)


class FlyingLapTests(unittest.TestCase):
    def test_skips_outlap_and_midlap_then_times_official_full_laps_continuously(self):
        d = Drive()
        self.assertEqual(d.sample(5, 0, 0, in_pits=True)["status"], "waiting")
        for state in d.circuit(0, 0, start=37):
            self.assertEqual(state["status"], "waiting")
        # Practice can start the first lap clock without incrementing completedLaps.
        self.assertEqual(d.sample(0, 0, 0)["status"], "running")
        for state in d.circuit(0, 0):
            self.assertNotIn("result", state)
        result = d.sample(0, 1, 10034)["result"]
        self.assertEqual(result["seconds"], 10.034)
        self.assertEqual(result["kind"], "circuit_lap")
        self.assertEqual(result["max_kmh"], 120)
        self.assertEqual(result["shift_rpms"], [12000])
        self.assertAlmostEqual(result["average_throttle_pct"], 75)
        self.assertAlmostEqual(result["average_brake_pct"], 10)
        for state in d.circuit(1, 10034):
            self.assertNotIn("result", state)
        self.assertEqual(d.sample(0, 2, 10011)["result"]["seconds"], 10.011)

    def test_waits_for_official_time_when_it_lags_the_line(self):
        d = Drive()
        d.sample(99, 0, 9970)
        d.sample(0, 1, 9970)
        list(d.circuit(1, 9970))
        self.assertNotIn("result", d.sample(0, 2, 9970))
        self.assertEqual(d.sample(1, 2, 10031)["result"]["seconds"], 10.031)
        self.assertNotIn("result", d.sample(2, 2, 10031))

    def test_counter_crossing_when_spline_wrap_is_elsewhere(self):
        d = Drive()
        d.sample(19, 0, 5555, current=9500)
        self.assertEqual(d.sample(20, 1, 5555, current=0)["status"], "running")
        for k in range(1, 100):
            self.assertNotIn("result", d.sample((20+k) % 100, 1, 5555, current=k*100))
        self.assertEqual(d.sample(20, 2, 10000, current=0)["result"]["seconds"], 10.0)

    def test_pits_invalidation_teleport_reverse_and_frame_gap_discard_partial_lap(self):
        for reason in ("pit", "penalty", "reverse", "teleport", "gap", "counter"):
            with self.subTest(reason=reason):
                d = Drive()
                d.sample(99, 1, 13000, xyz=(0, 0, 0))
                d.sample(0, 2, 12000, xyz=(1, 0, 0))
                for n in range(1, 71):
                    d.sample(n, 2, 12000, xyz=(n+1, 0, 0))
                kwargs = {"pit": {"in_pits": True}, "penalty": {"invalid": True},
                          "reverse": {"position": .64}, "teleport": {"xyz": (750,0,0)},
                          "gap": {"step": 2}, "counter": {"laps": 0}}[reason]
                state = d.sample(71, 2, 12000, **kwargs)
                self.assertEqual(state["status"], "waiting")
                for n in range(72, 100):
                    self.assertNotIn("result", d.sample(n, 2, 12000))
                self.assertNotIn("result", d.sample(0, 3, 10000))

    def test_explicit_pause_preserves_the_same_official_lap(self):
        d = Drive()
        d.sample(99, 0, 0)
        d.sample(0, 0, 0)
        list(d.sample(n, 0, 0, xyz=(n, 0, 0)) for n in range(1, 51))
        self.assertEqual(d.timer.pause()["status"], "paused")
        self.assertEqual(d.sample(50, 0, 0, step=40, xyz=(50, 0, 0))["status"], "running")
        for n in range(51, 100):
            d.sample(n, 0, 0, xyz=(n, 0, 0))
        self.assertEqual(d.sample(0, 1, 10000, xyz=(100, 0, 0))["result"]["seconds"], 10.0)

    def test_pause_with_changed_clock_or_position_waits_for_another_full_lap(self):
        for kwargs in ({"current": 2020}, {"xyz": (165, 1, 0)}, {"laps": 4}):
            with self.subTest(kwargs=kwargs):
                d = Drive()
                d.sample(99, 2, 0)
                d.sample(0, 3, 0)
                d.sample(1, 3, 0, xyz=(10, 0, 0))
                d.timer.pause()
                self.assertEqual(d.sample(2, 3, 0, step=20, **({"xyz": (11, 0, 0)} | kwargs))["status"], "waiting")

    def test_stale_invalid_or_identical_official_lap_times(self):
        for official, expected in ((40000, []), (10000, [10.0])):
            d = Drive()
            d.sample(99, 0, official)
            d.sample(0, 1, official)
            list(d.circuit(1, official))
            results = [d.sample(i, 2, official) for i in range(25)]
            self.assertEqual([r["result"]["seconds"] for r in results if "result" in r], expected)


if __name__ == "__main__":
    unittest.main()
