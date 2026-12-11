#!/usr/bin/env python3
"""Import verified SCENE/{SCENE-full.tar.gz,completion.json} downloads.

Uses only the portable bundle's final geometry. Timeline metadata is read at
build time; neither AGILE nor CHOIR source code is needed by this site.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile

from export_choir import ROOT, read_json, write_json
from export_ho3d_baselines import STRIDE, export_agile

DEFAULT_RELEASE = "20261211-agile-ho3d18-v1"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_results(results_root, timeline_manifest, config_dir, asset_root, release):
    if not release or Path(release).name != release or release in {".", ".."}:
        raise ValueError("release must be a single directory name")
    records = read_json(timeline_manifest)["sequences"]
    scenes = {r["sequence_id"] for r in records}
    if len(records) != 18 or len(scenes) != 18:
        raise ValueError("expected exactly 18 distinct HO3D sequences")
    expected_configs = {f"ho3d-report-stride5--{scene}.json" for scene in scenes}
    if {p.name for p in config_dir.glob("*.json")} != expected_configs:
        raise ValueError("download sequence set differs from site report sequence set")
    pending, summary = [], []
    for record in records:
        scene = record["sequence_id"]
        path = config_dir / f"ho3d-report-stride5--{scene}.json"
        config = read_json(path)
        timeline = list(range(0, record["frame_count"], STRIDE))
        if config["frameCount"] != len(timeline) or config["fps"] != 30:
            raise ValueError(f"site timeline differs: {scene}")
        completion_path = results_root / scene / "completion.json"
        completion = read_json(completion_path)
        archive = results_root / scene / f"{scene}-full.tar.gz"
        if completion.get("success") is not True or completion["scene"] != scene:
            raise ValueError(f"invalid completion: {scene}")
        checksum = sha256(archive)
        if archive.stat().st_size != completion["archive_bytes"] or checksum != completion["archive_sha256"]:
            raise ValueError(f"archive checksum or size mismatch: {scene}")
        relative = Path("experiments") / release / scene / "agile/reconstruction"
        output = asset_root / relative
        with tempfile.TemporaryDirectory(prefix="agile-site-") as directory:
            bundle = Path(directory)
            # Copy only named regular files; do not extract archive paths or links.
            with tarfile.open(archive, "r:gz") as source:
                for name in ("result.json", "geometry.npz", "object.glb"):
                    member = source.getmember(f"{scene}/bundle/{name}")
                    if not member.isfile():
                        raise ValueError(f"bundle member is not a regular file: {member.name}")
                    with source.extractfile(member) as src, (bundle / name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
            coverage = export_agile(bundle, output, record, completion)
        metadata = read_json(output / "reconstruction.json")
        if metadata["sourceFrameIndices"] != timeline or coverage["missingFrameCount"]:
            raise ValueError(f"expected complete stride-5 coverage: {scene}")
        reconstruction = (relative / "reconstruction.json").as_posix()
        baseline = {
            "id": "agile", "label": "AGILE", "color": "#06b6d4",
            "metricStatus": "not-evaluated",
            "metricNote": "AGILE has not been evaluated with the site's report evaluator.",
            "coverageNote": f"AGILE: {len(timeline)}/{len(timeline)} stride-5 frames. Input: AGILE prepared RGBD inputs.",
            "views": {
                "overlay2d": {"rgb": config["baselines"][0]["views"]["overlay2d"]["rgb"],
                              "reconstruction": reconstruction},
                "scene3d": {"reconstruction": reconstruction},
            },
        }
        previous = [b for b in config["baselines"] if b["id"] == "agile"]
        if len(previous) > 1:
            raise ValueError(f"duplicate AGILE layers: {scene}")
        if previous:
            config["baselines"] = [baseline if b["id"] == "agile" else b for b in config["baselines"]]
        else:
            config["baselines"].append(baseline)
            config["description"] = config["description"].rstrip(".") + " AGILE is also available."
        summary.append({"sequenceId": scene, "previouslyAvailable": bool(previous),
                        "completionSha256": sha256(completion_path),
                        "provenance": metadata["provenance"], **coverage})
        pending.append((path, config))
        print(f"AGILE {scene}: {len(timeline)}/{len(timeline)} frames; archive verified", flush=True)
    report = {"release": release, "sourceStride": STRIDE,
              "timelineManifestSha256": sha256(timeline_manifest),
              "metricStatus": "not-evaluated", "sequences": summary}
    # No page config changes until every archive and geometry has passed checks.
    for path, config in pending:
        write_json(path, config)
    write_json(asset_root / "experiments" / release / "export-summary.json", report)
    write_json(config_dir.parent / "agile-import.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-root", type=Path, required=True)
    parser.add_argument("--timeline-manifest", type=Path, required=True)
    parser.add_argument("--config-dir", type=Path, default=ROOT / "configs/HO3D_REPORT_STRIDE5_TEST/examples")
    parser.add_argument("--asset-root", type=Path, default=ROOT / "r2_assets")
    parser.add_argument("--release", default=DEFAULT_RELEASE)
    args = parser.parse_args()
    import_results(args.results_root, args.timeline_manifest, args.config_dir, args.asset_root, args.release)


if __name__ == "__main__":
    main()
