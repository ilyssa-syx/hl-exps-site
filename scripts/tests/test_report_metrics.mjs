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
  const pages = manifest.examples.filter((e) => e.reportMetrics);
  assert.equal(pages.length, 38);
  let available = 0, paper = 0, custom = 0;
  for (const page of pages) {
    const rows = page.reportMetrics.rows.filter((r) => r.baselineId.startsWith("astra90-"));
    assert.equal(new Set(rows.map((r) => r.baselineId)).size, 12);
    assert.equal(rows.length, 12);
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
  assert.deepEqual([available, paper, custom], [438, 429, 434]);
});

test("Terra reuses 5 Open layers and distinguishes Best, 170 min and Mask Compat", () => {
  const manifest = JSON.parse(fs.readFileSync(new URL("public/data/manifest.json", root)));
  const pages = manifest.examples.filter((e) => e.reportMetrics);
  assert.equal(pages.length, 38);
  let geometry = 0, custom = 0, paper = 0;
  for (const page of pages) {
    const rows = page.reportMetrics.rows.filter((r) => r.label.startsWith("Terra "));
    assert.equal(rows.filter((r) => r.label.includes("Best")).length, 12);
    assert.equal(rows.filter((r) => r.label.includes("170 min")).length, 3);
    assert.equal(new Set(rows.map((r) => r.baselineId)).size, 15);
    for (const row of rows) {
      const layer = page.baselines.find((b) => b.id === row.baselineId);
      if (row.baselineId.startsWith("five-refine-")) {
        assert.match(layer.label, /^Terra 5 Open/);
        continue;
      }
      if (!layer) {
        assert.equal(page.id, "ho3d-report-stride5--MC1");
        assert.equal(row.baselineId, "terra-best-5-enpire-r2");
        assert.ok(page.unavailableBaselines.some((b) => b.id === row.baselineId));
        assert.ok(row.missingReason);
        continue;
      }
      geometry++;
      assert.equal(layer.label, row.label);
      assert.equal(layer.views.overlay2d.reconstruction, layer.views.scene3d.reconstruction);
      assert.ok(layer.views.scene3d.reconstruction.endsWith(
        "/" + row.source.evaluation + "/" + page.id.split("--")[1] + "/reconstruction.json"));
      if (layer.id === "terra-best-20-enpire-r2") {
        assert.match(layer.label, /Mask Compat/);
        assert.match(row.source.evaluation, /mask-compat-q0017/);
      }
      if (row.customEvaluatedFrames > 0) custom++;
      if (!row.missingReason && Object.values(row.values).every(Number.isFinite)) paper++;
    }
  }
  assert.deepEqual([geometry, custom, paper], [455, 455, 451]);
});
