from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_choir import export_sequence, fit_object_pose, source_frames, write_json


class ChoirExportTest(unittest.TestCase):
    def test_crop_and_mano_interval_preserve_original_frames_and_left_hand(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video_id = "dexycb-example"
            sequence = root / "output" / video_id
            mano = sequence / "stage1/hand/mano_params"
            mano.mkdir(parents=True)
            # RGB crop retains source frames 1..4; MANO selects crop frames 1..2.
            for i in [1, 2]:
                write_json(mano / f"{i}.json", {})
            write_json(sequence / "inputs/frame_mapping.json", {
                "output_frame_to_input_frame": [1, 2, 3, 4],
            })
            write_json(sequence / "inputs/intrinsics.json", {
                "intrinsics": [[1200, 0, 960], [0, 900, 540], [0, 0, 1]],
            })
            rgb = sequence / "inputs/frames/rgb/0.png"
            rgb.parent.mkdir(parents=True)
            Image.new("RGB", (1920, 1080)).save(rgb)
            write_json(sequence / "stage3/diagnostics/sampling_policy.json", {"num_total_frames": 2})
            write_json(root / "status" / f"{video_id}.hand.json", {
                "selected_hand_side": "left",
                "candidates": {"left": {"mano_params": str(mano)}},
            })
            obj = trimesh.creation.icosphere(subdivisions=0, radius=0.04)
            obj.vertices += [0, 0, 0.8]
            hand = trimesh.creation.icosphere(subdivisions=0, radius=0.02)
            hand.vertices += [-0.1, 0.05, 0.7]
            for i in range(2):
                for kind, suffix, mesh in [("hand", "hand", hand), ("object", "mesh", obj)]:
                    posed = mesh.copy()
                    posed.vertices += [0.01 * i, 0, 0]
                    path = sequence / f"stage3/final/optimized_meshes/{kind}/{i:04d}_{suffix}.ply"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    posed.export(path)
            record = {
                "video_id": video_id, "sequence_id": "example", "frame_count": 6,
                "input_frame_to_source_frame": list(range(6)), "width": 640, "height": 480,
                "runtime_inputs": ["RGB", "first-frame GT object mask"],
                "first_mask_sha256": "test", "GT_camera_pose_mesh_loaded": False,
            }
            out = root / "export"
            summary = export_sequence(record, root, out, "manifest-test")
            metadata = json.loads((out / "reconstruction.json").read_text())
            self.assertEqual(summary["outputToSourceFrame"], [2, 3])
            self.assertEqual(metadata["sourceFrameIndices"], list(range(6)))
            self.assertEqual(metadata["hand"]["valid"], [False, False, True, True, False, False])
            self.assertEqual(metadata["object"]["valid"], metadata["hand"]["valid"])
            np.testing.assert_allclose(metadata["intrinsics"], [[400, 0, 320], [0, 400, 240], [0, 0, 1]])
            vertices = np.fromfile(out / "hand-vertices.bin", dtype="<f4").reshape(6, -1, 3)
            # Read the producer's left-hand PLY directly; never mirror it again.
            np.testing.assert_allclose(vertices[2], hand.vertices, atol=1e-7)
            np.testing.assert_array_equal(vertices[[0, 1, 4, 5]], 0)
            canonical = np.fromfile(out / "object-vertices.bin", dtype="<f4").reshape(-1, 3)
            poses = np.fromfile(out / "object-poses.bin", dtype="<f4").reshape(6, 4, 4)
            for output_frame, source_frame in enumerate([2, 3]):
                actual = trimesh.transform_points(canonical, poses[source_frame])
                np.testing.assert_allclose(actual, obj.vertices + [0.01 * output_frame, 0, 0], atol=1e-7)

            # Sample original frame IDs, not positions in the cropped prediction.
            sampled = root / "stride3"
            coverage = export_sequence(record, root, sampled, "manifest-test", source_stride=3)
            metadata = json.loads((sampled / "reconstruction.json").read_text())
            self.assertEqual(metadata["sourceFrameIndices"], [0, 3])
            self.assertEqual(coverage["outputToSourceFrame"], [3])
            self.assertEqual(metadata["hand"]["valid"], [False, True])
            vertices = np.fromfile(sampled / "hand-vertices.bin", dtype="<f4").reshape(2, -1, 3)
            np.testing.assert_allclose(vertices[1], hand.vertices + [0.01, 0, 0], atol=1e-7)

    def test_non_affine_object_deformation_is_rejected(self):
        vertices = trimesh.creation.icosphere(subdivisions=0).vertices
        target = vertices.copy()
        target[0] += [0.1, 0.2, 0.3]
        with self.assertRaisesRegex(ValueError, "not affine"):
            fit_object_pose(vertices, target)

    def test_out_of_range_crop_mapping_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            sequence = Path(directory)
            write_json(sequence / "inputs/frame_mapping.json", {"output_frame_to_input_frame": [0, 5]})
            with self.assertRaisesRegex(ValueError, "exceeds the input timeline"):
                source_frames({"frame_count": 3, "input_frame_to_source_frame": [0, 1, 2]}, sequence, sequence)


if __name__ == "__main__":
    unittest.main()
