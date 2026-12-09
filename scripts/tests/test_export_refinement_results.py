from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export_refinement_results import matched_configs, sequence_metrics


class RefinementImportTest(unittest.TestCase):
    def test_missing_prediction_cannot_be_silently_imported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configs, predictions = root / "configs", root / "predictions"
            configs.mkdir()
            predictions.mkdir()
            (configs / "report--A.json").write_text("{}")
            (configs / "report--B.json").write_text("{}")
            (predictions / "A").mkdir()
            with self.assertRaises(ValueError):
                matched_configs(configs, "report--", predictions, {"A": {}, "B": {}}, 2)
            (predictions / "B").mkdir()
            (predictions / ".A.runtime-input-leftover").mkdir()
            self.assertEqual(len(matched_configs(
                configs, "report--", predictions, {"A": {}, "B": {}}, 2)), 2)

    def test_unavailable_rotation_is_omitted_and_metric_units_are_preserved(self):
        row = {"wrist_pose_rotation_count": "0"}
        for prefix, unit in [("add_aligned", "cm"), ("object_amodal", "iou"),
                             ("hand_amodal", "iou"), ("cd_h", "cm"),
                             ("obj_rel", "cm"), ("wrist_pose_translation", "mm")]:
            row[f"{prefix}_count"] = "12"
            for stat in ["mean", "median", "scored_mean"]:
                row[f"{prefix}_{stat}_{unit}"] = "3.25"
        metrics = sequence_metrics(row)
        self.assertNotIn("wristRotation", metrics)
        self.assertEqual(metrics["wristTranslation"]["mean"], 3.25)
        self.assertEqual(metrics["cdH"]["scoredMean"], 3.25)


if __name__ == "__main__":
    unittest.main()
