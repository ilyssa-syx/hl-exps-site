#!/usr/bin/env python3
"""Add a CHOIR report20 run to the existing DexYCB report comparison pages.

Requires Python 3.10+, numpy and trimesh. Reads final camera-space PLY meshes,
not MANO models or dataset ground truth. Generated assets stay outside Git.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import trimesh


ROOT = Path(__file__).resolve().parents[1]
BASELINE_ID = "choir"
DEFAULT_RELEASE = "20261206-choir-dexycb-report20-v1"
MESH_TOLERANCE = 1e-5  # metres; reject a pose fit that changes the final mesh
NATIVE_COLUMNS = (
    ("mIoU", "Object mask IoU", "%"),
    ("Pen. Ratio", "Penetration ratio", "ratio"),
    ("H-O Dist.", "Hand–object distance", "cm"),
    ("Acc_h", "Hand acceleration", "cm/frame^2"),
    ("Acc_o", "Object acceleration", "cm/frame^2"),
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        value, indent=None if compact else 2, allow_nan=False,
        separators=(",", ":") if compact else None,
    ) + "\n", encoding="utf-8")


def source_frames(record: dict, sequence: Path, mano_directory: Path) -> list[int]:
    """Compose raw-input, RGB-crop and selected MANO-interval mappings."""
    mapping = read_json(sequence / "inputs/frame_mapping.json")
    input_to_source = record["input_frame_to_source_frame"]
    if input_to_source != list(range(record["frame_count"])):
        raise ValueError("expected the complete original report timeline")
    retained = mapping["output_frame_to_input_frame"]
    if retained != sorted(set(retained)) or not retained:
        raise ValueError("invalid RGB crop mapping")
    if retained[0] < 0 or retained[-1] >= len(input_to_source):
        raise ValueError("RGB crop mapping exceeds the input timeline")
    if not mano_directory.is_dir():
        raise FileNotFoundError("selected MANO parameter directory is missing")
    indices = sorted(int(p.stem) for p in mano_directory.glob("[0-9]*.json"))
    if not indices or indices != list(range(indices[0], indices[-1] + 1)):
        raise ValueError("selected MANO interval must be nonempty and contiguous")
    if indices[0] < 0 or indices[-1] >= len(retained):
        raise ValueError("selected MANO interval exceeds the RGB crop")
    return [input_to_source[retained[i]] for i in indices]


def intrinsics_for_source(sequence: Path, width: int, height: int) -> np.ndarray:
    """Undo CHOIR's full-image resize using the actual preprocessed PNG size."""
    from PIL import Image

    image = next((sequence / "inputs/frames/rgb").glob("*.png"))
    with Image.open(image) as rgb:
        processed_width, processed_height = rgb.size
    intrinsics = np.asarray(read_json(sequence / "inputs/intrinsics.json")["intrinsics"], dtype=float)
    if intrinsics.shape != (3, 3) or not np.isfinite(intrinsics).all():
        raise ValueError("invalid predicted intrinsics")
    return np.diag([width / processed_width, height / processed_height, 1.0]) @ intrinsics


def load_mesh(path: Path) -> tuple[np.ndarray, np.ndarray]:
    mesh = trimesh.load(path, force="mesh", process=False)
    vertices = np.asarray(mesh.vertices, dtype="<f4")
    faces = np.asarray(mesh.faces)
    if vertices.ndim != 2 or vertices.shape[1] != 3 or not np.isfinite(vertices).all():
        raise ValueError(f"invalid vertices: {path}")
    if not len(faces) or faces.shape[1] != 3 or faces.min() < 0 or faces.max() >= len(vertices):
        raise ValueError(f"invalid triangle indices: {path}")
    if faces.max() > np.iinfo(np.uint16).max:
        raise ValueError(f"mesh exceeds the viewer's uint16 index limit: {path}")
    return vertices, faces.astype("<u2")


def fit_object_pose(vertices: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, float]:
    """Recover a compact affine pose from corresponding final PLY vertices.

    CHOIR's transform JSON uses different rotation conventions from its final
    mesh writer. Fitting the actual output vertices avoids depending on either
    convention. Every frame is checked against its original final PLY.
    """
    design = np.column_stack([vertices, np.ones(len(vertices))])
    coefficients, _, rank, _ = np.linalg.lstsq(design, target, rcond=None)
    if rank != 4:
        raise ValueError("object mesh does not define a full-rank affine frame")
    pose = np.eye(4, dtype="<f4")
    pose[:3, :] = coefficients.T
    error = float(np.abs(design @ pose[:3, :].T - target).max())
    if error > MESH_TOLERANCE:
        raise ValueError(f"object is not affine over time (max error {error:g} m)")
    return pose, error


def export_sequence(record: dict, run_root: Path, output: Path, manifest_digest: str,
                    source_stride: int = 1) -> dict:
    if source_stride < 1:
        raise ValueError("source stride must be positive")
    sequence = run_root / "output" / record["video_id"]
    status = read_json(run_root / "status" / f"{record['video_id']}.hand.json")
    side = status["selected_hand_side"]
    # Retain the producer's selected candidate, also when a run was relocated.
    mano_parts = Path(status["candidates"][side]["mano_params"]).parts
    mano_directory = sequence / Path(*mano_parts[mano_parts.index("stage1"):])
    frames = source_frames(record, sequence, mano_directory)
    policy = read_json(sequence / "stage3/diagnostics/sampling_policy.json")
    if policy["num_total_frames"] != len(frames):
        raise ValueError("sampling policy disagrees with the selected hand interval")
    mesh_root = sequence / "stage3/final/optimized_meshes"
    hand_paths = sorted((mesh_root / "hand").glob("*_hand.ply"))
    object_paths = sorted((mesh_root / "object").glob("*_mesh.ply"))
    expected = list(range(len(frames)))
    for paths in [hand_paths, object_paths]:
        if [int(p.stem.split("_")[0]) for p in paths] != expected:
            raise ValueError("final mesh IDs do not cover the complete selected interval")

    first_hand, hand_faces = load_mesh(hand_paths[0])
    first_object, object_faces = load_mesh(object_paths[0])
    object_vertices = (first_object - first_object.mean(axis=0)).astype("<f4")
    timeline = list(range(0, record["frame_count"], source_stride))
    positions = {source: index for index, source in enumerate(timeline)}
    selected = [(source, hand, obj) for source, hand, obj in zip(frames, hand_paths, object_paths)
                if source in positions]
    count = len(timeline)
    # Missing frames are finite placeholders, hidden by explicit validity masks.
    hand_vertices = np.zeros((count, len(first_hand), 3), dtype="<f4")
    object_poses = np.tile(np.eye(4, dtype="<f4"), (count, 1, 1))
    valid = np.zeros(count, dtype=bool)
    max_error = 0.0
    for source, hand_path, object_path in selected:
        position = positions[source]
        hand, faces_h = load_mesh(hand_path)
        obj, faces_o = load_mesh(object_path)
        if hand.shape != first_hand.shape or obj.shape != first_object.shape:
            raise ValueError("final mesh vertex counts change across frames")
        if not np.array_equal(faces_h, hand_faces) or not np.array_equal(faces_o, object_faces):
            raise ValueError("final mesh topology changes across frames")
        hand_vertices[position] = hand
        pose, error = fit_object_pose(object_vertices, obj)
        object_poses[position] = pose
        max_error = max(max_error, error)
        valid[position] = True

    output.mkdir(parents=True, exist_ok=True)
    arrays = {
        "hand-vertices.bin": hand_vertices,
        "hand-faces.bin": hand_faces,
        "object-vertices.bin": object_vertices,
        "object-faces.bin": object_faces,
        "object-poses.bin": object_poses,
    }
    for filename, array in arrays.items():
        (output / filename).write_bytes(array.tobytes(order="C"))
    coverage = {
        "sourceFrameCount": count, "predictionFrameCount": len(selected),
        "missingFrameCount": count - len(selected),
        "outputToSourceFrame": [source for source, _, _ in selected],
        "handSide": side, "maxObjectVertexErrorMeters": max_error,
    }
    metadata = {
        "schemaVersion": 1,
        "coordinateConvention": "opencv-camera-x-right-y-down-z-forward-meters",
        "frameCount": count, "sourceFrameIndices": timeline,
        "imageWidth": record["width"], "imageHeight": record["height"],
        "intrinsics": intrinsics_for_source(sequence, record["width"], record["height"]).tolist(),
        "hand": {
            "vertices": "hand-vertices.bin", "faces": "hand-faces.bin",
            "vertexCount": len(first_hand), "faceCount": len(hand_faces),
            "valid": valid.tolist(),
        },
        "object": {
            "vertices": "object-vertices.bin", "faces": "object-faces.bin",
            "poses": "object-poses.bin", "vertexCount": len(object_vertices),
            "faceCount": len(object_faces), "valid": valid.tolist(),
        },
        "provenance": {
            "method": "CHOIR", "sequenceId": record["sequence_id"],
            "run": run_root.name, "manifestSha256": manifest_digest,
            "inputs": record["runtime_inputs"],
            "firstMaskSha256": record["first_mask_sha256"],
            "gtCameraPoseMeshLoaded": record["GT_camera_pose_mesh_loaded"],
            "geometrySource": "stage3/final/optimized_meshes camera-space PLY",
            "missingFrames": "hidden; no extrapolation or repeated geometry",
        },
        "coverage": coverage,
    }
    write_json(output / "reconstruction.json", metadata, compact=True)
    write_json(output / "coverage.json", coverage)
    return coverage


def native_metrics(path: Path) -> dict:
    source = read_json(path)
    columns = []
    for key, label, unit in NATIVE_COLUMNS:
        value = source["metrics"][key]
        if not isinstance(value, (int, float)) or not np.isfinite(value):
            raise ValueError(f"invalid native metric {key}: {path}")
        if source["units"][key] != unit:
            raise ValueError(f"unexpected native metric unit for {key}: {path}")
        columns.append({"label": label, "unit": unit, "value": value})
    return {
        "label": "CHOIR in-the-wild metrics", "frameCount": source["num_frames"],
        "columns": columns,
        "note": "CHOIR's native protocol, separate from evaluation v12. Object mask IoU uses predicted amodal masks, not GT silhouettes. Distance and penetration use interaction frames; acceleration uses the reconstructed timeline.",
        "provenance": source.get("provenance", {}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, help="Override the run_root recorded in the manifest")
    parser.add_argument("--asset-root", type=Path, default=ROOT / "r2_assets")
    parser.add_argument("--config-dir", type=Path, default=ROOT / "configs/DEXYCB_REPORT_TEST/examples")
    parser.add_argument("--release", default=DEFAULT_RELEASE)
    args = parser.parse_args()
    if not args.release or Path(args.release).name != args.release or args.release in {".", ".."}:
        parser.error("--release must be a single directory name")
    manifest = read_json(args.manifest)
    records = manifest["sequences"]
    ids = [r["sequence_id"] for r in records]
    if len(ids) != 20 or len(set(ids)) != 20:
        raise ValueError("expected exactly 20 unique CHOIR report sequences")
    configs = {p.stem: p for p in args.config_dir.glob("*.json")}
    if set(configs) != {f"dexycb-report--{s}" for s in ids}:
        raise ValueError("CHOIR selection differs from the site's DexYCB report selection")
    run_root = (args.run_root or Path(manifest["run_root"])).resolve()
    digest = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    pending, summaries = [], []
    for record in records:
        sequence_id = record["sequence_id"]
        config_path = configs[f"dexycb-report--{sequence_id}"]
        config = read_json(config_path)
        if (config["frameCount"], config["fps"]) != (record["frame_count"], record["fps"]):
            raise ValueError(f"source timeline differs from the site: {sequence_id}")
        relative = Path("experiments") / args.release / sequence_id / "choir/reconstruction"
        output = args.asset_root / relative
        coverage = export_sequence(record, run_root, output, digest)
        metrics = native_metrics(run_root / "metrics/in_the_wild" / f"{record['video_id']}.json")
        if metrics["frameCount"] != coverage["predictionFrameCount"]:
            raise ValueError("native metrics cover a different prediction timeline")
        write_json(output.parent / "native-metrics.json", metrics)
        reconstruction = (relative / "reconstruction.json").as_posix()
        baseline = {
            "id": BASELINE_ID, "label": "CHOIR", "color": "#f97316",
            "metricStatus": "not-evaluated", "metricNote": "CHOIR has not been evaluated with the site's evaluation-v12 scorer.",
            "nativeMetrics": metrics,
            "coverageNote": f"CHOIR: {coverage['predictionFrameCount']}/{coverage['sourceFrameCount']} source frames reconstructed. Missing frames show no CHOIR overlay. Input: RGB + first-frame GT object mask.",
            "views": {
                "overlay2d": {"rgb": config["baselines"][0]["views"]["overlay2d"]["rgb"], "reconstruction": reconstruction},
                "scene3d": {"reconstruction": reconstruction},
            },
        }
        config["baselines"] = [b for b in config["baselines"] if b["id"] != BASELINE_ID] + [baseline]
        config["description"] = "DexYCB report test sequence comparing D1–D3 RGB-only repeats, E1–E3 train-GT-assisted RGB-only repeats, and CHOIR (RGB + first-frame GT object mask)."
        pending.append((config_path, config))
        summaries.append({"sequenceId": sequence_id, **coverage})
        print(f"{sequence_id}: {coverage['predictionFrameCount']}/{coverage['sourceFrameCount']} frames; object vertex error {coverage['maxObjectVertexErrorMeters']:.2g} m", flush=True)
    # Do not change any page configs until all 20 exports have passed validation.
    for path, config in pending:
        write_json(path, config)
    write_json(args.asset_root / "experiments" / args.release / "export-summary.json", {
        "release": args.release, "manifestSha256": digest, "sequences": summaries,
        "sourceFrameCount": sum(s["sourceFrameCount"] for s in summaries),
        "predictionFrameCount": sum(s["predictionFrameCount"] for s in summaries),
    })
    print(f"Added CHOIR to {len(pending)} report pages; assets: {args.asset_root / 'experiments' / args.release}")


if __name__ == "__main__":
    main()
