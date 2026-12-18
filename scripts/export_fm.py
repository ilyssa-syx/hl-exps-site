#!/usr/bin/env python3
"""Export the two Astra reconstruction checkpoints from a local training and test archive."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path

import numpy as np

from export_astra import import_run
from export_reconstruction import export_bundle
from export_report_metrics import CUSTOM_V3_COLUMNS, ROOT, digest, read

CANDIDATES = (
    (20, "astra-fm20-115-7h-r1", 48, "#2ce4da"),
    (38, "astra-fm38-115-14h-r1", 14, "#ff905b"),
)
DATASETS = {
    "dexycb": ("dexycb_report_first_frame_gt_modal_v1", 20, 1456),
    "ho3d": ("ho3d_report_stride5_first_frame_gt_modal", 18, 3590),
    "oakink": ("oakink1_sp0_sample20_first_frame_gt_amodal_v1", 20, 1510),
}
VAL115 = (
    ("38-val-v1", "astra-fm38-val-115-14h-r1", 53, "#60a5fa"),
    ("38-val-v2", "astra-fm38-val-v2-115-14h-r1", 61, "#d4e95e"),
)
VAL_DATASETS = {
    "dexycb": ("dexycb_report_first_frame_gt_amodal_v1", 20, 1456),
    "ho3d": ("ho3d_report_stride5_first_frame_gt_amodal_v1", 18, 3590),
    "oakink": DATASETS["oakink"],
}
TIMEOUT = "20200709-subject-01__20200709_142853__836212060125"
OAKINK = ROOT / "configs/OAKINK_REPORT_TEST/examples"


def oakink_example(sequence, count, object_id):
    return {
        "schemaVersion": 2, "id": f"oakink-report--{sequence}",
        "label": sequence.replace("__", " / "), "objectName": object_id,
        "dataset": "OakInk report", "split": "report test", "fps": 30, "frameCount": count,
        "description": "Compare the two Astra reconstructions on OakInk SP0. "
                       "Both use RGB and the first frame’s amodal object mask.",
        "rgb": {"type": "video", "url": f"experiments/20261116-oakink-sample20/{sequence}/input-rgb.mp4"},
        "baselines": [], "metricLabel": "Report evaluation",
    }


def geometry(dataset, inputs, result, mano, output, evaluated):
    """Validate prediction indices first, then link to the original video frame IDs."""
    expected = [int(i) for i in read(inputs / "input/bundle_manifest.json")["timeline"]["frame_ids"]]
    if expected != [int(p.stem) for p in sorted((inputs / "rgb").glob("*.jpg"))]:
        raise ValueError(f"RGB files disagree with the input timeline for {inputs}")
    for file in ("scene.npz", "hand_results.npz", "object_results.npz"):
        with np.load(result / file, allow_pickle=False) as bundle:
            if bundle["frame_indices"].tolist() != expected:
                raise ValueError(f"Frame order mismatch in {result / file}")
    source = expected
    if dataset == "oakink":
        with np.load(inputs / "groundtruth/annotations.npz", allow_pickle=False) as gt:
            if gt["frame_indices"].tolist() != expected:
                raise ValueError(f"OakInk ordinal mapping differs for {inputs}")
            source = gt["source_frame_indices"].tolist()
    if (len(source) != len(expected) or source != sorted(set(source))
            or not evaluated or evaluated != sorted(set(evaluated))
            or not set(evaluated) <= {i for i in source if i % 5 == 0}):
        raise ValueError(f"Official frame selection disagrees with the source timeline for {inputs}")
    truth = read(inputs / "groundtruth/manifest.json")
    meta = export_bundle(result, mano, output, truth["hand"]["side"])
    if (meta["sourceFrameIndices"] != expected or not all(meta["hand"]["valid"])
            or not all(meta["object"]["valid"]) or not np.isfinite(meta["intrinsics"]).all()):
        raise ValueError(f"Incomplete geometry for {result}")
    if source != expected:
        meta["predictionFrameIndices"] = expected
        meta["sourceFrameIndices"] = source
        (output / "reconstruction.json").write_text(json.dumps(meta, separators=(",", ":"), allow_nan=False) + "\n")
    return len(source)


def export_dataset(archive, root, assets, dataset, candidate, oakink, datasets):
    name, count, frames = datasets[dataset]
    data = archive / "data" / name
    pred = read(root / "predictions/run_manifest.json")
    custom = read(root / "metrics/summary.json")
    paper = read(root / "metrics/official/summary.json")
    sequences = set(pred["sequence_ids"])
    missing = {TIMEOUT} if root.name == "astra-fm38-val-115-14h-r1-q0053-dexycb-test" else set()
    successes = count - len(missing)
    if (len(sequences) != count or len(pred["sequence_ids"]) != count
            or sequences != set(custom["sequence_ids"]) or sequences != set(paper["sequence_ids"])
            or pred["status"] != ("partial" if missing else "complete") or pred["exit_code"] != int(bool(missing))
            or set(pred["sequences"]) != sequences
            or any(v["status"] != ("timed_out" if k in missing else "complete")
                   for k, v in pred["sequences"].items())
            or pred["code_sha256"] != candidate["code_sha256"]
            or Path(pred["dataset_root"]).name != name
            or pred["input_fingerprint"]["dataset_manifest_sha256"] != digest(data / "manifest.json")
            or not (pred["split"] == custom["split"] == paper["split"] == "test")
            or not (custom["dataset"] == paper["dataset"] == dataset)
            or custom["protocol"] != "custom-test/v3" or paper["schema"] != "hoi-4dhof/v2"
            or custom["frame_count"] != frames or paper["protocol"]["stride"] != 5
            or not (custom["successful_sequences"] == paper["successful_sequences"] == successes)
            or any(custom["coverage"][part] != successes / count for part in ("hand", "object", "hoi"))
            or any({r["sequence_id"] for r in read(root / f)} != missing
                   for f in ("metrics/failures.json", "metrics/official/failures.json"))):
        raise ValueError(f"Checkpoint, source or coverage mismatch for {root.name}")
    mano = root / "evaluation_codebase/assets/mano"
    if digest(mano / "MANO_RIGHT.pkl") != custom["evaluator"]["mano_model_files"]["MANO_RIGHT.pkl"]:
        raise ValueError(f"MANO model mismatch for {root.name}")
    official = {row["sequence_id"]: row["evaluated_source_frame_ids"] for row in paper["sequences"] if row["success"]}
    if set(official) != sequences - missing or len(paper["sequences"]) != count:
        raise ValueError(f"Missing or duplicate official rows for {root.name}")
    for seq in sorted(sequences - missing):
        inputs = data / "test" / seq
        length = geometry(dataset, inputs, root / "predictions/test" / seq, mano,
                          assets / root.name / seq, official[seq])
        if dataset == "oakink":
            obj = read(inputs / "groundtruth/manifest.json")["object"]["object_id"]
            example = oakink_example(seq, length, obj)
            if oakink.setdefault(seq, example) != example:
                raise ValueError(f"OakInk inputs differ for {seq}")
    result = import_run(root, assets, candidate, custom_columns=CUSTOM_V3_COLUMNS)
    rows = result["sequences"]
    for seq in missing:
        if rows[seq]["available"] or "values" in rows[seq] or "customValues" in rows[seq]:
            raise ValueError(f"Unexpected data for timed-out sequence {seq}")
        rows[seq]["reason"] = "Inference timed out after 2 hours."
    if sum(row["frameCount"] for row in rows.values()) != frames or any(
        not row["available"] or not row["customEvaluatedFrames"] or not row["evaluatedFrames"]
        or None in row["customValues"].values() for seq, row in rows.items() if seq not in missing
    ):
        raise ValueError(f"Incomplete report for {root.name}")
    result["customProtocol"] = custom["protocol"]
    result["officialProtocol"] = paper["schema"]
    result["rgbSha256"] = pred["runtime_rgb_fingerprint"]["aggregate_sha256"]
    result["sha256"] = {file: digest(root / file) for file in (
        "predictions/run_manifest.json", "metrics/per_sequence.csv", "metrics/summary.json",
        "metrics/official/summary.json",
    )}
    return result


def export(archive, assets, val115=False):
    datasets = VAL_DATASETS if val115 else DATASETS
    runs, oakink = [], {}
    for size, slug, query, color in (VAL115 if val115 else CANDIDATES):
        training = archive / "runs" / f"run-{slug}"
        state = read(training / "state.json")
        candidate = read(training / f"queries/{query:04d}/response.json")
        if (candidate["status"] != "complete" or not (state["best_query"] == candidate["query"] == query)
                or state["best_score"] != candidate["score"]):
            raise ValueError(f"Unexpected best query for {slug}")
        run = {"id": f"astra-fm{size}", "label": f"Astra {size} Recon Open · q{query:04d}",
               "color": color, "score": candidate["score"], "codeSha256": candidate["code_sha256"]}
        if val115:
            version = size.split("-")[-1].upper()
            run["label"] = f"Astra 38 {version} @115 · q{query:04d}"
        for dataset in datasets:
            root = archive / "eval_runs" / f"{slug}-q{query:04d}-{dataset}-test"
            run[dataset] = export_dataset(archive, root, assets, dataset, candidate, oakink, datasets)
            if runs and runs[0][dataset]["rgbSha256"] != run[dataset]["rgbSha256"]:
                raise ValueError(f"RGB inputs differ on {dataset}")
        runs.append(run)
    return runs, oakink


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Root containing runs/, eval_runs/ and data/")
    parser.add_argument("--val115", action="store_true", help="Export FM38 Val V1 and V2 @115")
    parser.add_argument("--release", required=True, help="New immutable R2 release directory name")
    parser.add_argument("--asset-root", type=Path, default=ROOT / "r2_assets")
    args = parser.parse_args()
    dest = args.asset_root / "experiments" / args.release
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.release) or dest.exists():
        parser.error("Choose a new URL-safe release name")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        assets = Path(tmp) / args.release
        runs, oakink = export(args.archive, assets, args.val115)
        spec = json.dumps({"release": args.release, "runs": runs}, indent=2, allow_nan=False)
        assets.rename(dest)
    OAKINK.mkdir(parents=True, exist_ok=True)
    for example in ([] if args.val115 else oakink.values()):
        (OAKINK / (example["id"] + ".json")).write_text(json.dumps(example, indent=2) + "\n")
    target = "astra-fm-val115.json" if args.val115 else "astra-fm.json"
    (ROOT / "configs" / target).write_text(spec + "\n")
    print(f"Exported {len(runs)} candidates across {sum(v[1] for v in DATASETS.values())} pages to {dest}")


if __name__ == "__main__":
    main()
