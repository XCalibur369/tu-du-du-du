"""Candidate settings for the stock Kunos Lotus Exos 125 S1.

The tables below were read from the installed car's data.acd. setup.ini gives
the wing, pressure and differential limits and refers to 1st.rto through
6th.rto and final.rto. The game's generic/last.ini and the factory ratios in
drivetrain.ini agree for all six forward gear indices and the final drive.
"""

import hashlib
import json
import random
import re
from pathlib import Path


CAR_DATA_SHA256 = '4caafc7d938cac486e63241fb27ace5721f00d82353e0dbb5d578e4d920caf06'
GEAR_RATIOS = (
    (3.1538, 2.6428, 2.5000, 2.1579, 2.0000, 1.8947, 1.7727),
    (3.1538, 2.5000, 2.1579, 2.0000, 1.8947, 1.7727),
    (1.7619, 1.6818, 1.6190, 1.5600, 1.5217, 1.4000),
    (1.4400, 1.3750, 1.3076, 1.2413, 1.2000, 1.1333, 1.0937),
    (1.1333, 1.0937, 1.0312, 1.0000, 0.9696, 0.9412, 0.9117, 0.8857, 0.8571),
    (1.1333, 1.0937, 1.0312, 1.0000, 0.9696, 0.9412, 0.9117, 0.8857, 0.8571),
)
FINAL_RATIOS = (
    7.0000, 6.7000, 6.5000, 6.2000, 6.0000, 5.8000, 5.4000, 5.0000,
    4.8000, 4.7000, 4.5000, 4.1666, 4.0000, 3.9166, 3.7500, 3.5714,
    3.4285, 3.1333, 2.8125, 2.6250, 2.4117, 2.1666,
)
GEAR_KEYS = tuple(f'INTERNAL_GEAR_{i}' for i in range(2, 8))
FRONT = ('PRESSURE_LF', 'PRESSURE_RF')
REAR = ('PRESSURE_LR', 'PRESSURE_RR')
LIMITS = {
    **{key: range(len(choices)) for key, choices in zip(GEAR_KEYS, GEAR_RATIOS)},
    'FINAL_RATIO': range(len(FINAL_RATIOS)),
    'WING_1': range(31), 'WING_2': range(31),
    **{key: range(8, 21) for key in (*FRONT, *REAR)},
    'DIFF_POWER': range(10, 91, 5),
}
FACTORY_GEARS = (2, 4, 4, 2, 0, 3)
# From lotus_exos_125_s1/ks_silverstone/silv gp hotlap.ini. Pin the observed
# forward gears so historical results survive a rename or edit of that file.
SILVERSTONE_GEARS = (2, 4, 4, 2, 0, 2)

_HEADER = re.compile(rb'^\s*\[([^\]]+)\]')
_VALUE = re.compile(rb'^([ \t]*value[ \t]*=[ \t]*)([+-]?\d+)(?=[ \t]*(?:[;#]|//|$))', re.I)


def _slots(lines, keys):
    """Locate integer text spans only, preserving comments, whitespace and encoding."""
    section = None
    found = {}
    for index, raw in enumerate(lines):
        line = raw.rstrip(b'\r\n')
        if index == 0:
            line = line.removeprefix(b'\xef\xbb\xbf')
        header = _HEADER.match(line)
        if header:
            section = header[1].decode('ascii', errors='replace').strip().upper()
        elif section in keys and (match := _VALUE.match(line)):
            if section in found:
                raise ValueError(f'Duplicate VALUE in [{section}]')
            found[section] = (index, match.start(2), match.end(2), int(match[2]))
    missing = sorted(set(keys) - found.keys())
    if missing:
        raise ValueError(f'Setup missing an integer VALUE in {", ".join(missing)}')
    return found


def _validate(settings):
    for key, value in settings.items():
        if key not in LIMITS or type(value) is not int or value not in LIMITS[key]:
            raise ValueError(f'Unsupported Lotus setup value {key}={value}')


def render_setup(baseline_path, changes):
    """Return the original setup with only the requested numeric values replaced."""
    _validate(changes)
    raw = _contents(baseline_path)
    if not changes:
        return raw
    lines = raw.splitlines(keepends=True)
    for key, (index, start, end, old) in _slots(lines, changes).items():
        if old != changes[key]:
            lines[index] = lines[index][:start] + str(changes[key]).encode('ascii') + lines[index][end:]
    return b''.join(lines)


def _contents(source):
    return source if isinstance(source, bytes) else Path(source).read_bytes()


def _read_settings(path, keys):
    slots = _slots(_contents(path).splitlines(keepends=True), keys)
    settings = {key: slot[3] for key, slot in slots.items()}
    _validate(settings)
    return settings


def _gear_ratios(settings):
    return tuple(ratios[settings[key]] for key, ratios in zip(GEAR_KEYS, GEAR_RATIOS))


def _features(settings):
    return {
        'wing_front': settings['WING_1'], 'wing_rear': settings['WING_2'],
        'pressure_front_psi': sum(settings[k] for k in FRONT) / 2,
        'pressure_rear_psi': sum(settings[k] for k in REAR) / 2,
        'diff_power_pct': settings['DIFF_POWER'],
        'final_drive_ratio': FINAL_RATIOS[settings['FINAL_RATIO']],
        **{f'gear_{i}_ratio': ratio for i, ratio in enumerate(_gear_ratios(settings), 1)},
    }


def _description(settings, changes):
    parts = []
    for key, name in (('WING_1', 'Front wing'), ('WING_2', 'Rear wing')):
        if key in changes:
            parts.append(f'{name} {settings[key]}')
    if 'FINAL_RATIO' in changes:
        parts.append(f"Final drive {FINAL_RATIOS[settings['FINAL_RATIO']]:g}")
    for i, (key, ratio) in enumerate(zip(GEAR_KEYS, _gear_ratios(settings)), 1):
        if key in changes:
            parts.append(f'Gear {i} {ratio:g}')
    for axle, keys in (('Front', FRONT), ('Rear', REAR)):
        if any(k in changes for k in keys):
            parts.append(f'{axle} tyres {settings[keys[0]]} psi')
    if 'DIFF_POWER' in changes:
        parts.append(f"Power differential {settings['DIFF_POWER']}%")
    return ' · '.join(parts) if parts else 'Original Spa setup'


def build_catalog(baseline_path, setups_root=None):
    """Build a reproducible Lotus search pool. No files are written.

    The optional garage path is accepted for callers with a local installation.
    Both factory and observed settings are pinned so the same pool works offline.
    """
    base = _read_settings(baseline_path, LIMITS)
    candidates = []
    seen = set()

    def add(label, overrides):
        values = {**base, **overrides}
        _validate(values)
        changes = {k: v for k, v in overrides.items() if base[k] != v}
        # Reject a proposed box with duplicate or reversed forward speeds.
        if any(k in changes for k in GEAR_KEYS):
            ratios = _gear_ratios(values)
            if any(a <= b for a, b in zip(ratios, ratios[1:])):
                return
        encoded = json.dumps(values, sort_keys=True, separators=(',', ':')).encode('ascii')
        if encoded in seen:
            return
        seen.add(encoded)
        candidate_id = 'c-' + hashlib.sha256(encoded).hexdigest()[:16] if changes else 'baseline'
        candidates.append({'id': candidate_id, 'label': label, 'description': _description(values, changes),
                           'features': _features(values), 'changes': changes})

    add('Spa baseline', {})
    # Start with interpretable drag experiments, including coupled aero/gearing.
    for front, rear in ((3, 6), (0, 0), (0, 4), (6, 10), (12, 16)):
        wings = {'WING_1': front, 'WING_2': rear}
        add(f'Wings {front}/{rear}', wings)
        for final in (1, 3, 5):
            add(f'Wings {front}/{rear}, final {FINAL_RATIOS[final]:g}', {**wings, 'FINAL_RATIO': final})

    for key, label in (('WING_1', 'Front wing'), ('WING_2', 'Rear wing')):
        for value in (0, 5, 10, 15, 20, 25, 30):
            add(f'{label} {value}', {key: value})
    for idx, ratio in enumerate(FINAL_RATIOS):
        add(f'Final drive {ratio:g}', {'FINAL_RATIO': idx})
    for axle, keys in (('Front', FRONT), ('Rear', REAR)):
        for psi in (8, 11, 14, 17, 20):
            add(f'{axle} tyres {psi} psi', dict.fromkeys(keys, psi))
    for value in (10, 25, 40, 55, 70, 90):
        add(f'Power differential {value}%', {'DIFF_POWER': value})

    factory = dict(zip(GEAR_KEYS, FACTORY_GEARS))
    add('Factory forward gears', factory)
    add('Silverstone forward gears', dict(zip(GEAR_KEYS, SILVERSTONE_GEARS)))
    for gear, (key, ratios) in enumerate(zip(GEAR_KEYS, GEAR_RATIOS), 1):
        for index, ratio in enumerate(ratios):
            add(f'Gear {gear} ratio {ratio:g}', {key: index})

    # Explore interactions at a bounded cost. Include low wings and usable final
    # drives frequently, while single-variable probes above span the legal range.
    rng = random.Random(1251000)
    for trial in range(1, 97):
        values = {
            'WING_1': rng.randrange(0, 19), 'WING_2': rng.randrange(0, 25),
            'FINAL_RATIO': rng.randrange(0, 10), 'DIFF_POWER': rng.randrange(10, 91, 5),
            **dict.fromkeys(FRONT, rng.randint(8, 20)), **dict.fromkeys(REAR, rng.randint(8, 20)),
        }
        if trial % 3 == 0:
            values.update(factory)
        elif trial % 3 == 1:
            # Sample one of the legal gear options between neighboring gears.
            gear = rng.randrange(6)
            neighbors = _gear_ratios(base)
            upper = neighbors[gear - 1] if gear else float('inf')
            lower = neighbors[gear + 1] if gear < 5 else 0.0
            options = [i for i, ratio in enumerate(GEAR_RATIOS[gear]) if lower < ratio < upper]
            if options:
                values[GEAR_KEYS[gear]] = rng.choice(options)
        add(f'Drag trial {trial:02d}', values)
    return candidates


def build_personal_catalog(source):
    """Stock Lotus setups with the same first-gear wheel reduction as the driver's car."""
    raw = _contents(source)
    car = re.search(rb'(?im)^[ \t]*MODEL[ \t]*=[ \t]*([^;#\r\n]+)', raw)
    if car and car[1].strip().lower() != b'lotus_exos_125_s1':
        raise ValueError('Choose a setup saved for the Lotus Exos 125 S1.')
    base = _read_settings(raw, LIMITS)
    candidates, seen = [], set()
    base_ratios = _gear_ratios(base)
    launch_ratio = base_ratios[0] * FINAL_RATIOS[base['FINAL_RATIO']]

    def add(overrides):
        settings = {**base, **overrides}
        changes = {key: value for key, value in overrides.items() if value != base[key]}
        ratios = _gear_ratios(settings)
        if changes and any(a <= b for a, b in zip(ratios, ratios[1:])):
            return
        fingerprint = tuple(sorted(changes.items()))
        if fingerprint in seen:
            return
        seen.add(fingerprint)
        candidate_id = 'p-' + hashlib.sha256(repr(fingerprint).encode()).hexdigest()[:16] if changes else 'baseline'
        gear_change = any(key in changes for key in (*GEAR_KEYS, 'FINAL_RATIO'))
        wing_change = any(key in changes for key in ('WING_1', 'WING_2'))
        label = 'Gearing and wings' if gear_change and wing_change else 'Gearing' if gear_change else 'Wings'
        candidates.append({'id': candidate_id, 'label': label if changes else 'Normal setup',
                           'description': _description(settings, changes) if changes else 'Your selected setup',
                           'features': _features(settings), 'changes': changes})

    add({})
    wf, wr = base['WING_1'], base['WING_2']
    wings = list(dict.fromkeys([(wf, wr), (max(0, wf-3), max(0, wr-3)),
                                (wf//2, wr//2), (0, 0), (3, 6), (0, 4), (6, 10),
                                (wf, max(0, wr-5)), (max(0, wf-5), wr), (wf, min(30, wr+4))]))
    for front, rear in wings:
        add({'WING_1': front, 'WING_2': rear})
    # Cover each gear choice individually, then compare several complete boxes
    # at multiple wing settings so aero and gearing can interact.
    for key, ratios in zip(GEAR_KEYS[1:], GEAR_RATIOS[1:]):
        for index in range(len(ratios)):
            add({key: index})
            add({key: index, 'WING_1': wf//2, 'WING_2': wr//2})
    boxes = [dict(zip(GEAR_KEYS[1:], FACTORY_GEARS[1:]))]
    rng = random.Random(1000125)
    for _ in range(96):
        box = {key: rng.randrange(len(table)) for key, table in zip(GEAR_KEYS[1:], GEAR_RATIOS[1:])}
        r = _gear_ratios({**base, **box})
        if all(a > b for a, b in zip(r, r[1:])):
            boxes.append(box)
        if len(boxes) >= 24:
            break
    for box in boxes:
        for front, rear in wings[:5]:
            add({**box, 'WING_1': front, 'WING_2': rear})
    for f, final in enumerate(FINAL_RATIOS):
        for g, first in enumerate(GEAR_RATIOS[0]):
            if f != base['FINAL_RATIO'] and abs(first * final - launch_ratio) < 0.0001:
                add({'FINAL_RATIO': f, GEAR_KEYS[0]: g})
    return candidates
