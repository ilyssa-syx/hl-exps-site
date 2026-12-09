#!/usr/bin/env python3
"""Replace report layers from a reviewed source spec, retaining CHOIR and AGILE.

Run with the reconstruction exporter's Python dependencies installed. Source
paths are used only at export time; generated pages are self-contained.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = (
    ("MPJPE_mm", "MPJPE", "mm"), ("CD_cm2", "CD", "cm²"),
    ("CD_h_cm2", "CD_h", "cm²"), ("F5_percent", "F5", "%"),
    ("F10_percent", "F10", "%"),
)


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=ROOT / "configs/report-refinements.json")
    parser.add_argument("--mano-dir", type=Path, required=True)
    parser.add_argument("--asset-root", type=Path, default=ROOT / "r2_assets")
    args = parser.parse_args()
    # Import once: loading torch for each of the 266 bundles is unnecessary.
    import export_reconstruction
    import numpy as np

    spec = read(args.spec)
    pending = []
    for dataset in spec["datasets"]:
        config_paths = sorted((ROOT / dataset["config_dir"]).glob("*.json"))
        if len(config_paths) != dataset["count"]:
            raise ValueError("unexpected report sequence count")
        rows_by_run = {}
        for run in spec["runs"]:
            source = run["datasets"][dataset["key"]]
            csv_path = Path(source["metrics"])
            if digest(csv_path) != source["metrics_sha256"]:
                raise ValueError(f"metrics changed: {csv_path}")
            with csv_path.open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            rows_by_run[run["id"]] = {row["sequence_id"]: row for row in rows}
            if len(rows_by_run[run["id"]]) != dataset["count"]:
                raise ValueError(f"incomplete metrics: {csv_path}")
        for config_path in config_paths:
            config = read(config_path)
            sequence = config["id"].removeprefix(dataset["id_prefix"])
            preserved = [b for b in config["baselines"] if b["id"] in {"choir", "agile"}]
            rgb = config["baselines"][0]["views"]["overlay2d"]["rgb"]
            groundtruth = read(Path(dataset["groundtruth_root"]) / "test" / sequence / "groundtruth/manifest.json")
            baselines = []
            for run in spec["runs"]:
                source = run["datasets"][dataset["key"]]
                result = Path(source["predictions"]) / sequence
                if run["id"] == "adadex":
                    result /= "final"
                scene = np.load(result / "scene.npz", allow_pickle=False)
                timeline = scene["frame_indices"].tolist()
                expected = list(range(config["frameCount"]))
                if dataset["key"] == "ho3d":
                    expected = [i * 5 for i in expected]
                ordinal_mapping = None
                if run["id"] == "adadex":
                    staging_path = result.parent / "staging_manifest.json"
                    staging = read(staging_path)
                    mapping = staging["frame_mapping"]
                    if ([f["ordinal"] for f in mapping] != timeline
                            or [f["source_frame"] for f in mapping] != expected):
                        raise ValueError(f"AdaDex staging mapping differs: {result}")
                    ordinal_mapping = {"path": str(staging_path), "sha256": digest(staging_path)}
                elif timeline != expected:
                    raise ValueError(f"source timeline differs: {result}")
                relative = Path("experiments") / spec["release"] / dataset["key"] / sequence / run["id"] / "reconstruction"
                output = args.asset_root / relative
                if not (output / "reconstruction.json").exists():
                    argv = ["export_reconstruction", "--result-dir", str(result),
                            "--mano-dir", str(args.mano_dir), "--output", str(output),
                            "--hand-side", groundtruth["hand"]["side"]]
                    with patch.object(sys, "argv", argv):
                        export_reconstruction.main()
                geometry = read(output / "reconstruction.json")
                if ordinal_mapping is not None:
                    geometry["sourceFrameIndices"] = expected
                    geometry["provenance"] = {"ordinalToSourceMapping": ordinal_mapping}
                    (output / "reconstruction.json").write_text(json.dumps(geometry, separators=(",", ":")) + "\n")
                if geometry["frameCount"] != len(expected) or geometry["sourceFrameIndices"] != expected:
                    raise ValueError(f"export timeline differs: {output}")
                row = rows_by_run[run["id"]][sequence]
                if row["success"].lower() != "true":
                    raise ValueError(f"evaluation failed: {run['id']}/{sequence}")
                columns = [{"label": label, "unit": unit, "value": float(row[key])}
                           for key, label, unit in COLUMNS]
                if not all(math.isfinite(c["value"]) for c in columns):
                    raise ValueError("nonfinite metric")
                url = (relative / "reconstruction.json").as_posix()
                baselines.append({
                    "id": run["id"], "label": run["label"], "color": run["color"],
                    "views": {"overlay2d": {"rgb": rgb, "reconstruction": url},
                              "scene3d": {"reconstruction": url}},
                    "metricStatus": "not-evaluated",
                    "metricNote": "Evaluated with the official paper-metric protocol below; legacy evaluation-v12 metrics are unavailable.",
                    "nativeMetrics": {"label": "Report paper metrics", "frameCount": len(expected),
                        "columns": columns,
                        "note": "Frozen per-sequence evaluator output. CD and CD_h are squared distances in cm². Protocols differ from CHOIR native metrics.",
                        "provenance": source},
                })
            config["baselines"] = baselines + preserved
            config.pop("unavailableBaselines", None)
            config["description"] = "Report test comparison of AdaDex, 5 refine 1/2/3 and 5 refine parallel 1/2/3" + (", with " + " and ".join(b["label"] for b in preserved) if preserved else "") + "."
            config["metricLabel"] = "Report evaluation"
            config["metricNote"] = "Paper metrics and CHOIR native metrics are shown with their respective protocols below."
            pending.append((config_path, config))
    # Change the catalog only after all sources, timelines and exports validate.
    for path, config in pending:
        path.write_text(json.dumps(config, indent=2) + "\n")
    print(f"Updated {len(pending)} report examples", flush=True)


if __name__ == "__main__":
    main()
