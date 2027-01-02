"""Build paired fixed-intrinsics Report layers from a verified evaluation plan."""
import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np

from export_fm import ROOT, digest, geometry, read
from export_open10k import KEYS

COLORS = (("#22d3ee", "#0891b2"), ("#c4b5fd", "#a78bfa"), ("#86efac", "#22c55e"),
          ("#fcd34d", "#f59e0b"), ("#fda4af", "#f43f5e"))
EXTRA = [
    dict(key="absolute_add_s_cm", label="Absolute ADD-S", unit="cm", direction="min"),
    dict(key="absolute_wrist_translation_mm", label="Absolute wrist", unit="mm", direction="min"),
]


def share_assets(path, release):
    """Reuse identical meshes and textures by content within this release."""
    meta = read(path)
    obj = meta["object"]
    for section, key in [(meta["hand"], "faces"), (obj, "vertices"), (obj, "faces"),
                         (obj["texture"], "uv"), (obj["texture"], "image")]:
        source = path.parent / section[key]
        sha = digest(source)
        shared = release / "shared" / (sha + source.suffix)
        shared.parent.mkdir(exist_ok=True)
        if not shared.exists():
            source.rename(shared)
        elif digest(shared) == sha:
            source.unlink()
        else:
            raise ValueError(shared)
        section[key] = os.path.relpath(shared, path.parent)
    path.write_text(json.dumps(meta, separators=(",", ":"), allow_nan=False) + "\n")


def layer(archive, job, release, color):
    dataset = job["dataset"]
    root = archive / job["root"]
    data = archive / job["inputs"]
    train = (archive / job["code"]).parents[2]
    arm, variant = train.name.split("-scaled-")[1].split("-")[:2]
    q = int(job["query"])
    physics = variant == "physics"
    state = read(train / "state.json")
    chosen = state["best_query"] if physics else next(
        r["query"] for r in state["queries"] if r["status"] == "complete" and r["score"] >= 125)
    sha = job["code_sha256"]
    response = read(archive / job["code"] / "../response.json")
    pred = read(root / "predictions/run_manifest.json")
    custom = read(root / "metrics/summary.json")
    paper = read(root / "metrics/official/summary.json")
    mano = root / "evaluation_codebase/assets/mano"
    count, total = {"dexycb": (20, 1456), "ho3d": (18, 3590)}[dataset]
    if (chosen != q or response["code_sha256"] != sha or pred["code_sha256"] != sha
            or custom["protocol"] != "custom-test/v3" or paper["schema"] != "hoi-4dhof/v3"
            or digest(mano / "MANO_RIGHT.pkl") != custom["evaluator"]["mano_model_files"]["MANO_RIGHT.pkl"]
            or any(s["dataset"] != dataset or s["split"] != "test" or s["execution"]["candidate"] != sha
                   or s["successful_sequences"] != count for s in (custom, paper))
            or any(read(root / "metrics" / prefix / "failures.json") for prefix in ("", "official"))):
        raise ValueError(root)
    official = {s["sequence_id"]: s for s in paper["sequences"] if s["success"]}
    sequences = {}
    with (root / "metrics/per_sequence.csv").open() as stream:
        for row in csv.DictReader(stream):
            seq = row["sequence_id"]
            inputs = data / "test" / seq
            target = release / root.name / seq
            frames = official[seq]["evaluated_source_frame_ids"]
            n = geometry(dataset, inputs, root / "predictions/test" / seq, mano, target, frames)
            path = target / "reconstruction.json"
            k = np.load(inputs / "input/intrinsics.npy", allow_pickle=False)
            if n != int(row["frame_count"]) or not np.equal(read(path)["intrinsics"], k).all():
                raise ValueError(seq)
            share_assets(path, release)
            values = {key: float(row[key]) for key in (*KEYS, *(c["key"] for c in EXTRA))}
            sequences[seq] = dict(available=True, frameCount=n, customValues=values,
                                  customEvaluatedFrames=int(row["cd_h_count"]),
                                  values=official[seq]["metrics"], evaluatedFrames=len(frames))
    if (len(sequences) != count or set(sequences) != set(official)
            or set(sequences) != set(pred["sequence_ids"])
            or sum(s["frameCount"] for s in sequences.values()) != total):
        raise ValueError(root)
    score = float(job["train_score"])
    cal = job["calibration"]
    camera = {"gt": "GT K", "moge": "MoGe K"}[cal]
    label = f"Fixed K 75 {arm.upper()} {variant.title()} · {camera} · q{q:04d} · {score:.2f}/{240 if physics else 160}"
    run = dict(id=f"fixed-k-75-{arm}-{variant}-{cal}-q{q:04d}", label=label, color=color,
               score=score, codeSha256=sha)
    files = ("metrics/summary.json", "metrics/official/summary.json", "metrics/per_sequence.csv",
             "predictions/run_manifest.json", "inputs/evaluation_plan.json")
    run[dataset] = dict(evaluation=root.name, customProtocol=custom["protocol"], officialProtocol=paper["schema"],
                        sha256={f: digest(root / f) for f in files}, sequences=sequences)
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    plan = read(args.archive / "data/recon75_fixed_k_report_v1/plan.json")
    codes = list(dict.fromkeys(j["code"] for j in plan))
    if len(codes) != 5 or len(plan) != 20 or Path(args.release).name != args.release:
        raise ValueError("Expected five paired candidates and a release name")
    release = ROOT / "r2_assets/experiments" / args.release
    release.mkdir(parents=True, exist_ok=False)
    runs = []
    for code, colors in zip(codes, COLORS):
        for cal, color in zip(("gt", "moge"), colors):
            for dataset in ("dexycb", "ho3d"):
                job, = (j for j in plan if (j["code"], j["calibration"], j["dataset"]) == (code, cal, dataset))
                result = layer(args.archive, job, release, color)
                if dataset == "dexycb":
                    runs.append(result)
                else:
                    if any(result[k] != runs[-1][k] for k in ("id", "label", "codeSha256", "score")):
                        raise ValueError(code)
                    runs[-1][dataset] = result[dataset]
                print(job["root"], flush=True)
    spec = dict(release=args.release, runs=runs, extraColumns=EXTRA)
    (ROOT / "configs/recon75-fixed-k-scaled-test.json").write_text(
        json.dumps(spec, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
