"""Build a public Mesh35 → Mesh42 comparison from two frozen evaluation pairs.

Run with --eval-root <eval_runs> --previous <Mesh35 R2 release folder>
--out <fresh release directory>. Uses numpy, scipy and trimesh. Only the
new geometry and public metrics are emitted. Previous inputs stay in place.
"""
import argparse
import base64
import csv
import hashlib
import json
from itertools import permutations, product
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


def axes(vertices):
    return np.linalg.eigh(np.cov(vertices.T))[1]


def orient(vertices, target):
    """Display-only rigid fit. Resolve PCA sign and axis ambiguities against GT."""
    a = vertices - vertices.mean(0)
    b = target - target.mean(0)
    sample = a[::max(1, len(a)//500)]
    tree = cKDTree(b)
    left, right = axes(a), axes(b)
    starts = [left[:, p] @ np.diag(signs) @ right.T
              for p in permutations(range(3)) for signs in product((-1, 1), repeat=3)]
    rotations = [r for r in starts if np.linalg.det(r) > 0]
    r = min(rotations, key=lambda m: tree.query(sample @ m)[0].mean())
    for _ in range(12):
        match = b[tree.query(sample @ r)[1]]
        u, _, vt = np.linalg.svd(sample.T @ match)
        r = u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt
    return a @ r


def geometry(path, reference):
    mesh = trimesh.load(path, process=False, force="mesh")
    f = mesh.faces
    if not (len(f) and 0 <= f.min() <= f.max() < len(mesh.vertices) < 65536):
        raise ValueError(path)
    n, raw = reference
    target = np.frombuffer(base64.b64decode(raw), "<f4", n*3).reshape(-1, 3)
    extents = np.sort(mesh.bounding_box_oriented.primitive.extents)[::-1]
    v = orient(mesh.vertices / extents[0], target)
    if not np.isfinite(v).all():
        raise ValueError(path)
    buf = v.astype("<f4").tobytes() + f.astype("<u2").tobytes()
    return [len(v), base64.b64encode(buf).decode()], (100*extents/extents[0]).round(2).tolist()


def metrics(root, protocol):
    folder = root/"metrics"
    if protocol == "4dhof":
        folder /= "official"
    with (folder/"per_sequence.csv").open() as stream:
        return {row["sequence_id"]: row for row in csv.DictReader(stream)}


def export(args):
    out, prev = args.out, args.previous
    if digest(prev/"catalog.json") != "f1be198462d099c526267406047a2ab54ee5aba422804544ad30aa8421c54ec8":
        raise ValueError("unexpected Mesh35 catalog")
    old = json.loads((prev/"catalog.json").read_text())["items"]
    (out/"cases").mkdir(parents=True, exist_ok=False)
    items = []
    for ds, count in [("dexycb", 20), ("ho3d", 18)]:
        roots = [args.eval_root/f"astra-recon{k}-mesh-gen-8h-r1-q{q}-{ds}-test"
                 for k, q in [(35, "0013"), (42, "0032")]]
        if digest(roots[0]/"inputs/files.json") != digest(roots[1]/"inputs/files.json"):
            raise ValueError("input mismatch")
        tables = {(q, m): metrics(root, m) for q, root in zip(["q0013", "q0032"], roots)
                  for m in ["surface", "4dhof"]}
        manifest = json.loads((roots[1]/"predictions/run_manifest.json").read_text())["sequences"]
        selected = [r for r in old if r["dataset"].lower() == ds]
        ids = {r["sequence_id"] for r in selected}
        if len(ids) != count or ids != set(manifest) or any(set(t) != ids for t in tables.values()):
            raise ValueError(ds)
        for row in selected:
            sid, key = row["sequence_id"], row["short_id"]
            src = prev/"cases"/(key+".json")
            path = roots[1]/"predictions/test"/sid/"object_mesh/mesh.obj"
            if digest(src) != row["asset_sha256"] or digest(path) != manifest[sid]["mesh_sha256"]:
                raise ValueError(sid)
            gt = json.loads(src.read_text())["models"][row["keys"][2]]
            model, dims = geometry(path, gt)
            asset = out/"cases"/src.name
            save(asset, {"key":key,"model":model})
            r = {k:row[k] for k in ["dataset","sequence_id","short_id","obj","input_frames"]}
            for (q, m), table in tables.items():
                raw = table[sid]
                prefix = q+"_"+m+"_"
                fields = (["agile_object_cd_mean_cm2","agile_object_f5_percent","agile_object_f10_percent","score"]
                          if m == "surface" else ["CD_cm2","F5_percent","F10_percent"])
                for label, field in zip(["cd_cm2","f5_percent","f10_percent","score"], fields):
                    r[prefix+label] = float(raw[field]) if raw[field] else None
                r[prefix+"error"] = "数值失败" if raw.get("error") else ""
            delta = r["q0032_surface_score"] - r["q0013_surface_score"]
            r.update(delta_surface_score=delta, primary=key in ("111209","113441","142940"),
                     attempts=[row["attempts"][1],manifest[sid]["attempts"]],
                     keys=row["keys"][1:], dims=[row["dims"][1],dims,row["dims"][2]],
                     previous_sha256=row["asset_sha256"], asset_sha256=digest(asset))
            items.append(r)
    save(out/"catalog.json", {"items":items})
    with (out/"cases.csv").open("w", encoding="utf-8-sig", newline="") as f:
        cols = [k for k in items[0] if k not in {"keys","dims","attempts","asset_sha256","previous_sha256"}]
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(items)
    print("Catalog SHA256", digest(out/"catalog.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["eval-root","previous","out"]:
        parser.add_argument("--"+arg, type=Path, required=True)
    export(parser.parse_args())
