"""Versioned, complete saved-setup schema for the installed stock Lotus.

Raw INI clicks and physical values are deliberately separate. Unknown fields
are retained in snapshots; they are never silently assigned invented limits.
"""
import hashlib
import json
import math
import os
import re
from pathlib import Path

from catalog import _contents, _slots, GEAR_KEYS

SCHEMA_PATH = Path(__file__).parent / "assets" / "lotus_full_schema.json"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
SCHEMA_HASH = hashlib.sha256(SCHEMA_PATH.read_bytes()).hexdigest()
FIELDS = {p["key"]: p for p in SCHEMA["fields"]}
KEYS = tuple(FIELDS)
CAR = SCHEMA["car"]


def read_setup(source):
    raw = _contents(source)
    model = re.search(rb"(?im)^\s*MODEL\s*=\s*([^\r\n;]+)", raw)
    if model and model[1].strip().decode("ascii", "replace") != CAR:
        raise ValueError("This setup belongs to another car.")
    # Discover every saved VALUE, including fields added by game extensions.
    keys, section = set(), None
    for line in raw.removeprefix(b"\xef\xbb\xbf").splitlines():
        if match := re.match(rb"\s*\[([^\]]+)\]", line):
            section = match[1].decode("ascii", "replace").strip().upper()
        elif section and re.match(rb"\s*VALUE\s*=", line, re.I):
            keys.add(section)
    return {k: slot[3] for k, slot in _slots(raw.splitlines(keepends=True), keys).items()}


def audit_setup(settings):
    issues = []
    for key, value in settings.items():
        field = FIELDS.get(key)
        if field is None:
            issues.append(f"{key}: captured, but this model has no definition for it")
        elif field["raw"] and value not in field["raw"]:
            issues.append(f"{key}={value}: outside installed-car limits "
                          f"({min(field['raw'])} to {max(field['raw'])} saved units)")
    for key in (*GEAR_KEYS, "FINAL_RATIO", "TYRES"):
        if key not in settings:
            issues.append(f"{key}: missing from the selected setup")
    return issues


def decoded(key, value):
    field = FIELDS[key]
    if field["raw"]:
        if value not in field["raw"]:
            raise ValueError(f"{key}={value} is outside the installed-car limits")
        return field["physical"][field["raw"].index(value)]
    return float(value)


def describe(key, value):
    field = FIELDS.get(key)
    if not field:
        return str(value)
    try:
        if field.get("labels"):
            return field["labels"][field["raw"].index(value)]
        return f"{decoded(key, value):g} {field['unit']}".strip()
    except (ValueError, IndexError):
        return f"{value} (outside catalog)"


def setup_vector(settings):
    """Physical-value normalization, one-hot compounds, and presence masks."""
    result = []
    for key, field in FIELDS.items():
        present = key in settings
        v = settings.get(key, 0)
        if field["category"]:
            result.extend(float(present and v == choice) for choice in field["raw"])
        elif present:
            physical = decoded(key, v)
            lo = min(field["physical"]) if field["physical"] else 0.
            hi = max(field["physical"]) if field["physical"] else 100.
            result.append((physical - lo) / max(hi - lo, 1e-6))
        else:
            result.append(0.)
        result.append(float(present))
    return result


SETUP_DIM = len(setup_vector({}))


def validate_candidate(settings):
    issues = audit_setup(settings)
    if issues:
        raise ValueError("\n".join(issues))
    ratios = [decoded(k, settings[k]) for k in GEAR_KEYS]
    if any(a <= b for a, b in zip(ratios, ratios[1:])):
        raise ValueError("Forward gear ratios must decrease from first through sixth.")


def render_full_setup(source, changes):
    """Byte-preserving changes; never silently clamp or repair a user's setup."""
    raw = _contents(source)
    settings = read_setup(raw)
    for key, value in changes.items():
        if key not in settings:
            raise ValueError(f"{key} is absent. Save a complete setup in AC first.")
        field = FIELDS.get(key)
        if not field or not field["search"] or type(value) is not int or value not in field["raw"]:
            raise ValueError(f"Cannot export an unsupported setting: {key}={value}")
    validate_candidate(settings | changes)
    lines = raw.splitlines(keepends=True)
    for key, (index, start, end, _) in _slots(lines, changes).items():
        lines[index] = lines[index][:start] + str(changes[key]).encode("ascii") + lines[index][end:]
    return b"".join(lines)


def find_ac_root():
    candidates = [os.environ.get("ASSETTO_CORSA_ROOT", ""),
                  r"C:\Program Files (x86)\Steam\steamapps\common\assettocorsa"]
    for path in candidates:
        if path and (Path(path) / "content" / "cars" / CAR).is_dir():
            return Path(path)
    return None


def installed_car_hash(root=None):
    root = root or find_ac_root()
    if not root:
        return None
    folder = Path(root) / "content" / "cars" / CAR
    # An unpacked override changes the physics, even if data.acd is unchanged.
    if (folder / "data").is_dir():
        return "unpacked-data-override"
    path = folder / "data.acd"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def require_installed_schema(root=None):
    actual = installed_car_hash(root)
    if actual != SCHEMA["car_data_sha256"]:
        raise ValueError("Installed car physics do not match this model's Lotus catalog. "
                         "Set ASSETTO_CORSA_ROOT if the game is installed elsewhere.")
    return actual
