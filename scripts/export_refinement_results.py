#!/usr/bin/env python3
"""Add frozen reconstruction evaluations to matching existing report pages.

Run with a Python environment containing numpy, torch, trimesh, smplx and Pillow.
External evaluation roots are import inputs only; published pages are self-contained.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
import trimesh

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_BASE = "https://pub-1eb5d3d086d6442b89e5a0e0bca12d9d.r2.dev/hl-exps-site/v1"
METHOD_ID = "20-refine-parallel"
GROUPS = {
    "dexycb": ("DEXYCB_REPORT_TEST", "dexycb-report--", 20),
    "ho3d": ("HO3D_REPORT_STRIDE5_TEST", "ho3d-report-stride5--", 18),
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def sequence_metrics(row: dict) -> dict:
    result = {}
    fields = [
        ("addAligned", "add_aligned", "cm", False),
        ("objectAmodalIou", "object_amodal", "iou", True),
        ("handAmodalIou", "hand_amodal", "iou", True),
        ("cdH", "cd_h", "cm", True),
        ("objRel", "obj_rel", "cm", False),
        ("wristTranslation", "wrist_pose_translation", "mm", False),
        ("wristRotation", "wrist_pose_rotation", "deg", False),
    ]
    for key, prefix, unit, scored in fields:
        count = int(row[f"{prefix}_count"])
        if count == 0 and key == "wristRotation":
            continue
        value = {"count": count, "mean": float(row[f"{prefix}_mean_{unit}"]),
                 "median": float(row[f"{prefix}_median_{unit}"])}
        if scored:
            value["scoredMean"] = float(row[f"{prefix}_scored_mean_{unit}"])
        if not all(np.isfinite(v) for v in value.values()):
            raise ValueError(f"Nonfinite metric: {key}")
        result[key] = value
    return result


def matched_configs(config_dir: Path, prefix: str, prediction_root: Path,
                    rows: dict, expected_count: int) -> list:
    configs = {p.stem.removeprefix(prefix): p for p in config_dir.glob(f"{prefix}*.json")}
    predictions = {p.name for p in prediction_root.iterdir()
                   if p.is_dir() and not p.name.startswith(".")}
    if len(configs) != expected_count or set(configs) != predictions or set(configs) != set(rows):
        raise ValueError("Site, prediction and metric sequence sets must match exactly")
    return sorted(configs.items())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dexycb-eval-root", type=Path, required=True)
    parser.add_argument("--ho3d-eval-root", type=Path, required=True)
    parser.add_argument("--mano-dir", type=Path, required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--label", default="20 refine parallel")
    parser.add_argument("--asset-root", type=Path, default=ROOT / "r2_assets")
    args = parser.parse_args()
    if Path(args.release).name != args.release or args.release in {".", ".."}:
        parser.error("release must be a single directory name")
    pending, summaries = [], []
    for dataset, (group, prefix, count) in GROUPS.items():
        evaluation = getattr(args, f"{dataset}_eval_root").resolve()
        identity = read_json(evaluation / "eval_run.json")
        input_root = Path(identity["dataset"]["root"]) / identity["dataset"]["subset"]
        csv_path = evaluation / "metrics/per_sequence.csv"
        with csv_path.open() as stream:
            records = list(csv.DictReader(stream))
        rows = {row["sequence_id"]: row for row in records}
        if len(rows) != len(records):
            raise ValueError("Duplicate metric sequence IDs")
        predictions = evaluation / "predictions/test"
        matches = matched_configs(ROOT / "configs" / group / "examples", prefix,
                                  predictions, rows, count)
        for sequence_id, config_path in matches:
            config = read_json(config_path)
            source = predictions / sequence_id
            scene = np.load(source / "scene.npz", allow_pickle=False)
            objects = np.load(source / "object_results.npz", allow_pickle=False)
            timeline = scene["frame_indices"].astype(int).tolist()
            bundle = read_json(input_root / sequence_id / "input/bundle_manifest.json")
            expected = [int(value) for value in bundle["timeline"]["frame_ids"]]
            if timeline != expected or len(timeline) != config["frameCount"]:
                raise ValueError(f"Input/site timeline mismatch: {sequence_id}")
            if int(rows[sequence_id]["frame_count"]) != len(timeline):
                raise ValueError(f"Metric timeline mismatch: {sequence_id}")
            if not np.array_equal(scene["frame_indices"], objects["frame_indices"]):
                raise ValueError(f"Object timeline mismatch: {sequence_id}")
            # Verify the RGB already published on this exact page has the same timeline.
            previous = config["baselines"][0]["views"]["overlay2d"]
            existing = json.loads(subprocess.check_output([
                "curl", "--fail", "--silent", "--show-error", "--retry", "2",
                "--max-time", "45", f"{PUBLIC_BASE}/{previous['reconstruction']}",
            ], text=True))
            # Legacy report exports omitted frame IDs: their video exporter uses
            # sorted RGB files, dense for DexYCB and stride 5 for HO3D.
            legacy_stride = 1 if dataset == "dexycb" else 5
            published_timeline = existing.get(
                "sourceFrameIndices", list(range(0, existing["frameCount"] * legacy_stride, legacy_stride)),
            )
            if published_timeline != timeline:
                raise ValueError(f"Published RGB timeline mismatch: {sequence_id}")
            mesh = trimesh.load(source / "object_mesh/mesh.obj", force="mesh", process=False)
            if mesh.faces.min() < 0 or mesh.faces.max() > 65535:
                raise ValueError(f"Mesh exceeds browser uint16 index support: {sequence_id}")
            relative = Path("experiments") / args.release / dataset / sequence_id / METHOD_ID / "reconstruction"
            output = args.asset_root / relative
            subprocess.run([sys.executable, str(ROOT / "scripts/export_reconstruction.py"),
                            "--result-dir", str(source), "--mano-dir", str(args.mano_dir),
                            "--output", str(output)], check=True, stdout=subprocess.DEVNULL)
            metadata = read_json(output / "reconstruction.json")
            with Image.open(sorted((input_root / sequence_id / "rgb").glob("*"))[0]) as image:
                width, height = image.size
            if (width, height) != (existing["imageWidth"], existing["imageHeight"]):
                raise ValueError(f"Published RGB dimensions mismatch: {sequence_id}")
            metadata.update(imageWidth=width, imageHeight=height)
            if not all(metadata["hand"]["valid"]) or not all(metadata["object"]["valid"]):
                raise ValueError(f"Incomplete reconstruction: {sequence_id}")
            vertices = np.fromfile(output / "hand-vertices.bin", dtype="<f4")
            if vertices.size != len(timeline) * 778 * 3 or not np.isfinite(vertices).all():
                raise ValueError(f"Invalid hand buffer: {sequence_id}")
            write_json(output / "reconstruction.json", metadata)
            reconstruction = (relative / "reconstruction.json").as_posix()
            baseline = {
                "id": METHOD_ID, "label": args.label, "color": "#06b6d4",
                "views": {"overlay2d": {"rgb": previous["rgb"], "reconstruction": reconstruction},
                          "scene3d": {"reconstruction": reconstruction}},
                "metrics": sequence_metrics(rows[sequence_id]),
                "metricNote": "Round 8 final winner; hoi-reconstruction-evaluation raw per-sequence means. Evaluation frame selection can differ from older methods on this page.",
                "coverageNote": f"{args.label}: {len(timeline)}/{len(timeline)} source frames reconstructed.",
            }
            config["baselines"] = [b for b in config["baselines"] if b["id"] != METHOD_ID] + [baseline]
            pending.append((config_path, config))
            provenance = {"dataset": dataset, "sequenceId": sequence_id, "frameCount": len(timeline),
                          "sourceFrameIndices": timeline, "evaluation": identity,
                          "metricsCsvSha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
                          "predictionManifest": read_json(source / "manifest.json"),
                          "reconstruction": reconstruction}
            write_json(output.parent / "provenance.json", provenance)
            summaries.append(provenance)
            print(f"{dataset}/{sequence_id}: {len(timeline)} frames verified", flush=True)
    # Update configs only after both complete datasets pass export and alignment checks.
    for path, config in pending:
        write_json(path, config)
    write_json(args.asset_root / "experiments" / args.release / "export-summary.json",
               {"release": args.release, "label": args.label, "methodId": METHOD_ID,
                "sequenceCount": len(summaries), "sequences": summaries})


if __name__ == "__main__":
    main()
