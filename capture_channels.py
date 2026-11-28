"""Original Assetto Corsa telemetry channels, with finite-value/missing checks.

Offsets verified against CSP's original-AC sim_info.py (not ACC).
Wheel order in AC is LF, RF, LR, RR. Values retain documented game units.
"""
import math
import struct

WHEELS = ("lf", "rf", "lr", "rr")


def read_channels(physics, graphics):
    values = {}

    def add(key, offset, page=physics, integer=False):
        if len(page) < offset + 4:
            return
        v = struct.unpack_from("<i" if integer else "<f", page, offset)[0]
        if math.isfinite(v):
            values[key] = round(v, 6) if not integer else v

    for key, offset in (("steering", 24), ("fuel_l", 12), ("drs", 200),
                        ("tc", 204), ("heading_rad", 208), ("pitch_rad", 212),
                        ("roll_rad", 216), ("cg_height_m", 220), ("abs", 252),
                        ("kers_charge", 256), ("kers_input", 260),
                        ("ride_front_m", 268), ("ride_rear_m", 272),
                        ("turbo_boost", 276), ("ballast_kg", 280),
                        ("air_density", 284), ("air_c", 288), ("road_c", 292),
                        ("force_feedback", 308), ("clutch", 364), ("brake_bias", 564)):
        add(key, offset)
    for prefix, offset in (("velocity", 32), ("acceleration_g", 44),
                           ("angular_velocity", 296), ("local_velocity", 568)):
        for i, axis in enumerate("xyz"):
            add(f"{prefix}_{axis}", offset + i * 4)
    for prefix, offset in (("slip", 56), ("load_n", 72), ("pressure_psi", 88),
                           ("wheel_rad_s", 104), ("wear", 120), ("dirt", 136),
                           ("core_c", 152), ("camber_rad", 168), ("suspension_m", 184),
                           ("brake_c", 348), ("inner_c", 368), ("middle_c", 384), ("outer_c", 400)):
        for i, wheel in enumerate(WHEELS):
            add(f"{prefix}_{wheel}", offset + i * 4)
    for i in range(5):
        add(f"damage_{i}", 224 + 4 * i)
    for prefix, offset in (("contact_point", 420), ("contact_normal", 468), ("contact_heading", 516)):
        for i, wheel in enumerate(WHEELS):
            for j, axis in enumerate("xyz"):
                add(f"{prefix}_{wheel}_{axis}", offset + (i * 3 + j) * 4)
    for key, offset in (("tyres_out", 244), ("pit_limiter", 248), ("auto_shift", 264),
                        ("engine_brake", 316), ("ers_recovery", 320), ("ers_power", 324),
                        ("ers_heat", 328), ("ers_charging", 332), ("drs_available", 340),
                        ("drs_enabled", 344), ("ai_controlled", 416)):
        add(key, offset, integer=True)
    add("kers_kj", 336)
    for i, axis in enumerate("xyz"):
        add(f"world_{axis}", 252 + 4 * i, graphics)
    add("surface_grip", 280, graphics)
    return values


def read_conditions(physics, graphics, static):
    channels = read_channels(physics, graphics)
    keys = ("air_density", "air_c", "road_c", "auto_shift", "fuel_l", "surface_grip", "ballast_kg")
    result = {k: channels[k] for k in keys if k in channels}
    result["tyre_compound"] = graphics[176:242].decode("utf-16-le", "replace").split("\0")[0]
    # static fields: aids and track length are at fixed offsets in original AC.
    for key, offset, fmt in (("fuel_rate", 468, "f"), ("tyre_rate", 472, "f"),
                             ("damage_rate", 476, "f"), ("tyre_blankets", 480, "i"),
                             ("stability", 484, "f"), ("auto_clutch", 488, "i"),
                             ("auto_blip", 492, "i"), ("track_length_m", 520, "f")):
        if len(static) >= offset + 4:
            v = struct.unpack_from("<" + fmt, static, offset)[0]
            if math.isfinite(v):
                result[key] = v
    return result
