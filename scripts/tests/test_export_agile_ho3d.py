import copy
import hashlib
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_agile_ho3d import import_results
from export_choir import read_json, write_json


class DownloadImportTest(unittest.TestCase):
    def test_verified_import_preserves_other_layers_and_rejects_corruption_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "bundle"
            bundle.mkdir()
            trimesh.creation.box().export(bundle / "object.glb")
            np.savez(bundle / "geometry.npz", mano_verts=np.zeros((2, 4, 3)),
                     mano_faces=[[0, 1, 2]], intrinsic=np.eye(3),
                     object_poses_in_cam=np.tile(np.eye(4), (2, 1, 1)))
            write_json(bundle / "result.json", {
                "coordinates": "opencv-camera-metres", "object_scale_baked": True,
                "image_size": [480, 640], "frames": [
                    {"frame_id": i, "valid_hand": True, "valid_object": True} for i in [0, 5]]})
            records, originals = [], {}
            configs, results = root / "examples", root / "downloads"
            for index in range(18):
                scene = f"scene{index:02d}"
                records.append({"sequence_id": scene, "frame_count": 6, "width": 640, "height": 480})
                config = {"frameCount": 2, "fps": 30, "description": "Existing report.", "baselines": [
                    {"id": "adadex", "views": {"overlay2d": {"rgb": "original.mp4"}}},
                    {"id": "choir", "metrics": {"keep": 123}}]}
                if index % 2:
                    config["baselines"].append({"id": "agile", "label": "AGILE"})
                path = configs / f"ho3d-report-stride5--{scene}.json"
                write_json(path, config)
                originals[path] = copy.deepcopy(config)
                archive = results / scene / f"{scene}-full.tar.gz"
                archive.parent.mkdir(parents=True)
                with tarfile.open(archive, "w:gz") as out:
                    for name in ["result.json", "geometry.npz", "object.glb"]:
                        out.add(bundle / name, arcname=f"{scene}/bundle/{name}")
                write_json(archive.parent / "completion.json", {
                    "scene": scene, "success": True, "archive_bytes": archive.stat().st_size,
                    "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest()})
            manifest = root / "timeline.json"
            write_json(manifest, {"sequences": records})
            last_archive = results / "scene17/scene17-full.tar.gz"
            original_bytes = last_archive.read_bytes()
            last_archive.write_bytes(original_bytes + b"corruption")
            with self.assertRaisesRegex(ValueError, "checksum or size mismatch"):
                import_results(results, manifest, configs, root / "assets", "test")
            for path, original in originals.items():
                self.assertEqual(read_json(path), original)
            last_archive.write_bytes(original_bytes)
            import_results(results, manifest, configs, root / "assets", "test")
            for path, original in originals.items():
                updated = read_json(path)
                self.assertEqual([b for b in updated["baselines"] if b["id"] != "agile"],
                                 [b for b in original["baselines"] if b["id"] != "agile"])
                self.assertEqual(sum(b["id"] == "agile" for b in updated["baselines"]), 1)
                self.assertEqual(updated["baselines"][-1]["metricStatus"], "not-evaluated")


if __name__ == "__main__":
    unittest.main()
