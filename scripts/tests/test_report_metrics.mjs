import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import { reportMetricsTable } from "../../src/report-metrics.js";

const root = new URL("../../", import.meta.url);
const examples = ["DEXYCB_REPORT_TEST", "HO3D_REPORT_STRIDE5_TEST"].flatMap((group) => {
  const folder = new URL(`configs/${group}/examples/`, root);
  return fs.readdirSync(folder).filter((name) => name.endsWith(".json"))
    .map((name) => JSON.parse(fs.readFileSync(new URL(name, folder))));
});

test("38 report pages render exactly one table with all methods visible", () => {
  assert.equal(examples.length, 38);
  for (const example of examples) {
    const report = example.reportMetrics;
    const html = reportMetricsTable(report);
    assert.equal((html.match(/<table /g) || []).length, 1);
    assert.equal((html.match(/<tr /g) || []).length, report.rows.length);
    assert.ok(!html.includes(" hidden"));
    assert.ok(!html.includes("data-baseline="));
    assert.deepEqual(report.columns.map((c) => c.unit), ["mm", "cm²", "cm²", "%", "%"]);
    assert.equal(new Set(report.rows.map((row) => row.baselineId)).size, report.rows.length);
    for (const baseline of example.baselines) {
      assert.ok(report.rows.some((row) => row.baselineId === baseline.id));
    }
  }
});

test("round 8 has all five paper metrics and failed CHOIR stays unavailable", () => {
  let values = 0, missing = 0;
  for (const example of examples) {
    for (const row of example.reportMetrics.rows) {
      const cells = Object.values(row.values);
      if (row.baselineId === "20-refine-parallel") {
        assert.ok(cells.every(Number.isFinite));
        assert.ok(row.evaluatedFrames > 0 && row.customEvaluatedFrames > 0);
        assert.equal(row.missingReason, undefined);
      }
      for (const value of cells) {
        if (value === null) { missing++; assert.ok(row.missingReason); }
        else { values++; assert.ok(Number.isFinite(value)); }
      }
    }
  }
  assert.equal(values, 1795);
  assert.equal(missing, 5);
  const gpmf = examples.find((e) => e.id === "ho3d-report-stride5--GPMF12");
  assert.match(gpmf.reportMetrics.rows.find((r) => r.baselineId === "choir").missingReason, /Reconstruction failed/);
});

test("zero stays numeric and missing reasons are escaped", () => {
  const html = reportMetricsTable({ columns: [{ key: "x", label: "x", unit: "%", direction: "max" }],
    rows: [{ label: "<method>", color: "#000000", evaluatedFrames: 0, values: { x: 0 },
      missingReason: '<img src=x onerror="bad">' }], note: "<note>" });
  assert.match(html, />0\.000<\/td>/);
  assert.ok(!html.includes("<img"));
  assert.match(html, /&lt;method&gt;/);
});

test("custom metrics lead the same table and remain available when paper metrics are missing", () => {
  let available = 0, unavailable = 0, noGroundTruth = 0;
  for (const example of examples) {
    const report = example.reportMetrics;
    const html = reportMetricsTable(report);
    assert.ok(html.indexOf("Custom metrics") < html.indexOf("Paper metrics"));
    assert.equal(report.customColumns.length, 7);
    assert.deepEqual(report.customColumns.map((c) => c.unit), ["cm", "cm", "cm", "ratio", "ratio", "mm", "deg"]);
    for (const row of report.rows) {
      for (const [key, value] of Object.entries(row.customValues)) {
        if (value === null) {
          unavailable++;
          const reason = row.customMissingReasons[key];
          assert.ok(reason);
          if (reason.includes("ground truth")) noGroundTruth++;
        } else {
          available++;
          assert.ok(Number.isFinite(value));
        }
      }
      if (row.baselineId === "20-refine-parallel") {
        assert.ok(Number.isFinite(row.customValues.cd_h_scored_mean_cm));
        assert.ok(Number.isFinite(row.values.CD_h_cm2));
      }
    }
  }
  assert.equal(available, 2334);
  assert.equal(unavailable, 186);
  assert.equal(noGroundTruth, 180);
});

test("Astra first-90 geometry and scoring failures stay independent on report pages", () => {
  const manifest = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const pages = manifest.examples.filter((e) => e.reportMetrics && e.dataset !== "OakInk report");
  assert.equal(pages.length, 38);
  let available = 0, paper = 0, custom = 0;
  for (const page of pages) {
    const rows = page.reportMetrics.rows.filter((r) => r.baselineId.startsWith("astra90-"));
    assert.equal(new Set(rows.map((r) => r.baselineId)).size, 6);
    assert.equal(rows.length, 6);
    for (const row of rows) {
      const layer = page.baselines.find((b) => b.id === row.baselineId);
      const missing = page.unavailableBaselines?.find((b) => b.id === row.baselineId);
      assert.notEqual(Boolean(layer), Boolean(missing));
      assert.ok(row.source.first90Score >= 90);
      if (layer) {
        available++;
        assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
        assert.ok(layer.views.scene3d.reconstruction.endsWith(
          '/' + row.source.evaluation + '/' + page.id.split('--')[1] + '/reconstruction.json'));
      }
      if (!row.missingReason) {
        assert.ok(layer && Object.values(row.values).every(Number.isFinite));
        paper++;
      }
      if (row.customEvaluatedFrames > 0) {
        assert.ok(layer && Number.isFinite(row.customValues.cd_h_scored_mean_cm));
        custom++;
      }
    }
  }
  assert.deepEqual([available, paper, custom], [213, 210, 213]);
});

test("published galleries exclude Terra, parallel refinement and five-example aliases", () => {
  const manifest = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  assert.doesNotMatch(JSON.stringify(manifest),
    /terra|refine[- ]parallel|five-refine|astra90-5-|(?:five|5)[- ]examples|stageReplay/i);
  const legacy = manifest.examples.filter((e) => e.dataset === "DexYCB" && e.split === "test");
  assert.equal(legacy.length, 20);
  for (const page of legacy) {
    assert.deepEqual(page.baselines.map((b) => b.id), ["adadex", "experiment-a"]);
  }
});

test("FM20 is hidden and FM38 preserves native Custom v3 values and official frame counts across all reports", () => {
  const manifest = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const spec = JSON.parse(fs.readFileSync(new URL("configs/astra-fm.json", root)));
  const pages = manifest.examples.filter((e) => e.reportMetrics);
  assert.equal(pages.length, 58);
  assert.doesNotMatch(JSON.stringify(manifest), /astra-fm20|q0048/);
  const fm38 = spec.runs.find((r) => r.id === "astra-fm38");
  for (const [prefix, dataset, count, frames, custom, official] of [
    ["dexycb-report--", "dexycb", 20, 1456, 1262, 255],
    ["ho3d-report-stride5--", "ho3d", 18, 3590, 3437, 3437],
    ["oakink-report--", "oakink", 20, 1510, 1510, 302],
  ]) {
    const matching = pages.filter((e) => e.id.startsWith(prefix));
    assert.equal(matching.length, count);
    assert.equal(matching.reduce((sum, e) => sum + e.frameCount, 0), frames);
    {
      const run = fm38;
      let customCount = 0, officialCount = 0;
      const source = run[dataset];
      assert.equal(Object.keys(source.sequences).length, count);
      assert.match(source.evaluation, /fm38-.*-q0014-/);
      for (const page of matching) {
        const seq = page.id.slice(prefix.length);
        const layer = page.baselines.find((item) => item.id === run.id);
        const row = page.reportMetrics.rows[2];
        assert.equal(layer.id, run.id);
        assert.equal(row.baselineId, run.id);
        assert.equal(row.source.codeSha256, run.codeSha256);
        assert.equal(row.source.customProtocol, "custom-test/v3");
        assert.equal(row.source.officialProtocol, "hoi-4dhof/v2");
        assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
        assert.equal(layer.views.scene3d.reconstruction,
          `experiments/${spec.release}/${source.evaluation}/${seq}/reconstruction.json`);
        assert.ok(layer.views.overlay2d.rgb.url.endsWith(`/${seq}/input-rgb.mp4`));
        assert.equal(source.sequences[seq].frameCount, page.frameCount);
        assert.equal(Object.keys(row.customValues).length, 7);
        assert.equal(Object.keys(row.values).length, 5);
        assert.ok([...Object.values(row.customValues), ...Object.values(row.values)].every(Number.isFinite));
        assert.ok(Number.isFinite(row.customValues.wrist_pose_rotation_mean_deg));
        assert.ok(!("cd_h_scored_mean_cm" in row.customValues));
        const html = reportMetricsTable({ ...page.reportMetrics, rows: [row] });
        assert.ok(html.includes(`>${row.customValues.cd_h_mean_cm.toFixed(4)}</td>`));
        assert.ok(html.includes(`>${row.customValues.hand_amodal_mean_iou.toFixed(4)}</td>`));
        assert.doesNotMatch(html, /Metric unavailable|>N\/A</);
        customCount += row.customEvaluatedFrames;
        officialCount += row.evaluatedFrames;
      }
      assert.equal(customCount, custom);
      assert.equal(officialCount, official);
    }
  }
});

test("the 20 OakInk reports stay separate from the 11 GT-texture examples", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const legacy = examples.filter((e) => e.dataset === "OakInk" && e.split === "test");
  const reports = examples.filter((e) => e.dataset === "OakInk report");
  assert.equal(legacy.length, 11);
  assert.equal(reports.length, 20);
  for (const page of legacy) {
    assert.deepEqual(page.baselines.map((b) => b.id), ["adadex", "experiment-1"]);
    const report = reports.find((e) => e.id === "oakink-report--" + page.id);
    assert.equal(report.frameCount, page.frameCount);
    assert.deepEqual(report.baselines[0].views.overlay2d.rgb, page.baselines[0].views.overlay2d.rgb);
  }
  assert.ok(reports.every((e) => e.baselines.length === 10 && e.reportMetrics.rows.length === 10));
});

test("Val @115 reports retain V1 timeout and all 115 valid reconstructions", () => {
  const spec = JSON.parse(fs.readFileSync(new URL("configs/astra-fm-val115.json", root)));
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const pages = examples.filter((e) => e.reportMetrics);
  assert.deepEqual(spec.runs.map((r) => r.id), ["astra-fm38-val-v1", "astra-fm38-val-v2"]);
  let available = 0;
  for (const page of pages) {
    const [prefix, seq] = page.id.split("--");
    const dataset = prefix.split("-")[0];
    for (const [index, run] of spec.runs.entries()) {
      const row = page.reportMetrics.rows[index];
      const source = run[dataset];
      const record = source.sequences[seq];
      assert.equal(row.baselineId, run.id);
      assert.equal(row.source.codeSha256, run.codeSha256);
      assert.match(source.evaluation, index ? /-v2-.*-q0061-/ : /-val-115-.*-q0053-/);
      if (!record.available) {
        assert.equal(index, 0);
        assert.equal(seq, "20200709-subject-01__20200709_142853__836212060125");
        assert.ok(!page.baselines.some((b) => b.id === run.id));
        assert.match(row.missingReason, /timed out/);
        assert.ok([...Object.values(row.values), ...Object.values(row.customValues)].every(v => v === null));
        continue;
      }
      const layer = page.baselines.find((b) => b.id === run.id);
      assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
      assert.equal(layer.views.scene3d.reconstruction,
        `experiments/${spec.release}/${source.evaluation}/${seq}/reconstruction.json`);
      assert.deepEqual(row.values, record.values);
      assert.deepEqual(row.customValues, record.customValues);
      assert.equal(page.frameCount, record.frameCount);
      available++;
    }
  }
  assert.equal(available, 115);
});

test("FM38 @115 training pages reproduce both checkpoints on the same 4,915 frames", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const { runs } = JSON.parse(fs.readFileSync(new URL("configs/astra-fm-val115.json", root)));
  const pages = examples.filter((p) => ["DexYCB Train", "HO3D Train"].includes(p.dataset));
  assert.equal(pages.length, 38);
  assert.equal(pages.filter((p) => p.dataset === "DexYCB Train").length, 20);
  assert.equal(pages.reduce((sum, p) => sum + p.frameCount, 0), 4915);
  for (const [i, run] of runs.entries()) {
    const scores = pages.map((page) => {
      const [gt, v1, v2, previous] = page.baselines;
      assert.equal(gt.id, "gt");
      assert.equal(previous?.id, page.dataset === "HO3D Train" ? "astra38" : undefined);
      const layer = [v1, v2][i];
      assert.equal(layer.id, run.id);
      assert.equal(layer.label, run.label);
      assert.deepEqual(layer.views.overlay2d.rgb, gt.views.overlay2d.rgb);
      assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
      assert.ok(layer.views.scene3d.reconstruction.endsWith("/" + run.id + "/reconstruction.json"));
      assert.equal(layer.nativeMetrics.frameCount, page.frameCount);
      assert.ok(layer.nativeMetrics.columns.every((c) => Number.isFinite(c.value)));
      return layer.nativeMetrics.columns.find((c) => c.label === "Score").value;
    });
    assert.ok(Math.abs(scores.reduce((a, b) => a + b) / pages.length - run.score) < 1e-6);
  }
});

test("Astra 20 Open Reconstruction keeps q0031 geometry and Custom scores even on SMu1", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const pages = examples.filter((e) => e.reportMetrics);
  assert.equal(pages.length, 58);
  for (const page of pages) {
    const row = page.reportMetrics.rows[3];
    assert.equal(row.baselineId, "astra-recon20-open90");
    assert.equal(row.label, "Astra 20 Open Reconstruction");
    assert.match(row.source.evaluation, /^astra-recon20-old-90-7h-r1-q0031-/);
    const layer = page.baselines.find((b) => b.id === row.baselineId);
    assert.equal(layer.label, row.label);
    assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
    assert.ok(layer.views.scene3d.reconstruction.endsWith(
      "/" + row.source.evaluation + "/" + page.id.split("--")[1] + "/reconstruction.json"));
    assert.ok(row.customEvaluatedFrames > 0 && Object.values(row.customValues).every(Number.isFinite));
    if (page.id === "ho3d-report-stride5--SMu1") {
      assert.match(row.missingReason, /non-finite/);
      assert.ok(Object.values(row.values).every((v) => v === null));
    } else {
      assert.ok(row.evaluatedFrames > 0 && Object.values(row.values).every(Number.isFinite));
    }
  }
});

test("simplified prompt q0014 publishes 53 reconstructions and preserves five failed rows", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const spec = JSON.parse(fs.readFileSync(new URL("configs/astra-recon20-simplified.json", root)));
  const [run] = spec.runs;
  const counts = { dexycb: 0, ho3d: 0, oakink: 0 };
  const pages = examples.filter((e) => e.reportMetrics);
  assert.equal(pages.length, 58);
  for (const page of pages) {
    const [prefix, seq] = page.id.split("--");
    const dataset = prefix.split("-")[0];
    const row = page.reportMetrics.rows[4];
    assert.equal(row.baselineId, "astra-recon20-simplified");
    assert.equal(row.label, "Astra 20 Open Reconstruction Simplified Prompt");
    assert.equal(row.source.evaluation, "astra-recon20-new-90-7h-r1-q0014-" + dataset + "-test");
    assert.equal(row.source.codeSha256, run.codeSha256);
    const layer = page.baselines.find((b) => b.id === row.baselineId);
    const values = [...Object.values(row.values), ...Object.values(row.customValues)];
    if (!run[dataset].sequences[seq].available) {
      assert.equal(layer, undefined);
      assert.ok(page.unavailableBaselines.some((b) => b.id === row.baselineId && b.reason === row.missingReason));
      assert.match(row.missingReason, /Inference failed/);
      assert.ok(values.every((v) => v === null));
      continue;
    }
    assert.equal(layer.label, row.label);
    assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
    assert.equal(layer.views.scene3d.reconstruction,
      `experiments/${spec.release}/${row.source.evaluation}/${seq}/reconstruction.json`);
    assert.ok(values.every(Number.isFinite));
    counts[dataset]++;
  }
  assert.deepEqual(counts, { dexycb: 17, ho3d: 16, oakink: 20 });
});

for (const [id, label, runSuffix, query, index] of [
  ["astra-recon38-mesh", "astra 38 recon open mesh prompt", "90", "q0031", 5],
  ["astra-recon38-mesh-cd", "astra 38 recon open mesh prompt + object CD 108/140", "cd-108", "q0024", 6],
  ["astra-recon38-mesh-val-cd", "astra 38 recon open mesh prompt + val + object CD 108/140", "val-cd-108", "q0023", 7],
]) {
  test(`mesh prompt ${query} covers all 58 report pages`, () => {
    const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
    const spec = JSON.parse(fs.readFileSync(new URL(`configs/${id}.json`, root)));
    const [run] = spec.runs;
    assert.equal(run.id, id);
    const counts = { dexycb: 0, ho3d: 0, oakink: 0 };
    for (const page of examples) {
      const [prefix, seq] = page.id.split("--");
      const dataset = prefix.split("-")[0];
      const rows = page.reportMetrics?.rows.filter((r) => r.baselineId === run.id) ?? [];
      const layers = page.baselines.filter((b) => b.id === run.id);
      if (!page.reportMetrics || !(dataset in counts)) {
        assert.equal(rows.length + layers.length, 0);
        continue;
      }
      assert.equal(rows.length, 1);
      assert.equal(layers.length, 1);
      const [row] = rows;
      assert.equal(row.label, label);
      assert.equal(page.reportMetrics.rows[index].baselineId, id);
      assert.equal(row.source.evaluation, `astra-recon38-amodal-mesh-${runSuffix}-7h-r1-${query}-${dataset}-test`);
      assert.equal(row.source.codeSha256, run.codeSha256);
      assert.ok([...Object.values(row.values), ...Object.values(row.customValues)].every(Number.isFinite));
      for (const view of ["overlay2d", "scene3d"]) {
        assert.equal(layers[0].views[view].reconstruction,
          `experiments/${spec.release}/${row.source.evaluation}/${seq}/reconstruction.json`);
      }
      counts[dataset]++;
    }
    assert.deepEqual(counts, { dexycb: 20, ho3d: 18, oakink: 20 });
  });
}

test("Pen + Contact checkpoints have matched layers and signed metrics on all 58 reports", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const pages = examples.filter((e) => e.reportMetrics);
  assert.equal(pages.length, 58);
  for (const q of ["q0005", "q0007"]) {
    const totals = { dexycb: 0, ho3d: 0, oakink: 0 };
    for (const page of pages) {
      const id = "astra38-pen-contact-" + q;
      const layer = page.baselines.find(b => b.id === id);
      const row = page.reportMetrics.rows.find(r => r.baselineId === id);
      const url = layer.views.scene3d.reconstruction;
      assert.equal(url, layer.views.overlay2d.reconstruction);
      assert.ok(url.endsWith("/" + row.source.evaluation + "/" + page.id.split("--")[1] + "/reconstruction.json"));
      assert.ok(row.source.evaluation.includes("-" + q + "-"));
      assert.equal(row.source.officialProtocol, "hoi-4dhof/v3");
      totals[page.id.split("-")[0]] += row.evaluatedFrames;
      const html = reportMetricsTable({ ...page.reportMetrics, rows: [row] });
      assert.match(html, /Contact IoU/);
      for (const field of ["CA", "Contact_IoU", "PD_mm", "IV_cm3"]) {
        const v = row.values[field];
        assert.ok(Number.isFinite(v));
        const formatted = ["CA", "Contact_IoU"].includes(field) ? (100 * v).toFixed(2) : v.toFixed(3);
        assert.ok(html.includes(">" + formatted + "</td>"));
      }
    }
    assert.deepEqual(totals, { dexycb: 255, ho3d: 3183, oakink: 302 });
  }
});

test("4D-HOF uses the second pass on all 18 stride-5 pages only", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const spec = JSON.parse(fs.readFileSync(new URL("configs/4dhof-ho3d.json", root)));
  let pages = 0, shown = 0, scored = 0;
  for (const page of examples) {
    const layers = page.baselines.filter(b => b.id === "4dhof");
    const rows = page.reportMetrics?.rows.filter(r => r.baselineId === "4dhof") ?? [];
    const expected = Number(page.id.startsWith("ho3d-report-stride5--"));
    assert.equal(layers.length, expected);
    assert.equal(rows.length, expected);
    if (!expected) continue;
    const scene = page.id.split("--")[1];
    const { overlay2d, scene3d } = layers[0].views;
    assert.equal(scene3d.reconstruction, `experiments/${spec.release}/${scene}/reconstruction.json`);
    assert.equal(overlay2d.reconstruction, scene3d.reconstruction);
    assert.deepEqual(overlay2d.rgb, page.baselines.find(b => b.id === "adadex").views.overlay2d.rgb);
    assert.equal(rows[0].source.predictionSha256, spec.sequences[scene].predictionSha256);
    assert.deepEqual(rows[0].customValues, {});
    assert.match(reportMetricsTable(page.reportMetrics), /4D-HOF/);
    assert.ok(Object.values(rows[0].values).every(Number.isFinite));
    shown += page.frameCount;
    scored += rows[0].evaluatedFrames;
    pages++;
  }
  assert.deepEqual([pages, shown, scored], [18, 3590, 3183]);
});

test("Astra 75 q0185 keeps all 38 reconstructions and isolates five registration failures", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const id = "astra75-fah-q0185";
  const totals = { dexycb: [0, 0], ho3d: [0, 0] };
  for (const page of examples) {
    const row = page.reportMetrics?.rows.find(r => r.baselineId === id);
    const layer = page.baselines.find(b => b.id === id);
    assert.equal(Boolean(row), Boolean(layer));
    if (!row) continue;
    const stats = totals[page.id.split("-")[0]];
    stats[0]++;
    assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
    assert.ok(Number.isFinite(row.customValues.wa_mpjpe_mean_mm));
    assert.ok(Number.isFinite(row.customValues.contact_iou_mean_iou));
    const html = reportMetricsTable({ ...page.reportMetrics, rows: [row] });
    assert.match(html, /WA-MPJPE/);
    if (row.missingReason) {
      stats[1]++;
      assert.match(html, /Invalid registration scale/);
      assert.ok(Object.values(row.values).every(v => v === null));
    } else assert.ok(Object.values(row.values).every(Number.isFinite));
  }
  assert.deepEqual(totals, { dexycb: [20, 4], ho3d: [18, 1] });
});

test("Revised B q0085 exposes both metric sets and both views on 38 test pages", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const id = "astra75-revised-b-q0085";
  const counts = { dexycb: 0, ho3d: 0 };
  for (const page of examples) {
    const rows = page.reportMetrics?.rows.filter(r => r.baselineId === id) ?? [];
    const layers = page.baselines.filter(b => b.id === id);
    const expected = /^(dexycb-report|ho3d-report-stride5)--/.test(page.id);
    assert.equal(rows.length, Number(expected));
    assert.equal(layers.length, Number(expected));
    if (!expected) continue;
    const [dataset] = page.id.split("-");
    counts[dataset]++;
    const { overlay2d, scene3d } = layers[0].views;
    assert.equal(overlay2d.reconstruction, scene3d.reconstruction);
    assert.ok(scene3d.reconstruction.endsWith("/" + rows[0].source.evaluation + "/" + page.id.split("--")[1] + "/reconstruction.json"));
    for (const values of [rows[0].values, rows[0].customValues]) {
      assert.equal(Object.keys(values).length, 9);
      assert.ok(Object.values(values).every(Number.isFinite));
    }
  }
  assert.deepEqual(counts, { dexycb: 20, ho3d: 18 });
});

test("Fixed K compares each of five frozen candidates with both cameras on 38 pages", () => {
  const { examples } = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const pairs = ["a-geometry", "b-geometry", "c-geometry", "d-geometry", "a-physics"];
  const counts = { dexycb: 0, ho3d: 0 };
  for (const page of examples) {
    const layers = page.baselines.filter(b => b.id.startsWith("fixed-k-75-"));
    const rows = page.reportMetrics?.rows.filter(r => r.baselineId.startsWith("fixed-k-75-")) ?? [];
    if (!/^(dexycb-report|ho3d-report-stride5)--/.test(page.id)) {
      assert.equal(layers.length + rows.length, 0);
      continue;
    }
    counts[page.id.split("-")[0]]++;
    assert.deepEqual(layers.map(l => l.id), rows.map(r => r.baselineId));
    assert.equal(rows.length, 10);
    const html = reportMetricsTable(page.reportMetrics);
    assert.match(html, /Absolute ADD-S/);
    assert.match(html, /Absolute wrist/);
    for (const [i, pair] of pairs.entries()) {
      const [gt, moge] = rows.slice(2 * i, 2 * i + 2);
      assert.ok(gt.baselineId.startsWith("fixed-k-75-" + pair + "-gt-"));
      assert.equal(gt.baselineId.replace("-gt-", "-moge-"), moge.baselineId);
      assert.equal(gt.source.codeSha256, moge.source.codeSha256);
      assert.notEqual(gt.source.evaluation, moge.source.evaluation);
    }
    for (const [index, row] of rows.entries()) {
      const { overlay2d, scene3d } = layers[index].views;
      assert.equal(overlay2d.reconstruction, scene3d.reconstruction);
      assert.ok(scene3d.reconstruction.endsWith("/" + row.source.evaluation + "/" + page.id.split("--")[1] + "/reconstruction.json"));
      assert.equal(Object.keys(row.values).length, 9);
      assert.equal(Object.keys(row.customValues).length, 11);
      assert.ok([...Object.values(row.customValues), ...Object.values(row.values)].every(Number.isFinite));
    }
  }
  assert.deepEqual(counts, { dexycb: 20, ho3d: 18 });
});
