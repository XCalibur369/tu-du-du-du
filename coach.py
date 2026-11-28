"""Desktop companion for learning from repeated passes on the driver's own setup."""
import json
import hashlib
import sqlite3
import statistics
import tkinter as tk
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from catalog import build_personal_catalog, render_setup
from storage import History, car_setups, data_directory, install_setup
from session_presence import SessionPresence
from style_model import compatible_conditions, inspect_saved_drag_run, recommend_personal
from telemetry import DragRecorder, gearing_mismatch
from full_setup import installed_car_hash, SCHEMA_HASH
from track_features import track_geometry
from model_ui import ModelPanel
from chatbot.panel import ChatPanel

INK, MUTED, GREEN = "#162c35", "#475f68", "#126b53"
PAPER, WHITE = "#f1f5f3", "#ffffff"
FONT = "Segoe UI"


def course_name(track, layout):
    if track == "ks_drag" and layout == "drag1000":
        return "Drag 1000m"
    name = (track or "").removeprefix("ks_").replace("_", " ").title()
    variant = (layout or "").removeprefix("layout_").replace("_", " ").title()
    return f"{name} {variant}" if name and variant else name


def lap_time(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    return f"{minutes}:{ms // 1000:02d}.{ms % 1000:03d}"


def label(parent, text="", size=10, bold=False, color=INK):
    return tk.Label(parent, text=text, font=(FONT, size, "bold" if bold else "normal"),
                    fg=color, bg=parent.cget("bg"), anchor="w", justify="left", wraplength=850)


def button(parent, text, command, primary=False):
    bg, fg = (GREEN, WHITE) if primary else ("#e6eeea", INK)
    return tk.Button(parent, text=text, command=command, font=(FONT, 10, "bold"), bg=bg,
                     fg=fg, activebackground="#ceded7", activeforeground=INK, relief="flat",
                     borderwidth=0, cursor="hand2", padx=12, pady=5)


class Coach:
    def __init__(self, root, setup_root=None, directory=None):
        self.root = root
        self.setup_root = setup_root or car_setups()
        self.history = History(directory or data_directory())
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.revision = 0
        self.reader = None
        self.presence = SessionPresence()
        self.presence_job = None
        self.session = {}
        self.restorable = False
        self.last_file_state = None
        self.pending = None
        self.follow = False
        self.closing = False
        self.circuit_course = None
        self.course_identity = None
        self.capture_session = str(uuid.uuid4())
        self.capture_info = {}
        self.full_capture = False
        self.profile = tk.StringVar(value=self.history.preference("driver", "My driving"))
        if self.profile.get() not in self.history.profiles():
            self.profile.set("My driving")
        root.title("Setup Coach  |  Lotus Exos 125 S1")
        root.configure(bg=PAPER)
        root.geometry(f"{min(1100, root.winfo_screenwidth()-80)}x{min(900, root.winfo_screenheight()-100)}")
        root.minsize(850, 720)
        self._layout()
        self.model_panel = ModelPanel(self)
        self.chat_panel = ChatPanel(root)
        self.change_profile()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.presence_job = root.after(50, self.watch_session)

    def _layout(self):
        header = tk.Frame(self.root, bg=INK, padx=22, pady=10)
        header.pack(fill="x")
        label(header, "Setup Coach", 20, True, WHITE).pack(side="left")
        self.track_label = label(header, "Lotus Exos 125 S1", 11, color="#c5dfd3")
        self.track_label.pack(side="right")
        top = tk.Frame(self.root, bg=PAPER, padx=22, pady=7)
        top.pack(fill="x")
        label(top, "Driver & conditions", bold=True).pack(side="left")
        self.profiles = ttk.Combobox(top, textvariable=self.profile, width=26, state="readonly")
        self.profiles.pack(side="left", padx=8)
        self.profiles.bind("<<ComboboxSelected>>", self.change_profile)
        self.new_profile = button(top, "+ Profile", self.add_profile)
        self.new_profile.pack(side="left")
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(0, 64))
        drive = tk.Frame(self.tabs, bg=PAPER, padx=8, pady=4)
        history = tk.Frame(self.tabs, bg=WHITE, padx=14, pady=10)
        self.tabs.add(drive, text="  Drive  ")
        self.tabs.add(history, text="  Run history  ")

        def panel(title, background=WHITE):
            card = tk.Frame(drive, bg=background, padx=14, pady=8)
            card.pack(fill="both", expand=True, pady=3)
            label(card, title, 10, True, GREEN).pack(fill="x")
            return card

        normal = panel("Your normal setup")
        self.normal_name = label(normal, size=13, bold=True)
        self.normal_name.pack(fill="x")
        self.normal_hint = label(normal, color=MUTED)
        self.normal_hint.pack(fill="x")
        files = tk.Frame(normal, bg=WHITE)
        files.pack(fill="x", pady=(5, 0))
        self.choose = button(files, "Choose my setup…", self.choose_file)
        self.choose.pack(side="left")
        self.last = button(files, "Use last saved Lotus setup", self.choose_last)
        self.last.pack(side="left", padx=6)

        capture = panel("Your driving")
        self.progress = label(capture, size=13, bold=True)
        self.progress.pack(fill="x")
        self.capture_hint = label(capture, color=MUTED)
        self.capture_hint.pack(fill="x")
        self.circuit_hint = label(capture, "Practice timing begins at the next start/finish crossing. Keep driving for consecutive laps.",
                                  color=MUTED)
        actions = tk.Frame(capture, bg=WHITE)
        self.capture_actions = actions
        actions.pack(fill="x", pady=4)
        self.record_normal = button(actions, "Record my normal runs", self.start_normal, True)
        self.record_normal.pack(side="left")
        self.stop = button(actions, "Stop recording", self.stop_capture)
        self.stop.pack(side="left", padx=6)
        self.status = label(capture, color=GREEN, bold=True)
        self.status.pack(fill="x")

        result = panel("Drag gearing estimate · physics model", "#e1eee7")
        self.drag_box = result
        self.result_name = label(result, size=13, bold=True)
        self.result_name.pack(fill="x")
        self.result_reason = label(result, color=MUTED)
        self.result_reason.pack(fill="x")
        self.result_changes = label(result, size=9)
        self.result_changes.pack(fill="x")
        self.measured = label(result, size=9, bold=True)
        self.measured.pack(fill="x")
        result_actions = tk.Frame(result, bg=result.cget("bg"))
        result_actions.pack(fill="x", pady=(3, 0))
        self.verify = button(result_actions, "Record a verification pass", self.start_verification)
        self.retry_export = button(result_actions, "Retry garage export", self.publish)

        self.lap_box = panel("Practice lap times", "#e1eee7")
        self.lap_summary = label(self.lap_box, size=13, bold=True)
        self.lap_summary.pack(fill="x")
        self.lap_box.pack_forget()
        self.history_title = label(history, "Recorded runs", 13, True)
        self.history_title.pack(fill="x")
        table = tk.Frame(history, bg=WHITE)
        table.pack(fill="both", expand=True, pady=5)
        cols = ("Setup", "Course", "Elapsed", "Timing", "Local time")
        self.run_table = ttk.Treeview(table, columns=cols, show="headings", height=9, selectmode="browse")
        for col, width in zip(cols, (200, 150, 85, 100, 145)):
            self.run_table.heading(col, text=col, anchor="w")
            self.run_table.column(col, width=width, minwidth=70, stretch=(col == "Setup"))
        scroll = ttk.Scrollbar(table, command=self.run_table.yview)
        self.run_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.run_table.pack(side="left", fill="both", expand=True)
        self.run_table.bind("<<TreeviewSelect>>", self.show_details)
        self.details = label(history, color=MUTED)
        self.details.pack(fill="x", pady=4)
        history_actions = tk.Frame(history, bg=WHITE)
        history_actions.pack(fill="x")
        self.restore = button(history_actions, "Use this run’s saved reference setup", self.restore_reference)
        self.restore.pack(side="left")
        self.remove = button(history_actions, "Remove selected run…", self.remove_selected)
        self.remove.pack(side="left", padx=6)

    def add_profile(self):
        name = simpledialog.askstring("New driver profile", "Name this driver and set of conditions.", parent=self.root)
        if name is None:
            return
        try:
            self.profile.set(self.history.add_profile(name))
        except (ValueError, sqlite3.IntegrityError):
            messagebox.showerror("Profile name", "Choose a unique name of 1–80 characters.", parent=self.root)
            return
        self.change_profile()

    def change_profile(self, _=None):
        profiles = self.history.profiles()
        self.profiles.configure(values=list(profiles))
        self.driver_id = profiles[self.profile.get()]
        self.history.remember("driver", self.profile.get())
        self.load_normal()

    def choose_file(self):
        path = filedialog.askopenfilename(parent=self.root, title="Choose your normal Lotus Exos 125 S1 setup",
                    initialdir=self.setup_root, filetypes=[("Assetto Corsa setup", "*.ini")])
        if path:
            self.select_normal(Path(path))

    def choose_last(self):
        self.select_normal(self.setup_root / "generic" / "last.ini")

    def select_normal(self, path):
        try:
            try:
                relative = path.resolve().relative_to(self.setup_root.parent.resolve())
            except ValueError:
                relative = None
            if relative and len(relative.parts) > 1 and relative.parts[0].lower() != self.setup_root.name.lower():
                raise ValueError("The selected file is in another car’s setup folder.")
            content = path.read_bytes()
            catalog = build_personal_catalog(content)
            install_setup(self.setup_root / "generic", catalog[0], content)
            self.history.set_normal(self.driver_id, path.name, content)
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Could not select setup", f"{exc}\n\nChoose a saved setup for the stock Lotus Exos 125 S1.",
                                 parent=self.root)
            return
        self.load_normal()

    def load_normal(self):
        self.display_course(None)
        self.normal = self.history.get_normal(self.driver_id)
        self.candidates = build_personal_catalog(self.normal["content"]) if self.normal else []
        self.by_id = {item["id"]: item for item in self.candidates}
        self.context = (self.driver_id, "live", "normal/" + self.normal["digest"]) if self.normal else None
        self.active = "baseline" if self.normal else "unlinked"
        self.follow = False
        self.advice = None
        self.personal_file = None
        self.last_file_state = None
        self.status.config(text="")
        if self.normal:
            self.normal_name.config(text=self.normal["name"])
            try:
                garage_copy = install_setup(self.setup_root / "generic", self.candidates[0], self.normal["content"])
                hint = f"For drag tuning, load {garage_copy.name} from the Lotus garage’s generic folder."
            except OSError as exc:
                hint = f"Drive with your selected original setup loaded. Could not restore its garage copy. {exc}"
            self.normal_help = hint
            self.normal_hint.config(text=hint)
        else:
            self.normal_name.config(text="No setup linked")
            self.normal_hint.config(text="Circuit lap timing is available without a setup. Choose your Lotus .ini to label laps or tune Drag 1000m.")
        self.refresh()
        if self.session:
            self.show_session(self.session)

    def watch_session(self):
        if self.closing:
            return
        try:
            if not self.reader:
                self.check_last_saved()
                self.show_session(self.presence.poll())
        finally:
            self.presence_job = self.root.after(750, self.watch_session)

    def check_last_saved(self):
        if not self.normal or self.normal["name"].casefold() != "last.ini":
            return
        last = self.setup_root / "generic" / "last.ini"
        try:
            stat = last.stat()
            key = (stat.st_mtime_ns, stat.st_size)
            if key == self.last_file_state:
                return
            different = hashlib.sha256(last.read_bytes()).hexdigest() != self.normal["digest"]
        except OSError:
            return
        self.last_file_state = key
        note = " The game’s last.ini has changed. Choose “Use last saved Lotus setup” if you are driving the newer settings."
        self.normal_hint.config(text=self.normal_help + (note if different else ""))

    def show_session(self, state):
        self.session = state
        self.display_course(state.get("timing_kind"), state.get("track", ""), state.get("layout", ""))
        parts = [course_name(state.get("track"), state.get("layout")), state.get("session_mode")]
        if state.get("paused") or state.get("status") == "paused":
            parts.append("Paused")
        elif state.get("status") == "offline":
            parts.append("Waiting for Assetto Corsa")
        text = "   ·   ".join(str(p) for p in parts if p)
        self.track_label.config(text="Lotus Exos 125 S1" + (f"   /   {text}" if text else ""))
        if not self.reader:
            self.controls()

    def refresh(self):
        self.revision += 1
        if self.future:
            self.future.cancel()
        self.future = None
        runs = self.history.runs(self.context) if self.context else []
        self.update_history()
        if self.circuit_course:
            self.update_lap_summary()
        self.advice = None
        self.personal_file = None
        self.verify.pack_forget()
        self.retry_export.pack_forget()
        self.measured.config(text="")
        self.result_changes.config(text="")
        self.result_reason.config(text="")
        self.capture_hint.config(text="On circuits, drive through the start/finish line. On Drag 1000m, launch from rest.")
        self.progress.config(text="3 drag passes needed for setup tuning")
        self.result_name.config(text="Waiting for your driving")
        if self.normal:
            self.result_name.config(text="Reading your passes…" if runs else "Waiting for your driving")
            future = self.worker.submit(recommend_personal, self.candidates, runs)
            self.future = future
            self.root.after(10, lambda rev=self.revision: self.finish_analysis(rev, future, runs))
        self.controls()

    def finish_analysis(self, revision, future, runs):
        if revision != self.revision or self.closing:
            return
        if not future.done():
            self.root.after(60, lambda: self.finish_analysis(revision, future, runs))
            return
        self.future = None
        try:
            self.advice = future.result()
        except Exception as exc:
            self.follow = False
            self.result_name.config(text="Could not analyze these runs")
            self.result_reason.config(text=str(exc))
            self.controls()
            return
        count = self.advice["count"]
        saved = sum(r["candidate_id"] == "baseline" for r in runs)
        self.progress.config(text=f"{saved} baseline runs saved   ·   {count} usable for tuning"
                             + ("   ·   3 needed" if count < 3 else ""))
        self.capture_hint.config(text=self.advice.get("style") or
                                "Circuit Practice starts at the next start/finish crossing. Drag 1000m starts on launch.")
        cid = self.advice.get("candidate_id")
        self.result_reason.config(text=self.advice["reason"])
        if self.advice.get("phase") == "insufficient":
            self.capture_hint.config(text=self.advice.get("style") or "Check the setup and record another normal pass.")
        if cid is not None:
            self.follow = False
            self.publish()
            self.show_comparison(runs, cid)
        else:
            self.result_name.config(text="Collecting your driving style" if count < 3 else "More evidence needed")
        self.controls()
        if self.follow and not self.reader and not self.pending:
            if self.advice.get("phase") != "capture" or (runs and count <= self.count_before):
                self.follow = False
                self.status.config(text=self.advice.get("excluded_note") or "Recording paused. See the run feedback below.")
                self.controls()
            else:
                self.count_before = count
                self.arm("baseline")

    def publish(self):
        candidate = self.by_id[self.advice["candidate_id"]]
        try:
            content = render_setup(self.normal["content"], candidate["changes"])
            self.personal_file = install_setup(self.setup_root / "generic", candidate, content)
        except (OSError, ValueError) as exc:
            self.personal_file = None
            self.result_name.config(text="Garage export needs attention")
            self.result_changes.config(text=str(exc))
            self.retry_export.pack(side="left")
            return
        self.retry_export.pack_forget()
        if candidate["changes"]:
            self.result_name.config(text=self.personal_file.name)
            self.result_changes.config(text=f'{candidate["description"]}. Load this file from the Lotus garage’s generic folder.')
            self.verify.pack(side="left")
        else:
            self.result_name.config(text="Keep your normal setup")
            self.result_changes.config(text=f'Garage copy   ·   {self.personal_file.name}')

    def show_comparison(self, runs, cid):
        if cid == "baseline":
            return
        reference = self.advice.get("reference_seconds")
        conditions = self.advice.get("reference_conditions", {})
        attempts = [r for r in runs if r["candidate_id"] == cid
                    and r["details"].get("timing_kind", "drag_1000") == "drag_1000"]
        tested = [r["seconds"] for r in attempts if not r["details"].get("validation_issue")
                  and compatible_conditions(conditions, r["details"].get("conditions", {}))]
        if tested and reference is not None:
            delta = reference - statistics.median(tested)
            noun = "pass" if len(tested) == 1 else "passes"
            self.measured.config(text=f'Measured median {statistics.median(tested):.3f} s across {len(tested)} '
                                 f'verification {noun}, {abs(delta):.3f} s {"quicker" if delta >= 0 else "slower"} than normal.')
        elif attempts:
            self.measured.config(text="A verification pass was saved with different gearing or starting conditions.")
        else:
            self.measured.config(text="Predicted setup. Its first verification pass will appear here.")

    def controls(self):
        locked = bool(self.reader or self.follow or self.pending or
                      (hasattr(self, "model_panel") and self.model_panel.future))
        free = "disabled" if locked else "normal"
        self.choose.config(state=free)
        self.last.config(state=free if (self.setup_root / "generic" / "last.ini").is_file() else "disabled")
        self.new_profile.config(state=free)
        self.remove.config(state=free)
        self.profiles.config(state="disabled" if locked else "readonly")
        can_record = bool(self.context or self.circuit_course)
        self.record_normal.config(state="normal" if can_record and not locked and not self.future else "disabled",
                                  text="Record practice laps" if self.circuit_course else "Record my normal runs",
                                  command=self.start_normal)
        self.restore.config(state="normal" if not locked and self.restorable else "disabled")
        self.stop.config(state="normal" if (self.reader or self.follow) and not self.pending else "disabled")
        self.verify.config(state=free if self.personal_file else "disabled")
        if self.pending:
            self.record_normal.config(state="normal", text="Retry saving pass", command=self.persist)

    def start_normal(self):
        if not (self.context or self.circuit_course) or self.reader or self.pending:
            return
        self.count_before = self.advice.get("count", 0) if self.advice else 0
        self.check_last_saved()
        self.follow = True
        self.arm("baseline" if self.normal else "unlinked")

    def start_verification(self):
        if self.advice and self.personal_file and not self.reader:
            self.follow = False
            self.arm(self.advice["candidate_id"])

    def arm(self, cid, *, content=None, confirmed=False, name=None):
        self.active = cid
        self.full_capture = confirmed
        if content is None and self.normal:
            content = render_setup(self.normal["content"], self.by_id[cid]["changes"])
        self.capture_info = {"capture_session": self.capture_session, "setup_confirmed": confirmed,
                             "schema_hash": SCHEMA_HASH, "car_data_hash": installed_car_hash(),
                             "human_controlled": True}
        if content is not None:
            self.capture_info["setup_digest"] = self.history.snapshot(content)
        if name:
            self.capture_info["setup_label"] = name
        self.reader = DragRecorder()
        self.status.config(text="Waiting for live telemetry.")
        self.controls()
        self.root.after(1, lambda recorder=self.reader: self.poll(recorder))

    def poll(self, recorder):
        if recorder is not self.reader or self.closing:
            return
        try:
            state = recorder.poll()
            kind = state.get("timing_kind") or (state.get("result") or {}).get("timing_kind")
            if kind:
                route = state if state.get("track") else state.get("result") or state
                self.show_session({**route, "timing_kind": kind})
            if kind == "drag_1000" and not self.normal:
                self.stop_capture()
                self.status.config(text="Choose your normal setup to record a drag run for tuning.")
                return
            if state.get("result"):
                result = dict(state["result"])
                circuit = kind == "circuit_lap"
                if not circuit:
                    self.release()
                seconds = result.pop("seconds")
                if self.capture_info.get("setup_label"):
                    result["setup_label"] = self.capture_info["setup_label"]
                elif self.active == "unlinked":
                    result["setup_label"] = "Timing only"
                elif self.active == "baseline":
                    result["setup_label"] = self.normal["name"]
                else:
                    result["setup_label"] = self.personal_file.name
                if self.active in self.by_id:
                    issue = gearing_mismatch(result.get("trace", []), self.by_id[self.active]["features"])
                    if issue:
                        result["validation_issue"] = issue
                result.update(self.capture_info)
                try:
                    result["track_geometry"] = track_geometry(result.get("track", ""), result.get("layout", ""),
                                                               kind, result.get("conditions", {}))
                except (ValueError, OSError) as exc:
                    result["geometry_issue"] = str(exc)
                context = self.circuit_context() if circuit else self.context
                self.pending = (context, self.active, seconds, result, str(uuid.uuid4()))
                self.persist()
                return
            message = state.get("message") or state["status"]
            if state["status"] == "running" and kind == "circuit_lap" and "lap_elapsed_s" in state:
                message = f'Lap {lap_time(state["lap_elapsed_s"])}   ·   {state.get("speed_kmh", 0):.0f} km/h'
            elif state["status"] == "running" and kind != "circuit_lap":
                message = f'Recording   ·   {state.get("distance_m", 0):.0f} m   ·   {state.get("speed_kmh", 0):.0f} km/h'
            if state.get("session_mode"):
                message = f'{state["session_mode"]}   ·   {message}'
            self.status.config(text=message)
        except Exception as exc:
            self.stop_capture()
            self.status.config(text=f"Recorder stopped. {exc}")
            return
        self.root.after(15, lambda: self.poll(recorder))

    def release(self):
        if self.reader:
            self.reader.close()
            self.reader = None

    def display_course(self, kind, track="", layout=""):
        identity = (kind, track, layout)
        if identity == self.course_identity:
            return
        self.course_identity = identity
        course = (track, layout) if kind == "circuit_lap" else None
        name = course_name(track, layout)
        self.track_label.config(text="Lotus Exos 125 S1" + (f"   /   {name}" if name else ""))
        if course == self.circuit_course:
            return
        self.circuit_course = course
        if course:
            self.progress.pack_forget()
            self.capture_hint.pack_forget()
            self.circuit_hint.pack(fill="x", before=self.capture_actions)
            self.drag_box.pack_forget()
            self.lap_box.pack(fill="both", expand=True, pady=3)
            self.update_lap_summary()
        else:
            self.circuit_hint.pack_forget()
            self.progress.pack(fill="x", before=self.capture_actions)
            self.capture_hint.pack(fill="x", before=self.capture_actions)
            self.lap_box.pack_forget()
            self.drag_box.pack(fill="both", expand=True, pady=3)

    def update_lap_summary(self):
        track, layout = self.circuit_course
        rows = self.history.db.execute("""SELECT seconds FROM runs WHERE profile=? AND method='circuit'
                    AND baseline=? AND candidate_id=? AND json_extract(details,'$.track')=?
                    AND COALESCE(json_extract(details,'$.layout'),'')=? ORDER BY id DESC""",
                    (self.driver_id, self.circuit_context()[2], self.active, track, layout)).fetchall()
        if rows:
            times = [r[0] for r in rows]
            self.lap_summary.config(text=f'Last {lap_time(times[0])}   ·   Best {lap_time(min(times))}   ·   {len(times)} saved')
        else:
            self.lap_summary.config(text="No complete laps saved yet")

    def circuit_context(self):
        return self.driver_id, "circuit", self.context[2] if self.context else "timing_only"

    def stop_capture(self):
        self.follow = False
        self.release()
        self.status.config(text="Recording stopped.")
        self.controls()

    def persist(self):
        context, cid, seconds, details, event = self.pending
        try:
            self.history.record(context, cid, seconds, details, event)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.controls()
            self.status.config(text=f"Could not save the pass. {exc}")
            return
        self.pending = None
        if context[1] == "circuit":
            self.update_history()
            self.update_lap_summary()
            if self.reader and (self.follow or self.full_capture):
                self.root.after(1, lambda recorder=self.reader: self.poll(recorder))
            else:
                self.release()
            self.status.config(text=f'Saved lap {lap_time(seconds)}.')
            self.controls()
            return
        self.status.config(text=details.get("validation_issue") or f'Saved {seconds:.3f} s on {details["setup_label"]}.')
        self.refresh()

    def update_history(self):
        rows = self.history.db.execute("""SELECT id,baseline,candidate_id,method,seconds,timestamp,
                      json_extract(details,'$.setup_label') AS label, json_extract(details,'$.session_mode') AS session_mode,
                      json_extract(details,'$.track') AS track, json_extract(details,'$.layout') AS layout
                      FROM runs WHERE profile=? ORDER BY id DESC""",
                      (self.driver_id,)).fetchall()
        self.runs_by_id = {str(row["id"]): row for row in rows}
        self.restorable = False
        self.restore.config(state="disabled")
        self.history_title.config(text=f'Recorded runs   ·   {self.profile.get()}   ·   {len(rows)}')
        self.run_table.delete(*self.run_table.get_children())
        for key, row in self.runs_by_id.items():
            date = datetime.fromisoformat(row["timestamp"]).astimezone().strftime("%d %b %Y  %H:%M")
            course = course_name(row["track"], row["layout"]) or "Drag 1000m"
            elapsed = lap_time(row["seconds"]) if row["method"] == "circuit" else f'{row["seconds"]:.3f} s'
            self.run_table.insert("", "end", iid=key, values=(row["label"] or row["candidate_id"],
                     course, elapsed, row["session_mode"] or ("Live timer" if row["method"] == "live" else "Game result"), date))
        empty = f'No runs saved for {self.profile.get()}.'
        if not rows:
            others = self.history.db.execute("""SELECT p.name, count(*) FROM runs r JOIN profiles p ON p.id=r.profile
                WHERE r.profile<>? GROUP BY p.id ORDER BY max(r.id) DESC LIMIT 3""", (self.driver_id,)).fetchall()
            if others:
                empty += " Saved runs are available under " + ", ".join(f"{name} ({n})" for name,n in others) + "."
        self.details.config(text="Select a run to see its setup check and driving data." if rows else empty)

    def saved_reference(self, record):
        digest = record["baseline"].removeprefix("normal/")
        return self.history.db.execute("SELECT name,content FROM normal_setups WHERE profile=? AND digest=?",
                                       (self.driver_id, digest)).fetchone()

    def restore_reference(self):
        keys = self.run_table.selection()
        if not keys or self.reader or self.pending:
            return
        snapshot = self.saved_reference(self.runs_by_id[keys[0]])
        if snapshot:
            self.history.set_normal(self.driver_id, snapshot["name"], snapshot["content"])
            self.load_normal()
            self.tabs.select(0)

    def show_details(self, _=None):
        keys = self.run_table.selection()
        if not keys or keys[0] not in self.runs_by_id:
            return
        row = self.history.db.execute("SELECT details FROM runs WHERE id=? AND profile=?",
                                      (keys[0], self.driver_id)).fetchone()
        if not row:
            return
        data = json.loads(row[0])
        record = self.runs_by_id[keys[0]]
        snapshot = self.saved_reference(record)
        self.restorable = snapshot is not None
        self.restore.config(state="normal" if snapshot and not (self.reader or self.follow or self.pending) else "disabled")
        bits = [f"{k} m in {v:.3f} s" for k,v in data.get("splits", {}).items()]
        if data.get("finish_kmh"):
            bits.append(f'Finish {data["finish_kmh"]:.1f} km/h')
        if data.get("timing_kind") == "circuit_lap":
            bits.insert(0, "Full start/finish lap")
            if data.get("max_kmh"):
                bits.append(f'Peak {data["max_kmh"]:.1f} km/h')
        elif data.get("start_reference") == "practice_spawn":
            bits.insert(0, "Standing 1,000 m from Practice spawn")
        if data.get("shift_rpms"):
            bits.append("Shift RPM " + ", ".join(str(round(rpm)) for rpm in data["shift_rpms"]))
        issue = inspect_saved_drag_run(dict(record) | {"details": data}, snapshot["content"] if snapshot else None)
        if issue:
            bits.insert(0, issue)
        self.details.config(text="   ·   ".join(bits) or "Recorded elapsed time only.")

    def remove_selected(self):
        keys = self.run_table.selection()
        if not keys or self.reader or self.pending:
            return
        row = self.runs_by_id[keys[0]]
        if messagebox.askyesno("Remove run", "Remove this recorded pass from this profile?", parent=self.root):
            self.history.remove((self.driver_id, row["method"], row["baseline"]), row["id"])
            self.refresh()

    def close(self):
        if (self.pending or self.reader or self.follow) and not messagebox.askyesno("Close Setup Coach",
                "Close while recording or saving a pass?", parent=self.root):
            return
        self.closing = True
        if self.presence_job:
            self.root.after_cancel(self.presence_job)
        self.presence.close()
        self.release()
        self.model_panel.close()
        self.chat_panel.close()
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.history.db.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    try:
        Coach(window)
    except Exception as error:
        window.withdraw()
        messagebox.showerror("Setup Coach could not start", str(error), parent=window)
        raise
    window.mainloop()
