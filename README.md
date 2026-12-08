# HL Experiment Viewer

Static, sequence-level viewer for HOI reconstruction outputs. The finalized test
catalog contains all 20 DexYCB test sequences, the 11-sequence OakInk SP0
GT-texture test set, and all 13 sequences from `HO3D_v3-TEST`. DexYCB uses this
four-method comparison:

- **AdaDex** (dataset-provided input reconstruction);
- **Experiment A** (formerly baseline + lower batch; epoch 0 / iteration 28);
- **Experiment B** (`run-20261113-five-case-from-zero`, query 154 refinement);
- **Experiment C** (formerly 5 examples overfitting reconstruction; stitched query 154).

OakInk retains its existing AdaDex, Experiment 1, and Experiment 2 comparison.
All other methods are omitted from the finalized DexYCB and OakInk test pages.
Each sample has one
shareable page containing:

- calibrated 2D reconstruction overlays;
- a free-camera 3D reconstruction view;
- per-sequence evaluation-v12 metric tables for every baseline;
- independently toggleable experiment overlays in 2D and 3D;
- one shared sequence timeline.

All samples use their real input RGB, MANO hand mesh, object mesh, and per-frame
camera-space transforms.

The OakInk pages are restricted to the same 11-sequence GT-texture test set used
by the frozen final evaluator, so all six methods share identical inputs and
targets.

The catalog also has a dedicated **5 examples train overfit** section for five
fixed DexYCB training sequences. Those pages compare AdaDex with two earlier
five-case experiments and the best candidates from six independent seven-hour
RGB-only overfit runs:

- **Experiment B** (`run-20261113-five-case-from-zero`, query 150);
- **Experiment C** (`run-20261121-five-case-rgb-unitless-textured-mesh-adapt-v1`, query 40);
- **D1**, **D2**, and **D3** (queries 138, 162, and 168);
- **E1**, **E2**, and **E3** (train-GT-assisted queries 199, 139, and 175).

D1–D3 and E1–E3 share the same frozen dataset, sequence set, evaluator, and
scorer. AdaDex and Experiments B/C use earlier refinement-v12 evaluations and
are shown as context rather than as fully protocol-matched comparisons.

Two additional report-test sections keep newly rerun sequences separate from
the legacy test galleries:

- **DexYCB report test** contains 20 RGB-only sequences with D1–D3 and the
  train-GT-assisted E1–E3 repeats. E3 has frozen predictions for 18 sequences;
  its two missing predictions are shown as unavailable rather than synthesized.
  These pages also include **CHOIR**, using RGB and the first-frame GT object
  mask, from `dexycb20-raw-firstmask-20261206`;
- **HO3D report test · stride 5** contains 18 RGB-only sequences with R1, R2,
  and R3, exporting only every fifth source frame while playing the sampled
  timeline at 30 FPS. Completed CHOIR (17 sequences) and AGILE (9 sequences)
  reconstructions are additional toggleable layers on these same pages.

These RGB-only datasets have no initial reconstruction, so their pages use the
input RGB as the visualization background and expose the available run results
as toggleable reconstruction layers.

The CHOIR export preserves the complete original 1,456-frame report timeline.
Its final predictions cover 1,281 frames; the other 175 frames have no CHOIR
geometry. Its native in-the-wild metrics appear in a separate table. CHOIR's
evaluation-v12 cells remain unavailable until that evaluator is run; existing
D/E metrics retain their columns and best-score highlighting.

## Development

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
