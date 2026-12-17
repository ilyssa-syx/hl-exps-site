#!/usr/bin/env python3
"""Attach verified custom and paper metrics to 38 report pages without changing geometry."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = [
    {"key": key, "label": label, "unit": unit, "direction": direction}
    for key, label, unit, direction in [
        ("MPJPE_mm", "MPJPE", "mm", "min"),
        ("CD_cm2", "CD", "cm²", "min"),
        ("CD_h_cm2", "CD_h", "cm²", "min"),
        ("F5_percent", "F5", "%", "max"),
        ("F10_percent", "F10", "%", "max"),
    ]
]
CUSTOM_COLUMNS = [
    {"key": key, "label": label, "unit": unit, "direction": direction, "digits": 4,
     "legacyKey": legacy, "statistic": statistic}
    for key, label, unit, direction, legacy, statistic in [
        ("add_aligned_mean_cm", "ADD-S aligned", "cm", "min", "addAligned", "mean"),
        ("obj_rel_mean_cm", "Object-relative motion", "cm", "min", "objRel", "mean"),
        ("cd_h_scored_mean_cm", "Scored CD-H", "cm", "min", "cdH", "scoredMean"),
        ("object_amodal_mean_iou", "Object amodal IoU", "ratio", "max", "objectAmodalIou", "mean"),
        ("hand_amodal_scored_mean_iou", "Scored hand amodal IoU", "ratio", "max", "handAmodalIou", "scoredMean"),
        ("wrist_pose_translation_mean_mm", "Wrist translation", "mm", "min", "wristTranslation", "mean"),
        ("wrist_pose_rotation_mean_deg", "Wrist rotation", "deg", "min", "wristRotation", "mean"),
    ]
]
# Custom test v3 reports ordinary means on eligible frames, without training penalties.
CUSTOM_V3_COLUMNS = [
    {**column, "key": column["key"].replace("_scored_mean_", "_mean_"),
     "label": {"cdH": "CD-H", "handAmodalIou": "Hand amodal IoU"}[column["legacyKey"]],
     "statistic": "mean"}
    if column["statistic"] == "scoredMean" else column
    for column in CUSTOM_COLUMNS
]
COMBINED_NOTE = "Custom metrics are shown first, using scored CD-H and scored hand IoU; ordinary CD-H (cm) and paper CD_h (cm²) are separate metrics. Paper metrics follow in the same table. Each group records its own evaluated frame count; frame populations and evaluator revisions can differ by method. HO3D wrist rotation is N/A because ground truth is unavailable."
ROUND8 = "20-refine-parallel"
AGILE_FIELDS = {
    "MPJPE_mm": "wa_mpjpe_mean_mm",
    "CD_cm2": "agile_object_cd_mean_cm2",
    "CD_h_cm2": "agile_cd_h_mean_cm2",
    "F5_percent": "agile_object_f5_percent",
    "F10_percent": "agile_object_f10_percent",
}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_source(source):
    root = Path(source["eval_root"])
    for name, expected in source["sha256"].items():
        if digest(root / name) != expected:
            raise ValueError(f"Source changed: {root / name}")
    summary = read(root / "metrics/summary.json")
    identity = read(root / "eval_run.json")
    with (root / "metrics/per_sequence.csv").open() as stream:
        records = list(csv.DictReader(stream))
    rows = {row["sequence_id"]: row for row in records}
    if len(rows) != len(records):
        raise ValueError(f"Duplicate sequence metrics: {root}")
    return rows, summary, {**source, "identity": identity}


def export(spec_path=ROOT / "configs/report-refinements.json",
           sources_path=ROOT / "configs/report-metrics-sources.json", round8_only=False):
    spec, source_spec = read(spec_path), read(sources_path)
    extra = source_spec["sources"]
    pending, missing, sources_used = [], [], {}
    custom_missing, custom_sources_used = [], {}
    if round8_only:
        previous = read(ROOT / "configs/report-metrics-audit.json")
        sources_used = previous["sources"]
        custom_sources_used = previous["customSources"]
        custom_missing = [m for m in previous["customMissingCells"] if m["method"] != ROUND8]
    agile_import = read(ROOT / "configs/HO3D_REPORT_STRIDE5_TEST/agile-import.json")
    agile_hashes = {s["sequenceId"]: s["provenance"]["archiveSha256"] for s in agile_import["sequences"]}
    for dataset in spec["datasets"]:
        ds = dataset["key"]
        sources = dict(extra[ds])
        for run in spec["runs"]:
            s = run["datasets"][ds]
            sources[run["id"]] = {"eval_root": s["eval_run"], "sha256": {
                "metrics/per_sequence.csv": s["metrics_sha256"],
                "metrics/summary.json": s["summary_sha256"],
            }}
        custom_sources = source_spec["custom_sources"][ds]
        loaded = {m: load_source(sources[m]) for m in ([ROUND8] if round8_only else sources)}
        custom = {m: load_source(custom_sources[m]) for m in ([ROUND8] if round8_only else custom_sources)}
        for group, audit_group in [(loaded, sources_used), (custom, custom_sources_used)]:
            audit_group.setdefault(ds, {}).update({m: data[2] for m, data in group.items()})
            records, summary, source = group[ROUND8]
            if summary["dataset"] != ds or summary["split"] != "test" or len(records) != dataset["count"]:
                raise ValueError("Round 8 source mismatch")
        paths = sorted((ROOT / dataset["config_dir"]).glob("*.json"))
        if len(paths) != dataset["count"]:
            raise ValueError("Unexpected report sequence set")
        for path in paths:
            config = read(path)
            sequence = config["id"].removeprefix(dataset["id_prefix"])
            rows = []
            # Include a metrics-only CHOIR row when reconstruction failed.
            baselines = list(config["baselines"])
            if not any(b["id"] == "choir" for b in baselines):
                baselines.append({"id": "choir", "label": "CHOIR", "color": "#f97316"})
            for baseline in baselines:
                method = baseline["id"]
                row = {"baselineId": method, "label": baseline["label"],
                       "color": baseline["color"], "values": {c["key"]: None for c in COLUMNS}}
                if round8_only and method != ROUND8:
                    existing = next(r for r in config["reportMetrics"]["rows"] if r["baselineId"] == method)
                    rows.append(existing)
                    if existing.get("missingReason"):
                        missing.append({"dataset": ds, "sequenceId": sequence, **existing})
                    continue
                if method == ROUND8:
                    record = loaded[method][0][sequence]
                    row["values"] = {key: float(record[field]) for key, field in AGILE_FIELDS.items()}
                    row["evaluatedFrames"] = int(record["frame_count"])
                    row["source"] = {"dataset": ds, "method": method}
                else:
                    metrics, summary, provenance = loaded[method]
                    if summary.get("dataset", ds) != ds or summary.get("split", "test") != "test":
                        raise ValueError("Dataset/split mismatch")
                    record = metrics.get(sequence)
                    if record is None or record["success"].lower() != "true":
                        excluded = next((s for s in summary.get("excluded_reconstructions", [])
                                         if s["sequence_id"] == sequence), None)
                        if excluded is None:
                            raise ValueError(f"Unexplained missing evaluation: {method}/{sequence}")
                        row["missingReason"] = "Reconstruction failed; no predictions or paper metrics are available."
                    else:
                        row["values"] = {c["key"]: float(record[c["key"]]) for c in COLUMNS}
                        if not all(math.isfinite(v) for v in row["values"].values()):
                            raise ValueError("Nonfinite paper metric")
                        sequence_summary = next(s for s in summary["sequences"] if s["sequence_id"] == sequence)
                        row["evaluatedFrames"] = len(sequence_summary["evaluated_source_frame_ids"])
                        if method == "agile":
                            manifest = read(Path(provenance["eval_root"]) / "inputs/manifest.json")
                            entry = next(r for r in manifest["records"] if r["sequence_id"] == sequence)
                            if entry["input_sha256"][entry["archive"]] != agile_hashes[sequence]:
                                raise ValueError(f"AGILE evaluation/archive mismatch: {sequence}")
                        # Existing paper values must be byte-for-byte numerically consistent.
                        native = baseline.get("nativeMetrics", {})
                        if native.get("label") == "Report paper metrics":
                            old = {c["label"]: c["value"] for c in native["columns"]}
                            if any(old[c["label"]] != row["values"][c["key"]] for c in COLUMNS):
                                raise ValueError("Existing paper values changed")
                        # Keep legacy/native data as provenance, but remove stale unevaluated UI text.
                        if method in {"agile", "choir"}:
                            baseline["metricNote"] = "Paper metrics are available in the unified comparison table."
                    row["source"] = {"dataset": ds, "method": method}
                if row.get("missingReason"):
                    missing.append({"dataset": ds, "sequenceId": sequence, **row})
                row["customValues"] = {}
                row["customMissingReasons"] = {}
                if method in custom:
                    records, custom_summary, custom_provenance = custom[method]
                    if custom_summary["dataset"] != ds or custom_summary["split"] != "test":
                        raise ValueError("Custom dataset/split mismatch")
                    record = records[sequence] if method == ROUND8 else records.get(sequence)
                    if record:
                        row["customEvaluatedFrames"] = int(record["cd_h_count"])
                    row["customSource"] = {"dataset": ds, "method": method}
                else:
                    raise ValueError(f"Custom source not configured: {method}")
                for column in CUSTOM_COLUMNS:
                    key = column["key"]
                    raw = record.get(key) if record else None
                    value = float(raw) if raw not in (None, "") else None
                    row["customValues"][key] = value
                    if value is None:
                        reason = ("HO3D does not supply wrist rotation ground truth."
                                  if ds == "ho3d" and key == "wrist_pose_rotation_mean_deg"
                                  else "Reconstruction failed; custom metrics are unavailable.")
                        row["customMissingReasons"][key] = reason
                        custom_missing.append({"dataset": ds, "sequenceId": sequence,
                                               "method": method, "metric": key, "reason": reason})
                    elif not math.isfinite(value):
                        raise ValueError("Nonfinite custom metric")
                rows.append(row)
            config["reportMetrics"] = {"columns": COLUMNS, "customColumns": CUSTOM_COLUMNS, "rows": rows, "note": COMBINED_NOTE}
            config["metricNote"] = COMBINED_NOTE
            pending.append((path, config))
    audit = {"sequenceCount": len(pending), "columns": COLUMNS, "sources": sources_used,
             "totalCells": sum(len(c["reportMetrics"]["rows"]) * len(COLUMNS) for _, c in pending),
             "missingCells": len(missing) * len(COLUMNS), "missingRows": missing,
             "unavailableSources": source_spec["unavailable_sources"],
             "customSources": custom_sources_used, "customMissingCells": custom_missing,
             "customTotalCells": sum(len(c["reportMetrics"]["rows"]) * len(CUSTOM_COLUMNS) for _, c in pending)}
    for path, config in pending:
        path.write_text(json.dumps(config, indent=2, allow_nan=False) + "\n")
    (ROOT / "configs/report-metrics-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(f"Updated {len(pending)} sequences; {audit['customTotalCells'] - len(custom_missing)}/{audit['customTotalCells']} custom cells and {audit['totalCells'] - audit['missingCells']}/{audit['totalCells']} paper cells available")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=ROOT / "configs/report-refinements.json")
    parser.add_argument("--sources", type=Path, default=ROOT / "configs/report-metrics-sources.json")
    parser.add_argument("--round8-only", action="store_true", help="Keep all other published rows and their source records")
    args = parser.parse_args()
    export(args.spec, args.sources, args.round8_only)
