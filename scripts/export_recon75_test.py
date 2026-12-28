"""Regenerate the Astra 75 report layers from the evaluation archive."""
import argparse
import csv
import math
import json
from pathlib import Path

from export_fm import ROOT, digest, export_dataset, read

DATASETS = {
    "dexycb": ("dexycb_report_first_frame_gt_amodal_v1", 20, 1456),
    "ho3d": ("ho3d_report_stride5_first_frame_gt_amodal_v1", 18, 3590),
}
SHA = "bc0ea4e02d7ed5803837c217325ba3f4b3b1528593f3be3043aed4bb8b76ae66"


def apply_b_rescore(root, result):
    # Keep the original geometry and Official rows. Only Custom was rescored.
    rescored = root.with_name(root.name.replace("-q0110-", "-unrectified-q0110-"))
    original, updated = [
        read(path / "inputs/dataset_manifest.json")["predictions"].copy()
        for path in (root, rescored)
    ]
    for files in (original, updated):
        files.pop("run_manifest.json")  # Grogu paths were relocated to Tao.
    metrics = rescored / "metrics"
    summary = read(metrics / "summary.json")
    if (original != updated or summary["protocol"] != "custom-surface-unrectified-separate/v1"
            or read(metrics / "failures.json") or summary["successful_sequences"] != len(result["sequences"])):
        raise ValueError(f"Unexpected B rescore for {root.name}")
    with (metrics / "per_sequence.csv").open() as stream:
        records = list(csv.DictReader(stream))
    if sorted(r["sequence_id"] for r in records) != sorted(result["sequences"]):
        raise ValueError("B rescore sequence mismatch")
    for record in records:
        row = result["sequences"][record["sequence_id"]]
        if int(record["frame_count"]) != row["frameCount"]:
            raise ValueError("B rescore timeline mismatch")
        row["customValues"] = {key: float(record[key]) for key in row["customValues"]}
        row["customEvaluatedFrames"] = int(record["cd_h_count"])
    result["customEvaluation"] = rescored.name
    result["customProtocol"] = summary["protocol"]
    result["customSha256"] = {f: digest(rescored / f) for f in ("metrics/per_sequence.csv", "metrics/summary.json")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("--revised-b", action="store_true", help="Export Revised B R2 q0085")
    parser.add_argument("--v3", choices=["s", "n", "u", "b"])
    args = parser.parse_args()
    protocol = "custom-test/v3"
    run = dict(id="astra75-fah-q0185", label="Astra 75 FAH · q0185 · 168.38/250",
               color="#c990ff", score=168.37956625261774, codeSha256=SHA)
    prefix = "astra-recon75-fah-250-14h-r1-q0185"
    query = "q0185"
    expected_failures = {"dexycb": 4, "ho3d": 1}
    if args.revised_b:
        query = "q0085"
        prefix = "astra-recon75-revised-b-tao-14h-r2-q0085"
        expected_failures = {"dexycb": 0, "ho3d": 0}
        run = dict(id="astra75-revised-b-q0085", label="Astra 75 Revised B · q0085 · 178.76/260",
                   color="#ffac66", score=178.7560622081143,
                   codeSha256="20dc7004478083a35fc403a535e12fa50a16c46ee798044a74e28945d34af466")
    if args.v3 == "b":
        # Experiments, By experiment K79:L79. Both test manifests pin this source.
        query = "q0110"
        prefix = f"astra-recon75-v3-b-24h-r1-{query}"
        expected_failures = {"dexycb": 0, "ho3d": 0}
        # The archived test evaluator rectifies intrinsics despite unrectified training.
        protocol = "custom-surface-rectified-separate/v1"
        run = dict(id="astra75-v3-b-q0110", label="Astra 75 V3 B · q0110 · 177.75/260",
                   color="#ffcf69", score=177.75421734306357,
                   codeSha256="50b23b06b2e3bdaf04fe2e689066beca2e89faa6aa8893a3f993f117e94cfa91")
    elif args.v3:
        arm = args.v3
        revision = 3 if arm == "s" else 1
        name = f"astra-recon75-v3-{arm}-24h-r{revision}"
        train = args.archive / "runs" / f"run-{name}"
        state = read(train / "state.json")
        query = {"s": "q0147", "n": "q0153", "u": "q0156"}[arm]
        with (train / "queries.csv").open() as stream:
            row = next(r for r in csv.DictReader(stream) if r["query"] == query[1:])
        score = float(row["raw_score"])
        matched = (row.get("hash_and_score") == "matched" if arm == "s"
                   else row.get("hash_and_score_matched") == "True")
        if state["best_query"] != int(query[1:]) or score != state["best_score"] or not matched:
            raise ValueError("Unexpected v3 candidate")
        host = "" if arm == "s" else "-tao-a5000"
        prefix = f"{name}{host}-{query}"
        expected_failures = {"dexycb": 0, "ho3d": 0}
        mode = "unrectified" if arm == "u" else "rectified"
        protocol = f"custom-surface-{mode}-separate/v1"
        run = dict(id=f"astra75-v3-{arm}-{query}", label=f"Astra 75 V3 {arm.upper()} · {query} · {score:.2f}/260",
                   color={"s": "#6dcaff", "n": "#41d9af", "u": "#fb82bc"}[arm],
                   score=score, codeSha256=row["source_sha256"])
    columns = [
        dict(key="wa_mpjpe_mean_mm", label="WA-MPJPE", unit="mm", direction="min", digits=2),
        dict(key="contact_iou_mean_iou", label="Contact IoU", unit="%", direction="max", scale=100, digits=2),
    ]
    reference = read(ROOT / "configs/astra-fm-val115.json")["runs"][0]
    for dataset, failed_count in expected_failures.items():
        root = args.archive / "eval_runs" / f"{prefix}-{dataset}-test"
        failures = {row["sequence_id"] for row in read(root / "metrics/official/failures.json")}
        if len(failures) != failed_count:
            raise ValueError(f"Unexpected official failure count for {dataset}")
        run[dataset] = export_dataset(
            args.archive, root, args.assets, dataset, {"code_sha256": run["codeSha256"]}, {}, DATASETS,
            contact=True, registration_failures=failures, custom_protocol=protocol,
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
        if args.v3 == "b":
            apply_b_rescore(root, run[dataset])
        if args.v3:
            # The aggregate includes the absolute dataset path, which differs on Tao and Grogu.
            prior = args.archive / "eval_runs" / f"astra-recon75-revised-b-tao-14h-r2-q0085-{dataset}-test"
            old, new = [read(path / "predictions/run_manifest.json")["runtime_rgb_fingerprint"]
                        for path in (prior, root)]
            if old["aggregate_sha256"] != reference[dataset]["rgbSha256"] or any(
                    old[k] != new[k] for k in ("schema", "split", "sequence_ids", "sequences")):
                raise ValueError(f"RGB sequence mismatch on {dataset}")
        elif run[dataset]["rgbSha256"] != reference[dataset]["rgbSha256"]:
            raise ValueError(f"RGB mismatch on {dataset}")
    out = ROOT / f"configs/astra75-{query}-test.json"
    out.write_text(json.dumps({"release": args.assets.name, "runs": [run], "extraColumns": columns}, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
