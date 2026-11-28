"""Time complete Practice laps using the original AC graphics page's lap clock."""
from dataclasses import dataclass, field
import math


WAIT_LINE = "Drive to start/finish. Timing starts on your next fresh lap."
MAX_FRAME_GAP = 1.0
# On some tracks the lap counter, spline wrap and time fields advance on
# neighboring frames. Confirm the small new lap clock within this window.
CROSSING_WINDOW = 0.8


@dataclass
class _Frame:
    t: float
    position: float
    laps: int
    current_ms: int
    last_ms: int
    speed: float
    xyz: tuple | None


@dataclass
class _Lap:
    boundary_t: float
    start_laps: int
    old_last_ms: int
    progress: float = 0.0
    furthest: float = 0.0
    max_clock_ms: int = 0
    top_speed: float = 0.0
    throttle_seconds: float = 0.0
    brake_seconds: float = 0.0
    observed_seconds: float = 0.0
    drive_gear: int = 0
    previous_rpm: int = 0
    shifts: list = field(default_factory=list)
    trace: list = field(default_factory=list)
    conditions: dict = field(default_factory=dict)

    def trace_frame(self, sample, gear, rpm, gas, brake, channels):
        elapsed = sample.current_ms / 1000
        if elapsed < 0 or (self.trace and elapsed - self.trace[-1]["t"] < .045):
            return
        row = dict(channels or {})
        row.update(t=elapsed, progress=sample.position, speed_kmh=sample.speed,
                   gear=gear, rpm=rpm, throttle=gas, brake=brake)
        if sample.xyz:
            row.update(zip(("world_x", "world_y", "world_z"), sample.xyz))
        # Shared-memory wheel speeds remain available for loaded-gearing checks.
        if all(k in row for k in ("wheel_rad_s_lr", "wheel_rad_s_rr")):
            row["rear_wheel_rad_s"] = abs((row["wheel_rad_s_lr"] + row["wheel_rad_s_rr"]) / 2)
        self.trace.append(row)

    def observe(self, sample, delta, dt, gear, rpm, gas, brake):
        self.progress += delta
        self.furthest = max(self.furthest, self.progress)
        self.max_clock_ms = max(self.max_clock_ms, sample.current_ms)
        self.top_speed = max(self.top_speed, sample.speed)
        self.observed_seconds += dt
        self.throttle_seconds += gas * dt
        self.brake_seconds += brake * dt
        if gear > 0:
            if gear > self.drive_gear > 0:
                self.shifts.append(self.previous_rpm)
            self.drive_gear, self.previous_rpm = gear, rpm

    def result(self, sample):
        return {
            "kind": "circuit_lap", "timing": "Assetto Corsa start/finish lap time",
            "seconds": sample.last_ms / 1000, "circuit_lap": sample.laps,
            "max_kmh": round(self.top_speed, 1), "shift_rpms": self.shifts,
            "average_throttle_pct": round(100 * self.throttle_seconds / self.observed_seconds, 1),
            "average_brake_pct": round(100 * self.brake_seconds / self.observed_seconds, 1),
            "trace": self.trace, "conditions": self.conditions,
        }


class CircuitTimer:
    """Skip the in-progress lap and continuously record line-to-line laps.

    The caller supplies live frames for one car, track and Practice session,
    and discards this object on a session change or disconnect.
    """

    def __init__(self):
        self.previous = None
        self.line_signal = -math.inf
        self.clock_reset = None
        self.lap = None
        self.finished = None
        self.paused = False

    def pause(self):
        self.paused = True
        text = ("Lap timing is paused with the game." if self.lap else
                "Game paused. Resume driving and cross start/finish to begin a fresh lap.")
        return {"connected": True, "status": "paused", "message": text}

    def _resume(self, previous, frame):
        # AC freezes its own clock in Pause. Only bridge an explicit pause
        # when the returning car is still at the same point of the same lap.
        elapsed = (frame.current_ms - previous.current_ms) / 1000
        if (frame.laps != previous.laps or not 0 <= elapsed <= .30
                or abs(frame.position - previous.position) > .012):
            return False
        if previous.xyz is not None and frame.xyz is not None:
            if math.dist(frame.xyz, previous.xyz) > 1 + max(previous.speed, frame.speed) * elapsed / 3.6 * 1.5:
                return False
        pause_duration = max(0., frame.t - previous.t - max(0.000001, elapsed))
        previous.t += pause_duration
        self.line_signal += pause_duration
        if self.lap:
            self.lap.boundary_t += pause_duration
        if self.clock_reset is not None:
            self.clock_reset += pause_duration
        return True

    def _waiting(self, message, sample=None):
        self.__init__()
        self.previous = sample
        return {"connected": True, "status": "waiting", "message": message}

    def _official_result(self, frame):
        if not self.finished:
            return None
        lap = self.finished
        age = frame.t - self.lap.boundary_t
        if age > MAX_FRAME_GAP + CROSSING_WINDOW:
            self.finished = None
            return None
        # iLastTime is the authoritative duration. Check it against the old
        # lap clock seen near the line so a stale/pit-invalid time is rejected.
        published = frame.last_ms != lap.old_last_ms
        if not published and not (frame.laps > lap.start_laps and age >= 0.20):
            return None
        if not (0 < frame.last_ms < 3600000
                and -50 <= frame.last_ms - lap.max_clock_ms <= 1000 * (MAX_FRAME_GAP + CROSSING_WINDOW)):
            return None
        self.finished = None
        return lap.result(frame)

    def update(self, *, t, laps, position, current_ms, last_ms, speed_kmh=0, gas=0, brake=0,
               gear=0, rpm=0, in_pits=False, invalid=False, xyz=None, channels=None, conditions=None):
        if in_pits:
            return self._waiting("Leave the pits. Timing starts on your next fresh lap at start/finish.")
        if invalid:
            return self._waiting("Lap discarded after an invalid frame. " + WAIT_LINE)
        numbers = (t, position, current_ms, last_ms, speed_kmh, gas, brake, rpm, laps, gear)
        if (not all(math.isfinite(v) for v in numbers) or not 0 <= position <= 1 or laps < 0
                or speed_kmh < 0 or not 0 <= gas <= 1.01 or not 0 <= brake <= 1.01
                or xyz is not None and (len(xyz) != 3 or not all(math.isfinite(v) for v in xyz))):
            return self._waiting("Waiting for valid circuit telemetry.")
        frame = _Frame(t, position, laps, current_ms, last_ms, speed_kmh, xyz)
        prev = self.previous
        self.previous = frame
        if self.paused:
            self.paused = False
            if prev and not self._resume(prev, frame):
                return self._waiting("The car or lap changed while paused. " + WAIT_LINE, frame)
        if prev is None:
            return {"connected": True, "status": "waiting", "message": WAIT_LINE}
        dt = t - prev.t
        if not 0 < dt <= MAX_FRAME_GAP or not 0 <= laps - prev.laps <= 1:
            return self._waiting("Lap timing was interrupted. " + WAIT_LINE, frame)
        raw_delta = position - prev.position
        delta = (raw_delta + .5) % 1 - .5
        if xyz is not None and prev.xyz is not None:
            possible_travel = 10 + 1.8 * max(prev.speed, speed_kmh) * dt / 3.6
            if math.dist(prev.xyz, xyz) > possible_travel:
                return self._waiting("The car moved discontinuously. " + WAIT_LINE, frame)
        if abs(delta) > .20 or raw_delta > .5:
            return self._waiting("Cross start/finish in the driving direction for a fresh lap.", frame)
        # A game lap increment is also a line signal on layouts whose spline
        # starts elsewhere. The first crossing on leaving the pits can wrap
        # the spline and start the clock without incrementing completedLaps.
        if raw_delta < -.5 or laps > prev.laps:
            self.line_signal = t
        if self.lap and prev.current_ms - current_ms > 1000:
            self.clock_reset = t
        fresh_clock = 0 <= current_ms <= 1000 * CROSSING_WINDOW
        crossing = (t - self.line_signal <= CROSSING_WINDOW and fresh_clock and delta >= -0.0005
                    and (self.lap is None or t - self.lap.boundary_t > 2 * CROSSING_WINDOW))
        if crossing:
            old = self.lap
            self.finished = old if old and old.observed_seconds > 0 and old.progress + delta >= .90 else None
            self.lap = _Lap(t, laps, last_ms, top_speed=speed_kmh, conditions=dict(conditions or {}))
            self.line_signal = -math.inf
            self.clock_reset = None
        elif self.lap:
            if t - self.lap.boundary_t <= CROSSING_WINDOW:
                # Counter publication can lag the wrap/beginning of the new clock.
                self.lap.start_laps = max(self.lap.start_laps, laps)
                self.lap.old_last_ms = last_ms
            if self.clock_reset is not None and t - self.clock_reset > CROSSING_WINDOW:
                return self._waiting("The game lap clock reset. " + WAIT_LINE, frame)
            self.lap.observe(frame, delta, dt, gear, rpm, gas, brake)
            if self.lap.furthest - self.lap.progress > .025:
                return self._waiting("Lap interrupted by reverse travel. " + WAIT_LINE, frame)
        if self.lap is None:
            return {"connected": True, "status": "waiting", "message": WAIT_LINE}
        self.lap.trace_frame(frame, gear, rpm, gas, brake, channels)
        result = self._official_result(frame)
        if result:
            return {"connected": True, "status": "complete", "message": "Full circuit lap recorded.",
                    "result": result}
        return {"connected": True, "status": "running", "message": "Timing your fresh circuit lap.",
                "lap_elapsed_s": max(0, current_ms) / 1000, "speed_kmh": round(speed_kmh, 1)}
