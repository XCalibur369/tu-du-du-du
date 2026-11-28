"""Inspect the original AC session while Setup Coach is idle."""

from contextlib import closing

from telemetry import AC_LIVE, SESSION_MODES, _Pages, _i, _timing_kind, _w


def _offline():
    return {"status": "offline", "message": "Waiting for Assetto Corsa.", "connected": False,
            "car": "", "track": "", "layout": "", "session": None, "session_mode": None,
            "timing_kind": None, "paused": False}


class SessionPresence:
    """Sample at UI refresh frequency. Never hold the game pages between samples."""

    def __init__(self):
        self._last = _offline()
        self._misses = 0

    def close(self):
        self._last = _offline()
        self._misses = 0

    def poll(self):
        # A Windows mapping stays alive while any reader has a mapped view.
        # Reopening releases our own reference even when a paused packet is frozen.
        try:
            with closing(_Pages()) as pages:
                static = pages.read("static")
                graphics = pages.read("graphics")
        except OSError:
            static = graphics = None
        if static is None or graphics is None:
            self._misses += 1
            if self._misses >= 2:
                self._last = _offline()
            return dict(self._last)

        self._misses = 0
        car, track, layout = (_w(static, i) for i in (68, 134, 524))
        game_state, session = _i(graphics, 4), _i(graphics, 8)
        kind = _timing_kind(car, track, layout, session)
        paused = game_state == 3
        if not car or not track or game_state == 0:
            status, message = "waiting", "Waiting for the session to load."
        elif kind is None:
            status, message = "wrong_session", "Choose the Lotus Exos 125 S1 in circuit Practice or on Drag 1000m."
        elif paused:
            status, message = "paused", "Game paused. Resume driving when ready."
        elif game_state == AC_LIVE:
            status, message = "live", "Live telemetry connected."
        else:
            status, message = "waiting", "Waiting for live driving."
        self._last = {
            "status": status, "message": message, "connected": True,
            "car": car, "track": track, "layout": layout, "session": session,
            "session_mode": SESSION_MODES.get(session), "timing_kind": kind, "paused": paused,
        }
        return dict(self._last)
