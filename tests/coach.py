import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from coach import Coach
from catalog import build_personal_catalog, render_setup
from storage import BASELINE, History, install_setup, parse_seconds
from tests.drag_model import synthetic_pass


class StorageTests(unittest.TestCase):
    def test_time_formats(self):
        for text in ("15.021", "0:15.021", "15,021"):
            self.assertEqual(parse_seconds(text), 15.021)
        for text in ("NaN", "-15", "1:65", "", "0", "1.34567"):
            with self.assertRaises(ValueError):
                parse_seconds(text)

    def test_atomic_install_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            content = BASELINE.read_bytes()
            candidate = {"changes": {}}
            out = install_setup(path, candidate, content)
            self.assertEqual(install_setup(path, candidate, content), out)
            out.write_bytes(b"player edit")
            with self.assertRaises(FileExistsError):
                install_setup(path, candidate, content)
            self.assertEqual(out.read_bytes(), b"player edit")
            store = History(path)
            context = (1, "game", "reference")
            store.record(context, "baseline", 16.75, {}, "event1")
            store.record(context, "baseline", 16.75, {}, "event1")
            self.assertEqual(len(store.runs(context)), 1)
            self.assertFalse(store.runs((1, "live", "reference")))
            store.db.close()


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "desktop required")
class DesktopFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = tk.Tk()
        self.root.withdraw()
        with patch("coach.SessionPresence") as presence:
            presence.return_value.poll.return_value = {"status": "offline", "connected": False}
            self.app = Coach(self.root, Path(self.temp.name) / "car", Path(self.temp.name) / "history")
        self.addCleanup(self.app.close)

    def wait_for(self, condition, limit=10):
        until = time.monotonic() + limit
        while not condition() and time.monotonic() < until:
            self.root.update()
            time.sleep(0.005)
        self.assertTrue(condition())

    def choose_normal(self):
        path = Path(self.temp.name) / "Daily drag.ini"
        path.write_bytes(BASELINE.read_bytes())
        self.app.select_normal(path)
        self.wait_for(lambda: self.app.future is None)
        return path

    def test_three_pass_flow_exports_and_checks_recommendation(self):
        app = self.app
        self.assertIsNone(app.normal)
        self.assertEqual(str(app.record_normal["state"]), "disabled")
        self.choose_normal()
        normal = app.candidates[0]
        packets = [synthetic_pass(normal["features"], shift) for shift in (16000, 16100, 16200)]

        class SimulatedTelemetry:
            def poll(self):
                return {"result": packets.pop(0)}

            def close(self):
                pass

        with patch("coach.DragRecorder", SimulatedTelemetry):
            app.record_normal.invoke()
            self.wait_for(lambda: app.personal_file is not None)
            self.assertIsNone(app.reader)
            self.assertFalse(app.follow)
            self.assertEqual(app.advice["count"], 3)
            self.assertNotEqual(app.advice["candidate_id"], "baseline")
            candidate = app.by_id[app.advice["candidate_id"]]
            self.assertEqual(app.personal_file.read_bytes(), render_setup(app.normal["content"], candidate["changes"]))
            self.assertEqual(app.personal_file.parent, app.setup_root / "generic")
            self.assertEqual([r["candidate_id"] for r in app.history.runs(app.context)], ["baseline"] * 3)
            packets.append(synthetic_pass(candidate["features"], 16100))
            app.verify.invoke()
            self.wait_for(lambda: "Measured median" in app.measured["text"])
            self.assertEqual(app.advice["count"], 3)
            self.assertEqual(len(app.history.runs(app.context)), 4)

    def test_normal_snapshot_is_immutable_and_profile_specific(self):
        app = self.app
        path = self.choose_normal()
        context = app.context
        original = app.normal["content"]
        app.history.record(context, "baseline", 17.5, {}, "legacy-without-trace")
        app.refresh()
        self.wait_for(lambda: app.future is None)
        self.assertEqual(app.advice["count"], 0)
        path.write_bytes(b"changed externally")
        app.change_profile()
        self.assertEqual(app.normal["content"], original)
        self.assertEqual(app.context, context)
        app.profile.set(app.history.add_profile("Wheel driver"))
        app.change_profile()
        self.assertIsNone(app.normal)
        self.assertFalse(app.run_table.get_children())
        app.profile.set("My driving")
        app.change_profile()
        self.wait_for(lambda: app.future is None)
        self.assertEqual(app.context, context)
        self.assertEqual(len(app.history.runs(context)), 1)
        self.assertTrue(app.run_table.get_children())

    def test_stop_waiting_for_game(self):
        self.choose_normal()
        self.app.record_normal.invoke()
        self.assertIsNotNone(self.app.reader)
        self.app.stop.invoke()
        self.root.update()
        self.assertIsNone(self.app.reader)
        self.assertFalse(self.app.follow)
        self.assertEqual(self.app.history.runs(self.app.context), [])

