"""Tests for continuous Practice lap recording with an isolated profile."""
import os
import sqlite3
import tempfile
import time
import tkinter as tk
import unittest
from collections import deque
from pathlib import Path
from unittest.mock import patch

from coach import Coach
from storage import BASELINE


class CircuitStream:
    def __init__(self):
        self.results = deque()
        self.closed = False

    def poll(self):
        if self.closed:
            raise AssertionError("A closed recorder cannot follow the next flying lap.")
        frame = {"timing_kind": "circuit_lap", "session_mode": "Practice", "track": "spa", "layout": "",
                 "status": "running", "message": "Timing the current lap.", "connected": True}
        if self.results:
            lap, elapsed = self.results.popleft()
            frame["result"] = {
                "timing_kind": "circuit_lap", "session_mode": "Practice", "track": "spa", "layout": "",
                "circuit_lap": lap, "seconds": elapsed, "max_kmh": 260,
            }
        return frame

    def close(self):
        self.closed = True


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "desktop required")
class CircuitFlowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        self.root = tk.Tk()
        self.root.withdraw()
        with patch("coach.SessionPresence") as presence:
            presence.return_value.poll.return_value = {"status": "offline", "connected": False}
            self.app = Coach(self.root, path / "car", path / "history")
        self.addCleanup(self.close_app)
        self.setup_path = path / "Normal circuit.ini"
        self.setup_path.write_bytes(BASELINE.read_bytes())
        self.app.select_normal(self.setup_path)
        self.wait_for(lambda: self.app.future is None)
        self.circuit_context = (self.app.driver_id, "circuit", "normal/" + self.app.normal["digest"])
        self.drag_context = (self.app.driver_id, "live", self.circuit_context[2])
        self.stream = CircuitStream()
        recorder_patch = patch("coach.DragRecorder", return_value=self.stream)
        self.factory = recorder_patch.start()
        self.addCleanup(recorder_patch.stop)

    def close_app(self):
        with patch("coach.messagebox.askyesno", return_value=True):
            self.app.close()

    def wait_for(self, predicate):
        deadline = time.monotonic() + 2
        while not predicate() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.003)
        self.assertTrue(predicate())

    def circuit_runs(self):
        return self.app.history.runs(self.circuit_context)

    def test_consecutive_laps_are_saved_separately_from_drag_runs(self):
        app = self.app
        app.record_normal.invoke()
        for lap, seconds in [(2, 92.345), (3, 91.902)]:
            self.stream.results.append((lap, seconds))
            self.wait_for(lambda: len(self.circuit_runs()) == lap - 1)
            self.assertIs(app.reader, self.stream)
            self.assertFalse(self.stream.closed)
        app.stop.invoke()
        self.root.update()
        self.assertTrue(self.stream.closed)
        self.factory.assert_called_once()
        rows = self.circuit_runs()
        self.assertEqual([r["seconds"] for r in rows], [92.345, 91.902])
        self.assertEqual([r["details"]["circuit_lap"] for r in rows], [2, 3])
        for row in rows:
            self.assertEqual(row["details"]["track"], "spa")
            self.assertEqual(row["details"]["setup_label"], self.setup_path.name)
            self.assertEqual(row["candidate_id"], "baseline")
        self.assertEqual(len(app.run_table.get_children()), 2)
        self.assertEqual(app.history.runs(self.drag_context), [])
        self.assertIsNone(app.personal_file)
        self.assertEqual(app.history.get_normal(app.driver_id)["name"], self.setup_path.name)

    def test_new_profile_can_record_live_circuit_without_an_ini(self):
        app = self.app
        app.profile.set(app.history.add_profile("New circuit driver"))
        app.change_profile()
        paused = {"status": "paused", "paused": True, "connected": True, "session_mode": "Practice",
                  "timing_kind": "circuit_lap", "track": "ks_highlands", "layout": "layout_short"}
        with patch.object(app.presence, "poll", return_value=paused):
            self.wait_for(lambda: app.circuit_course == ("ks_highlands", "layout_short"))
            self.assertIsNone(app.normal)
            self.assertIn("Highlands Short", app.track_label["text"])
            self.assertIn("Paused", app.track_label["text"])
            self.assertEqual(app.record_normal["text"], "Record practice laps")
            self.assertEqual(str(app.record_normal["state"]), "normal")
            self.assertIsNone(app.reader)
            self.stream.results.append((1, 95.123))
            app.record_normal.invoke()
            context = (app.driver_id, "circuit", "timing_only")
            self.wait_for(lambda: bool(app.history.runs(context)))
            row = app.history.runs(context)[0]
            self.assertEqual(row["candidate_id"], "unlinked")
            self.assertEqual(row["details"]["setup_label"], "Timing only")
            self.assertIsNone(app.personal_file)
            self.assertEqual(app.history.runs((app.driver_id, "live", "timing_only")), [])
            app.stop.invoke()

    def test_committed_lap_retry_does_not_duplicate_or_lose_the_next_lap(self):
        app = self.app
        record = app.history.record
        events = []

        def write_with_one_error(*args):
            record(*args)
            events.append(args[-1])
            if len(events) == 1:
                raise sqlite3.OperationalError("simulated error after commit")

        with patch.object(app.history, "record", side_effect=write_with_one_error):
            self.stream.results.append((2, 100.001))
            app.record_normal.invoke()
            self.wait_for(lambda: bool(app.pending))
            self.assertEqual(len(self.circuit_runs()), 1)
            app.persist()
            self.assertEqual(events[0], events[1])
            self.assertEqual(len(self.circuit_runs()), 1)
            self.stream.results.append((3, 99.002))
            self.wait_for(lambda: len(self.circuit_runs()) == 2)
            self.assertIs(app.reader, self.stream)
        app.stop.invoke()
        self.factory.assert_called_once()
        self.assertEqual([r["seconds"] for r in self.circuit_runs()], [100.001, 99.002])
