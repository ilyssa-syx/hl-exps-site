# HL Experiment Viewer

Static, sequence-level viewer for HOI reconstruction outputs.

## Astra reconstruction reports

The catalog links to 20 DexYCB, 18 HO3D stride-5 and 20 OakInk SP0 report
pages. The first two metric rows compare **Astra 38 V1 @115 · q0053** with
**Astra 38 V2 @115 · q0061**. Both use amodal first-frame masks. V1 timed out
on DexYCB `20200709-subject-01__20200709_142853__836212060125`, so its
layer is disabled and its metrics are blank there. The other 57 sequences
have both overlays and 3D meshes. Astra 38 q0014 follows in the third row. The separate 11-sequence OakInk
GT-texture comparison retains its original URLs.

The fourth row, **Astra 20 Open Reconstruction**, uses the old prompt and
checkpoint q0031 from `astra-recon20-old-90-7h-r1` (90.4003 training points).
All 58 sequences have geometry and Custom scores. HO3D SMu1 failed official
evaluation with non-finite values, so its paper metrics are blank. To regenerate
`configs/astra-recon20-open90.json`, use `--open90` in place of `--val115`
in the export command below with a fresh release name.

The fifth row, **Astra 20 Open Reconstruction Simplified Prompt**, uses
`astra-recon20-new-90-7h-r1` q0014 (90.0855 training points). Inference
succeeded on 17/20 DexYCB, 16/18 HO3D and 20/20 OakInk sequences. Failed
sequences have a disabled layer and blank metrics. Use `--simplified`
with a fresh release name to regenerate `configs/astra-recon20-simplified.json`.

DexYCB, HO3D and OakInk include **astra 38 recon open mesh prompt** in the
sixth row. All 58 test sequences have geometry and both sets of scores
from `astra-recon38-amodal-mesh-90-7h-r1` q0031. Use `--mesh` with a fresh
release name to regenerate `configs/astra-recon38-mesh.json`.

The seventh row, **astra 38 recon open mesh prompt + object CD 108/140**,
uses `astra-recon38-amodal-mesh-cd-108-7h-r1` q0024 (108.0355 training points).
Object CD contributes up to 20 of the 140 points. All 58 sequences have
geometry and both sets of scores. Use `--mesh-cd` with a fresh release
name to regenerate `configs/astra-recon38-mesh-cd.json`.

The eighth row, **astra 38 recon open mesh prompt + val + object CD 108/140**,
uses `astra-recon38-amodal-mesh-val-cd-108-7h-r1` q0023 (108.0979 training points).
The prompt asks the agent to hold out examples from the training set during
development. The scorer still evaluates all 38 training sequences. All 58 test
sequences have geometry and both sets of scores. Use `--mesh-val-cd` with a
fresh release name to regenerate `configs/astra-recon38-mesh-val-cd.json`.

Rows nine and ten compare Astra 38 Pen + Contact q0005 (170.52/220) and
q0007 (173.31/220) on all 58 test pages. q0007 is the first checkpoint
to cross 173 in the continuation. Both rows include 4D-HOF v3 CA, Contact IoU,
IV and PD. Earlier reports leave these columns blank. The two runs use the
official HO3D vertex flags and signed distance below 4 mm for the other GT
sets and all predictions. The official HO3D frame list selects 3,183 valid
frames. To regenerate, use `--pen-contact` with a new release name.

The reconstruction rows show Custom v3 means on eligible frames, including
HO3D wrist rotation. Earlier rows retain their scored CD-H and hand IoU
statistics. The custom frame count covers CD-H. The five paper metrics use
the official 4D-HOF evaluator and its own eligible frame count. OakInk uses
original video frame IDs for official sampling and ordinal IDs for prediction.
The viewer keeps the full input timeline for both layers.

`configs/astra-fm.json` and `configs/astra-fm-val115.json` record checkpoint hashes, evaluation directories, source
checksums and per-sequence metrics. `configs/OAKINK_REPORT_TEST/examples/`
contains the OakInk page definitions. The standard site build reads these
files without the training archive or its dependencies.

To regenerate the browser buffers from the verified archive, choose a fresh
release name and use Python with NumPy, PyTorch, SMPL-X and trimesh installed.
The archive must contain `runs/`, `eval_runs/` and `data/`. Each evaluation
supplies its frozen MANO model. Existing RGB videos are reused.

```bash
release=20261217-astra-fm38-val115-v1
python scripts/export_fm.py /path/to/archive --val115 --release "$release"
npm run build
node --test scripts/tests/*.mjs
python -m unittest discover -s scripts/tests
python scripts/publish_r2.py --dry-run \
  --asset-root "r2_assets/experiments/$release" \
  --prefix "hl-exps-site/v1/experiments/$release"
```

Upload and verify only the new release prefix before deploying the frontend.
The browser buffers stay outside Git.

## Astra @115 training comparisons

The DexYCB Train and HO3D Train sections cover all 38 training sequences.
Select V1 q0053 and V2 q0061 to compare overlays, meshes, and scores from
the training evaluator. Both share the same RGB timeline and ground truth.
The HO3D pages also retain the earlier Astra 38 q0014 layer.

To refresh these pages, restore the two queries' original predictions under
`runs/<run>/queries/<query>/results/train/<sequence>/`. The exporter uses
the pinned checkpoints in `configs/astra-fm-val115.json`, the amodal FM38
training dataset and the archived evaluation MANO models. It requires
FFmpeg and ffprobe in addition to the reconstruction export dependencies.
Keep the original HO3D training reference and q0014 assets available.

```bash
python scripts/export_train115.py /path/to/archive --release 20261217-astra-fm38-train115-v1
npm run build
```

Choose a fresh release name for changed assets and publish only its prefix
as described above.

## Earlier galleries

The original test
catalog contains all 20 DexYCB test sequences, the 11-sequence OakInk SP0
GT-texture test set, and all 13 sequences from `HO3D_v3-TEST`. DexYCB compares AdaDex and Experiment A. OakInk compares
AdaDex and Experiment 1.
Each sample has one
shareable page containing:

- calibrated 2D reconstruction overlays;
- a free-camera 3D reconstruction view;
- per-sequence evaluation-v12 metric tables for every baseline;
- independently toggleable experiment overlays in 2D and 3D;
- one shared sequence timeline.

Sample pages start with no baselines selected and show only the input RGB.
Click a baseline in the sidebar or a layer chip to load and show it; click again
to hide it. Selection is shared across 2D, 3D, SPIDER, and the metric rows.
Reconstruction data is loaded only for baselines you select.

All samples use their real input RGB, MANO hand mesh, object mesh, and per-frame
camera-space transforms.

The original OakInk pages use the 11-sequence GT-texture test set from the
frozen final evaluator.

The report pages show Astra 20 refinement alongside reconstruction methods,
AdaDex, CHOIR and, on HO3D, AGILE where available. The site exporter omits
Terra, parallel refinement, five-example runs and their stage replays.
Historical input configs and asset generation instructions remain available
for reproducibility. The counts below describe those original inputs.

### Historical report inputs

`configs/report-refinements.json` records the confirmed display names, exact
frozen codebases, dataset roots, evaluator outputs and metric checksums.
The parallel runs use their final code, identical to the second-round merge
outputs. The older query numbers in evaluation directory names are provenance,
not website display names.

Report paper metrics (MPJPE, CD, CD_h, F5, F10) retain their own protocol and
units, separately from CHOIR native metrics. Legacy evaluation-v12 values are
not synthesized for these results. Existing RGB videos are reused. AdaDex's
HO3D ordinal frame IDs are mapped to source stride-5 IDs using the recorded
staging manifest; geometry is not downsampled a second time.

To regenerate these layers, use a Python environment with the dependencies of
`export_reconstruction.py` installed:

```bash
python scripts/export_report_refinements.py --mano-dir /path/to/mano/models
npm run build
```

The exporter reads external prediction bundles only at build time. All browser
assets are exported to `r2_assets/experiments/20261209-report-refinement-v1/`;
the deployed website has no dependency on those source checkouts.

## Development

All 58 report pages show one comparison table, with all methods visible
independently of geometry selection. The custom group includes ADD-S aligned,
object-relative motion, CD-H (cm), object amodal IoU, hand amodal IoU, wrist translation
(mm) and wrist rotation (degrees). The second group contains paper MPJPE (mm), CD
and CD_h (cm²), F5 and F10 (%). Each group has its own evaluated frame count.
Other galleries retain their existing metrics displays.

```bash
python3 scripts/export_report_metrics.py
npm run build
```

The exporter reads the frozen sources in `configs/report-refinements.json` and
`configs/report-metrics-sources.json`, checks their hashes, and verifies the AGILE
archive identity against the displayed release. It preserves reconstruction URLs
and the original legacy/native metric data. Each metric group uses its own
matching evaluation. Frame sets can differ by method, so the table reports their
counts and does not mark a best method across unmatched populations.
`configs/report-metrics-audit.json` records sources and every missing metric row.
Custom sources are pinned in `custom_sources` in the same source spec. Custom
values fill 2,334 of 2,520 cells: 180 HO3D wrist rotations have no ground truth,
and six other custom metrics are absent for the failed CHOIR GPMF12 result.
Paper metrics fill 1,795 of 1,800 cells. Only CHOIR GPMF12 lacks paper metrics.
All 38 `20 refine parallel` rows use evaluator `4f1577c` for custom metrics and
the AGILE official evaluation for paper metrics. To refresh just those rows
from pinned sources, run `python3 scripts/export_report_metrics.py --round8-only`
before building the site.

## Local development

```bash
npm install
npm run dev
```

Production build:

```bash
npm run build
```

The site is deployed from `main` by `.github/workflows/pages.yml`.

The main catalog presents DexYCB, OakInk, and `HO3D_v3-TEST` sections with
the same card and per-sample comparison format.

HO3D sequence pages contain full-sequence metrics and links to independently
loadable five-second visualization pages. Segment pages keep the shared 2D/3D
baseline controls while loading only that segment's RGB and reconstruction data.

## R2 assets

Production visualization assets use the `hl-exps-site` Cloudflare R2 bucket.
The S3-compatible uploader uses the local `hl-exps-r2` AWS profile with region
`auto`; credentials are never stored in this repository. The browser origin
policy is tracked in `configs/r2-cors.json`.

Export generated assets below `r2_assets/` and publish them incrementally:

```bash
python3 scripts/publish_r2.py --dry-run
python3 scripts/publish_r2.py
```

The uploader never deletes remote objects. Production and development builds
resolve experiment assets below the public base URL recorded in the two tracked
Vite environment files; credentials remain only in the local AWS profile.

## Add an example

Add `configs/examples/<example-id>.json`, then run `npm run export`. The config
is the editable source of truth. `public/data/manifest.json` is regenerated and
must not be edited manually.

Every sample is emitted as its own static HTML page:

```text
https://ilyssa-syx.github.io/hl-exps-site/samples/<sample-id>/
```

Generated videos and geometry bundles belong in object storage, not Git.
`scripts/export_reconstruction.py` converts `hand_results.npz`, the object mesh,
camera intrinsics, and object poses into browser-readable typed-array buffers.

### Import CHOIR report20 results

Use Python 3.10+ with `numpy`, `trimesh`, and `Pillow`. Supply the batch manifest
explicitly; neither the browser nor the deployment build needs the CHOIR source
checkout or its model environments. `--run-root` can override the run location
recorded in the manifest.

```bash
python3 scripts/export_choir.py --manifest /path/to/choir-batch/manifest.json
npm run build
python3 scripts/publish_r2.py --dry-run
python3 scripts/publish_r2.py
```

The converter updates the existing 20 `configs/DEXYCB_REPORT_TEST/examples`
configs and stages a versioned release under
`r2_assets/experiments/20261206-choir-dexycb-report20-v1/`. It reads final PLY
meshes directly, checks every exported object pose against its final mesh,
rescales predicted intrinsics to the source RGB dimensions, and composes the
RGB-crop and selected-MANO-interval frame mappings. It supports both hand sides
without decoding or mirroring MANO again. Source-frame coverage and native
metric provenance accompany the geometry in R2. Existing published RGB videos
are reused.

After replacing D/E configs with `export:rgb-only-report-comparisons`, rerun the
CHOIR converter to restore the extra layer. Repeating the CHOIR import replaces
the same layer rather than adding duplicates. Use a new `--release` name when
publishing changed geometry, since R2 assets use immutable cache headers.

Upload R2 assets before deploying the updated frontend through the existing
GitHub Pages workflow. Deployment requires outbound network access, the
`hl-exps-r2` AWS profile, AWS CLI, and GitHub push access. Do not commit
`r2_assets/` or credentials.

Converter and metric-display regressions can be checked with:

```bash
python3 -m unittest discover -s scripts/tests
node --test scripts/tests/test_metrics.mjs
```

### Import completed HO3D CHOIR and AGILE results

For the complete 18-sequence downloaded AGILE release, use:

```bash
python3 scripts/export_agile_ho3d.py \
  --results-root /path/to/baseline_runs/AGILE \
  --timeline-manifest /path/to/ho3d18-dense-rgb-scoring-inputs/manifest.json
npm run build
```

This imports `SCENE/{SCENE-full.tar.gz,completion.json}` directly, verifies
each archive's SHA256 and size, and reads only the portable final geometry
and textured mesh. The timeline manifest supplies sequence lengths and image
dimensions; CHOIR predictions and source code are not required. All 18 sequences
must have complete, matching stride-5 frame coverage before configs are updated.
Existing RGB and all other baseline records are preserved. AGILE remains labelled
as not evaluated with the site's report evaluator.

The release is staged at `r2_assets/experiments/20261211-agile-ho3d18-v1/`.
`configs/HO3D_REPORT_STRIDE5_TEST/agile-import.json` records archive and bundle
hashes and per-sequence coverage. Upload the release to its matching R2 prefix
before publishing the frontend. Choose a new `--release` for changed geometry
because published assets use immutable cache headers.

The earlier combined importer remains available for older extracted bundles:

```bash
python3 scripts/export_ho3d_baselines.py \
  --choir-manifest /path/to/choir-dense-rgb-batch/manifest.json \
  --agile-batch /path/to/agile-batch \
  --agile-results /path/to/extracted-results
npm run build
```

The importer requires NumPy, trimesh and Pillow. The AGILE results directory
contains `SCENE/bundle/{result.json,geometry.npz,object.glb}` from each successful
`SCENE-complete.json` archive. Only completed sequences are imported. CHOIR's
dense final meshes are sampled by original frame IDs `0,5,10,...`; AGILE's saved
stride-5 frames retain their original IDs without being sampled again. Both
layers match the existing sampled RGB timeline and 30 FPS presentation. Missing
predictions remain hidden, including three sampled frames in CHOIR GSF14.
AGILE's saved camera-space hand geometry and scale-baked textured object are
preserved. Site report metrics remain unavailable until that evaluator is run.
Existing A/B metrics are retained.

Assets are staged under
`r2_assets/experiments/20261208-ho3d-choir-agile-stride5-v1/`; the release's
`export-summary.json` records per-method sequence and source-frame coverage.
Use a new `--release` when publishing changed outputs. Upload this directory
with its matching R2 prefix before deploying updated page configs.

`baselines[].views.overlay2d.rgb` is required for real samples. It points to either a
published input RGB video or, in a future schema revision, an RGB image
sequence. Camera-space overlay geometry is rendered above that RGB layer.

## 4D-HOF on HO3D

The 18 HO3D stride-5 reports show the second refinement pass of the released
4D-HOF network. The 3,590 displayed frames include frames without eligible
annotations. The original evaluator scores 3,183 frames. Its CA and IV use
5 mm surface voxels. Custom scores, contact IoU and penetration depth are
unavailable for this row.

To regenerate, use the 4D-HOF Python environment with embreex installed.
Supply the verified evaluation directory (including its frozen codebase)
and the official asset directory containing mano and ho3dv3_init. Use a
fresh release prefix and publish only that prefix before deploying the site.

```bash
python scripts/export_4dhof.py "$run" "$assets" --release "$release"
npm run build
```
