import assert from "node:assert/strict";
import test from "node:test";
import { comparisonMetrics, metricValue } from "../../src/metrics.js";

test("adding an unevaluated CHOIR layer retains columns and existing best scores", () => {
  const columns = [
    { label: "error", direction: "min", value: (m) => m.error.mean },
    { label: "IoU", direction: "max", value: (m) => m.iou.mean },
    { label: "optional", direction: "min", value: (m) => m.optional.mean },
  ];
  const baselines = [
    { id: "D1", metrics: { error: { mean: 2 }, iou: { mean: 0.8 } } },
    { id: "D2", metrics: { error: { mean: 0 }, iou: { mean: 0.7 } } },
    { id: "choir", metricStatus: "not-evaluated" },
  ];
  const actual = comparisonMetrics(columns, baselines);
  assert.deepEqual(actual.map(({ label, best }) => ({ label, best })), [
    { label: "error", best: 0 }, { label: "IoU", best: 0.8 },
  ]);
  assert.equal(metricValue(actual[0], baselines[2]), null);
});

test("null and nonfinite values cannot win a metric", () => {
  const columns = [{ label: "error", direction: "min", value: (m) => m.value }];
  const actual = comparisonMetrics(columns, [
    { metrics: { value: null } }, { metrics: { value: NaN } },
    { metrics: { value: Infinity } }, { metrics: { value: 12 } },
  ]);
  assert.equal(actual.length, 1);
  assert.equal(actual[0].best, 12);
});
