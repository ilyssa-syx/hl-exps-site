"""Export the 18 HO3D training comparisons from archived FM38 q0014 outputs."""
import argparse
import csv
import json
from pathlib import Path
import subprocess

import numpy as np

from export_reconstruction import export_bundle, load_mano_pickle, write_geometry

ROOT = Path(__file__).resolve().parents[1]
FPS = 30  # Match the existing stride-5 report player.
RUN = "run-astra-fm38-115-14h-r1"
CODE = "4e3692d93606ab6022a47a5b1b00b153a0d6a80942305970a5bdd4393c89a372"


def video(rgb, target, count):
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-pattern_type", "glob",
        "-i", str(rgb / "*.jpg"), "-an", "-c:v", "libx264", "-threads", "4",
        "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(target),
    ], check=True)
    frames = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames",
        "-of", "csv=p=0", str(target),
    ])
    if int(frames) != count:
        raise ValueError(f"Video length mismatch in {target}")


def baseline(prefix, name, label, color):
    url = f"{prefix}/{name}/reconstruction.json"
    rgb = {"type": "video", "url": f"{prefix}/input-rgb.mp4"}
    return dict(id=name, label=label, color=color, views={
        "overlay2d": dict(rgb=rgb, reconstruction=url), "scene3d": dict(reconstruction=url),
    })


def attach_scores(pred, row, label, query):
    pred["metrics"] = {}
    for name, key in [
        ("addAligned", "add_aligned"), ("objectAmodalIou", "object_amodal"),
        ("handAmodalIou", "hand_amodal"), ("cdH", "cd_h"), ("objRel", "obj_rel"),
        ("wristTranslation", "wrist_pose_translation"), ("wristRotation", "wrist_pose_rotation"),
    ]:
        values = pred["metrics"][name] = {}
        for field, suffix in [("mean", "mean"), ("scoredMean", "scored_mean")]:
            column = next((c for c in row if c.startswith(f"{key}_{suffix}_")), None)
            if column:
                values[field] = float(row[column])
    pred["nativeMetrics"] = dict(
        label=f"{label} training score and diagnostics", frameCount=int(row["frame_count"]),
        note=f"Frozen {query} training results. The score includes all ten components.",
        columns=[dict(label=label, unit=unit, value=float(row[key])) for label, unit, key in [
            ("Score", "/ 135", "score"), ("WA-MPJPE", "mm", "wa_mpjpe_mean_mm"),
            ("Object CD", "cm²", "agile_object_cd_mean_cm2"), ("F5", "%", "agile_object_f5_percent"),
            ("F10", "%", "agile_object_f10_percent"), ("Relative scale", "abs log ratio", "relative_scale_mean_abs_log_ratio"),
        ]],
    )


def example(source, row, prefix, truth):
    seq = source.name
    n = int(row["frame_count"])
    gt = baseline(prefix, "gt", "Ground truth", "#2ce4da")
    gt.update(metricStatus="not-evaluated", metricNote="Reference geometry")
    pred = baseline(prefix, "astra38", "Astra 38 · q0014", "#ff905b")
    attach_scores(pred, row, "Astra 38", "q0014")
    return dict(
        schemaVersion=2, id=f"ho3d-train--{seq}", label=seq, dataset="HO3D Train",
        split="train stride-5", frameCount=n, fps=FPS, objectName=truth["object"]["name"],
        description="Compare ground truth with Astra 38 on a training sequence. "
                    "The model received RGB and the first frame’s amodal object mask.",
        metricLabel="Training · q0014", baselines=[gt, pred],
        metricNote=f"GT is visible on {truth['valid_frame_count']} of {n} frames. "
                   f"Training CD-H uses {row['cd_h_count']} frames and is measured in cm. "
                   "Select Astra 38 to see its training metrics.",
    )


def export(source, result, row, mano, faces, release):
    seq = source.name
    ref = source / "groundtruth"
    truth = json.loads((ref / "manifest.json").read_text())
    ids = json.loads((source / "input/bundle_manifest.json").read_text())["timeline"]["frame_ids"]
    ids = [int(i) for i in ids]
    if (row["score_valid"] != "True" or len(ids) != int(row["frame_count"])
            or truth["hand"]["side"] != "right" or truth["sampling"]["stride"] != 5
            or ids != [int(p.stem) for p in sorted((source / "rgb").glob("*.jpg"))]):
        raise ValueError(f"Unexpected training inputs for {seq}")
    for path in [result / f for f in ("scene.npz", "hand_results.npz", "object_results.npz")]:
        with np.load(path) as data:
            if data["frame_indices"].tolist() != ids:
                raise ValueError(f"Frame order mismatch in {path}")
    prefix = f"experiments/{release}/{seq}"
    output = ROOT / "r2_assets" / prefix
    meta = export_bundle(result, mano, output / "astra38", "right")
    if not all(meta["hand"]["valid"]) or not all(meta["object"]["valid"]):
        raise ValueError(f"Incomplete prediction for {seq}")
    with np.load(ref / "annotations.npz") as a, np.load(ref / "hand_vertices.npz") as h:
        hv, ov = h["valid"], a["object_valid"]
        verts = h["vertices_camera"].astype("<f4")
        poses = a["camera_from_object"].copy()
        if (a["frame_indices"].tolist() != ids or h["frame_indices"].tolist() != ids
                or not np.array_equal(hv, a["hand_valid"]) or not np.array_equal(ov, hv)
                or hv.sum() != truth["valid_frame_count"] or not np.isfinite(verts[hv]).all()
                or not np.isfinite(poses[ov]).all() or a["image_size"].tolist() != [480, 640]
                or not np.allclose(a["intrinsics"], a["intrinsics"][0])):
            raise ValueError(f"GT mismatch for {seq}")
        verts[~hv] = 0
        poses[~ov] = np.eye(4)
        write_geometry(ref, output / "gt", np.asarray(ids), a["intrinsics"][0],
                       verts, faces, hv, poses, ov)
    video(source / "rgb", output / "input-rgb.mp4", len(ids))
    return example(source, row, prefix, truth)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    train = args.archive / "data/dexycb20_ho3d18_first_mask_v1/train"
    query = args.archive / "runs" / RUN / "queries/0014"
    if json.loads((query / "response.json").read_text())["code_sha256"] != CODE:
        raise ValueError("Unexpected FM38 q0014 candidate")
    mano = args.archive / "eval_runs/astra-fm38-115-14h-r1-q0014-ho3d-test/evaluation_codebase/assets/mano"
    faces = np.asarray(load_mano_pickle(mano / "MANO_RIGHT.pkl")["f"], dtype="<u2")
    with (query / "results/train/per_sequence.csv").open() as stream:
        rows = {r["sequence_id"]: r for r in csv.DictReader(stream)}
    sources = sorted(train.glob("[A-Z]*"))
    if len(sources) != 18 or sum(int(rows[p.name]["frame_count"]) for p in sources) != 3463:
        raise ValueError("Unexpected HO3D training split")
    folder = ROOT / "configs/HO3D_TRAIN/examples"
    folder.mkdir(parents=True, exist_ok=True)
    for source in sources:
        item = export(source, args.predictions / source.name, rows[source.name], mano, faces, args.release)
        (folder / (item["id"] + ".json")).write_text(json.dumps(item, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
