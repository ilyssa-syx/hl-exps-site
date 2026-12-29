"""Stage q0085 static predictions and score rows without copying training or GT assets."""
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "experiments/20261229-mesh75-q0085-v1"
RUN = "astra-recon75-mesh-8h-r1-q0085"


def export(archive):
    output = ROOT / "r2_assets" / RELEASE
    output.mkdir(parents=True, exist_ok=True)
    samples = {x["id"]: x for x in json.loads((ROOT / "public/data/manifest.json").read_text())["examples"]}
    items = {}
    for dataset, prefix, count in [("dexycb", "dexycb-report", 20), ("ho3d", "ho3d-report-stride5", 18)]:
        root = archive / "eval_runs" / f"{RUN}-{dataset}-test"
        manifest = json.loads((root / "predictions/run_manifest.json").read_text())
        ids = manifest["sequence_ids"]
        assert len(set(ids)) == len(ids) == count
        for sid in ids:
            key = f"{prefix}--{sid}"
            mesh = (root / "predictions/test" / sid / "object_mesh/mesh.obj").read_bytes()
            digest = hashlib.sha256(mesh).hexdigest()
            assert digest == manifest["sequences"][sid]["mesh_sha256"]
            assert all(line.startswith((b"v ", b"f ")) for line in mesh.splitlines())
            target = output / (key + ".obj")
            if target.exists() and target.read_bytes() != mesh:
                raise ValueError("Choose a new release for changed geometry")
            target.write_bytes(mesh)
            items[key] = dict(object=samples[key]["objectName"], sha256=digest)
        for protocol, path, keys in [
            ("surface", "metrics", ("agile_object_cd_mean_cm2", "agile_object_f5_percent", "agile_object_f10_percent")),
            ("official", "metrics/official", ("CD_cm2", "F5_percent", "F10_percent")),
        ]:
            with (root / path / "per_sequence.csv").open() as file:
                rows = {r["sequence_id"]: r for r in csv.DictReader(file)}
            assert set(rows) == set(ids)
            for sid, row in rows.items():
                items[f"{prefix}--{sid}"][protocol] = None if row.get("error") else [float(row[k]) for k in keys]
    (ROOT / "configs/mesh75-q0085.json").write_text(json.dumps(dict(query="q0085", release=RELEASE, items=items), indent=2, allow_nan=False) + "\n")
    print(len(items), "meshes,", sum(bool(x["official"]) for x in items.values()), "official scores")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
