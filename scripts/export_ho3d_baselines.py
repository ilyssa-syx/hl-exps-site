#!/usr/bin/env python3
"""Import completed CHOIR and portable AGILE results on the HO3D stride-5 pages.

Requires numpy, trimesh and Pillow. AGILE input is a directory containing
SCENE/bundle/{result.json,geometry.npz,object.glb}, extracted from accepted runs.
No training code, MANO model or evaluation ground truth is required.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import trimesh

from export_choir import ROOT, export_sequence, read_json, write_json

STRIDE = 5
DEFAULT_RELEASE = "20261208-ho3d-choir-agile-stride5-v1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sampled_indices(frame_ids, timeline):
    ids = [int(frame) for frame in frame_ids]
    if ids != sorted(set(ids)) or not set(ids) <= set(timeline):
        raise ValueError("prediction frame IDs must be unique, ordered stride-5 source IDs")
    lookup = {frame: index for index, frame in enumerate(timeline)}
    return np.asarray([lookup[frame] for frame in ids], dtype=int)


def export_agile(bundle, output, record, completion):
    manifest = read_json(bundle / "result.json")
    if manifest["coordinates"] != "opencv-camera-metres" or manifest["object_scale_baked"] is not True:
        raise ValueError("AGILE bundle must use camera coordinates with object scale baked once")
    timeline = list(range(0, record["frame_count"], STRIDE))
    frames = manifest["frames"]
    ids = [frame["frame_id"] for frame in frames]
    positions = sampled_indices(ids, timeline)
    geometry = np.load(bundle / "geometry.npz", allow_pickle=False)
    hand = np.asarray(geometry["mano_verts"], dtype="<f4")
    if hand.ndim == 4 and hand.shape[1] == 1:
        hand = hand[:, 0]
    if hand.ndim != 3 or hand.shape[0] != len(frames) or hand.shape[2] != 3:
        raise ValueError("expected one camera-space hand per AGILE frame")
    faces_h = np.asarray(geometry["mano_faces"])
    poses = np.asarray(geometry["object_poses_in_cam"], dtype="<f4")
    if poses.shape != (len(frames), 4, 4):
        raise ValueError("AGILE object pose count differs from frame IDs")
    obj = trimesh.load(bundle / "object.glb", force="mesh", process=False)
    verts_o = np.asarray(obj.vertices, dtype="<f4")
    faces_o = np.asarray(obj.faces)
    for vertices, faces in [(hand[0], faces_h), (verts_o, faces_o)]:
        if not np.isfinite(vertices).all() or faces.ndim != 2 or faces.shape[1] != 3:
            raise ValueError("invalid mesh")
        if faces.min() < 0 or faces.max() >= len(vertices) or faces.max() > 65535:
            raise ValueError("mesh exceeds viewer index limits")
    valid_h = np.asarray([f["valid_hand"] for f in frames], bool) & np.isfinite(hand).all(axis=(1, 2))
    valid_o = np.asarray([f["valid_object"] for f in frames], bool) & np.isfinite(poses).all(axis=(1, 2))
    if not valid_h.all() or not valid_o.all():
        raise ValueError("completed AGILE bundle contains invalid geometry")
    dense_hand = np.zeros((len(timeline), hand.shape[1], 3), dtype="<f4")
    dense_poses = np.tile(np.eye(4, dtype="<f4"), (len(timeline), 1, 1))
    dense_hand[positions] = hand
    dense_poses[positions] = poses
    valid = np.zeros(len(timeline), bool)
    valid[positions] = True
    intrinsic = np.asarray(geometry["intrinsic"])
    if intrinsic.shape != (3, 3) or not np.isfinite(intrinsic).all():
        raise ValueError("invalid AGILE camera intrinsics")
    if manifest["image_size"] != [record["height"], record["width"]]:
        raise ValueError("AGILE image dimensions differ from site RGB")
    output.mkdir(parents=True, exist_ok=True)
    for filename, values in {
        "hand-vertices.bin": dense_hand, "hand-faces.bin": faces_h.astype("<u2"),
        "object-vertices.bin": verts_o, "object-faces.bin": faces_o.astype("<u2"),
        "object-poses.bin": dense_poses,
    }.items():
        (output / filename).write_bytes(values.tobytes())
    object_meta = {"vertices": "object-vertices.bin", "faces": "object-faces.bin",
                   "poses": "object-poses.bin", "vertexCount": len(verts_o),
                   "faceCount": len(faces_o), "valid": valid.tolist()}
    # GLB UVs use bottom-left origin; the viewer loads the exported PNG with flipY.
    visual = obj.visual
    if getattr(visual, "uv", None) is not None:
        material = visual.material
        texture = getattr(material, "baseColorTexture", None)
        if texture is None:
            texture = getattr(material, "image", None)
        if texture is not None:
            uv = np.asarray(visual.uv, dtype="<f4")
            if uv.shape != (len(verts_o), 2) or not np.isfinite(uv).all():
                raise ValueError("invalid object texture UVs")
            (output / "object-uv.bin").write_bytes(uv.tobytes())
            texture.save(output / "object-texture.png")
            object_meta["texture"] = {"uv": "object-uv.bin", "image": "object-texture.png"}
    coverage = {"sourceFrameCount": len(timeline), "predictionFrameCount": len(ids),
                "missingFrameCount": len(timeline) - len(ids), "outputToSourceFrame": ids}
    metadata = {
        "schemaVersion": 1, "coordinateConvention": "opencv-camera-x-right-y-down-z-forward-meters",
        "frameCount": len(timeline), "sourceFrameIndices": timeline,
        "imageWidth": record["width"], "imageHeight": record["height"],
        "intrinsics": intrinsic.tolist(),
        "hand": {"vertices": "hand-vertices.bin", "faces": "hand-faces.bin",
                 "vertexCount": hand.shape[1], "faceCount": len(faces_h), "valid": valid.tolist()},
        "object": object_meta, "coverage": coverage,
        "provenance": {"method": "AGILE", "sequenceId": record["sequence_id"],
                       "archiveSha256": completion["archive_sha256"],
                       "bundleManifestSha256": digest(bundle / "result.json"),
                       "geometrySha256": digest(bundle / "geometry.npz"),
                       "objectMeshSha256": digest(bundle / "object.glb"),
                       "objectScaleBaked": True, "sourceStride": STRIDE},
    }
    write_json(output / "reconstruction.json", metadata, compact=True)
    write_json(output / "coverage.json", coverage)
    return coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--choir-manifest", type=Path, required=True)
    parser.add_argument("--agile-batch", type=Path, required=True)
    parser.add_argument("--agile-results", type=Path, required=True)
    parser.add_argument("--config-dir", type=Path, default=ROOT / "configs/HO3D_REPORT_STRIDE5_TEST/examples")
    parser.add_argument("--asset-root", type=Path, default=ROOT / "r2_assets")
    parser.add_argument("--release", default=DEFAULT_RELEASE)
    args = parser.parse_args()
    if not args.release or Path(args.release).name != args.release or args.release in {".", ".."}:
        parser.error("release must be a single directory name")
    manifest = read_json(args.choir_manifest)
    run_root = Path(manifest["run_root"])
    records = manifest["sequences"]
    if len({r["sequence_id"] for r in records}) != 18 or len(records) != 18:
        raise ValueError("expected exactly 18 HO3D sequences")
    pending, summary = [], []
    for record in records:
        scene = record["sequence_id"]
        path = args.config_dir / f"ho3d-report-stride5--{scene}.json"
        config = read_json(path)
        expected = list(range(0, record["frame_count"], STRIDE))
        if config["frameCount"] != len(expected) or config["fps"] != 30:
            raise ValueError(f"site timeline differs: {scene}")
        status = read_json(run_root / "status" / f"{record['video_id']}.json")
        marker = args.agile_batch / f"{scene}-complete.json"
        for method, ready in [("choir", status["status"] == "reconstruction_complete"),
                              ("agile", marker.is_file())]:
            if not ready:
                continue
            relative = Path("experiments") / args.release / scene / method / "reconstruction"
            output = args.asset_root / relative
            if method == "choir":
                choir_record = {**record,
                                "runtime_inputs": manifest["input_contract"]["runtime_inputs"],
                                "GT_camera_pose_mesh_loaded": False}
                coverage = export_sequence(choir_record, run_root, output, digest(args.choir_manifest), STRIDE)
                inputs = "RGB + first-frame GT visible object mask"
            else:
                completion = read_json(marker)
                if completion.get("success") is not True or completion["scene"] != scene:
                    raise ValueError(f"AGILE completion marker is invalid: {scene}")
                coverage = export_agile(args.agile_results / scene / "bundle", output, record, completion)
                inputs = "AGILE prepared RGBD inputs"
            metadata = read_json(output / "reconstruction.json")
            if metadata["sourceFrameIndices"] != expected:
                raise ValueError(f"source frame alignment differs: {method}/{scene}")
            reconstruction = (relative / "reconstruction.json").as_posix()
            baseline = {
                "id": method, "label": method.upper(), "color": "#f97316" if method == "choir" else "#06b6d4",
                "metricStatus": "not-evaluated",
                "metricNote": f"{method.upper()} has not been evaluated with the site's report evaluator.",
                "coverageNote": f"{method.upper()}: {coverage['predictionFrameCount']}/{len(expected)} stride-5 frames. Input: {inputs}.",
                "views": {"overlay2d": {"rgb": config["baselines"][0]["views"]["overlay2d"]["rgb"],
                                        "reconstruction": reconstruction},
                          "scene3d": {"reconstruction": reconstruction}},
            }
            config["baselines"] = [b for b in config["baselines"] if b["id"] != method] + [baseline]
            summary.append({"method": method, "sequenceId": scene, **coverage})
            print(f"{method.upper()} {scene}: {coverage['predictionFrameCount']}/{len(expected)} frames", flush=True)
        methods = [b["label"] for b in config["baselines"] if b["id"] in {"choir", "agile"}]
        if methods:
            config["description"] = "HO3D report test sequence comparing A1–A3 and B1–B3 on stride-5 frames, with " + " and ".join(methods) + "."
        pending.append((path, config))
    # Validate all geometry and timeline mappings before changing any page.
    for path, config in pending:
        write_json(path, config)
    write_json(args.asset_root / "experiments" / args.release / "export-summary.json", {
        "release": args.release, "sourceStride": STRIDE, "sequences": summary,
    })


if __name__ == "__main__":
    main()
