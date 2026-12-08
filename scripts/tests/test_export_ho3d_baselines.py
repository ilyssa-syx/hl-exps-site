from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_choir import read_json, write_json
from export_ho3d_baselines import export_agile, sampled_indices


class Ho3dBaselineTest(unittest.TestCase):
    def test_agile_saved_stride5_is_not_downsampled_again_and_scale_is_not_reapplied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "bundle"
            bundle.mkdir()
            mesh = trimesh.creation.box(extents=[0.1, 0.2, 0.3])
            mesh.export(bundle / "object.glb")
            hand = np.arange(2 * 4 * 3, dtype="<f4").reshape(2, 1, 4, 3) / 100
            poses = np.tile(np.eye(4), (2, 1, 1))
            poses[:, 2, 3] = [0.7, 0.9]
            np.savez(bundle / "geometry.npz", mano_verts=hand,
                     mano_faces=[[0, 1, 2], [1, 2, 3]],
                     object_poses_in_cam=poses, intrinsic=np.eye(3))
            write_json(bundle / "result.json", {
                "coordinates": "opencv-camera-metres", "object_scale_baked": True,
                "optimized_object_scale": [2.0], "image_size": [480, 640],
                "frames": [{"frame_id": frame, "valid_hand": True, "valid_object": True}
                           for frame in [0, 10]],
            })
            output = root / "export"
            coverage = export_agile(bundle, output,
                                    {"frame_count": 11, "width": 640, "height": 480, "sequence_id": "test"},
                                    {"archive_sha256": "verified"})
            metadata = read_json(output / "reconstruction.json")
            self.assertEqual(metadata["sourceFrameIndices"], [0, 5, 10])
            self.assertEqual(metadata["hand"]["valid"], [True, False, True])
            self.assertEqual(coverage["predictionFrameCount"], 2)
            exported = np.fromfile(output / "hand-vertices.bin", dtype="<f4").reshape(3, 4, 3)
            np.testing.assert_array_equal(exported[[0, 2]], hand[:, 0])
            obj = np.fromfile(output / "object-vertices.bin", dtype="<f4").reshape(-1, 3)
            np.testing.assert_allclose(np.ptp(obj, axis=0), [0.1, 0.2, 0.3])
            saved_poses = np.fromfile(output / "object-poses.bin", dtype="<f4").reshape(3, 4, 4)
            np.testing.assert_allclose(saved_poses[[0, 2]], poses)

    def test_frame_ids_must_match_original_stride5_timeline(self):
        for ids in [[0, 5, 5], [5, 0], [1, 6], [0, 15]]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                sampled_indices(ids, [0, 5, 10])


if __name__ == "__main__":
    unittest.main()
