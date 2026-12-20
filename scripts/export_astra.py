"""Import first-90 report scores and verified browser geometry from an Astra archive."""
import argparse
import csv
import json
from pathlib import Path

from export_report_metrics import COLUMNS, CUSTOM_COLUMNS, ROOT

COLORS = ["#38bdf8", "#2563eb", "#818cf8", "#fbbf24", "#fb923c", "#f97316",
          "#34d399", "#14b8a6", "#84cc16", "#f472b6", "#c084fc", "#e879f9"]


def read(path):
    return json.loads(path.read_text())


def import_run(root, assets, source, *, custom_columns=CUSTOM_COLUMNS):
    manifest = read(root / "predictions/run_manifest.json")
    if manifest["code_sha256"] != source["code_sha256"]:
        raise ValueError(f"Wrong checkpoint for {root.name}")
    metrics = root / "metrics"
    official = read(metrics / "official/summary.json")
    paper = {s["sequence_id"]: s for s in official["sequences"]}
    failures = {s["sequence_id"] for s in read(metrics / "failures.json")}
    with (metrics / "per_sequence.csv").open() as stream:
        custom = {s["sequence_id"]: s for s in csv.DictReader(stream)}
    if set(paper) != set(custom) or set(paper) != set(manifest["sequence_ids"]):
        raise ValueError(f"Sequence mismatch for {root.name}")
    rows = {}
    for seq, result in paper.items():
        record = custom[seq]
        path = assets / root.name / seq / "reconstruction.json"
        if path.is_file() != (manifest["sequences"][seq]["status"] == "complete"):
            raise ValueError(f"Geometry and inference status disagree for {path}")
        row = {"available": path.is_file(), "frameCount": int(record["frame_count"])}
        if path.is_file() and read(path)["frameCount"] != row["frameCount"]:
            raise ValueError(f"Timeline mismatch for {path}")
        if result["success"]:
            row["values"] = {c["key"]: float(result["metrics"][c["key"]]) for c in COLUMNS}
            row["evaluatedFrames"] = len(result["evaluated_source_frame_ids"])
        if seq not in failures:
            row["customValues"] = {c["key"]: float(record[c["key"]]) if record[c["key"]] else None
                                   for c in custom_columns}
            row["customEvaluatedFrames"] = int(record["cd_h_count"])
        rows[seq] = row
    return {"evaluation": root.name, "sequences": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("assets", type=Path, help="Directory containing the release under experiments/")
    args = parser.parse_args()
    sources = read(args.archive / "first90-1213/sources.json")
    roots = list(args.archive.glob("**/eval_runs/astra-*-test"))
    runs = []
    for size, count in [("five", 5), ("twenty", 20)]:
        for mode in ["open", "enpire"]:
            for repeat in range(1, 4):
                source = sources[f"{size[0]}{mode[0]}{repeat}"]
                prefix = f"astra-{size}-refinement-{mode}-r{repeat}"
                detail = "Refinement" if count == 20 and mode == "open" else f"q{source['query']:04d}"
                run = {"id": f"astra90-{count}-{mode}-r{repeat}",
                       "label": f"Astra {count} {mode.title()} R{repeat} · {detail}",
                       "color": COLORS[len(runs)], "score": source["score"],
                       "codeSha256": source["code_sha256"]}
                for ds in ["dexycb", "ho3d"]:
                    suffix = f"-q{source['query']:04d}-{ds}-test"
                    root, = [p for p in roots if p.name.startswith(prefix) and p.name.endswith(suffix)]
                    run[ds] = import_run(root, args.assets, source)
                runs.append(run)
    data = {"release": args.assets.name, "runs": runs}
    (ROOT / "configs/astra-first90.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
