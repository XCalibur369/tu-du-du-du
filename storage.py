"""Local driver histories and byte-for-byte installation of AC setup files."""
import ctypes
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

CAR = "lotus_exos_125_s1"
BASELINE = Path(__file__).resolve().parent / "assets" / "spa_baseline.ini"
METHODS = {"game": "Game result", "live": "Live timer", "circuit": "Circuit lap"}


def car_setups():
    documents = Path.home() / "Documents"
    if os.name == "nt":
        target = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, target) == 0:
            documents = Path(target.value)
    return documents / "Assetto Corsa" / "setups" / CAR


def data_directory():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LotusSetupCoach"


def parse_seconds(value):
    match = re.fullmatch(r"(?:(\d+):([0-5]\d)|(\d+))(?:[.,](\d{1,3}))?", value.strip())
    if not match:
        raise ValueError("Enter elapsed time as 18.452 or 0:18.452.")
    minutes, remainder, whole, fraction = match.groups()
    seconds = int(minutes or 0) * 60 + int(remainder or whole) + int((fraction or "").ljust(3, "0")) / 1000
    if not 0 < seconds < 3600:
        raise ValueError("Elapsed time must be positive and under one hour.")
    return seconds


class History:
    def __init__(self, directory):
        self.directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(directory / "coach.sqlite3", timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE
            );
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY, profile INTEGER NOT NULL, method TEXT NOT NULL,
                baseline TEXT NOT NULL, candidate_id TEXT NOT NULL, seconds REAL NOT NULL,
                details TEXT NOT NULL, timestamp TEXT NOT NULL, event TEXT NOT NULL UNIQUE
            );
            CREATE INDEX IF NOT EXISTS profile_runs ON runs(profile, method, baseline);
            CREATE TABLE IF NOT EXISTS preferences (name TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS normal_setups (
                profile INTEGER NOT NULL, digest TEXT NOT NULL, name TEXT NOT NULL, content BLOB NOT NULL,
                PRIMARY KEY (profile, digest)
            );
            CREATE TABLE IF NOT EXISTS setup_snapshots (
                digest TEXT PRIMARY KEY, content BLOB NOT NULL
            );
            INSERT OR IGNORE INTO profiles (name) VALUES ('My driving');
        """)

    def preference(self, key, default):
        row = self.db.execute("SELECT value FROM preferences WHERE name=?", (key,)).fetchone()
        return row[0] if row else default

    def remember(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES (?, ?)", (key, value))

    def profiles(self):
        return {row["name"]: row["id"] for row in self.db.execute("SELECT * FROM profiles ORDER BY id")}

    def set_normal(self, profile, name, content):
        digest = hashlib.sha256(content).hexdigest()
        with self.db:
            self.db.execute("""INSERT INTO normal_setups VALUES (?,?,?,?) ON CONFLICT(profile,digest)
                               DO UPDATE SET name=excluded.name""", (profile, digest, name, content))
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES (?,?)", (f"normal/{profile}", digest))
        return digest

    def get_normal(self, profile):
        key = self.preference(f"normal/{profile}", "")
        row = self.db.execute("SELECT * FROM normal_setups WHERE profile=? AND digest=?", (profile, key)).fetchone()
        return dict(row) if row else None

    def add_profile(self, name):
        name = name.strip()
        if not name or len(name) > 80:
            raise ValueError("Use a profile name between 1 and 80 characters.")
        with self.db:
            self.db.execute("INSERT INTO profiles (name) VALUES (?)", (name,))
        return name

    def runs(self, context):
        rows = self.db.execute("""SELECT * FROM runs WHERE profile=? AND method=? AND baseline=?
                                  ORDER BY id""", context)
        return [dict(row) | {"details": json.loads(row["details"])} for row in rows]

    def record(self, context, candidate_id, seconds, details, event):
        if not math.isfinite(seconds) or not 0 < seconds < 3600:
            raise ValueError("The elapsed time is outside the supported range.")
        if context[1] not in METHODS:
            raise ValueError("Unknown timing method.")
        with self.db:
            self.db.execute("""INSERT INTO runs (profile,method,baseline,candidate_id,seconds,
                details,timestamp,event) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(event) DO NOTHING""",
                (*context, candidate_id, seconds, json.dumps(details, allow_nan=False),
                 datetime.now(timezone.utc).isoformat(timespec="seconds"), event))

    def snapshot(self, content):
        digest = hashlib.sha256(content).hexdigest()
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO setup_snapshots VALUES (?,?)", (digest, content))
        return digest

    def all_runs(self):
        return [dict(r) | {"details": json.loads(r["details"])}
                for r in self.db.execute("SELECT * FROM runs ORDER BY id")]

    def remove(self, context, run_id):
        with self.db:
            self.db.execute("DELETE FROM runs WHERE profile=? AND method=? AND baseline=? AND id=?",
                            (*context, run_id))


def install_setup(directory, candidate, content):
    """Atomic publish. An existing file belonging to the player is never replaced."""
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(content).hexdigest()[:12]
    stem = "Normal" if not candidate["changes"] else "Personal"
    target = directory / f"Coach_{stem}_{digest}.ini"
    if target.exists():
        if target.read_bytes() == content:
            return target
        raise FileExistsError(f"{target.name} has been edited. Rename the edited copy in the garage folder and try again.")
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".coach-", suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if os.name == "nt":
            os.rename(temp, target)  # Windows fails safely if the destination appeared.
        else:
            os.link(temp, target)
    except FileExistsError:
        if target.read_bytes() != content:
            raise
    finally:
        temp.unlink(missing_ok=True)
    return target
