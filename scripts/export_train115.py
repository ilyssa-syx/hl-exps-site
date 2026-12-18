"""Export verified V1/V2 training predictions and DexYCB ground truth for the viewer."""
import argparse
import csv
import json
from pathlib import Path
import re
import tempfile

import numpy as np
import smplx
from smplx.utils import Struct
import torch

from export_ho3d_train import ROOT, FPS, attach_scores, baseline, video
from export_reconstruction import export_bundle, load_mano_pickle, write_geometry


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def dex_truth(ref, side, mano, output, ids):
    # Native DexYCB uses all 45 MANO PCA coefficients, including the hand mean.
    path = mano / f"MANO_{side.upper()}.pkl"
    data = load_mano_pickle(path)
    model = smplx.MANO(str(path), data_struct=Struct(**data), is_rhand=side == "right",
                       use_pca=False, flat_hand_mean=False, create_hand_pose=False).eval()
    with np.load(ref / "annotations.npz") as a, torch.inference_mode():
        valid = a["hand_mano_valid"]
        if a["frame_indices"].tolist() != ids or not np.array_equal(valid, a["hand_valid"]):
            raise ValueError(f"DexYCB timeline or validity mismatch in {ref}")
        pose = torch.tensor(a["hand_mano_pose_m"][valid], dtype=torch.float32)
        out = model(global_orient=pose[:, :3], transl=pose[:, 48:51],
                    hand_pose=pose[:, 3:48] @ torch.tensor(data["hands_components"], dtype=torch.float32),
                    betas=torch.tensor(a["hand_mano_betas"], dtype=torch.float32).expand(len(pose), 10))
        vertices = np.zeros((len(ids), 778, 3), dtype="<f4")
        vertices[valid] = out.vertices.numpy()
        if not np.allclose(out.joints[:, 0].numpy(), a["hand_joints_camera"][valid, 0], atol=1e-5):
            raise ValueError(f"Decoded wrist disagrees with DexYCB in {ref}")
        target = int(a["target_object_index"])
        poses = a["camera_from_object"][:, target].astype("<f4")
        obj_valid = a["object_valid"][:, target]
        poses[~obj_valid] = np.eye(4)
        if not np.isfinite(vertices).all() or not np.isfinite(poses).all():
            raise ValueError(ref)
        write_geometry(ref, output, np.asarray(ids), a["intrinsics"], vertices,
                       np.asarray(model.faces, dtype="<u2"), valid, poses, obj_valid)
        return int(valid.sum())


def checkpoint(archive, run):
    slug, suffix = run["dexycb"]["evaluation"].split("-q")
    query = suffix.split("-")[0]
    training = archive / "runs" / ("run-" + slug)
    state = read(training / "state.json")
    folder = training / "queries" / query
    response = read(folder / "response.json")
    results = folder / "results/train"
    if not (response["status"] == "complete" and response["code_sha256"] == run["codeSha256"]
            and state["best_query"] == response["query"] == int(query)
            and state["best_score"] == response["score"] == run["score"] == read(results / "summary.json")["score"]
            and not read(results / "failures.json")):
        raise ValueError(f"Training identity mismatch for {slug}")
    with (results / "per_sequence.csv").open() as f:
        rows = {row["sequence_id"]: row for row in csv.DictReader(f)}
    if (len(rows) != 38 or sum(int(r["frame_count"]) for r in rows.values()) != 4915
            or any(r["score_valid"] != "True" for r in rows.values())
            or abs(sum(float(r["score"]) for r in rows.values()) / 38 - run["score"]) > 1e-6):
        raise ValueError(f"Invalid training scores for {slug}")
    mano = archive / "eval_runs" / run["dexycb"]["evaluation"] / "evaluation_codebase/assets/mano"
    return run, results, rows, mano, "q" + query


def export(archive, release, assets):
    train = archive / "data/dexycb20_ho3d18_first_frame_gt_amodal_v1/train"
    runs = [checkpoint(archive, r) for r in read(ROOT / "configs/astra-fm-val115.json")["runs"]]
    pages = {}
    for seq in sorted(runs[0][2]):
        source = train / seq
        ref = source / "groundtruth"
        truth = read(ref / "manifest.json")
        side = truth["hand"]["side"]
        ids = [int(i) for i in read(source / "input/bundle_manifest.json")["timeline"]["frame_ids"]]
        if ids != [int(p.stem) for p in sorted((source / "rgb").glob("*.jpg"))]:
            raise ValueError(f"RGB mismatch for {seq}")
        prefix = f"experiments/{release}/{seq}"
        output = assets / seq
        if seq.startswith("2020"):
            n = dex_truth(ref, side, runs[0][3], output / "gt", ids)
            video(source / "rgb", output / "input-rgb.mp4", len(ids))
            gt = baseline(prefix, "gt", "Ground truth", "#2ce4da")
            gt.update(metricStatus="not-evaluated", metricNote="Reference geometry")
            page = dict(schemaVersion=2, id=f"dexycb-train--{seq}", label=seq.replace("__", " / "),
                        dataset="DexYCB Train", split="train", fps=FPS, frameCount=len(ids),
                        objectName=truth["objects"]["target_name"], baselines=[gt])
        else:
            page = read(ROOT / f"configs/HO3D_TRAIN/examples/ho3d-train--{seq}.json")
            page["baselines"] = [b for b in page["baselines"] if b["id"] in {"gt", "astra38"}]
            n = truth["valid_frame_count"]
            if page["frameCount"] != len(ids) or truth["sampling"]["stride"] != 5:
                raise ValueError(f"HO3D timeline mismatch for {seq}")
        page["description"] = "Compare training reconstructions with ground truth. V1 and V2 use RGB and the first frame’s amodal object mask."
        page["metricLabel"] = "Training · per-sequence scores"
        page["metricNote"] = (f"Hand ground truth is available on {n} of {len(ids)} frames. "
                              "Select a method to see its score out of 135 and training diagnostics.")
        for index, (run, results, rows, mano, query) in enumerate(runs, 1):
            result = results / seq
            row = rows[seq]
            for file in ("scene.npz", "hand_results.npz", "object_results.npz"):
                with np.load(result / file) as a:
                    if a["frame_indices"].tolist() != ids or int(row["frame_count"]) != len(ids):
                        raise ValueError(f"Frame mismatch for {result}")
            meta = export_bundle(result, mano, output / run["id"], side)
            if not all(meta["hand"]["valid"]) or not all(meta["object"]["valid"]):
                raise ValueError(f"Incomplete reconstruction for {result}")
            pred = baseline(prefix, run["id"], run["label"], run["color"])
            pred["views"]["overlay2d"]["rgb"] = page["baselines"][0]["views"]["overlay2d"]["rgb"]
            attach_scores(pred, row, run["label"], query)
            page["baselines"].insert(index, pred)
        pages[page["id"]] = page
    if sum(p["dataset"] == "DexYCB Train" for p in pages.values()) != 20 or len(pages) != 38:
        raise ValueError("Unexpected training split")
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    dest = ROOT / "r2_assets/experiments" / args.release
    if dest.exists() or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.release):
        parser.error("Choose an unused URL-safe release name")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        assets = Path(tmp) / args.release
        pages = export(args.archive, args.release, assets)
        assets.rename(dest)
    for key, page in pages.items():
        group = "DEXYCB_TRAIN" if key.startswith("dexycb") else "HO3D_TRAIN"
        save(ROOT / f"configs/{group}/examples/{key}.json", page)


if __name__ == "__main__":
    main()
