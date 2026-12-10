import assert from "node:assert/strict";
import test from "node:test";
import { replayExample, replayPanel, replaySidebarLink, selectedStageIndex } from "../../src/stage-replay.js";

const baseline = { id: "20-refine-parallel", label: "20 refine parallel", views: {
  overlay2d: { rgb: { url: "rgb.mp4" }, reconstruction: "original.json" },
  scene3d: { reconstruction: "original.json" },
} };
const source = { id: "sample", baselines: [baseline],
  stageReplay: { baselineId: baseline.id, data: "replay.json" } };
const replay = { baselineId: baseline.id, stages: Array.from({ length: 24 }, (_, i) => ({
  label: `Stage ${i}`, reconstruction: `stage-${i}.json`, cdH: 100 - i,
  deltaCdH: i ? -1 : null, eligibleFrames: 59, operations: [], frameCdH: {},
})), originalCdH: 108.36, finalCdH: 108.40, inputNote: "Input initialized", endpointEqual: false };

test("replay link is a compact separate anchor only for its own baseline", () => {
  const link = replaySidebarLink(source, baseline, "/sample/stage-replay/");
  assert.match(link, /^<a class="stage-replay-link"/);
  assert.doesNotMatch(link, /data-baseline=|baseline-toggle/);
  assert.equal(replaySidebarLink(source, { id: "other" }, "/"), "");
});

test("stage selection loads only selected, previous and original geometry", () => {
  const current = replayExample(source, replay, 10);
  assert.equal(current.baselines.length, 3);
  assert.equal(current.baselines[0].views.overlay2d.reconstruction, "stage-10.json");
  assert.equal(current.baselines[1].views.scene3d.reconstruction, "stage-9.json");
  assert.equal(current.baselines[2].views.scene3d.reconstruction, "original.json");
  assert.equal(replayExample(source, replay, 0).baselines.length, 2);
  assert.equal(source.baselines[0].id, "20-refine-parallel");
});

test("invalid stage links safely select the first stage", () => {
  for (const invalid of [null, -1, 24, "bad", 1.5]) assert.equal(selectedStageIndex(invalid, 24), 0);
  assert.equal(selectedStageIndex("23", 24), 23);
});

test("source snippets are escaped and metric units are explicit", () => {
  const data = structuredClone(replay);
  data.stages[0].operations = [{ code: 'x < 3; <script>alert("x")</script>', module: "test", changed: true }];
  const panel = replayPanel(data, 0);
  assert.doesNotMatch(panel, /<script>/);
  assert.match(panel, /&lt;script&gt;/);
  assert.match(panel, /prediction-to-GT intrinsics/);
  assert.match(panel, /cm²/);
  assert.match(panel, /not video segments/);
});
