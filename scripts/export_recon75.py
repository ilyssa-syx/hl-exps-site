"""Convert the original q0185 train bundles and recon75_v1 references for the viewer."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import subprocess

import numpy as np

from export_ho3d_train import baseline
from export_reconstruction import export_bundle, load_mano_pickle, write_geometry

CODE = "bc0ea4e02d7ed5803837c217325ba3f4b3b1528593f3be3043aed4bb8b76ae66"
NAMES = dict(oakink="OakInk", hocap="HOCap", showme="SHOWMe", dexhoi="DexHOI", astra="Astra")
RELEASE = "recon75-q0185"


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def check(ok, context):
    if not ok:
        raise ValueError(context)


def video(rgb, path, fps, n):
    if not path.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-n", "-framerate", str(fps), "-pattern_type", "glob",
                        "-i", str(rgb / "*.jpg"), "-an", "-c:v", "libx264", "-threads", "3",
                        "-preset", "veryfast", "-g", str(fps), "-crf", "18", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(path)], check=True)
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=nb_frames,width,height,r_frame_rate", "-of", "json", str(path)]))["streams"][0]
    check(int(info["nb_frames"]) == n and info["r_frame_rate"] == f"{fps}/1", path)
    return info["width"], info["height"]


def scores(row):
    keys = dict(addAligned="add_aligned", objectAmodalIou="object_amodal",
                handAmodalIou="hand_amodal", cdH="cd_h", objRel="obj_rel",
                wristTranslation="wrist_pose_translation", wristRotation="wrist_pose_rotation")
    metrics = {name: {field: float(row[k]) for field, suffix in
                      (("mean", "_mean_"), ("scoredMean", "_scored_mean_"))
                      for k in row if k.startswith(key + suffix)} for name, key in keys.items()}
    fields = [
        ("Score", "/ 250", "score"), ("WA-MPJPE", "mm", "wa_mpjpe_scored_mean_mm"),
        ("Object CD", "cm²", "agile_object_cd_mean_cm2"), ("Scale consistency", "log", "scales_consistency_error"),
        ("Relative size", "log", "scales_size_error"), ("IV", "cm³", "iv_mean_cm3"),
        ("PD", "mm", "pd_mean_mm"), ("CA", "", "ca_mean_accuracy"), ("Contact IoU", "", "contact_iou_mean_iou"),
        ("Object T acc.", "mm/s²", "object_acc_error_translation_mean_mm_s2"),
        ("Object R acc.", "°/s²", "object_acc_error_rotation_mean_deg_s2"),
        ("Wrist T acc.", "mm/s²", "wrist_acc_error_translation_mean_mm_s2"),
        ("Wrist R acc.", "°/s²", "wrist_acc_error_rotation_mean_deg_s2"),
        ("Joint acc.", "mm/s²", "finger_acc_error_mean_mm_s2"),
    ]
    return metrics, [dict(label=label, unit=unit, value=float(row[k])) for label, unit, k in fields]


def convert(args, entry, row, faces):
    seq, dataset, n = (entry[k] for k in ("sequence_id", "dataset", "frame_count"))
    src = args.dataset / "train" / seq
    ref = src / "groundtruth"
    result = args.query / "results/train" / seq
    out = args.assets / seq
    out.mkdir(parents=True, exist_ok=True)
    fps = 10 if dataset == "showme" else 30
    ids = list(range(n))
    check(int(row["frame_count"]) == n and row["score_valid"] == "True"
          and [int(x) for x in read(src / "input/bundle_manifest.json")["timeline"]["frame_ids"]] == ids
          and [int(x.stem) for x in sorted((src / "rgb").glob("*.jpg"))] == ids, seq)
    for name in ["scene", "hand_results", "object_results"]:
        with np.load(result / (name + ".npz")) as a:
            check(a["frame_indices"].tolist() == ids, seq)
    width, height = video(src / "rgb", out / "input-rgb.mp4", fps, n)
    side = read(ref / "manifest.json")["hand"]["side"]
    pred = export_bundle(result, args.mano, out / "q0185", side)
    check(all(pred["hand"]["valid"]) and all(pred["object"]["valid"]), seq)
    with np.load(ref / "annotations.npz") as a:
        check(a["frame_indices"].tolist() == ids and np.all(a["image_size"] == [height, width])
              and np.allclose(a["intrinsics"], a["intrinsics"][0]), seq)
        valid = a["hand_valid"].astype(bool)
        vertices = a["hand_vertices_camera"].astype("<f4")
        vertices[~valid] = 0
        poses = a["camera_from_object"].astype("<f4")
        poses[~a["object_valid"].astype(bool)] = np.eye(4)
        check(np.isfinite(vertices).all() and np.isfinite(poses).all(), seq)
        topology = a["hand_faces"] if "hand_faces" in a else faces
        gt = write_geometry(ref, out / "reference", np.arange(n), a["intrinsics"][0],
                            vertices, topology.astype("<u2"), valid, poses, a["object_valid"].astype(bool))
    for key, meta in [("reference", gt), ("q0185", pred)]:
        meta.update(imageWidth=width, imageHeight=height)
        save(out / key / "reconstruction.json", meta)
    prefix = f"experiments/{RELEASE}/{seq}"
    model = baseline(prefix, "q0185", "Astra 75 · q0185", "#ff945c")
    model["metrics"], columns = scores(row)
    model["nativeMetrics"] = dict(label="q0185 training diagnostics", frameCount=n, columns=columns,
                                  note="The score uses all 20 components. Acceleration columns show errors.")
    pseudo = dataset == "astra"
    truth = baseline(prefix, "reference", "Astra pseudo-GT" if pseudo else "Ground truth", "#2ce4da")
    truth.update(metricStatus="not-evaluated", metricNote="Reference geometry")
    return dict(schemaVersion=2, id=f"recon75--{seq}", label=seq, dataset=NAMES[dataset],
                split="train", fps=fps, frameCount=n, objectName=NAMES[dataset],
                description="Compare the frozen q0185 training prediction with " +
                ("Astra pseudo-GT." if pseudo else "the dataset annotations."),
                defaultBaseline="q0185", baselines=[model, truth], metricLabel="Training · q0185",
                metricNote=f"Reference hand available on {valid.sum()} of {n} frames. CD-H uses {row['cd_h_count']} frames.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("query", "dataset", "mano", "assets", "configs"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = args.query / "results/train"
    response, summary = read(args.query / "response.json"), read(result / "summary.json")
    check(response["query"] == 185 and response["status"] == "complete" and response["code_sha256"] == CODE
          and summary["score"] == response["score"] == 168.37956625261774 and summary["split"] == "train"
          and summary["frame_count"] == 13087 and not read(result / "failures.json"), "Checkpoint mismatch")
    mano = args.mano / "MANO_RIGHT.pkl"
    check(hashlib.sha256(mano.read_bytes()).hexdigest() == summary["evaluator"]["mano_model_files"][mano.name], mano)
    faces = load_mano_pickle(mano)["f"]
    entries = read(args.dataset / "manifest.json")["sequences"]
    with (result / "per_sequence.csv").open() as f:
        records = list(csv.DictReader(f))
    rows = {r["sequence_id"]: r for r in records}
    check(len(rows) == len(entries) == len(records) == 75 and set(rows) == {e["sequence_id"] for e in entries}
          and set(rows) == set(summary["sequence_ids"]) and sum(e["frame_count"] for e in entries) == 13087
          and abs(statistics.mean(float(r["score"]) for r in records) - summary["score"]) < 1e-8, "Coverage mismatch")
    args.configs.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        payload = convert(args, entry, rows[entry["sequence_id"]], faces)
        payload["codeSha256"] = CODE
        save(args.configs / (payload["id"] + ".json"), payload)


if __name__ == "__main__":
    main()
