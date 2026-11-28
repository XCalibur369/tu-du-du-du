"""Offline training and CLI. Models use safetensors, never executable pickle.

python train_model.py audit --local
python train_model.py export data.json
python train_model.py train data.json --output model-directory
"""
import argparse
import hashlib
import json
import math
import random
import threading
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import save_file, load_file

from full_setup import SCHEMA_HASH, SCHEMA, KEYS
from learning_data import (CHANNELS, Normalizer, audit_dataset, load_dataset, local_dataset, write_json,
                           split_drivers, episodes, context_key)
from neural_model import ARCHITECTURE_VERSION, PerformancePredictor, prepared_record, make_batch, objective


class Cancelled(Exception):
    pass


def check_cancel(cancel):
    if cancel and cancel.is_set():
        raise Cancelled("Operation cancelled. Existing models are unchanged.")


def _predict(models, items, cache):
    predictions = []
    with torch.inference_mode():
        for start in range(0, len(items), 16):
            batch = make_batch(items[start:start+16], cache)
            predictions.append(torch.stack([m(batch)[0] for m in models]).numpy())
    return np.concatenate(predictions, axis=1)


def conformal_radius(predictions, items, alpha=.2):
    truth = np.log([q["seconds"] for _, q in items])
    low, high = np.min(predictions[:, :, 0], 0), np.max(predictions[:, :, 2], 0)
    scores = np.maximum.reduce([low-truth, truth-high, np.zeros_like(truth)])
    # One worst residual per held-out driver, avoiding pseudo-replication of laps.
    groups = defaultdict(list)
    for score, (_, q) in zip(scores, items):
        groups[q["driver"]].append(float(score))
    scores = sorted(max(v) for v in groups.values())
    rank = math.ceil((len(scores)+1)*(1-alpha))
    if not scores or rank > len(scores):
        raise ValueError("Too few independent calibration drivers for an 80% interval")
    return scores[rank-1], len(scores)


def evaluate(predictions, items, radius):
    true = np.array([q["seconds"] for _, q in items])
    median = np.exp(np.median(predictions[:, :, 1], 0))
    lo = np.exp(np.min(predictions[:, :, 0], 0)-radius)
    hi = np.exp(np.max(predictions[:, :, 2], 0)+radius)
    reference = np.array([np.median([r["seconds"] for r in s]) for s, _ in items])
    return {"queries": len(items), "drivers": len({q["driver"] for _, q in items}),
            "mae_seconds": float(np.mean(abs(true-median))),
            "reference_only_mae_seconds": float(np.mean(abs(true-reference))),
            "interval_coverage": float(np.mean((lo <= true) & (true <= hi))),
            "mean_interval_width_seconds": float(np.mean(hi-lo)),
            "setup_effect_sign_accuracy": float(np.mean(np.sign(reference-median) == np.sign(reference-true)))}


def train(data, output, *, epochs=50, ensemble_size=5, seed=42, progress=lambda x: None, cancel=None):
    if ensemble_size != 5 or not 1 <= epochs <= 1000:
        raise ValueError("Use five ensemble members and 1–1000 epochs")
    report, records = audit_dataset(data)
    split = split_drivers(records, seed)
    tasks = {k: episodes(v, seed) for k, v in split.items()}
    if any(len(v) < 10 for v in tasks.values()):
        raise ValueError("Each split needs at least 10 earlier-reference / later-different-setup queries. "
                         + ", ".join(f"{k}: {len(v)}" for k, v in tasks.items()))
    # No held-out telemetry contributes to normalizer statistics or training.
    normalizer = Normalizer.fit(split["train"])
    cache = {r["id"]: prepared_record(r, normalizer) for r in records}
    output = Path(output)
    if output.exists():
        raise FileExistsError("Choose a new model directory; trained models are immutable.")
    output.mkdir(parents=True)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    models, training = [], []
    train_drivers = sorted({q["driver"] for _, q in tasks["train"]})
    by_driver = {d: [ep for ep in tasks["train"] if ep[1]["driver"] == d] for d in train_drivers}
    try:
        for member in range(ensemble_size):
            check_cancel(cancel)
            torch.manual_seed(seed+member)
            rng = random.Random(seed+member)
            # Cluster bootstrap: independently resample drivers for each member.
            boot = [ep for d in rng.choices(train_drivers, k=len(train_drivers)) for ep in by_driver[d]]
            model = PerformancePredictor()
            opt = torch.optim.AdamW(model.parameters(), lr=.0005, weight_decay=.0001)
            best, best_state, stale = math.inf, None, 0
            losses = []
            for epoch in range(epochs):
                check_cancel(cancel)
                rng.shuffle(boot); model.train(); epoch_loss = 0.
                for start in range(0, len(boot), 16):
                    check_cancel(cancel)
                    batch = make_batch(boot[start:start+16], cache)
                    opt.zero_grad(set_to_none=True)
                    loss = objective(model(batch), batch)
                    if not torch.isfinite(loss):
                        raise ValueError("Training produced non-finite loss")
                    loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
                    opt.step(); epoch_loss += float(loss.detach())
                model.eval()
                with torch.inference_mode():
                    validation = []
                    for start in range(0, len(tasks["validation"]), 16):
                        batch = make_batch(tasks["validation"][start:start+16], cache)
                        validation.append(float(objective(model(batch), batch)))
                score = float(np.mean(validation)); losses.append(score)
                progress(f"Ensemble {member+1}/5 · epoch {epoch+1}/{epochs} · validation loss {score:.5f}")
                if score < best - 1e-6:
                    best = score; stale = 0
                    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                else:
                    stale += 1
                if stale >= 8:
                    break
            model.load_state_dict(best_state); model.eval(); models.append(model)
            save_file(model.state_dict(), str(output / f"member_{member}.safetensors"))
            training.append({"member": member, "validation_loss": best, "epochs": len(losses), "curve": losses})
        check_cancel(cancel)
        progress("Calibrating on separate drivers and evaluating the untouched test split")
        radius, calibration_drivers = conformal_radius(_predict(models, tasks["calibration"], cache), tasks["calibration"])
        test = evaluate(_predict(models, tasks["test"], cache), tasks["test"], radius)
        deployment_issues = []
        if test["mae_seconds"] >= test["reference_only_mae_seconds"]:
            deployment_issues.append("Held-out prediction error did not beat the reference-time baseline")
        if test["interval_coverage"] < .75:
            deployment_issues.append("Held-out interval coverage is below the 75% release floor")
        if test["setup_effect_sign_accuracy"] < .6:
            deployment_issues.append("Held-out setup-effect direction accuracy is below 60%")
        contexts = {}
        for r in split["train"]:
            c = contexts.setdefault(context_key(r), {"geometry_hash": r["geometry"]["hash"], "setups": [], "conditions": []})
            if c["geometry_hash"] != r["geometry"]["hash"]:
                raise ValueError("Track geometry changed inside one training context")
            if r["setup"] not in c["setups"]:
                c["setups"].append(r["setup"])
            c["conditions"].append(r["conditions"])
        manifest = {"format": 1, "architecture": ARCHITECTURE_VERSION, "schema_hash": SCHEMA_HASH,
                    "car_hash": SCHEMA["car_data_sha256"], "channels": list(CHANNELS),
                    "created_utc": datetime.now(timezone.utc).isoformat(), "seed": seed,
                    "ensemble_size": 5, "normalizer": normalizer.serial(), "log_interval_radius": radius,
                    "calibration_drivers": calibration_drivers, "nominal_coverage": .8,
                    "calibration_scope": "Human queries on independent drivers; adaptive search has no coverage guarantee",
                    "deployable": not deployment_issues, "deployment_issues": deployment_issues,
                    "test": test, "training": training, "dataset_audit": report,
                    "splits": {k: {"drivers": sorted({r["driver"] for r in v}), "runs": [r["id"] for r in v],
                                    "queries": len(tasks[k])} for k, v in split.items()}, "contexts": contexts,
                    "files": {f"member_{i}.safetensors": hashlib.sha256((output/f"member_{i}.safetensors").read_bytes()).hexdigest() for i in range(5)}}
        write_json(output/"manifest.json", manifest)
        progress("Training complete. " + ("Validation gates passed." if manifest["deployable"] else "Validation gates did not pass; model cannot recommend setups."))
        return manifest
    except BaseException as exc:
        write_json(output/"incomplete.json", {"status": "incomplete", "reason": str(exc)})
        raise


def load_bundle(path, *, require_deployable=True):
    path = Path(path)
    manifest_path = path/"manifest.json"
    if manifest_path.stat().st_size > 50_000_000:
        raise ValueError("Oversized model manifest")
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (m.get("format") != 1 or m.get("architecture") != ARCHITECTURE_VERSION or
        m.get("schema_hash") != SCHEMA_HASH or m.get("channels") != list(CHANNELS) or
        m.get("car_hash") != SCHEMA["car_data_sha256"] or m.get("ensemble_size") != 5):
        raise ValueError("Model architecture, channels or car version is incompatible")
    if require_deployable and not m.get("deployable"):
        raise ValueError("Model did not pass held-out validation: " + "; ".join(m.get("deployment_issues", [])))
    radius = m.get("log_interval_radius")
    if not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius < 0:
        raise ValueError("Invalid calibration radius")
    normalizer = Normalizer(**m["normalizer"])
    models = []
    for i in range(5):
        name = f"member_{i}.safetensors"
        file = path/name
        if file.stat().st_size > 100_000_000 or hashlib.sha256(file.read_bytes()).hexdigest() != m["files"].get(name):
            raise ValueError(f"Model checksum failed: {name}")
        model = PerformancePredictor()
        model.load_state_dict(load_file(str(file)), strict=True); model.eval()
        if any(not torch.isfinite(t).all() for t in model.state_dict().values()):
            raise ValueError("Model contains non-finite weights")
        models.append(model)
    return m, normalizer, models


def main():
    from storage import History, data_directory
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit"); audit.add_argument("dataset", nargs="?"); audit.add_argument("--local", action="store_true")
    export = sub.add_parser("export"); export.add_argument("output")
    fit = sub.add_parser("train"); fit.add_argument("dataset"); fit.add_argument("--output", required=True); fit.add_argument("--epochs", type=int, default=50)
    inspect = sub.add_parser("inspect"); inspect.add_argument("model")
    args = parser.parse_args()
    try:
        if args.command == "inspect":
            m, _, _ = load_bundle(args.model, require_deployable=False)
            print(json.dumps({k: m[k] for k in ("created_utc", "deployable", "deployment_issues", "test")}, indent=2)); return
        if args.command == "export" or (args.command == "audit" and args.local):
            history = History(data_directory())
            try:
                data = local_dataset(history)
            finally:
                history.db.close()
        else:
            if not args.dataset:
                parser.error("Choose a dataset or --local")
            data = load_dataset(args.dataset)
        if args.command == "export":
            write_json(args.output, data); print(f"Exported {len(data['records'])} records to {args.output}")
        elif args.command == "audit":
            print(json.dumps(audit_dataset(data)[0], indent=2))
        else:
            train(data, args.output, epochs=args.epochs, progress=print)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
