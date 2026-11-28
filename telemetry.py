"""Time original Assetto Corsa's standing drag starts and fresh Practice laps.

Shared-memory layout reference (AC, not ACC):
https://github.com/ac-custom-shaders-patch/acc-extension-apps/blob/master/apps/python/AccExtHelper/sim_info.py
"""

import ctypes
import math
import os
import struct
import time
from dataclasses import dataclass
from statistics import median

from circuit_timer import CircuitTimer
from capture_channels import read_channels, read_conditions


# AC_START_0/1 in ks_drag.kn5 and AC_OPEN_FINISH_L/R in 1000.kn5.
GRID_X = 26.94852
PRACTICE_SPAWN_X = 5.448
LANE_CENTRES = (-16.07748, -5.27748)
FINISH_X = 1027.00378
CAR = "lotus_exos_125_s1"
TRACK = "ks_drag"
LAYOUT = "drag1000"
AC_LIVE = 2
AC_PAUSE = 3
AC_PRACTICE = 0
AC_DRAG = 6
SESSION_MODES = {AC_PRACTICE: "Practice", AC_DRAG: "Drag"}
START_SPEED = 1.0  # km/h; excludes reaction time
MAX_SAMPLE_GAP = 0.25
SPLITS = (100, 400, 800)
TRACE_PERIOD = 0.05
# Through localVelocity in original AC's packed SPageFilePhysics.
PHYSICS_SIZE = 580


class _Pages:
    """Open existing read-only mappings. mmap.mmap(-1, size, tag) can create one."""

    def __init__(self, prefix="acpmf_"):
        if os.name != "nt":
            raise OSError("Windows is required for AC telemetry")
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        pointer, uint = ctypes.c_void_p, ctypes.c_uint32
        for name, args, result in (
            ("OpenFileMappingW", [uint, ctypes.c_int, ctypes.c_wchar_p], pointer),
            ("MapViewOfFile", [pointer, uint, uint, uint, ctypes.c_size_t], pointer),
            ("CloseHandle", [pointer], ctypes.c_int),
            ("UnmapViewOfFile", [pointer], ctypes.c_int),
        ):
            fn = getattr(api, name)
            fn.argtypes, fn.restype = args, result
        self.api = api
        self.views = {}
        try:
            for name, size in (("static", 590), ("graphics", 284), ("physics", PHYSICS_SIZE)):
                handle = api.OpenFileMappingW(4, False, prefix + name)
                if not handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    address = api.MapViewOfFile(handle, 4, 0, 0, size)
                    if not address:
                        raise ctypes.WinError(ctypes.get_last_error())
                    self.views[name] = address, size
                finally:
                    api.CloseHandle(handle)
        except OSError:
            self.close()
            raise

    def close(self):
        for address, _ in self.views.values():
            self.api.UnmapViewOfFile(address)
        self.views.clear()

    def read(self, name):
        address, size = self.views[name]
        for _ in range(3):
            before = ctypes.c_int32.from_address(address).value
            data = ctypes.string_at(address, size)
            if name == "static" or before == _i(data, 0) == ctypes.c_int32.from_address(address).value:
                return data
        return None  # A game update overlapped the copy. Try again next poll.


def _i(data, offset):
    return struct.unpack_from("<i", data, offset)[0]


def _f(data, offset):
    return struct.unpack_from("<f", data, offset)[0]


def _w(data, offset, length=33):
    return data[offset:offset + length * 2].decode("utf-16-le", "replace").partition("\0")[0]


@dataclass(frozen=True)
class _Sample:
    t: float
    x: float
    z: float
    speed: float
    rpm: int
    gear: int
    gas: float
    brake: float
    rear_slip: float
    rear_wheel_rad_s: float = 0.0
    drs: bool = False
    clutch: float = 0.0
    channels: dict | None = None


def _crossing(a, b, low, high, threshold):
    fraction = min(1.0, max(0.0, (threshold - low) / (high - low)))
    return a + fraction * (b - a)


def _status(state, message, connected=True, **extra):
    return {"status": state, "message": message, "connected": connected, **extra}


def _grid_guidance(x):
    remaining = GRID_X - x
    if remaining > 2.5:
        return f"Roll forward {remaining:.0f} m to the marked starting grid, then stop in either lane."
    if remaining < -2.5:
        return f"Return to the marked starting grid, {abs(remaining):.0f} m behind you, and stop in either lane."
    return "Line up in the center of either lane on the marked starting grid and stop."


def _timing_kind(car, track, layout, session):
    if car != CAR or not track:
        return None
    if track == TRACK:
        return "drag_1000" if layout == LAYOUT and session in SESSION_MODES else None
    # Known stock hillclimb and bridge-to-gantry layouts have separate timing lines.
    if track == "trento-bondone" or (track, layout) == ("ks_nordschleife", "touristenfahrten"):
        return None
    return "circuit_lap" if session == AC_PRACTICE else None


def gearing_mismatch(trace, setup_features):
    """Detect sustained disagreement in observed engine-to-driven-wheel ratios.

    The Lotus is rear-wheel drive. With the clutch transmitting and a settled
    gear, engine angular speed / mean rear wheel speed = gear ratio * final
    drive. This can detect mismatched gearing without guessing tyre radius.
    Old traces can lack rear wheel speed and remain inconclusive.
    """
    ratios = {}
    last_gear = None
    for row in trace:
        gear = row.get("gear")
        if gear != last_gear:
            last_gear, engaged_since = gear, row.get("t", 0)
        if gear not in range(2, 7):
            continue
        t, rpm, wheel, speed, gas = (row.get(key) for key in
                                      ("t", "rpm", "rear_wheel_rad_s", "speed_kmh", "throttle"))
        if not all(isinstance(v, (float, int)) and math.isfinite(v)
                   for v in (t, rpm, wheel, speed, gas, engaged_since)):
            continue
        if t - engaged_since < 0.30 or speed < 80 or rpm < 3000 or wheel < 10 or gas < 0.65:
            continue
        ratios.setdefault(gear, []).append(rpm * math.tau / (60 * wheel))
    different = []
    for gear, values in ratios.items():
        final = setup_features.get("final_drive_ratio")
        gear_ratio = setup_features.get(f"gear_{gear}_ratio")
        if len(values) < 10 or not final or not gear_ratio:
            continue
        observed = median(values)
        # Require a tight distribution to avoid misreading a slipping clutch
        # or sporadic wheel-speed samples as the fitted gear ratio.
        settled = sum(abs(v - observed) < 0.018 * observed for v in values)
        if settled >= 0.85 * len(values) and abs(observed / (gear_ratio * final) - 1) > 0.035:
            different.append(str(gear))
    if different:
        return ("The measured gearing differs from the selected setup in gear "
                + ", ".join(different) + ". Reload your selected .ini before recording again.")
    return None


class _Pass:
    """Requires a stationary grid observation before accepting forward motion."""

    def __init__(self):
        self.previous = None
        self.stationary_since = None
        self.armed = False
        self.start = None
        self.done = False
        self.splits = {}
        self.shift_rpms = []
        self.launch_rpm = 0
        self.max_rear_slip = 0.0
        self.launch_throttle_seconds = 0.0
        self.launch_observation_seconds = 0.0
        self.last_drive_gear = 0
        self.last_in_gear_rpm = 0
        self.speed_integral = 0.0
        self.trace = []
        self.start_reference = None
        self.origin_x = GRID_X
        self.finish_x = FINISH_X

    def _trace_point(self, s, *, t=None, x=None, speed=None):
        elapsed = round((s.t if t is None else t) - self.start, 4)
        if self.trace and elapsed <= self.trace[-1]["t"]:
            if elapsed == self.trace[-1]["t"] and t is not None and elapsed > 0:
                # Interpolation can put the finish inside the last sample's rounded timestamp.
                self.trace.pop()
            else:
                return
        gear = s.gear - 1 if 2 <= s.gear <= 7 else 0
        self.trace.append({
            **(s.channels or {}),
            "t": elapsed,
            "distance_m": round(max(0.0, (s.x if x is None else x) - self.origin_x), 3),
            "speed_kmh": round(s.speed if speed is None else speed, 3),
            "rpm": s.rpm, "gear": gear,
            "throttle": round(min(1.0, max(0.0, s.gas)), 3),
            "brake": round(min(1.0, max(0.0, s.brake)), 3),
            "clutch": round(min(1.0, max(0.0, s.clutch)), 3),
            "rear_wheel_rad_s": round(s.rear_wheel_rad_s, 3), "rear_slip": round(s.rear_slip, 3),
            "drs": s.drs,
        })

    def reject(self, reason):
        self.__init__()
        return _status("waiting", reason + " Return to a starting position and hold still.")

    def sample(self, s, *, practice=False, in_pits=False):
        if self.done:
            return _status("complete", "Pass recorded.")
        in_lane = min(abs(s.z - z) for z in LANE_CENTRES) < 2.5
        on_grid = abs(s.x - GRID_X) <= 2.5 and in_lane
        on_spawn = practice and abs(s.x - PRACTICE_SPAWN_X) <= 2.5 and in_lane
        leaving_spawn = (practice and self.start_reference == "practice_spawn" and in_lane
                         and PRACTICE_SPAWN_X - 2.5 <= s.x <= GRID_X + 2.5)
        if in_pits and not (on_spawn or leaving_spawn):
            self.__init__()
            return _status("waiting", "Leave the pits. " + _grid_guidance(s.x))
        if self.start_reference == "practice_spawn" and self.start is not None and on_grid and s.speed <= .35:
            # The driver taxied to the marked start. Stage a fresh grid pass here.
            self.__init__()
        prev = self.previous
        self.previous = s
        extras = {"speed_kmh": round(s.speed, 1), "distance_m": round(max(0, s.x - self.origin_x), 1)}
        if prev is not None and not 0 < s.t - prev.t <= MAX_SAMPLE_GAP:
            return self.reject("Telemetry was interrupted.")
        if self.start is None:
            ref = "marked_grid" if on_grid and not in_pits else ("practice_spawn" if on_spawn else None)
            if ref is None:
                self.__init__()
                return _status("waiting", _grid_guidance(s.x), **extras)
            if ref != self.start_reference:
                self.__init__()
                self.previous = s
                prev = None
                self.start_reference = ref
                self.origin_x = PRACTICE_SPAWN_X if on_spawn else GRID_X
            if s.speed <= 0.35:
                if self.stationary_since is None:
                    self.stationary_since = s.t
                self.armed = self.armed or s.t - self.stationary_since >= 0.35
            elif not self.armed:
                self.stationary_since = None
            if self.armed and prev and prev.speed < START_SPEED <= s.speed:
                self.start = _crossing(prev.t, s.t, prev.speed, s.speed, START_SPEED)
                self.launch_rpm = prev.rpm
                launch_x = _crossing(prev.x, s.x, prev.speed, s.speed, START_SPEED)
                if ref == "practice_spawn":
                    self.origin_x = launch_x
                    self.finish_x = launch_x + 1000
                self._trace_point(prev, t=self.start, x=launch_x, speed=START_SPEED)
            else:
                state = "armed" if self.armed else "waiting"
                message = "Ready for your launch." if self.armed else "Hold still at the start."
                return _status(state, message, **extras)

        dt = s.t - prev.t
        dx = s.x - prev.x
        expected_dx = (prev.speed + s.speed) / 7.2 * dt
        # Position and speed pages update independently. Allow frame jitter while
        # rejecting teleportation, reversed runs, and large clock discontinuities.
        if (dx < -0.6 or abs(dx - expected_dx) > 4 + 0.65 * expected_dx
                or (self.start_reference == "practice_spawn" and s.x < self.origin_x - .6)):
            return self.reject("The car reset or moved discontinuously.")
        if not -21.69 <= s.z <= 0.16:
            return self.reject("The car left the drag strip.")
        if s.t - self.start > 120:
            return self.reject("The pass timed out.")
        state_changed = s.gear != prev.gear or s.drs != prev.drs
        if state_changed and prev.t >= self.start:
            self._trace_point(prev)
        self.speed_integral += expected_dx
        if s.x < self.origin_x + 100:
            self.max_rear_slip = max(self.max_rear_slip, s.rear_slip)
            self.launch_throttle_seconds += s.gas * dt
            self.launch_observation_seconds += dt
        if s.gear >= 2:
            if s.gear > self.last_drive_gear >= 2:
                self.shift_rpms.append(self.last_in_gear_rpm)
            self.last_drive_gear, self.last_in_gear_rpm = s.gear, s.rpm
        for distance in SPLITS:
            gate = self.origin_x + distance
            if prev.x < gate <= s.x:
                self.splits[str(distance)] = round(_crossing(prev.t, s.t, prev.x, s.x, gate) - self.start, 3)
        if prev.x < self.finish_x <= s.x:
            finish = _crossing(prev.t, s.t, prev.x, s.x, self.finish_x)
            elapsed = finish - self.start
            if len(self.splits) != len(SPLITS) or not 8 < elapsed <= 120:
                return self.reject("Incomplete crossing data.")
            if abs(self.speed_integral - (s.x - self.origin_x)) > 15:
                return self.reject("The simulation clock and recorded speed diverged.")
            finish_speed = _crossing(prev.speed, s.speed, prev.x, s.x, self.finish_x)
            self._trace_point(s, t=finish, x=self.finish_x, speed=finish_speed)
            self.done = True
            result = {
                "seconds": round(elapsed, 3),
                "splits": dict(self.splits),
                "finish_kmh": round(finish_speed, 1),
                "launch_rpm": self.launch_rpm,
                "shift_rpms": list(self.shift_rpms),
                "launch_peak_rear_slip": round(self.max_rear_slip, 3),
                "launch_throttle_pct": round(100 * self.launch_throttle_seconds / self.launch_observation_seconds, 1),
                "timing": ("1 km/h to Drag 1000m finish gate" if self.start_reference == "marked_grid"
                           else "1 km/h to 1000 m from Practice spawn launch"),
                "start_reference": self.start_reference,
                "trace": self.trace,
            }
            return _status("complete", "Pass recorded.", result=result, **extras)
        if state_changed or s.t - self.start - self.trace[-1]["t"] >= TRACE_PERIOD - 0.0001:
            self._trace_point(s)
        return _status("running", "Recording the pass.", **extras)


class DragRecorder:
    """Poll every 20–40 ms. Each finished pass or circuit lap emits one result."""

    def __init__(self):
        self._pages = None
        self._timer = _Pass()
        self._lap = CircuitTimer()
        self._packet = None
        self._session_key = None
        self._last_frame = 0.0
        self._next_connect = 0.0
        self._launch_conditions = {}
        self._last = _status("offline", "Waiting for Assetto Corsa.", False)

    def close(self):
        if self._pages is not None:
            self._pages.close()
            self._pages = None
        self._packet = None
        self._session_key = None

    def poll(self):
        self._last.pop("result", None)
        if self._timer.done:
            return dict(self._last)
        now = time.monotonic()
        if self._pages is None:
            if now < self._next_connect:
                return dict(self._last)
            self._next_connect = now + 1
            try:
                self._pages = _Pages()
            except OSError:
                self._lap = CircuitTimer()
                self._timer = _Pass()
                self._session_key = None
                self._packet = None
                self._last = _status("offline", "Waiting for Assetto Corsa.", False)
                return dict(self._last)
        static = self._pages.read("static")
        graphics = self._pages.read("graphics")
        physics = self._pages.read("physics")
        if graphics is None or physics is None:
            return dict(self._last)
        car, track, layout = (_w(static, offset) for offset in (68, 134, 524))
        status, session = struct.unpack_from("<ii", graphics, 4)
        mode = SESSION_MODES.get(session)
        key = (car, track, layout, session)
        kind = _timing_kind(car, track, layout, session)
        frame = _i(graphics, 0)
        if key != self._session_key or (self._packet is not None and frame < self._packet):
            self._timer = _Pass()
            self._lap = CircuitTimer()
            self._packet = None
            self._launch_conditions = {}
            self._session_key = key
        if status == AC_PAUSE and kind is not None:
            self._timer = _Pass()
            if frame != self._packet:
                self._packet, self._last_frame = frame, now
            elif now - self._last_frame >= 1.0:
                # Drop our views regularly so a dead game cannot appear paused
                # forever. Keep the circuit state until the next open attempt.
                self._pages.close()
                self._pages = None
                self._next_connect = now + .05
                self._last_frame = now
            self._last = (self._lap.pause() if kind == "circuit_lap" else
                          _status("paused", "Game paused. Resume at the start for a fresh drag run."))
            self._last.update(car=car, track=track, layout=layout, session=session, session_mode=mode, timing_kind=kind)
            return dict(self._last)
        if frame == self._packet:
            if now - self._last_frame >= 1.0:
                self.close()
                self._timer = _Pass()
                self._lap = CircuitTimer()
                self._last = _status("waiting", "Waiting for live telemetry frames.", False)
            return dict(self._last)
        self._packet, self._last_frame = frame, now
        in_pits = bool(_i(graphics, 160) or _i(graphics, 276))
        penalty = _i(graphics, 268) in (3, 6) or _f(graphics, 264) > 0
        if kind is None:
            self._last = _status("wrong_session", "Select the Lotus Exos 125 S1 in circuit Practice, or Drag 1000m in Practice or Drag.")
        elif status != AC_LIVE:
            self._timer = _Pass()
            self._lap = CircuitTimer()
            self._last = _status("waiting", "Waiting for live driving.")
        elif _i(physics, 416):
            self._timer = _Pass()
            self._lap = CircuitTimer()
            self._last = _status("waiting", "Waiting for player control.")
        elif kind == "circuit_lap":
            self._last = self._lap.update(
                t=now, laps=_i(graphics, 132), position=_f(graphics, 248),
                current_ms=_i(graphics, 140), last_ms=_i(graphics, 144),
                speed_kmh=_f(physics, 28), gas=_f(physics, 4), brake=_f(physics, 8),
                gear=max(0, _i(physics, 16) - 1), rpm=_i(physics, 20),
                in_pits=in_pits, invalid=penalty or _i(physics, 244) == 4,
                xyz=struct.unpack_from("<3f", graphics, 252),
                channels=read_channels(physics, graphics),
                conditions=read_conditions(physics, graphics, static))
        elif penalty:
            self._last = self._timer.reject("Penalty flag detected.")
        else:
            x, _, z = struct.unpack_from("<3f", graphics, 252)
            speed = _f(physics, 28)
            slip = max(abs(n) for n in struct.unpack_from("<2f", physics, 64))
            rear_wheel_rad_s = abs(sum(struct.unpack_from("<2f", physics, 112)) * 0.5)
            drs = _f(physics, 200)
            clutch = _f(physics, 364)
            gas, brake = struct.unpack_from("<2f", physics, 4)
            if all(math.isfinite(v) for v in (x, z, speed, slip, rear_wheel_rad_s, drs, clutch,
                                               gas, brake)) and 0 <= speed < 700:
                sample = _Sample(now, x, z, speed, _i(physics, 20), _i(physics, 16),
                                 gas, brake, slip, rear_wheel_rad_s, drs > 0.5, clutch,
                                 read_channels(physics, graphics))
                self._last = self._timer.sample(sample, practice=session == AC_PRACTICE, in_pits=in_pits)
                if self._last["status"] == "armed":
                    fuel, grip = _f(physics, 12), _f(graphics, 280)
                    self._launch_conditions = read_conditions(physics, graphics, static)
                    for key, offset in (("air_density", 284), ("air_c", 288), ("road_c", 292)):
                        value = _f(physics, offset)
                        if math.isfinite(value):
                            self._launch_conditions[key] = round(value, 3)
                    self._launch_conditions["auto_shift"] = bool(_i(physics, 264))
                    if math.isfinite(fuel) and math.isfinite(grip):
                        self._launch_conditions.update(fuel_l=round(fuel, 2), surface_grip=round(grip, 4))
                if "result" in self._last:
                    self._last["result"]["conditions"] = dict(self._launch_conditions,
                                                             start_reference=self._timer.start_reference)
            else:
                self._last = self._timer.reject("Invalid telemetry.")
        self._last.update(car=car, track=track, layout=layout, session=session, session_mode=mode, timing_kind=kind)
        if "result" in self._last:
            self._last["result"].update(car=car, track=track, layout=layout, session_mode=mode, timing_kind=kind)
        if self._timer.done:
            self.close()
        return dict(self._last)
