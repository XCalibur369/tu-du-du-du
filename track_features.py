"""Ordered reference-path geometry. No AI driver is run or controlled.

AC fast_lane.ai contains an existing reference path, not a surveyed centreline.
Unknown road width and banking are masked; they are never fabricated.
"""
import hashlib
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np

from full_setup import find_ac_root

TRACK_CHANNELS = ("distance_m", "curvature_per_m", "grade", "width_m", "bank_rad")
TRACK_STEPS = 128


@lru_cache(maxsize=32)
def _read_path(path, mtime, size):
    data = Path(path).read_bytes()
    if len(data) < 16:
        raise ValueError("Truncated track reference path")
    version, count, _, _ = struct.unpack_from("<4i", data)
    if version != 7 or not 20 <= count <= 500000 or len(data) < 16 + count * 20:
        raise ValueError("Unsupported track reference-path format")
    rows = np.frombuffer(data, dtype=np.dtype([("xyz", "<f4", (3,)), ("d", "<f4"), ("id", "<i4")]),
                         count=count, offset=16)
    xyz = rows["xyz"].astype(float)
    d = rows["d"].astype(float)
    if not np.isfinite(xyz).all() or not np.isfinite(d).all() or np.any(np.diff(d) <= 0) or d[-1] < 100:
        raise ValueError("Invalid track reference-path coordinates")
    length = float(d[-1] + np.linalg.norm(xyz[-1] - xyz[0]))
    axis = np.linspace(0, length, TRACK_STEPS)
    closed = np.vstack([xyz, xyz[0]])
    points = np.column_stack([np.interp(axis, np.append(d, length), closed[:, i]) for i in range(3)])
    dx, dy, dz = (np.gradient(points[:, i], axis) for i in range(3))
    curvature = (dx * np.gradient(dz, axis) - dz * np.gradient(dx, axis)) / np.maximum((dx*dx + dz*dz)**1.5, 1e-6)
    grade = dy / np.maximum(np.hypot(dx, dz), 1e-6)
    return {"source": "AC reference path (not road centreline)", "hash": hashlib.sha256(data).hexdigest(),
            "length_m": length, "values": np.column_stack([axis, curvature, grade, np.zeros((TRACK_STEPS, 2))]).tolist(),
            "mask": [[1, 1, 1, 0, 0]] * TRACK_STEPS}


def track_geometry(track, layout, kind, conditions=None, root=None):
    conditions = conditions or {}
    if kind == "drag_1000":
        from telemetry import GRID_X, PRACTICE_SPAWN_X, FINISH_X
        origin = PRACTICE_SPAWN_X if conditions.get("start_reference") == "practice_spawn" else GRID_X
        length = 1000.0 if conditions.get("start_reference") == "practice_spawn" else FINISH_X - origin
        # Only plan curvature is known from the straight's definition.
        return {"source": "Stock drag timing lines", "hash": f"ks_drag/{layout}/{origin}/{length}",
                "length_m": length,
                "values": [[float(d), 0, 0, 0, 0] for d in np.linspace(0, length, TRACK_STEPS)],
                "mask": [[1, 1, 0, 0, 0]] * TRACK_STEPS}
    root = root or find_ac_root()
    if root and all(part not in (".", "..") and "/" not in part and "\\" not in part for part in (track, layout)):
        folder = Path(root) / "content" / "tracks" / track
        path = (folder / layout if layout else folder) / "ai" / "fast_lane.ai"
        if path.is_file():
            stat = path.stat()
            return _read_path(str(path), stat.st_mtime_ns, stat.st_size)
    length = conditions.get("track_length_m", 0)
    if not isinstance(length, (int, float)) or not np.isfinite(length) or length <= 100:
        raise ValueError("Track geometry and a valid track length are unavailable.")
    return {"source": "Track length only; other geometry missing", "hash": f"{track}/{layout}/length/{length}",
            "length_m": length,
            "values": [[float(d), 0, 0, 0, 0] for d in np.linspace(0, length, TRACK_STEPS)],
            "mask": [[1, 0, 0, 0, 0]] * TRACK_STEPS}


def track_vector(geometry):
    values = np.asarray(geometry["values"], dtype=np.float32)
    mask = np.asarray(geometry["mask"], dtype=np.float32)
    if (values.shape != (TRACK_STEPS, 5) or mask.shape != values.shape or not np.isfinite(values).all()
            or not np.isfinite(mask).all() or not np.isin(mask, [0, 1]).all()):
        raise ValueError("Invalid track feature array")
    # Fixed physical scales. No test-set statistics are used here.
    values = values / np.array([10000., .1, .2, 20., .3], dtype=np.float32)
    return np.concatenate([values * mask, mask], axis=-1).T
