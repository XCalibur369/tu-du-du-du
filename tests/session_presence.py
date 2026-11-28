"""Tests for live-session detection and disconnected shared-memory pages."""
import struct
import unittest
from unittest.mock import patch

from session_presence import SessionPresence


class SessionPages:
    def __init__(self, track="ks_highlands", layout="layout_short", state=3, mode=0):
        self.static = bytearray(590)
        for offset, value in ((68, "lotus_exos_125_s1"), (134, track), (524, layout)):
            encoded = value.encode("utf-16-le")
            self.static[offset:offset + len(encoded)] = encoded
        self.graphics = bytearray(284)
        struct.pack_into("<3i", self.graphics, 0, 1234, state, mode)
        self.closed = False

    def read(self, name):
        if self.closed:
            raise AssertionError("Presence reused a closed mapping")
        return getattr(self, name)

    def close(self):
        self.closed = True


class SessionPresenceTests(unittest.TestCase):
    def test_frozen_paused_pages_are_released_and_disconnection_is_debounced(self):
        connection = SessionPresence()
        pages = [SessionPages(), SessionPages(), SessionPages()]
        with patch("session_presence._Pages", side_effect=[pages[0], OSError(), *pages[1:], OSError(), OSError()]):
            state = connection.poll()
            self.assertEqual((state["status"], state["track"], state["layout"], state["timing_kind"]),
                             ("paused", "ks_highlands", "layout_short", "circuit_lap"))
            self.assertTrue(pages[0].closed)
            for _ in range(4):
                self.assertEqual(connection.poll(), state)
            self.assertFalse(connection.poll()["connected"])
        self.assertTrue(all(p.closed for p in pages))

    def test_loading_then_live_and_mode_changes(self):
        connection = SessionPresence()
        with patch("session_presence._Pages", side_effect=[
                SessionPages("", "", 0), SessionPages("ks_drag", "drag1000", 2, 6),
                SessionPages(mode=2), OSError()]):
            self.assertEqual(connection.poll()["status"], "waiting")
            drag = connection.poll()
            self.assertEqual((drag["timing_kind"], drag["status"], drag["session_mode"]),
                             ("drag_1000", "live", "Drag"))
            self.assertEqual(connection.poll()["status"], "wrong_session")
            connection.close()
            self.assertEqual(connection.poll()["status"], "offline")
