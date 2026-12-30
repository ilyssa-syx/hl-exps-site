"""Export the Open 10k comparison from the local evaluation archive."""
import argparse
import csv
import json
from pathlib import Path

from export_fm import ROOT, digest, geometry, read
from export_recon75_test import DATASETS

KEYS = ("add_aligned_mean_cm", "obj_rel_mean_cm", "cd_h_mean_cm", "object_amodal_mean_iou",
        "hand_amodal_mean_iou", "wrist_pose_translation_mean_mm", "wrist_pose_rotation_mean_deg",
        "wa_mpjpe_mean_mm", "contact_iou_mean_iou")


def export(archive, dataset, release, variant, query, maximum, color):
    folder, count, frames = DATASETS[dataset]
    name = f"astra-recon75-open-10k-{variant}-12h-r1"
    train = archive / "runs" / f"run-{name}"
    root = archive / "eval_runs" / f"{name}-q{query:04d}-{dataset}-test"
    state = read(train / "state.json")
    sha = read(train / f"queries/{query:04d}/response.json")["code_sha256"]
    pred = read(root / "predictions/run_manifest.json")
    summary = read(root / "metrics/summary.json")
    mano = train / "codebase/assets/mano"
    if (state["best_query"] != query or pred["code_sha256"] != sha
            or summary["protocol"] != "custom-surface-unrectified-separate/v1"
            or summary["dataset"] != dataset or summary["split"] != "test"
            or summary["successful_sequences"] != count or read(root / "metrics/failures.json")
            or any(summary["coverage"][k] != 1 for k in ("hand", "object", "hoi"))
            or digest(mano / "MANO_RIGHT.pkl") != summary["evaluator"]["mano_model_files"]["MANO_RIGHT.pkl"]):
        raise ValueError(f"Unexpected candidate or evaluation for {name}")
    with (root / "metrics/per_sequence.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    if (len(rows) != count or sorted(r["sequence_id"] for r in rows) != sorted(summary["sequence_ids"])
            or sum(int(r["frame_count"]) for r in rows) != frames):
        raise ValueError(f"Unexpected sequence set for {name}")
    sequences = {}
    for row in rows:
        seq = row["sequence_id"]
        inputs = archive / "data" / folder / "test" / seq
        output = ROOT / "r2_assets/experiments" / release / root.name / seq
        length = geometry(dataset, inputs, root / "predictions/test" / seq, mano, output, None)
        if length != int(row["frame_count"]):
            raise ValueError(f"Unexpected timeline for {seq}")
        sequences[seq] = dict(available=True, frameCount=length,
                              customValues={k: None if dataset == "ho3d" and k == "wrist_pose_rotation_mean_deg"
                                            else float(row[k]) for k in KEYS},
                              customEvaluatedFrames=int(row["cd_h_count"]),
                              paperFailure="Official 4D-HOF evaluation was not run.")
    files = ("metrics/summary.json", "metrics/per_sequence.csv", "predictions/run_manifest.json")
    score = state["best_score"]
    label = f"Astra 75 Open 10k {variant.title()} · q{query:04d} · {score:.2f}/{maximum}"
    run = dict(id=f"astra75-open10k-{variant}-q{query:04d}", label=label, color=color,
               score=score, codeSha256=sha)
    run[dataset] = dict(evaluation=root.name, customProtocol=summary["protocol"], officialProtocol=None,
                        sha256={f: digest(root / f) for f in files}, sequences=sequences)
    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--dataset", choices=DATASETS, default="dexycb")
    args = parser.parse_args()
    release = f"20261230-astra75-open10k-{args.dataset}-v1"
    suffix = "-ho3d" if args.dataset == "ho3d" else ""
    runs = [export(args.archive, args.dataset, release, "geometry", 107, 160, "#22d3ee"),
            export(args.archive, args.dataset, release, "physics", 83, 240, "#fb923c")]
    (ROOT / f"configs/astra75-open10k{suffix}-test.json").write_text(
        json.dumps(dict(release=release, runs=runs), indent=2, allow_nan=False) + "\n")
