"""Import the Terra best and 170-minute checkpoints from a verified report backup."""
import argparse
import csv
import json
from pathlib import Path

from export_astra import ROOT, import_run

# Mask Compat used a separate inference adapter for the q0017 winner.
MASK_COMPAT_SHA = "51edfb8d973a9d7a5b0ff877497851328c899d3f66bc77f949da8e1b875c73c2"
GROUPS = [
    ("five", "enpire", False, ["#facc15", "#e87926", "#ef4444"]),
    ("twenty", "open", False, ["#22d3ee", "#60a5fa", "#a78bfa"]),
    ("twenty", "enpire", False, ["#10b981", "#a3e635", "#2dd4bf"]),
    ("five", "enpire", True, ["#f9a8d4", "#db2777", "#d946ef"]),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("assets", type=Path, help="Release folder under experiments/")
    args = parser.parse_args()
    with (args.archive / "queries.csv").open() as stream:
        queries = list(csv.DictReader(stream))
    with (args.archive / "runs.csv").open() as stream:
        best = {r["id"]: r["best_code"] for r in csv.DictReader(stream)}
    roots = {p.name: p for p in args.archive.glob("**/eval_runs/terra-*-test")}
    runs = []
    for size, mode, early, colors in GROUPS:
        count = 5 if size == "five" else 20
        for repeat, color in enumerate(colors, 1):
            key = f"{size[0]}{mode[0]}{repeat}"
            compat = key == "te2"
            if early:
                agent, number = [("agent-01", "0029"), ("agent-01", "0037"), ("agent-03", "0032")][repeat - 1]
                query, = [q for q in queries if q["id"] == key and q["agent"] == agent and q["query"] == number]
            else:
                query, = [q for q in queries if q["code"] == best[key]]
            if query["hash_match"] != "True":
                raise ValueError(f"Unverified query for {key}")
            number = query["query"]
            variant = "170m" if early else "best"
            label = f"Terra {count} {mode.title()} R{repeat} · {'170 min' if early else 'Best'} · q{number}"
            run = {"id": f"terra-{variant}-{count}-{mode}-r{repeat}",
                   "label": label + (" · Mask Compat" if compat else ""), "color": color,
                   "score": float(query["train_score"]), "queryCodeSha256": query["sha256"],
                   "codeSha256": MASK_COMPAT_SHA if compat else query["sha256"]}
            prefix = f"terra-{size}-refinement-{mode}{'-170m' if early else ''}-r{repeat}"
            if compat:
                prefix += "-mask-compat"
            for ds in ["dexycb", "ho3d"]:
                root = roots[f"{prefix}-q{number}-{ds}-test"]
                run[ds] = import_run(root, args.assets, {"code_sha256": run["codeSha256"]})
            runs.append(run)
    data = {"release": args.assets.name, "runs": runs}
    (ROOT / "configs/terra-report.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
