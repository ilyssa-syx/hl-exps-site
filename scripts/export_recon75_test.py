"""Regenerate the two q0185 report layers from the evaluation archive."""
import argparse
import csv
import math
import json
from pathlib import Path

from export_fm import ROOT, export_dataset, read

DATASETS = {
    "dexycb": ("dexycb_report_first_frame_gt_amodal_v1", 20, 1456),
    "ho3d": ("ho3d_report_stride5_first_frame_gt_amodal_v1", 18, 3590),
}
SHA = "bc0ea4e02d7ed5803837c217325ba3f4b3b1528593f3be3043aed4bb8b76ae66"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("assets", type=Path)
    args = parser.parse_args()
    run = dict(id="astra75-fah-q0185", label="Astra 75 FAH · q0185 · 168.38/250",
               color="#c990ff", score=168.37956625261774, codeSha256=SHA)
    columns = [
        dict(key="wa_mpjpe_mean_mm", label="WA-MPJPE", unit="mm", direction="min", digits=2),
        dict(key="contact_iou_mean_iou", label="Contact IoU", unit="%", direction="max", scale=100, digits=2),
    ]
    reference = read(ROOT / "configs/astra-fm-val115.json")["runs"][0]
    for dataset, failed_count in (("dexycb", 4), ("ho3d", 1)):
        root = args.archive / "eval_runs" / f"astra-recon75-fah-250-14h-r1-q0185-{dataset}-test"
        failures = {row["sequence_id"] for row in read(root / "metrics/official/failures.json")}
        if len(failures) != failed_count:
            raise ValueError(f"Unexpected official failure count for {dataset}")
        run[dataset] = export_dataset(
            args.archive, root, args.assets, dataset, {"code_sha256": SHA}, {}, DATASETS,
            contact=True, registration_failures=failures,
        )
        with (root / "metrics/per_sequence.csv").open() as stream:
            for row in csv.DictReader(stream):
                values = run[dataset]["sequences"][row["sequence_id"]]["customValues"]
                for column in columns:
                    key = column["key"]
                    value = float(row[key])
                    if not math.isfinite(value):
                        raise ValueError(f"Invalid {key} in {dataset}")
                    values[key] = value
        if run[dataset]["rgbSha256"] != reference[dataset]["rgbSha256"]:
            raise ValueError(f"RGB mismatch on {dataset}")
    out = ROOT / "configs/astra75-q0185-test.json"
    out.write_text(json.dumps({"release": args.assets.name, "runs": [run], "extraColumns": columns}, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
