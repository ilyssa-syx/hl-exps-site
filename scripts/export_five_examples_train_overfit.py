#!/usr/bin/env python3
"""Export the five DexYCB RGB-only train-overfit run comparisons."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
HOI_ROOT = Path("/home/ilyssa_syx/models/hoi-recon-hl")
DATA = HOI_ROOT / "data/dexycb_hl_v3_100_20_20_cleaned"
INPUT_METRICS = HOI_ROOT / "runs/run-20261106/baseline/results/train/per_sequence.csv"
FROZEN_Q150_METRICS = ROOT / "configs/frozen_metrics/five-case-refinement-q0150.json"
LEGACY_RELEASE = "20261122-five-examples-train-overfit-q0150"
FEATURED = (
    {
        "id": "experiment-b",
        "label": "Experiment B",
        "color": "#6366f1",
        "release": LEGACY_RELEASE,
        "asset_id": "iteration-150",
        "run": "run-20261113-five-case-from-zero",
        "query": 150,
        "frozen_assets_only": True,
    },
    {
        "id": "experiment-c",
        "label": "Experiment C",
        "color": "#06b6d4",
        "release": LEGACY_RELEASE,
        "asset_id": "five-examples-overfit-reconstruction",
        "run": "run-20261121-five-case-rgb-unitless-textured-mesh-adapt-v1",
        "query": 40,
    },
)
RUNS = (
    {
        "id": "rgb-only-overfit-r1",
        "label": "D1",
        "color": "#f43f5e",
        "run": "run-20261126-five-case-rgb-only-overfit-from-zero-7h-r1",
        "query": 138,
    },
    {
        "id": "rgb-only-overfit-r2",
        "label": "D2",
        "color": "#14b8a6",
        "run": "run-20261126-five-case-rgb-only-overfit-from-zero-7h-r2",
        "query": 162,
    },
    {
        "id": "rgb-only-overfit-r3",
        "label": "D3",
        "color": "#3b82f6",
        "run": "run-20261126-five-case-rgb-only-overfit-from-zero-7h-r3",
        "query": 168,
    },
    {
        "id": "rgb-only-train-gt-assisted-overfit-r1",
        "label": "E1",
        "color": "#a855f7",
        "run": "run-20261127-five-case-rgb-only-gt-visible-overfit-from-zero-7h-parallel-r1",
        "query": 199,
        "release": "20261128-five-examples-train-gt-assisted-overfit-b1-b2-b3",
    },
    {
        "id": "rgb-only-train-gt-assisted-overfit-r2",
        "label": "E2",
        "color": "#f59e0b",
        "run": "run-20261127-five-case-rgb-only-gt-visible-overfit-from-zero-7h-parallel-r2",
        "query": 139,
        "release": "20261128-five-examples-train-gt-assisted-overfit-b1-b2-b3",
    },
    {
        "id": "rgb-only-train-gt-assisted-overfit-r3",
        "label": "E3",
        "color": "#84cc16",
        "run": "run-20261127-five-case-rgb-only-gt-visible-overfit-from-zero-7h-parallel-r3",
        "query": 175,
        "release": "20261128-five-examples-train-gt-assisted-overfit-b1-b2-b3",
    },
)
PYTHON = Path("/home/ilyssa_syx/miniforge3/envs/dynhamr/bin/python")
MANO = Path("/home/ilyssa_syx/models/hoi-from-rgb-d/mano_v1_2/models")
RELEASE = "20261128-five-examples-rgb-only-overfit-r1-r2-r3"
CATALOG_SPLIT = "5 examples train overfit"
SEQUENCE_IDS = (
    "20200709-subject-01__20200709_141931__932122060861",
    "20200813-subject-02__20200813_154917__932122060857",
    "20200820-subject-03__20200820_145035__932122062010",
    "20200903-subject-04__20200903_103749__839512060362",
    "20200918-subject-06__20200918_113441__932122061900",
)
BASELINES = (
    {"id": "input", "label": "adadex", "color": "#fb923c"},
    *(
        {"id": item["id"], "label": item["label"], "color": item["color"]}
        for item in FEATURED
    ),
    *(
        {"id": item["id"], "label": item["label"], "color": item["color"]}
        for item in RUNS
    ),
)


def _stat(
    row: dict[str, str], prefix: str, unit: str, *, scored: bool = False,
) -> dict[str, int | float]:
    result: dict[str, int | float] = {
        "count": int(row[f"{prefix}_count"]),
        "mean": float(row[f"{prefix}_mean_{unit}"]),
        "median": float(row[f"{prefix}_median_{unit}"]),
    }
    if scored:
        result["scoredMean"] = float(row[f"{prefix}_scored_mean_{unit}"])
    return result


def load_metrics(path: Path) -> dict[str, dict]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    result = {}
    for row in rows:
        result[row["sequence_id"]] = {
            "addAligned": _stat(row, "add_aligned", "cm"),
            "objectAmodalIou": _stat(row, "object_amodal", "iou", scored=True),
            "handAmodalIou": _stat(row, "hand_amodal", "iou", scored=True),
            "cdH": _stat(row, "cd_h", "cm", scored=True),
            "objRel": _stat(row, "obj_rel", "cm"),
            "wristTranslation": {
                "count": int(row["wrist_pose_translation_count"]),
                "mean": float(row["wrist_pose_translation_mean_mm"]),
                "median": float(row["wrist_pose_translation_median_mm"]),
            },
            "wristRotation": {
                "count": int(row["wrist_pose_rotation_count"]),
                "mean": float(row["wrist_pose_rotation_mean_deg"]),
                "median": float(row["wrist_pose_rotation_median_deg"]),
            },
        }
    return result


def ensure_reconstruction(source: Path, output: Path, hand_side: str) -> None:
    if (output / "reconstruction.json").exists():
        return
    subprocess.run([
        str(PYTHON), str(ROOT / "scripts/export_reconstruction.py"),
        "--result-dir", str(source), "--mano-dir", str(MANO),
        "--output", str(output), "--hand-side", hand_side,
    ], check=True)


def ensure_rgb_video(source_root: Path, output: Path) -> None:
    if output.exists():
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    packaged = source_root / "input/color_video.mp4"
    if packaged.exists():
        shutil.copy2(packaged, output)
        return
    subprocess.run([
        str(PYTHON.parent / "ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
        "-framerate", "30", "-pattern_type", "glob", "-i", "*.jpg",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output),
    ], cwd=source_root / "rgb", check=True)


def main() -> None:
    config_root = ROOT / "configs/examples"
    asset_root = ROOT / "r2_assets/experiments" / RELEASE
    run_roots = {
        item["id"]: HOI_ROOT / "runs" / item["run"]
        / f"queries/{item['query']:04d}/results/train"
        for item in (*FEATURED, *RUNS)
        if not item.get("frozen_assets_only")
    }
    metrics = {
        "input": load_metrics(INPUT_METRICS),
        "experiment-b": json.loads(FROZEN_Q150_METRICS.read_text(encoding="utf-8")),
    }
    metrics.update({
        run_id: load_metrics(run_root / "per_sequence.csv")
        for run_id, run_root in run_roots.items()
    })
    exported_ids = set()

    for sequence_id in SEQUENCE_IDS:
        source_root = DATA / "train" / sequence_id
        if not source_root.is_dir() or any(
            not (run_root / sequence_id).is_dir()
            for run_root in run_roots.values()
        ):
            raise FileNotFoundError(sequence_id)
        for baseline_id, rows in metrics.items():
            if sequence_id not in rows:
                raise ValueError(f"missing {baseline_id} metrics for {sequence_id}")

        groundtruth = json.loads(
            (source_root / "groundtruth/manifest.json").read_text(encoding="utf-8")
        )
        page_id = f"dexycb-five-examples-train-overfit--{sequence_id}"
        exported_ids.add(page_id)
        sample_assets = asset_root / sequence_id
        ensure_rgb_video(source_root, sample_assets / "input-rgb.mp4")

        baselines = []
        for baseline in BASELINES:
            baseline_id = baseline["id"]
            if baseline_id == "input":
                source = source_root / "input/final"
                release = RELEASE
                asset_id = baseline_id
            else:
                run = next(
                    item for item in (*FEATURED, *RUNS)
                    if item["id"] == baseline_id
                )
                release = run.get("release", RELEASE)
                asset_id = run.get("asset_id", baseline_id)
            reconstruction = (
                ROOT / "r2_assets/experiments" / release / sequence_id
                / asset_id / "reconstruction"
            )
            if baseline_id == "input":
                ensure_reconstruction(
                    source, reconstruction, groundtruth["hand"]["side"]
                )
            elif run.get("frozen_assets_only"):
                if not (reconstruction / "reconstruction.json").is_file():
                    raise FileNotFoundError(
                        f"missing frozen {run['label']} asset for {sequence_id}"
                    )
            else:
                source = run_roots[baseline_id] / sequence_id
                ensure_reconstruction(
                    source, reconstruction, groundtruth["hand"]["side"]
                )
            reconstruction_url = (
                f"experiments/{release}/{sequence_id}/{asset_id}"
                "/reconstruction/reconstruction.json"
            )
            baselines.append({
                **baseline,
                "metrics": metrics[baseline_id][sequence_id],
                "views": {
                    "overlay2d": {
                        "rgb": {
                            "type": "video",
                            "url": f"experiments/{RELEASE}/{sequence_id}/input-rgb.mp4",
                        },
                        "reconstruction": reconstruction_url,
                    },
                    "scene3d": {"reconstruction": reconstruction_url},
                },
            })

        config = {
            "schemaVersion": 2,
            "id": page_id,
            "label": sequence_id.replace("__", " / "),
            "description": (
                "One of the five fixed DexYCB train-overfit examples, comparing "
                "AdaDex with Experiments B and C, D1–D3 RGB-only repeats, and "
                "E1–E3 train-GT-assisted RGB-only repeats."
            ),
            "dataset": "DexYCB",
            "split": CATALOG_SPLIT,
            "objectName": groundtruth["objects"]["target_name"],
            "fps": 30,
            "frameCount": int(groundtruth["timeline"]["frame_count"]),
            "metricLabel": "Train-set evaluation",
            "metricNote": (
                "D1–D3 and E1–E3 share the frozen RGB-only evaluator and scorer. "
                "AdaDex, Experiment B, and Experiment C metrics come from earlier "
                "refinement-v12 evaluations and are contextual rather than fully "
                "protocol-matched to D1–D3 and E1–E3."
            ),
            "baselines": baselines,
        }
        (config_root / f"{page_id}.json").write_text(
            json.dumps(config, indent=2) + "\n", encoding="utf-8",
        )

    for old_config in config_root.glob("dexycb-five-examples-train-overfit--*.json"):
        if old_config.stem not in exported_ids:
            old_config.unlink()
    print(f"Exported {len(exported_ids)} five-example train-overfit configs")


if __name__ == "__main__":
    main()
