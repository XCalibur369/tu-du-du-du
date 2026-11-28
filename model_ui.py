"""Local model workbench: collection, audit, training, search and verification."""
import hashlib
import json
import queue
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from full_setup import (FIELDS, SCHEMA_HASH, read_setup, audit_setup, describe,
                        render_full_setup, require_installed_schema)
from learning_data import local_dataset, audit_dataset, load_dataset, merge_datasets, write_json, context_key
from storage import install_setup

BG, INK, BLUE, PURPLE = "#f4f6fc", "#202b45", "#2559ba", "#6941a5"


class ModelPanel:
    def __init__(self, coach):
        self.coach = coach
        self.root = coach.root
        self.folder = coach.history.directory / "learning"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.imports = self.folder/"imported.json"
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="setup-model")
        self.future = None
        self.cancel = threading.Event()
        self.messages = queue.Queue()
        self.job = None
        self.selected_content = None
        self.selected_name = ""
        self.proposal = None
        self.bundle = coach.history.preference("neural_model", "")
        self.restore_proposal()
        self.locked = {"FUEL", "FF_FEEDBACK", "FF_DAMPER", "ABS", "TRACTION_CONTROL"}
        self.confirmed = tk.BooleanVar(value=False)
        self.frame = tk.Frame(coach.tabs, bg=BG, padx=16, pady=12)
        coach.tabs.add(self.frame, text="  Full setup model  ")
        self._layout()
        self.refresh_job = self.root.after(500, self.refresh_recording)
        self.show("The neural model needs a trained human-driving prior. Your runs personalize that prior.\n"
                  "All saved parameters are captured; search uses verified limits and observed training variation.")

    def _label(self, text, color=INK, size=10):
        return tk.Label(self.frame, text=text, fg=color, bg=BG, anchor="w", justify="left",
                        font=("Segoe UI", size), wraplength=865)

    def restore_proposal(self):
        path = self.folder/"latest_proposal.json"
        if not path.is_file():
            return
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
            row = self.coach.history.db.execute("SELECT content FROM setup_snapshots WHERE digest=?",
                                                (result.get("baseline_digest"),)).fetchone()
            if row and result.get("schema_hash") == SCHEMA_HASH and result.get("status") == "proposal":
                render_full_setup(bytes(row[0]), result["changes"])
                self.proposal = result, bytes(row[0])
        except (OSError, ValueError, KeyError):
            # A damaged proposal must not stop recording or install any setup.
            self.proposal = None

    def _layout(self):
        self._label("Full setup learning", BLUE, 18).pack(fill="x")
        self.banner = self._label("", PURPLE)
        self.banner.pack(fill="x", pady=(2, 7))
        self._label("1  Record normal runs and human setup comparisons", BLUE, 11).pack(fill="x")
        row = tk.Frame(self.frame, bg=BG); row.pack(fill="x", pady=4)
        for text, command in (("Use normal setup", self.use_normal), ("Choose comparison .ini", self.choose_comparison),
                              ("New test session", self.new_session)):
            ttk.Button(row, text=text, command=command).pack(side="left", padx=(0, 5))
        self.file_label = self._label("Choose the exact file you will load in the AC garage.")
        self.file_label.pack(fill="x")
        check = tk.Frame(self.frame, bg=BG); check.pack(fill="x", pady=3)
        tk.Checkbutton(check, text="I loaded this exact file in the AC garage", variable=self.confirmed,
                       bg=BG, fg=INK, font=("Segoe UI", 10)).pack(side="left")
        self.record_button = ttk.Button(check, text="Record this setup", command=self.record)
        self.record_button.pack(side="left", padx=7)
        ttk.Button(check, text="Stop", command=self.coach.stop_capture).pack(side="left")
        self.record_status = self._label("", PURPLE)
        self.record_status.pack(fill="x")
        self._label("2  Inspect all parameters · double-click a row to lock/unlock search", BLUE, 11).pack(fill="x", pady=(6, 3))
        holder = tk.Frame(self.frame, bg=BG); holder.pack(fill="both", expand=True)
        self.table = ttk.Treeview(holder, columns=("parameter", "raw", "decoded", "search"), show="headings", height=6)
        for key, title, width in (("parameter", "Parameter", 205), ("raw", "Saved value", 80),
                                   ("decoded", "Decoded value", 210), ("search", "Search status", 260)):
            self.table.heading(key, text=title); self.table.column(key, width=width, minwidth=60)
        self.table.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(holder, command=self.table.yview); scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.bind("<Double-1>", self.toggle_lock)
        footer_title = self._label("3  Data → prior model → personal proposal → A/B verification", BLUE, 11)
        footer_title.pack(fill="x", pady=(7, 3))
        row = tk.Frame(self.frame, bg=BG); row.pack(fill="x")
        data_actions = row
        for text, command in (("Audit data", self.audit), ("Export data", self.export), ("Import data", self.import_data),
                              ("Train prior", self.train), ("Load model", self.load_model)):
            ttk.Button(row, text=text, command=command).pack(side="left", padx=(0, 4))
        row = tk.Frame(self.frame, bg=BG); row.pack(fill="x", pady=4)
        model_actions = row
        for text, command in (("Find my setup", self.search), ("Export proposal", self.export_proposal),
                              ("Check A/B results", self.verify), ("Cancel job", self.cancel_job)):
            ttk.Button(row, text=text, command=command).pack(side="left", padx=(0, 4))
        output_holder = tk.Frame(self.frame, bg="white")
        output_holder.pack(fill="x", pady=(4, 0))
        self.output = tk.Text(output_holder, height=5, bg="white", fg=INK, wrap="word", font=("Segoe UI", 10),
                              relief="flat", padx=10, pady=7)
        output_scroll = ttk.Scrollbar(output_holder, command=self.output.yview)
        self.output.configure(yscrollcommand=output_scroll.set)
        output_scroll.pack(side="right", fill="y")
        self.output.pack(side="left", fill="both", expand=True)
        # Reserve the status/controls before giving remaining height to the table.
        # This keeps results visible on smaller windows; the table can scroll.
        for widget in (output_holder, model_actions, data_actions, footer_title):
            widget.pack_configure(side="bottom", before=holder)

    def show(self, text):
        self.output.configure(state="normal"); self.output.delete("1.0", "end")
        self.output.insert("1.0", text); self.output.configure(state="disabled")
        self.banner.configure(text="Model: " + (Path(self.bundle).name if self.bundle else "No validated prior installed"))

    def refresh_recording(self):
        self.record_status.configure(text=self.coach.status.cget("text"))
        self.record_button.configure(state="disabled" if self.future or self.coach.reader or self.coach.pending else "normal")
        self.refresh_job = self.root.after(500, self.refresh_recording)

    def idle(self):
        if self.future or self.coach.reader or self.coach.pending or self.coach.follow:
            self.show("Finish or stop the current recording/job first.")
            return False
        return True

    def select(self, content, name):
        settings = read_setup(content)
        self.selected_content, self.selected_name = content, name
        self.confirmed.set(False)
        self.file_label.configure(text=name)
        self.table.delete(*self.table.get_children())
        for key in sorted(set(FIELDS) | set(settings)):
            f = FIELDS.get(key, {})
            status = "Locked" if key in self.locked else "Search when training supports it"
            if not f.get("search"):
                status = "Captured context; held fixed"
            if key not in settings:
                status = "Absent from file; masked"
            if f.get("raw") and key in settings and settings[key] not in f["raw"]:
                status = "Outside installed-car limits"
            self.table.insert("", "end", iid=key, values=(key.replace("_", " ").title(), settings.get(key, "—"),
                               describe(key, settings[key]) if key in settings else "Unknown", status))
        issues = audit_setup(settings)
        self.show("\n".join(issues) if issues else f"{len(settings)} saved parameters read. Load this file in AC, confirm it above, then record.")

    def use_normal(self):
        if self.idle() and self.coach.normal:
            self.select(self.coach.normal["content"], self.coach.normal["name"])
        elif not self.coach.normal:
            self.show("Choose your normal setup in the Drive tab first.")

    def choose_comparison(self):
        if not self.idle(): return
        path = filedialog.askopenfilename(parent=self.root, initialdir=self.coach.setup_root, filetypes=[("AC setup", "*.ini")])
        if path:
            try: self.select(Path(path).read_bytes(), Path(path).name)
            except (ValueError, OSError) as exc: self.show(str(exc))

    def toggle_lock(self, event):
        row = self.table.identify_row(event.y)
        mandatory = {"FUEL", "FF_FEEDBACK", "FF_DAMPER", "ABS", "TRACTION_CONTROL"}
        if row in FIELDS and FIELDS[row]["search"] and row not in mandatory and self.idle():
            self.locked.symmetric_difference_update({row})
            self.select(self.selected_content, self.selected_name)

    def new_session(self):
        if self.idle():
            self.coach.capture_session = str(uuid.uuid4())
            self.confirmed.set(False)
            self.show("New comparison session started. Alternate normal/proposed setups under the same conditions.")

    def record(self):
        if not self.idle(): return
        if not self.selected_content or not self.coach.normal:
            self.show("Choose a normal setup in Drive, then select the file to record here."); return
        if not self.confirmed.get():
            self.show("Load the selected setup in AC and tick the confirmation. Shared memory cannot verify every garage setting."); return
        try:
            require_installed_schema()
            settings = read_setup(self.selected_content)
            issues = audit_setup(settings)
            if issues: raise ValueError("\n".join(issues) + "\nLoad and save a current setup in AC before training on it.")
            from catalog import _features
            digest = hashlib.sha256(self.selected_content).hexdigest()
            cid = "baseline" if self.selected_content == self.coach.normal["content"] else "full-" + digest[:12]
            self.coach.by_id[cid] = {"id": cid, "changes": {}, "features": _features(settings)}
            self.coach.follow = False
            self.coach.arm(cid, content=self.selected_content, confirmed=True, name=self.selected_name)
            self.confirmed.set(False)
            self.show("Recording enabled. Practice begins on the next fresh lap; drag begins on launch.\n"
                      "Circuit laps continue until Stop. After a drag pass, press Record this setup again for another pass.")
        except (ValueError, OSError, KeyError) as exc:
            self.show(str(exc))

    def dataset(self):
        local = local_dataset(self.coach.history)
        return merge_datasets(local, load_dataset(self.imports)) if self.imports.exists() else local

    def audit(self):
        try:
            report, _ = audit_dataset(self.dataset())
            write_json(self.folder/"latest_audit.json", report)
            reasons = sorted({reason for e in report["excluded"] for reason in e["reasons"]})
            self.show(f"{report['total']} saved · {report['usable']} eligible · {report['drivers']} drivers · {report['setups']} setups\n"
                      + "\n".join(reasons[:9]) + "\nFull audit: " + str(self.folder/"latest_audit.json"))
        except (ValueError, OSError, KeyError) as exc: self.show(str(exc))

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json", initialfile="human_driving_data.json",
                                           filetypes=[("Coach dataset", "*.json")])
        if path:
            try:
                data = self.dataset(); write_json(path, data)
                self.show(f"Exported {len(data['records'])} records, including audit-excluded history. Driver IDs are pseudonymous.")
            except (ValueError, OSError) as exc: self.show(str(exc))

    def import_data(self):
        if not self.idle(): return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Coach dataset", "*.json")])
        if path:
            try:
                incoming = load_dataset(path)
                old = load_dataset(self.imports) if self.imports.exists() else {"version": 1, "schema_hash": SCHEMA_HASH, "records": []}
                write_json(self.imports, merge_datasets(old, incoming)); self.audit()
            except (ValueError, OSError, KeyError) as exc: self.show(str(exc))

    def submit(self, work, done):
        if not self.idle(): return
        self.cancel.clear()
        self.future = self.worker.submit(work)
        self.coach.controls()
        self.show("Working locally. Progress will appear here.")
        self.job = self.root.after(80, lambda: self.poll_job(done))

    def poll_job(self, done):
        self.job = None
        while not self.messages.empty():
            self.show(self.messages.get_nowait())
        if not self.future.done():
            self.job = self.root.after(150, lambda: self.poll_job(done)); return
        future, self.future = self.future, None
        self.coach.controls()
        try: done(future.result())
        except Exception as exc: self.show(str(exc))

    def train(self):
        if not self.idle(): return
        try: data = self.dataset()
        except (ValueError, OSError) as exc: self.show(str(exc)); return
        target = self.folder/"models"/("prior_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
        def work():
            from train_model import train
            return train(data, target, progress=self.messages.put, cancel=self.cancel)
        def done(manifest):
            if manifest["deployable"]:
                self.bundle = str(target); self.coach.history.remember("neural_model", self.bundle)
            self.show("Training finished.\n" + json.dumps(manifest["test"], indent=2) +
                      "\n" + "\n".join(manifest["deployment_issues"]) + "\nSaved to " + str(target))
        self.submit(work, done)

    def load_model(self):
        if not self.idle(): return
        path = filedialog.askdirectory(parent=self.root, title="Choose a trained model directory")
        if not path: return
        def work():
            from train_model import load_bundle
            return load_bundle(path)[0]
        def done(manifest):
            self.bundle = path; self.coach.history.remember("neural_model", path)
            self.show("Validated model loaded.\n" + json.dumps(manifest["test"], indent=2))
        self.submit(work, done)

    def search(self):
        if not self.idle(): return
        if not self.bundle or not self.coach.normal:
            self.show("Choose a normal setup and load a trained, validated prior first."); return
        try:
            require_installed_schema()
            baseline = read_setup(self.coach.normal["content"])
            _, good = audit_dataset(local_dataset(self.coach.history))
            driver = self.coach.history.preference("dataset_id", "") + "/" + str(self.coach.driver_id)
            support = [r for r in good if r["driver"] == driver and r["setup"] == baseline]
            current_track = self.coach.session.get("track")
            if current_track:
                support = [r for r in support if (r["track"], r["layout"]) ==
                           (current_track, self.coach.session.get("layout", ""))]
            if not support: raise ValueError("No eligible normal runs for this driver and current track. Use Record this setup above.")
            latest = support[-1]
            support = [r for r in support if context_key(r) == context_key(latest)][-5:]
            content = self.coach.normal["content"]
            locks = set(self.locked)
        except (ValueError, OSError) as exc: self.show(str(exc)); return
        self.proposal = None
        def work():
            from setup_search import search
            return search(self.bundle, support, baseline, locked=locks, progress=self.messages.put, cancel=self.cancel)
        def done(result):
            result["baseline_digest"] = self.coach.history.snapshot(content)
            result["schema_hash"] = SCHEMA_HASH
            result["model_directory"] = self.bundle
            self.proposal = (result, content)
            write_json(self.folder/"latest_proposal.json", result)
            p = result["prediction"]
            changes = "\n".join(f"{k}: {describe(k, baseline[k])} → {describe(k, v)}" for k, v in result["changes"].items())
            self.show(result["reason"] + f"\nPrediction {p['median_seconds']:.3f} s; estimated interval {p['low_seconds']:.3f}–{p['high_seconds']:.3f} s.\n"
                      + changes + "\n" + result["interval_note"])
        self.submit(work, done)

    def export_proposal(self):
        if not self.idle(): return
        if not self.proposal or self.proposal[0]["status"] != "proposal":
            self.show("There is no supported proposal to export. See the latest model result."); return
        result, original = self.proposal
        try:
            require_installed_schema()
            content = render_full_setup(original, result["changes"])
            path = install_setup(self.coach.setup_root/"generic", result, content)
            self.select(content, path.name)
            self.show(f"Exported {path.name}. Load it from the AC generic setup folder, then record it here.\n"
                      "Alternate normal/proposed setups for a measured comparison.")
        except (ValueError, OSError) as exc: self.show(str(exc))

    def verify(self):
        if not self.proposal or self.proposal[0]["status"] != "proposal" or not self.coach.normal:
            self.show("Generate a proposal, record normal/proposed runs, then check the comparison."); return
        from setup_search import compare_runs
        _, good = audit_dataset(local_dataset(self.coach.history))
        result, original = self.proposal
        baseline = read_setup(original)
        driver = self.coach.history.preference("dataset_id", "") + "/" + str(self.coach.driver_id)
        reference = [r for r in good if r["driver"] == driver and r["setup"] == baseline and context_key(r) == result["context"]]
        candidate = [r for r in good if r["driver"] == driver and r["setup"] == result["setup"] and context_key(r) == result["context"]]
        measured = compare_runs(reference, candidate)
        write_json(self.folder/"latest_comparison.json", measured)
        self.show(json.dumps(measured, indent=2))

    def cancel_job(self):
        self.cancel.set()
        if self.future:
            self.show("Cancellation requested. Waiting for the current training batch or search generation to finish.")

    def close(self):
        self.cancel.set()
        if self.job:
            self.root.after_cancel(self.job)
        if self.refresh_job:
            self.root.after_cancel(self.refresh_job)
        self.worker.shutdown(wait=False, cancel_futures=True)
