#!/usr/bin/env python3
"""Export accepted stage-replay geometry and metrics into self-contained web assets.

Reconstruction outputs are build-time inputs only; no sibling checkout is needed
by the deployed site. Existing RGB videos and original-final layers are reused.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import torch

from export_reconstruction import main as export_reconstruction

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def operation_modules(codebase, layer):
    file = codebase / ("base/main.py" if layer == "base" else "main.py")
    aliases = {}
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module and (codebase / f"{node.module}.py").is_file():
            for alias in node.names:
                aliases[alias.asname or alias.name] = node.module
    return aliases


def stage_operations(row, prior_boundary, aliases):
    geometry = Path(row["geometry"])
    events_path = geometry.parent / "events.jsonl"
    if not events_path.exists():
        return [], prior_boundary
    events = [json.loads(line) for line in events_path.read_text().splitlines()]
    boundary = next(i for i, event in enumerate(events) if event["snapshot"] == geometry.name
                    and event["checkpoint_kind"] == "stage_boundary")
    operations = []
    for event in events[prior_boundary + 1:boundary + 1]:
        if event["checkpoint_kind"] != "statement_boundary" or event["statement"] == "initial normalized state":
            continue
        node = ast.parse(event["statement"])
        modules = list(dict.fromkeys(aliases[call.func.id] for call in ast.walk(node)
                       if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id in aliases))
        if event["changed"] or modules:
            operations.append({"sourceLine": event["source_line"], "code": event["statement"],
                               "module": " + ".join(modules), "changed": event["changed"],
                               "changedFields": event["changed_fields"]})
    return operations, boundary


def frame_values(metrics, sid):
    groups = {}
    for row in csv.DictReader((metrics / "per_frame.csv").open()):
        if row["sequence_id"] == sid and row.get("cd_h_cm"):
            groups.setdefault(row["source_frame_id"], []).append(float(row["cd_h_cm"]))
    return {key: sum(values) / len(values) for key, values in groups.items()}


def export(args):
    spec = read(args.spec)
    if not spec.get("name_confirmed") or spec.get("status") != "complete":
        raise ValueError("A completed replay with a confirmed display name is required")
    replay_root = args.replay_root.resolve()
    rows = read(replay_root / "diagnostics/stage-metrics.json")
    release = args.release
    asset_root = ROOT / "r2_assets/experiments" / release
    if asset_root.exists():
        raise FileExistsError("Use a fresh immutable release name")
    aliases = {layer: operation_modules(Path(spec["baseline_codebase"]), layer) for layer in ("base", "outer")}
    torch.set_num_threads(1)
    summaries = []
    for sequence in spec["sequences"]:
        sid = sequence["sequence_id"]
        config_path = ROOT / "configs/DEXYCB_REPORT_TEST/examples" / f"dexycb-report--{sid}.json"
        example = read(config_path)
        baseline = next(item for item in example["baselines"] if item["id"] == "20-refine-parallel")
        if abs(baseline["metrics"]["cdH"]["mean"] - sequence["historical_cd_h_mean_cm"]) > 1e-8:
            raise ValueError(f"Website baseline is not the replay's source run: {sid}")
        selected = [row for row in rows if row["sequence_id"] == sid and row["accepted_path"] and row["layer"] != "input"]
        if not selected or selected[-1]["layer"] != "final":
            raise ValueError(f"Replay has no final checkpoint: {sid}")
        stages = []
        boundaries = {}
        source_frames = None
        for index, row in enumerate(selected):
            geometry = Path(row["geometry"])
            branch = geometry.parent.name if row["layer"] in aliases else "final"
            operations, boundary = stage_operations(row, boundaries.get(branch, -1), aliases.get(row["layer"], {}))
            boundaries[branch] = boundary
            modules = list(dict.fromkeys(op["module"] for op in operations if op["module"]))
            if index == 0:
                label = "Initialized input (interpolation and fallback included)"
            elif row["layer"] == "final":
                label = "Final serialized output"
            elif row["layer"] == "outer" and not any(item["layer"] == "outer" for item in stages):
                label = "Base output loaded by outer refinements"
            else:
                label = " + ".join(modules) or "Final geometry updates"
            stage_id = f"stage-{index:03d}"
            destination = asset_root / sid / stage_id / "reconstruction"
            previous_argv = sys.argv
            try:
                sys.argv = ["export_reconstruction", "--result-dir", str(geometry),
                            "--mano-dir", str(args.mano_dir.resolve()), "--output", str(destination),
                            "--hand-side", "right"]
                export_reconstruction()
            finally:
                sys.argv = previous_argv
            metadata = read(destination / "reconstruction.json")
            if metadata["frameCount"] != example["frameCount"]:
                raise ValueError(f"Checkpoint/RGB timeline length mismatch: {sid}/{stage_id}")
            frames = metadata["sourceFrameIndices"]
            if source_frames is not None and frames != source_frames:
                raise ValueError(f"Checkpoint source-frame mapping mismatch: {sid}/{stage_id}")
            source_frames = frames
            value = row["cd_h_mean_cm"]
            previous = stages[-1]["cdH"] if stages else None
            stages.append({"id": stage_id, "label": label, "layer": row["layer"],
                "cdH": value, "medianCdH": row["cd_h_median_cm"],
                "scoredCdH": row["cd_h_scored_mean_cm"], "eligibleFrames": row["cd_h_count"],
                "deltaCdH": value - previous if value is not None and previous is not None else None,
                "reconstruction": f"experiments/{release}/{sid}/{stage_id}/reconstruction/reconstruction.json",
                "frameCdH": frame_values(Path(row["metrics"]), sid), "operations": operations,
                "source": {"layer": row["layer"], "line": row["source_line"], "checkpoint": row["stage"]}})
        failures = read(replay_root / "diagnostics" / sid / "raw-input/metrics/failures.json")
        raw_rows = [row for row in rows if row["sequence_id"] == sid and row["layer"] == "input"]
        raw_count = raw_rows[0]["cd_h_count"] if raw_rows else 0
        input_note = (f"Raw upstream input has {raw_count} evaluable frames. "
                      "Its camera archive does not meet the evaluator's intrinsics-shape contract; "
                      "the first displayed stage follows input repair and initialization.") if failures else "The first displayed stage follows input initialization."
        comparison = read(replay_root / "diagnostics" / sid / "endpoint-reproduction.json")
        data = {"schemaVersion": 1, "displayName": spec["display_name"], "sequenceId": sid,
            "baselineId": "20-refine-parallel", "sourceFrameIndices": source_frames,
            "originalCdH": sequence["historical_cd_h_mean_cm"], "finalCdH": stages[-1]["cdH"],
            "endpointEqual": comparison["equal_at_1e_6"], "inputNote": input_note,
            "protocol": {"metric": "cd_h", "unit": "cm", "frameSelection": "all",
                "evaluatorImplementationSha256": spec["baseline_evaluator"]["implementation_sha256"]},
            "stages": stages}
        write(asset_root / sid / "replay.json", data)
        example["stageReplay"] = {"baselineId": "20-refine-parallel",
                                  "data": f"experiments/{release}/{sid}/replay.json"}
        write(config_path, example)
        summaries.append({"sequenceId": sid, "stageCount": len(stages),
                          "initialCdH": stages[0]["cdH"], "finalCdH": stages[-1]["cdH"]})
    write(asset_root / "export-summary.json", {"release": release, "sequences": summaries,
        "sourceMetricsSha256": hashlib.sha256((replay_root / "diagnostics/stage-metrics.json").read_bytes()).hexdigest(),
        "displayName": spec["display_name"], "nameConfirmed": True})
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-root", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--mano-dir", type=Path, required=True)
    parser.add_argument("--release", default="20261210-round8-dexycb-stage-replay-v1")
    export(parser.parse_args())
