#!/usr/bin/env python3
"""Validate experiment configs and build site manifests and HTML entries."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil

from export_report_metrics import COLUMNS, CUSTOM_V3_COLUMNS


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "public/data"
REQUIRED = {"schemaVersion", "id", "label", "fps", "frameCount", "baselines", "split"}
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
METRIC_KEYS = {
    "addAligned",
    "objectAmodalIou",
    "handAmodalIou",
    "cdH",
    "objRel",
    "wristTranslation",
    "wristRotation",
}
OPTIONAL_METRIC_KEYS = {"wristRotation"}
COLLECTIONS = (
    {
        "config_groups": (
            {
                "config_dir": ROOT / "configs/examples/RealSense",
                "expected_baselines": (["astra-direct"],),
            },
            {
                "config_dir": ROOT / "configs/examples",
                "expected_baselines": ([
                    "input",
                    "experiment-b",
                    "experiment-c",
                    "rgb-only-overfit-r1",
                    "rgb-only-overfit-r2",
                    "rgb-only-overfit-r3",
                    "rgb-only-train-gt-assisted-overfit-r1",
                    "rgb-only-train-gt-assisted-overfit-r2",
                    "rgb-only-train-gt-assisted-overfit-r3",
                ], [
                    "adadex",
                    "experiment-a",
                    "experiment-b",
                    "experiment-c",
                ], [
                    "adadex",
                    "experiment-1",
                    "experiment-2",
                ], [
                    "input",
                    "exp-4",
                    "exp-7",
                    "exp-8-latest",
                ], [
                    "input",
                    "exp-4",
                    "exp-7",
                    "exp-8-latest",
                    "five-examples-overfit",
                ], [
                    "input",
                    "exp-4",
                    "exp-7",
                    "exp-8-latest",
                    "five-examples-overfit",
                    "exp-11",
                    "exp-13",
                    "five-examples-overfit-reconstruction",
                ], [
                    "input",
                    "exp-8",
                    "five-examples-overfit",
                    "exp-11",
                    "exp-13",
                ], [
                    "input",
                    "exp-8",
                    "five-examples-overfit",
                    "exp-11",
                    "exp-13",
                    "five-examples-overfit-reconstruction",
                ]),
            },
            {
                "config_dir": ROOT / "configs/HO3D_v3-TEST/examples",
                "expected_baselines": ([
                    "input",
                    "cd-iou-fourth-run-20261029",
                    "successful-differentiable-first-run",
                ],),
            },
            {
                "config_dir": ROOT / "configs/DEXYCB_REPORT_TEST/examples",
                "optional_baselines": ["choir", "20-refine-parallel"],
                "expected_baselines": (['adadex', 'five-refine-1', 'five-refine-2', 'five-refine-3', 'five-refine-parallel-1', 'five-refine-parallel-2', 'five-refine-parallel-3'],),
            },
            {
                "config_dir": ROOT / "configs/HO3D_REPORT_STRIDE5_TEST/examples",
                "optional_baselines": ["choir", "agile", "20-refine-parallel"],
                "expected_baselines": (['adadex', 'five-refine-1', 'five-refine-2', 'five-refine-3', 'five-refine-parallel-1', 'five-refine-parallel-2', 'five-refine-parallel-3'],),
            },
            {
                "config_dir": ROOT / "configs/OAKINK_REPORT_TEST/examples",
                "expected_baselines": ([],),
                "oakink_report": True,
            },
            {
                "config_dir": ROOT / "configs/DEXYCB_TRAIN/examples",
                "expected_baselines": (["gt", "astra-fm38-val-v1", "astra-fm38-val-v2"],),
            },
            {
                "config_dir": ROOT / "configs/HO3D_TRAIN/examples",
                "expected_baselines": (["gt", "astra-fm38-val-v1", "astra-fm38-val-v2", "astra38"],),
            },
        ),
        "output": PUBLIC_DATA / "manifest.json",
        "samples_dir": ROOT / "samples",
        "manifest_path": "data/manifest.json",
        "catalog_path": "",
        "catalog": {
            "eyebrow": "RealSense + DexYCB + OakInk + HO3D v3",
            "title": "Experiment samples",
            "description": "Explore self-recorded interactions, compare Astra V1 and V2 on 58 test and 38 training sequences, or browse earlier experiments.",
            "sampleRoot": "samples",
            "sections": [
                {"dataset": "RealSense", "title": "RealSense · Self-recorded interactions", "anchor": "realsense"},
                {"dataset": "DexYCB", "split": "train", "title": "dexycb-train · visible error cases"},
                {"dataset": "DexYCB", "split": "validation", "title": "dexycb-validation · visible error cases"},
                {"dataset": "DexYCB", "split": "test", "title": "dexycb-test"},
                {"dataset": "OakInk", "split": "test", "title": "oakink-sp0-GT-texture-11-test"},
                {"dataset": "HO3D v3", "split": "test", "title": "HO3D_v3-TEST"},
                {"dataset": "DexYCB report", "split": "report test", "title": "DexYCB report test · reconstruction and refinement", "anchor": "dexycb-report"},
                {"dataset": "HO3D report stride-5", "split": "report test stride-5", "title": "HO3D report test · stride 5 · reconstruction and refinement", "anchor": "ho3d-report"},
                {"dataset": "OakInk report", "split": "report test", "title": "OakInk report test · SP0 reconstruction", "anchor": "oakink-report"},
                {"dataset": "DexYCB Train", "split": "train", "title": "DexYCB Train · Astra 38 V1 & V2 @115", "anchor": "dexycb-train"},
                {"dataset": "HO3D Train", "split": "train stride-5", "title": "HO3D Train · Astra 38 V1 & V2 @115 and q0014", "anchor": "ho3d-train"},
            ],
            "relatedCatalogs": [
                {"label": "Astra 75 · q0085 · Mesh", "url": "experiments/mesh75-q0085/"},
                {"label": "Astra 75 · q0185 · Train", "url": "experiments/recon75-q0185/"},
                {"label": "Mesh42 · q0032 对比 Mesh35 · 38 条测试网格", "url": "experiments/mesh42-q0032/"},
                {"label": "Mesh35 · q0013 失分案例与网格对照", "url": "experiments/mesh35-q0013/"},
                {"label": "HO3D · q0011 失败样例与上次对比", "url": "experiments/ho3d-mesh-q0011/"},
                {"label": "DexYCB · q0011 物体几何失真对比", "url": "experiments/dexycb-mesh-q0011/"},
                {"label": "Mesh20 · First-frame occlusion", "url": "experiments/mesh20-occlusion/"},
                {"label": "Mesh · 桌面干扰与形状变化 · 11 条候选", "url": "experiments/mesh-selection-1231/"},
                {"label": "OakInk Train · Review 20", "url": "experiments/oakink-train20/"},
                {"label": "HOCap Train · Review 20", "url": "experiments/hocap-train20/"},
                {"label": "SHOWMe Train · Review 20", "url": "experiments/showme-train20/"},
                {"label": "DexHOI Train · Review 12", "url": "experiments/dexhoi-train12/"},
                {"label": "RealSense · Astra · Review 3", "url": "experiments/realsense-train3/"},
            ],
        },
    },
    {
        "config_groups": ({
            "config_dir": ROOT / "configs/RECON75_TRAIN/examples",
            "expected_baselines": (["q0185", "reference"],),
        },),
        "output": PUBLIC_DATA / "recon75-q0185.json",
        "samples_dir": ROOT / "experiments/recon75-q0185/samples",
        "manifest_path": "data/recon75-q0185.json",
        "catalog_path": "experiments/recon75-q0185/",
        "catalog": {
            "eyebrow": "Astra 75 · FAH · Training",
            "title": "q0185 · 168.38 / 250",
            "description": "75 sequences · 13,087 frames. Compare each reconstruction with its reference. "
                           "The three Astra clips use pseudo-GT.",
            "sampleRoot": "experiments/recon75-q0185/samples",
            "sections": [
                {"dataset": name, "title": name, "anchor": name.lower()}
                for name in ("OakInk", "HOCap", "SHOWMe", "DexHOI", "Astra")
            ],
            "relatedCatalogs": [{"label": "All experiments", "url": ""}],
        },
    },
)


def sample_html(
    sample_id: str, label: str, manifest_path: str, catalog_path: str,
    segment_id: str | None = None, stage_replay: bool = False,
) -> str:
    escaped_id = sample_id.replace("&", "&amp;").replace('"', "&quot;")
    escaped_label = label.replace("&", "&amp;").replace("<", "&lt;")
    segment_attr = f' data-segment-id="{segment_id}"' if segment_id else ""
    if stage_replay:
        segment_attr += ' data-stage-replay="true"'
    return f'''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="description" content="HOI reconstruction sample {escaped_label}" />
    <title>{escaped_label} · HL Experiments</title>
  </head>
  <body data-sample-id="{escaped_id}"{segment_attr} data-manifest="{manifest_path}" data-catalog="{catalog_path}">
    <div id="app"></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
'''


def sequence_html(sample_id: str, label: str, manifest_path: str, catalog_path: str) -> str:
    escaped_id = sample_id.replace("&", "&amp;").replace('"', "&quot;")
    escaped_label = label.replace("&", "&amp;").replace("<", "&lt;")
    return f'''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="description" content="HOI reconstruction sequence {escaped_label}" />
    <title>{escaped_label} · HL Experiments</title>
  </head>
  <body data-sample-id="{escaped_id}" data-manifest="{manifest_path}" data-catalog="{catalog_path}">
    <div id="app"></div>
    <script type="module" src="/src/sequence.js"></script>
  </body>
</html>
'''


def catalog_html(manifest_path: str) -> str:
    return f'''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="description" content="HOI reconstruction experiment catalog" />
    <title>HL Experiments</title>
  </head>
  <body data-manifest="{manifest_path}">
    <div id="app"></div>
    <script type="module" src="/src/catalog.js"></script>
  </body>
</html>
'''


def add_report_layers(payload, spec, score_key):
    prefix, sequence = payload["id"].split("--", 1)
    dataset = {"dexycb-report": "dexycb", "ho3d-report-stride5": "ho3d", "oakink-report": "oakink"}[prefix]
    report = payload["reportMetrics"]
    rgb = payload.pop("rgb") if "rgb" in payload else payload["baselines"][0]["views"]["overlay2d"]["rgb"]
    for run in spec["runs"]:
        source = run[dataset]
        data = source["sequences"][sequence]
        if data["frameCount"] != payload["frameCount"]:
            raise ValueError(f"Timeline mismatch for {run['id']} on {sequence}")
        layer = {key: run[key] for key in ("id", "label", "color")}
        if data["available"]:
            url = f"experiments/{spec['release']}/{source['evaluation']}/{sequence}/reconstruction.json"
            layer["views"] = {"overlay2d": {"rgb": rgb, "reconstruction": url},
                              "scene3d": {"reconstruction": url}}
            payload["baselines"].append(layer)
        else:
            layer["reason"] = data.get("reason", "Inference failed for this sequence.")
            payload.setdefault("unavailableBaselines", []).append(layer)
        row = {"baselineId": run["id"], "label": run["label"], "color": run["color"],
               "source": {"evaluation": source["evaluation"], score_key: run["score"]},
               "customMissingReasons": {}}
        if "customEvaluation" in source:
            row["source"]["customEvaluation"] = source["customEvaluation"]
        if "customProtocol" in source:
            row["source"].update(customProtocol=source["customProtocol"],
                                 officialProtocol=source["officialProtocol"], codeSha256=run["codeSha256"])
        for key in ("values", "evaluatedFrames", "customValues", "customEvaluatedFrames"):
            if key in data:
                row[key] = data[key]
        if "values" not in row:
            row["values"] = {c["key"]: None for c in report["columns"]}
            row["missingReason"] = data.get("paperFailure", "Evaluation failed.") if data["available"] else layer["reason"]
        if "customValues" not in row:
            row["customValues"] = {c["key"]: None for c in report["customColumns"]}
        for key, value in row["customValues"].items():
            if value is None:
                row["customMissingReasons"][key] = (
                    "HO3D does not supply wrist rotation ground truth."
                    if dataset == "ho3d" and key == "wrist_pose_rotation_mean_deg"
                    else "Evaluation failed." if data["available"] else layer["reason"])
        report["rows"].append(row)


def filter_gallery(payload):
    # Historical test pages used aliases for the five-example runs.
    excluded = {"experiment-b", "experiment-c", "experiment-2",
                "five-examples-overfit", "five-examples-overfit-reconstruction",
                "20-refine-parallel"}

    def visible(key):
        return key not in excluded and not key.startswith("five-refine-")

    for field in ("baselines", "unavailableBaselines"):
        if field in payload:
            payload[field] = [b for b in payload[field] if visible(b["id"])]
    if "reportMetrics" in payload:
        report = payload["reportMetrics"]
        report["rows"] = [r for r in report["rows"] if visible(r["baselineId"])]
    if "stageReplay" in payload and not visible(payload["stageReplay"]["baselineId"]):
        del payload["stageReplay"]
    if payload["split"] == "test" and payload["dataset"] in ("DexYCB", "OakInk"):
        labels = [b["label"] for b in payload["baselines"]]
        payload["description"] = f"Compare {' and '.join(labels)} on this {payload['dataset']} test sequence."


def add_reconstructions(payload, releases, oakink):
    note = ("Astra Recon uses Custom v3 means on eligible frames and the official 4D-HOF evaluator. "
            "The Custom frame count refers to CD-H. Paper metrics use the original frame IDs divisible by five.")
    if oakink:
        payload["description"] = "Compare Astra reconstructions on OakInk SP0 using RGB and an amodal first-frame object mask."
        payload["reportMetrics"] = {"columns": COLUMNS, "customColumns": CUSTOM_V3_COLUMNS,
                                    "rows": [], "note": note}
    else:
        payload["description"] = (
            "Compare Astra Recon with earlier methods. Astra 20 trained on 20 DexYCB sequences. "
            "Astra 38 also trained on 18 HO3D sequences."
        )
        note += (" Earlier methods report scored CD-H and hand IoU. Frame sets and protocols can differ. "
                 "Astra refinement uses the first checkpoint scoring at least 90.")
        if payload["id"].startswith("ho3d-"):
            note += " Only the new Recon rows use the updated HO3D wrist rotation annotations."
        payload["reportMetrics"].update(customColumnsV3=CUSTOM_V3_COLUMNS, note=note)
        payload["metricNote"] = note
    report = payload["reportMetrics"]
    report["note"] += " V1 and V2 use amodal first-frame masks and the first checkpoint to reach 115 training points."
    report["note"] += (" Pen + Contact uses signed distance below 4 mm for Contact IoU, with official"
                       " HO3D handVertContact labels. The HO3D paper metrics use the 4D-HOF frame list.")
    # Prepend each group in reverse so the displayed order matches the config order.
    for release in reversed(releases):
        start = len(payload["baselines"])
        add_report_layers(payload, release, "trainingScore")
        # An unavailable prediction still has a metrics row, but no geometry.
        layers = payload["baselines"]
        layers[:] = layers[start:] + layers[:start]
        rows = report["rows"]
        n = len(release["runs"])
        rows[:] = rows[-n:] + rows[:-n]


def add_4dhof(payload, spec):
    scene = payload["id"].split("--", 1)[1]
    data = spec["sequences"][scene]
    if data["frameCount"] != payload["frameCount"]:
        raise ValueError(f"4D-HOF timeline mismatch for {scene}")
    rgb = payload["baselines"][0]["views"]["overlay2d"]["rgb"]
    url = f"experiments/{spec['release']}/{scene}/reconstruction.json"
    label, color = "4D-HOF", "#e35d21"
    payload["baselines"].append({
        "id": "4dhof", "label": label, "color": color,
        "coverageNote": f"4D-HOF · second pass · {data['frameCount']} stride-5 frames",
        "views": {"overlay2d": {"rgb": rgb, "reconstruction": url},
                  "scene3d": {"reconstruction": url}},
    })
    report = payload["reportMetrics"]
    report["rows"].append({
        "baselineId": "4dhof", "label": label, "color": color,
        "values": data["values"], "evaluatedFrames": data["evaluatedFrames"],
        "customValues": {},
        "source": {"dataset": "ho3d", "method": "4dhof", "evaluation": spec["evaluation"],
                   "officialProtocol": spec["evaluator"], "predictionSha256": data["predictionSha256"]},
    })
    report["note"] += (" The 4D-HOF row uses the released network and evaluator on valid correspondence"
                       " frames. CA and IV use the original 5 mm voxel protocol. Custom metrics were not run.")


def export_collection(collection: dict) -> int:
    examples, seen = [], set()
    astra = json.loads((ROOT / "configs/astra-first90.json").read_text())
    astra["runs"] = [run for run in astra["runs"] if not run["id"].startswith("astra90-5-")]
    val115 = json.loads((ROOT / "configs/astra-fm-val115.json").read_text())
    fm = json.loads((ROOT / "configs/astra-fm.json").read_text())
    fm["runs"] = [run for run in fm["runs"] if run["id"] != "astra-fm20"]
    open90 = json.loads((ROOT / "configs/astra-recon20-open90.json").read_text())
    simplified = json.loads((ROOT / "configs/astra-recon20-simplified.json").read_text())
    mesh = json.loads((ROOT / "configs/astra-recon38-mesh.json").read_text())
    mesh_cd = json.loads((ROOT / "configs/astra-recon38-mesh-cd.json").read_text())
    mesh_val_cd = json.loads((ROOT / "configs/astra-recon38-mesh-val-cd.json").read_text())
    recon75 = json.loads((ROOT / "configs/astra75-q0185-test.json").read_text())
    revised_b = json.loads((ROOT / "configs/astra75-q0085-test.json").read_text())
    v3_s = json.loads((ROOT / "configs/astra75-q0147-test.json").read_text())
    v3_n = json.loads((ROOT / "configs/astra75-q0153-test.json").read_text())
    v3_b = json.loads((ROOT / "configs/astra75-q0110-test.json").read_text())
    v3_u = json.loads((ROOT / "configs/astra75-q0156-test.json").read_text())
    fixed_k = json.loads((ROOT / "configs/recon75-fixed-k-scaled-test.json").read_text())
    open10k = {
        "dexycb": json.loads((ROOT / "configs/astra75-open10k-test.json").read_text()),
        "ho3d": json.loads((ROOT / "configs/astra75-open10k-ho3d-test.json").read_text()),
    }
    open396 = {
        "dexycb": json.loads((ROOT / "configs/astra396-open10k-test.json").read_text()),
        "ho3d": json.loads((ROOT / "configs/astra396-open10k-ho3d-test.json").read_text()),
    }
    pen_contact = json.loads((ROOT / "configs/astra38-pen-contact.json").read_text())
    hof = json.loads((ROOT / "configs/4dhof-ho3d.json").read_text())
    releases = (val115, fm, open90, simplified, mesh, mesh_cd, mesh_val_cd, pen_contact)
    for group in collection["config_groups"]:
        paths = sorted(group["config_dir"].glob("*.json"))
        if not paths:
            raise ValueError(f"no example configs found below {group['config_dir']}")
        for path in paths:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("split") == "5 examples train overfit":
                continue
            missing = REQUIRED - payload.keys()
            if missing:
                raise ValueError(f"{path}: missing {sorted(missing)}")
            if payload["schemaVersion"] != 2:
                raise ValueError(f"{path}: unsupported schemaVersion")
            if not isinstance(payload["id"], str) or not SAFE_ID.fullmatch(payload["id"]):
                raise ValueError(f"{path}: id is not URL-safe")
            if payload["id"] in seen:
                raise ValueError(f"{path}: duplicate id {payload['id']!r}")
            if not isinstance(payload["frameCount"], int) or payload["frameCount"] <= 0:
                raise ValueError(f"{path}: frameCount must be a positive integer")
            if not isinstance(payload["fps"], (int, float)) or payload["fps"] <= 0:
                raise ValueError(f"{path}: fps must be positive")
            baseline_ids = [item.get("id") for item in payload["baselines"]]
            optional_ids = group.get("optional_baselines", [])
            required_ids = [item for item in baseline_ids if item not in optional_ids]
            extra_ids = [item for item in baseline_ids if item in optional_ids]
            if (
                required_ids not in group["expected_baselines"]
                or len(baseline_ids) != len(set(baseline_ids))
                or baseline_ids != required_ids + extra_ids
            ):
                raise ValueError(f"{path}: unexpected baselines {baseline_ids}")
            unavailable_ids = [
                item.get("id") for item in payload.get("unavailableBaselines", [])
            ]
            if unavailable_ids:
                complete_ids = list(group["expected_baselines"][0])
                if required_ids + unavailable_ids != complete_ids:
                    raise ValueError(
                        f"{path}: unavailable baselines do not complete {complete_ids}"
                    )
            for baseline in payload["baselines"]:
                metrics = baseline.get("metrics")
                metric_keys = set(metrics) if isinstance(metrics, dict) else set()
                if payload.get("hideMetrics") and metrics is None:
                    continue
                if metrics is None and baseline.get("metricStatus") == "not-evaluated":
                    if not baseline.get("metricNote"):
                        raise ValueError(f"{path}: unevaluated baseline needs a metricNote")
                    native = baseline.get("nativeMetrics")
                    if native is not None and (
                        not isinstance(native, dict) or not native.get("columns")
                        or any(not isinstance(c.get("value"), (int, float)) for c in native["columns"])
                    ):
                        raise ValueError(f"{path}: invalid native metrics")
                    continue
                if (
                    not isinstance(metrics, dict)
                    or not METRIC_KEYS - OPTIONAL_METRIC_KEYS <= metric_keys
                    or metric_keys - METRIC_KEYS
                ):
                    raise ValueError(
                        f"{path}: {baseline.get('id')} has invalid per-sequence metrics"
                    )
            filter_gallery(payload)
            if "reportMetrics" in payload:
                add_report_layers(payload, astra, "first90Score")
                dataset = "ho3d" if payload["id"].startswith("ho3d-report-stride5--") else "dexycb"
                v3 = [spec for spec in (v3_s, v3_n, v3_u, v3_b) if dataset in spec["runs"][0]]
                v3.extend((open10k[dataset], open396[dataset], fixed_k))
                add_reconstructions(payload, (*releases, recon75, revised_b, *v3), oakink=False)
                report = payload["reportMetrics"]
                report["extraCustomColumns"] = recon75["extraColumns"] + fixed_k["extraColumns"]
                report["note"] += (" Fixed K 75 pairs use the same checkpoint with GT K or MoGe K."
                                   " Geometry uses the first query to reach 125. Physics uses the best query."
                                   " Absolute ADD-S and wrist translation use raw camera coordinates without scale fitting.")
                report["note"] += (" Astra 75 FAH q0185 and Revised B q0085 use amodal first-frame masks."
                                   " Custom WA-MPJPE and Contact IoU are available for both. Their training scores use different scales."
                                   " Astra 75 V3 uses Surface Separate. Custom test metrics correct camera intrinsics for S and N. U and B share the same unrectified protocol."
                                   " Open 10k uses fixed GT meshes simplified to 10k faces, unrectified Custom metrics and Official 4D-HOF scores."
                                   " A failed 4D-HOF registration leaves the Custom results intact.")
                if payload["id"].startswith("ho3d-report-stride5--"):
                    add_4dhof(payload, hof)
            elif group.get("oakink_report"):
                add_reconstructions(payload, releases, oakink=True)
            seen.add(payload["id"])
            examples.append(payload)
            page = collection["samples_dir"] / payload["id"] / "index.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            replay = payload.get("stageReplay")
            if replay is None:
                (page.parent / "stage-replay/index.html").unlink(missing_ok=True)
            else:
                if replay.get("baselineId") not in baseline_ids or not isinstance(replay.get("data"), str):
                    raise ValueError(f"{path}: stage replay must reference an existing baseline and data asset")
                replay_page = page.parent / "stage-replay/index.html"
                replay_page.parent.mkdir(parents=True, exist_ok=True)
                replay_page.write_text(sample_html(
                    payload["id"], f"{payload['label']} · Stage replay",
                    collection["manifest_path"], collection["catalog_path"], stage_replay=True,
                ), encoding="utf-8")
            if payload.get("segments"):
                page.write_text(sequence_html(
                    payload["id"], payload["label"], collection["manifest_path"], collection["catalog_path"],
                ), encoding="utf-8")
                segments_dir = page.parent / "segments"
                segment_ids = set()
                for segment in payload["segments"]:
                    segment_id = segment.get("id")
                    if not isinstance(segment_id, str) or not SAFE_ID.fullmatch(segment_id):
                        raise ValueError(f"{path}: segment id is not URL-safe")
                    if segment_id in segment_ids:
                        raise ValueError(f"{path}: duplicate segment {segment_id!r}")
                    segment_ids.add(segment_id)
                    segment_page = segments_dir / segment_id / "index.html"
                    segment_page.parent.mkdir(parents=True, exist_ok=True)
                    segment_page.write_text(sample_html(
                        payload["id"], f"{payload['label']} · {segment['label']}",
                        collection["manifest_path"], collection["catalog_path"], segment_id,
                    ), encoding="utf-8")
                for segment_page in segments_dir.glob("*/index.html"):
                    if segment_page.parent.name not in segment_ids:
                        shutil.rmtree(segment_page.parent)
            else:
                page.write_text(sample_html(
                    payload["id"], payload["label"], collection["manifest_path"], collection["catalog_path"],
                ), encoding="utf-8")
    if not examples:
        raise ValueError("no example configs found")
    for page in collection["samples_dir"].glob("*/index.html"):
        if page.parent.name not in seen:
            shutil.rmtree(page.parent)
    collection["output"].parent.mkdir(parents=True, exist_ok=True)
    collection["output"].write_text(json.dumps({
        "schemaVersion": 2, "catalog": collection["catalog"], "examples": examples,
    }, indent=2) + "\n", encoding="utf-8")
    return len(examples)


def main() -> None:
    for collection in COLLECTIONS:
        count = export_collection(collection)
        if collection["catalog_path"]:
            catalog = ROOT / collection["catalog_path"] / "index.html"
            catalog.parent.mkdir(parents=True, exist_ok=True)
            catalog.write_text(catalog_html(collection["manifest_path"]), encoding="utf-8")
        print(f"Exported {count} example(s) to {collection['output'].relative_to(ROOT)}")


if __name__ == "__main__":
    main()
