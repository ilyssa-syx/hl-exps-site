"""Export the released 4D-HOF second pass for the 18 HO3D report pages."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import pickle
import sys

import numpy as np
from PIL import Image
import torch

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(output, scene, frames, pred, mano, init, prediction_hash):
    def asset(name):
        with (init / scene / name).open("rb") as f:
            return pickle.load(f)

    mesh = asset("mesh.pkl")["mesh"]
    camera = asset("intrinsics.pkl")["intrinsics"][frames]
    if not np.allclose(camera, camera[0]) or not np.isfinite(camera).all():
        raise ValueError(f"Expected fixed intrinsics for {scene}")
    # Released intrinsics are normalized by the original HO3D RGB width/height.
    k = np.diag([640, 480, 1]) @ camera[0]

    def tensor(key):
        return torch.as_tensor(pred["pred_" + key][frames]).float()

    with torch.no_grad():
        hand = mano(global_orient=tensor("global_orient"), hand_pose=tensor("hand_pose"),
                    betas=tensor("betas"), pose2rot=False)
    vertices = hand.vertices.numpy() + pred["pred_hand_trans"][frames]
    poses = np.tile(np.eye(4), (len(frames), 1, 1))
    poses[:, :3, :3] = pred["pred_obj_rot"][frames]
    poses[:, :3, 3] = pred["pred_obj_trans"][frames]
    output.mkdir(parents=True)

    def buffer(name, array, dtype="<f4"):
        data = np.asarray(array, dtype=dtype)
        if not np.isfinite(data).all():
            raise ValueError(f"Nonfinite {scene}/{name}")
        data.tofile(output / name)
        return name

    def surface(name, points, faces):
        count = points.shape[-2]
        if faces.min() < 0 or faces.max() >= min(count, 65536):
            raise ValueError(f"Invalid {name} indices for {scene}")
        return {"vertices": buffer(f"{name}-vertices.bin", points),
                "faces": buffer(f"{name}-faces.bin", faces, "<u2"),
                "vertexCount": count, "faceCount": len(faces), "valid": [True] * len(frames)}

    obj = surface("object", mesh.vertices, mesh.faces)
    obj["poses"] = buffer("object-poses.bin", poses)
    if mesh.visual.uv.shape != (len(mesh.vertices), 2):
        raise ValueError(f"Invalid UVs for {scene}")
    image = mesh.visual.material.baseColorTexture.convert("RGB")
    image.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    image.save(output / "object.webp", quality=92)
    obj["texture"] = {"uv": buffer("object-uv.bin", mesh.visual.uv), "image": "object.webp"}
    meta = {"schemaVersion": 1, "coordinateConvention": "opencv-camera-x-right-y-down-z-forward-meters",
            "frameCount": len(frames), "sourceFrameIndices": frames,
            "imageWidth": 640, "imageHeight": 480, "intrinsics": k.tolist(),
            "hand": surface("hand", vertices, mano.faces), "object": obj,
            "provenance": {"method": "4D-HOF", "sequenceId": scene, "sourceStride": 5,
                           "pass": 2, "predictionSha256": prediction_hash,
                           "meshSha256": digest(init / scene / "mesh.pkl")}}
    (output / "reconstruction.json").write_text(json.dumps(meta, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("assets", type=Path, help="Released _DATA directory with mano and ho3dv3_init")
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    run, release = args.run.resolve(), args.release
    if not release or Path(release).name != release or release in {".", ".."}:
        raise ValueError("Expected one fresh release name")
    target = ROOT / "r2_assets/experiments" / release
    if target.exists():
        raise FileExistsError(target)
    sys.path.insert(0, str(run / "codebase"))
    from hof.evaluation.ho3d import create_mano, load_predictions
    mano = create_mano(args.assets / "mano")
    counts = read(run / "inputs/counts.json")
    predictions = read(run / "predictions/run_manifest.json")
    scores = run / "metrics/per_sequence.csv"
    with scores.open() as f:
        rows = list(csv.DictReader(f))
    if (predictions["status"] != "complete" or read(run / "metrics/failures.json")
            or len(rows) != 18 or {r["sequence"] for r in rows} != set(counts)
            or sum(int(r["frames"]) for r in rows) != 3183):
        raise ValueError("Incomplete official release")
    spec = {"release": release, "evaluation": run.name, "scoresSha256": digest(scores),
            "evaluator": read(run / "eval_run.json")["evaluator_id"], "sequences": {}}
    for row in rows:
        scene = row["sequence"]
        _, length, scored, obj = counts[scene]
        frames = list(range(0, length, 5))
        page = read(ROOT / f"configs/HO3D_REPORT_STRIDE5_TEST/examples/ho3d-report-stride5--{scene}.json")
        key = f"chunk_128/re_1/{scene}.pkl"
        path = run / "predictions" / key
        sha = digest(path)
        if (page["frameCount"] != len(frames) or page["objectName"] != obj
                or scored != int(row["frames"]) or sha != predictions["sha256"][key]):
            raise ValueError(f"Input mismatch for {scene}")
        geometry(target / scene, scene, frames, load_predictions(path, length), mano,
                 args.assets / "ho3dv3_init", sha)
        spec["sequences"][scene] = {
            "frameCount": len(frames), "evaluatedFrames": scored, "predictionSha256": sha,
            "values": {"MPJPE_mm": float(row["mpjpe_mm"]), "CD_cm2": float(row["cd"]),
                       "CD_h_cm2": float(row["cd_hand"]), "F5_percent": 100 * float(row["f5"]),
                       "F10_percent": 100 * float(row["f10"]), "CA": float(row["contact_accuracy"]),
                       "IV_cm3": float(row["intersection_volume_cm3"])}}
        print(scene, len(frames), scored, flush=True)
    (ROOT / "configs/4dhof-ho3d.json").write_text(json.dumps(spec, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
