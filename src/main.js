import meshData from "../configs/mesh75-q0056.json";
import "./style.css";
import { Preview2D } from "./preview-2d.js";
import { loadReconstruction } from "./reconstruction-data.js";
import { comparisonMetrics, metricValue } from "./metrics.js";
import { reportMetricsTable } from "./report-metrics.js";
import { selectedStageIndex, replayExample, replaySidebarLink, replayPanel } from "./stage-replay.js";

const base = import.meta.env.BASE_URL;
const assetBase = import.meta.env.VITE_ASSET_BASE_URL || base;
const versionedAsset = (path) => `${base}${path}?v=${encodeURIComponent(__BUILD_ID__)}`;
const experimentAsset = (path) => {
  if (__LOCAL_NU__ && path.startsWith("experiments/20261227-astra75-v3-nu-test-v1/")) {
    return versionedAsset(`assets/${path}`);
  }
  if (__LOCAL_RECON75__ && path.startsWith("experiments/recon75-q0185/")) {
    return versionedAsset(`assets/${path}`);
  }
  return `${assetBase}${path}?v=${encodeURIComponent(__BUILD_ID__)}`;
};
const manifestPath = document.body.dataset.manifest || "data/manifest.json";
const catalogPath = document.body.dataset.catalog || "";
const response = await fetch(versionedAsset(manifestPath), { cache: "no-store" });
if (!response.ok) throw new Error(`Could not load manifest: ${response.status}`);
const manifest = await response.json();
const sourceExample = manifest.examples.find((item) => item.id === document.body.dataset.sampleId);
if (!sourceExample) throw new Error(`Unknown sample page: ${document.body.dataset.sampleId}`);
const segmentId = document.body.dataset.segmentId;
const segment = segmentId ? sourceExample.segments?.find((item) => item.id === segmentId) : null;
if (segmentId && !segment) throw new Error(`Unknown segment page: ${sourceExample.id}/${segmentId}`);
let example = segment ? {
  ...sourceExample,
  ...segment,
  label: `${sourceExample.label} · ${segment.label}`,
  description: `${sourceExample.description} Segment frames ${segment.startFrame}–${segment.endFrame - 1}.`,
  baselines: segment.baselines.map((item) => ({
    ...sourceExample.baselines.find((baseline) => baseline.id === item.id),
    ...item,
  })),
} : sourceExample;
const isSegment = Boolean(segment);
const isReplay = document.body.dataset.stageReplay === "true";
const hasMesh = manifestPath === "data/manifest.json" && Object.hasOwn(meshData.items, example.id);
const pageParams = new URLSearchParams(window.location.search);
let replay = null;
let replayIndex = 0;
if (isReplay) {
  if (!sourceExample.stageReplay) throw new Error("No stage replay for this sequence");
  const replayResponse = await fetch(experimentAsset(sourceExample.stageReplay.data));
  if (!replayResponse.ok) throw new Error(`Could not load stage replay: ${replayResponse.status}`);
  replay = await replayResponse.json();
  replayIndex = selectedStageIndex(pageParams.get("stage"), replay.stages.length);
  example = replayExample(sourceExample, replay, replayIndex);
}

const catalog = manifest.catalog || {};
const palette = ["#55a7ff", "#ff6f91", "#62e0c5", "#f6c85f"];
const colors = Object.fromEntries(example.baselines.map((item, index) => [
  item.id, item.color || palette[index % palette.length],
]));
const direct = example.directReconstruction === true;
const initialLayer = direct ? example.baselines[0].id : example.defaultBaseline;
const selected = new Set(initialLayer ? [initialLayer] : []);
const reconstructionCache = new Map();
const reconstructionFor = (item) => {
  if (!reconstructionCache.has(item.id)) {
    reconstructionCache.set(item.id, loadReconstruction(experimentAsset(item.views.overlay2d.reconstruction)));
  }
  return reconstructionCache.get(item.id);
};
const layers = example.baselines.map((item) => ({
  id: item.id, label: item.label, color: colors[item.id], load: () => reconstructionFor(item),
}));
const rgbUrl = experimentAsset(example.baselines[0].views.overlay2d.rgb.url);
const exampleIndex = manifest.examples.findIndex((item) => item.id === example.id);
const neighbor = (offset) => manifest.examples[(exampleIndex + offset + manifest.examples.length) % manifest.examples.length];
const sampleHref = (sample) => `${base}${catalog.sampleRoot || "samples"}/${encodeURIComponent(sample.id)}/`;
const sequenceHref = `${base}${catalog.sampleRoot || "samples"}/${encodeURIComponent(sourceExample.id)}/`;
const segmentIndex = isSegment ? sourceExample.segments.findIndex((item) => item.id === segment.id) : -1;
const segmentNeighborHref = (offset) => {
  const segments = sourceExample.segments;
  const item = segments[(segmentIndex + offset + segments.length) % segments.length];
  return `${sequenceHref}segments/${encodeURIComponent(item.id)}/`;
};

const replayHref = `${sequenceHref}stage-replay/`;
const baselineControls = example.baselines.map((item) => {
  const replayLink = !isReplay ? replaySidebarLink(sourceExample, item, replayHref) : "";
  const toggle = `
  <button class="baseline-toggle" data-baseline="${item.id}" aria-pressed="false" style="--baseline:${colors[item.id]}">
    <i></i><span>${item.label}</span><small>${item.views.spider ? "2D · 3D · SPIDER" : "2D · 3D"}</small>
  </button>`;
  return replayLink ? `<div class="baseline-with-replay">${toggle}${replayLink}</div>` : toggle;
}).join("") + (example.unavailableBaselines || []).map((item) => `
  <button class="baseline-toggle" disabled aria-pressed="false" style="--baseline:${item.color}" title="${item.reason}">
    <i></i><span>${item.label}</span><small>UNAVAILABLE</small>
  </button>`).join("");
const layerChips = example.baselines.map((item) => `
  <button class="layer-chip" data-baseline="${item.id}" aria-pressed="false" style="--baseline:${colors[item.id]}"><i></i>${item.label}</button>`).join("");
const spiderCards = example.baselines.filter((item) => item.views.spider).map((item) => {
  const spider = item.views.spider;
  return `<article class="spider-run" hidden data-baseline="${item.id}" style="--baseline:${colors[item.id]}">
    <div class="spider-head">
      <div><i class="baseline-dot"></i><strong>${item.label}</strong><span class="status evaluated">evaluated</span><small>${spider.robot} · ${spider.embodiment}</small></div>
    </div>
    <video class="spider-video" data-src="${experimentAsset(spider.video)}" controls muted playsinline preload="none"></video>
  </article>`;
}).join("");

const metricColumns = comparisonMetrics([
  { label: "ADD-S", unit: "cm", direction: "min", value: (m) => m.addAligned.mean },
  { label: "Object amodal IoU", unit: "", direction: "max", value: (m) => m.objectAmodalIou.mean, digits: 4 },
  { label: "Hand amodal IoU", unit: "", direction: "max", value: (m) => m.handAmodalIou.mean, digits: 4 },
  { label: "Hand scored IoU", unit: "", direction: "max", value: (m) => m.handAmodalIou.scoredMean, digits: 4 },
  { label: "CD-H", unit: "cm", direction: "min", value: (m) => m.cdH.mean },
  { label: "CD-H scored", unit: "cm", direction: "min", value: (m) => m.cdH.scoredMean },
  { label: "Obj-rel", unit: "cm", direction: "min", value: (m) => m.objRel.mean },
  { label: "Wrist trans.", unit: "mm", direction: "min", value: (m) => m.wristTranslation.mean },
  { label: "Wrist rot.", unit: "deg", direction: "min", value: (m) => m.wristRotation.mean },
], example.baselines);
const scoreUnit = example.baselines[0].nativeMetrics?.columns.find((c) => c.label === "Score")?.unit ?? "/ 135";
const trainingScore = (item) => item.nativeMetrics?.columns.find(
  (column) => column.label === "Score" && column.unit === scoreUnit
)?.value;
const scores = example.baselines.map(trainingScore).filter(Number.isFinite);
const scoreHeader = scores.length ? `<th>Score<small>↑ · ${scoreUnit}</small></th>` : "";
const scoreCell = (item) => {
  if (!scores.length) return "";
  const score = trainingScore(item);
  if (!Number.isFinite(score)) return "<td>—</td>";
  return `<td class="${score === Math.max(...scores) ? "best" : ""}">${score.toFixed(3)}</td>`;
};
const metricTable = `<div class="metric-scroll"><table class="metric-table">
  <thead><tr><th>Baseline</th>${scoreHeader}${metricColumns.map((metric) => `<th>${metric.label}<small>${metric.direction === "max" ? "↑" : "↓"}${metric.unit ? ` · ${metric.unit}` : ""}</small></th>`).join("")}</tr></thead>
  <tbody>${example.baselines.map((item) => `<tr hidden data-baseline="${item.id}" style="--baseline:${colors[item.id]}">
    <th><i></i>${item.label}</th>${scoreCell(item)}${metricColumns.map((metric) => {
      const value = metricValue(metric, item);
      if (!Number.isFinite(value)) return `<td title="${item.metricNote || "Not evaluated"}">—</td>`;
      return `<td class="${value === metric.best ? "best" : ""}">${value.toFixed(metric.digits ?? 3)}</td>`;
    }).join("")}</tr>`).join("")}</tbody>
</table></div><p class="metric-note">${example.metricNote || catalog.metricNote || "Per-sequence means from evaluation v12. Missing eligible hand predictions score 0 in scored metrics; raw means include evaluated frames only."}${example.unavailableBaselines?.length ? ` Unavailable: ${example.unavailableBaselines.map((item) => item.label).join(", ")}.` : ""}</p>`;
const nativeMetricTables = example.baselines.filter((item) => item.nativeMetrics).map((item) => {
  const native = item.nativeMetrics;
  return `<section class="native-metrics" hidden data-baseline-panel="${item.id}" style="--baseline:${colors[item.id]}">
    <div class="metrics-heading"><h2>${native.label}</h2><p>${native.frameCount} reconstructed frames</p></div>
    <div class="metric-scroll"><table class="metric-table native-metric-table">
      <thead><tr><th>Baseline</th>${native.columns.map((column) => `<th>${column.label}<small>${column.unit}</small></th>`).join("")}</tr></thead>
      <tbody><tr><th><i></i>${item.label}</th>${native.columns.map((column) => `<td>${column.value.toFixed(3)}</td>`).join("")}</tr></tbody>
    </table></div><p class="metric-note">${native.note} ${item.metricNote || ""}</p>
  </section>`;
}).join("");
const coverageNotes = example.baselines.filter((item) => item.coverageNote).map((item) =>
  `<p class="coverage-note" hidden data-baseline-panel="${item.id}">${item.coverageNote}</p>`
).join("");

const app = document.querySelector("#app");
app.classList.toggle("report-page", Boolean(example.reportMetrics) && !example.hideMetrics);
app.innerHTML = `
  <aside class="sidebar">
    <a class="brand" href="${base}${catalogPath}"><span class="brand-mark">HL</span><span><strong>Experiments</strong><small>${direct ? "self-recorded" : example.split.startsWith("train") ? "training comparison" : "test comparison"}</small></span></a>
    <div class="sidebar-label">${direct ? "Reconstruction" : "Visible baselines"}</div>
    <nav class="baseline-controls">${baselineControls}</nav>
    <p class="sidebar-hint">${direct ? "Toggle Astra to show or hide the reconstruction." : initialLayer ? "Toggle the prediction and reference to compare them separately or together." : "No baselines selected by default. Select a baseline to load and show it; select again to hide it."}</p>
    <a class="repo-link" href="https://github.com/ilyssa-syx/hl-exps-site">GitHub repository ↗</a>
  </aside>
  <main>
    <div class="sample-nav"><a href="${isSegment || isReplay ? sequenceHref : `${base}${catalogPath}`}">← ${isReplay ? "sequence comparison" : isSegment ? "sequence metrics" : "all samples"}</a><span><a href="${isSegment ? segmentNeighborHref(-1) : sampleHref(neighbor(-1))}">← previous</a><a href="${isSegment ? segmentNeighborHref(1) : sampleHref(neighbor(1))}">next →</a></span></div>
    <header class="topbar">
      <div><div class="eyebrow">${example.dataset} / ${example.split} / ${direct ? "hand–object interaction" : "baseline comparison"}</div><h1>${example.label}</h1><p>${example.description}</p></div>
      <div class="meta"><span><small>object</small>${example.objectName}</span><span><small>frames</small>${example.frameCount}</span><span><small>fps</small>${example.fps}</span></div>
    </header>
    ${isReplay ? replayPanel(replay, replayIndex) : ""}
    <section class="workspace">
      <div class="tabs" role="tablist" aria-label="Visualization type">
        <button class="tab active" data-tab="overlay" role="tab">2D overlay</button>
        <button class="tab" data-tab="scene" role="tab">3D reconstruction</button>
        ${hasMesh ? '<button class="tab" data-tab="mesh" role="tab">Mesh</button>' : ""}
        ${spiderCards ? `<button class="tab" data-tab="spider" role="tab">SPIDER</button>` : ""}
      </div>
      <div class="panel active" data-panel="overlay">
        <div class="stage single overlay-stage"><video id="input-rgb" src="${rgbUrl}" preload="auto" muted playsinline></video><canvas id="overlay-canvas"></canvas><span class="stage-tag">${direct ? "INPUT RGB" : "INPUT RGB + SELECTED BASELINES"}</span></div>
        <div class="layer-row baseline-legend">${layerChips}</div>
      </div>
      <div class="panel" data-panel="scene" hidden>
        <div class="stage single scene-stage">
          <canvas id="scene-canvas" tabindex="0" aria-label="Interactive 3D reconstruction. Drag to rotate, scroll to zoom, and right-drag to pan."></canvas>
          <span class="stage-tag">${direct ? "" : "SELECTED BASELINES · "}CAMERA-SPACE GEOMETRY</span>
          <div class="scene-controls" aria-label="3D navigation help">
            <span><b>drag</b> rotate</span><span><b>scroll</b> zoom</span><span><b>right-drag</b> pan</span>
            <button id="reset-view" type="button">Reset view</button>
          </div>
        </div>
        <div class="layer-row baseline-legend">${layerChips}</div>
      </div>
      ${hasMesh ? '<div class="panel" data-panel="mesh" hidden></div>' : ""}
      ${spiderCards ? `<div class="panel" data-panel="spider" hidden><div class="spider-stack">${spiderCards}</div><p class="spider-empty" hidden>No successful SPIDER rollout for the selected baselines.</p></div>` : ""}
      <div class="transport"><button id="play" aria-label="Play sequence">▶</button><span id="frame">000 / ${String(example.frameCount - 1).padStart(3, "0")}</span><input id="timeline" type="range" min="0" max="${example.frameCount - 1}" value="0" aria-label="Sequence frame" /><span id="time">0.00 s</span></div>
      ${coverageNotes}
      ${isSegment || example.hideMetrics ? "" : `<div class="metrics-inline">
        <div class="metrics-heading"><div><div class="eyebrow">${example.metricLabel || catalog.metricLabel || "Evaluation v12"}</div><h2>Per-sequence metrics</h2></div><p>${example.reportMetrics ? "All methods · full sequence" : "Mean performance for this sequence across the selected baselines."}</p></div>
        ${example.reportMetrics ? reportMetricsTable(example.reportMetrics) : metricTable + nativeMetricTables}
      </div>`}
    </section>
  </main>`;

const inputRgb = document.querySelector("#input-rgb");
const overlayCanvas = document.querySelector("#overlay-canvas");
let preview2d;
try {
  preview2d = new Preview2D(overlayCanvas, inputRgb, layers, (_error, layer) => {
    document.querySelector(".overlay-stage .stage-tag").textContent =
      `OVERLAY LOAD ERROR · ${layer.label}`;
  });
} catch (error) {
  console.error(error);
  overlayCanvas.hidden = true;
  document.querySelector(".overlay-stage .stage-tag").textContent = "INPUT RGB · WEBGL OVERLAY UNAVAILABLE";
  preview2d = { setVisible() {}, setProgress() {}, dispose() {} };
}
if (selected.size) preview2d.setVisible(selected);
let sceneViewer = null;
let sceneLoading = null;
let activeTab = "overlay";
let currentFrame = isReplay && Number.isFinite(Number(pageParams.get("frame")))
  ? Math.max(0, Math.min(example.frameCount - 1, Math.round(Number(pageParams.get("frame"))))) : 0;
let playing = false;
let videoCallback = null;
let animationFrame = null;

function ensureSceneViewer() {
  if (sceneViewer) return Promise.resolve(sceneViewer);
  sceneLoading ??= import("./scene-viewer.js").then(({ SceneViewer }) => {
    sceneViewer = new SceneViewer(document.querySelector("#scene-canvas"), layers);
    sceneViewer.setVisible(selected);
    sceneViewer.setProgress(currentFrame / Math.max(1, example.frameCount - 1));
    return sceneViewer;
  });
  return sceneLoading;
}

function updateSpider() {
  const cards = [...document.querySelectorAll(".spider-run")];
  let visible = 0;
  cards.forEach((card) => {
    const show = selected.has(card.dataset.baseline);
    card.hidden = !show;
    const video = card.querySelector("video");
    if (!show) video.pause();
    if (show && activeTab === "spider" && !video.src) { video.src = video.dataset.src; video.load(); }
    if (show) visible += 1;
  });
  const empty = document.querySelector(".spider-empty");
  if (empty) empty.hidden = visible !== 0;
}

function updateBaselineControls() {
  document.querySelectorAll("[data-baseline]").forEach((control) => {
    if (control.matches("button")) control.setAttribute("aria-pressed", String(selected.has(control.dataset.baseline)));
    if (control.matches("tr")) control.hidden = !selected.has(control.dataset.baseline);
  });
  document.querySelectorAll("[data-baseline-panel]").forEach((panel) => {
    panel.hidden = !selected.has(panel.dataset.baselinePanel);
  });
}

function toggleBaseline(id) {
  if (selected.has(id)) selected.delete(id); else selected.add(id);
  updateBaselineControls();
  preview2d.setVisible(selected);
  sceneViewer?.setVisible(selected);
  updateSpider();
  setFrame(currentFrame, false, true);
}

document.querySelectorAll(".baseline-toggle, .layer-chip").forEach((button) => button.addEventListener("click", () => toggleBaseline(button.dataset.baseline)));
document.querySelector("#reset-view").addEventListener("click", () => sceneViewer?.resetView());
const tabs = [...document.querySelectorAll(".tab")];
const panels = [...document.querySelectorAll(".panel")];
tabs.forEach((tab) => tab.addEventListener("click", () => {
  activeTab = tab.dataset.tab;
  tabs.forEach((item) => item.classList.toggle("active", item === tab));
  panels.forEach((panel) => { const active = panel.dataset.panel === activeTab; panel.hidden = !active; panel.classList.toggle("active", active); });
  document.querySelector(".transport").hidden = activeTab === "spider" || activeTab === "mesh";
  if (activeTab === "mesh") {
    stopPlayback();
    const panel = document.querySelector('[data-panel="mesh"]');
    if (!panel.hasChildNodes()) {
      panel.textContent = "Loading mesh viewer…";
      import("./static-mesh.js").then(({ showMesh }) => showMesh(panel, example.id))
        .catch(() => { panel.textContent = "Could not load mesh viewer."; });
    }
    return;
  }
  if (activeTab === "scene") void ensureSceneViewer();
  if (activeTab === "spider") { stopPlayback(); updateSpider(); }
  else setFrame(currentFrame, false, true);
}));

const timeline = document.querySelector("#timeline");
const frameLabel = document.querySelector("#frame");
const timeLabel = document.querySelector("#time");
const play = document.querySelector("#play");
function setFrame(frame, seekVideo = true, force = false) {
  const safeFrame = Math.max(0, Math.min(example.frameCount - 1, Math.round(frame)));
  if (!force && safeFrame === currentFrame) return;
  currentFrame = safeFrame;
  timeline.value = safeFrame;
  const progress = safeFrame / Math.max(1, example.frameCount - 1);
  if (activeTab === "overlay") preview2d.setProgress(progress);
  if (activeTab === "scene") sceneViewer?.setProgress(progress);
  frameLabel.textContent = `${String(safeFrame).padStart(3, "0")} / ${String(example.frameCount - 1).padStart(3, "0")}`;
  timeLabel.textContent = `${(safeFrame / example.fps).toFixed(2)} s`;
  if (isReplay) {
    const sourceFrame = replay.sourceFrameIndices[safeFrame];
    const value = replay.stages[replayIndex].frameCdH[String(sourceFrame)];
    document.querySelector("#replay-frame-cdh").textContent = Number.isFinite(value) ? `${value.toFixed(2)} cm` : "Not eligible";
  }
  if (seekVideo && Number.isFinite(inputRgb.duration)) inputRgb.currentTime = Math.min(Math.max(0, inputRgb.duration - 0.001), safeFrame / example.fps);
}
function cancelFrameUpdates() {
  if (videoCallback !== null && inputRgb.cancelVideoFrameCallback) inputRgb.cancelVideoFrameCallback(videoCallback);
  if (animationFrame !== null) cancelAnimationFrame(animationFrame);
  videoCallback = null;
  animationFrame = null;
}
function scheduleFrameUpdate() {
  if (!playing || document.hidden) return;
  if (inputRgb.requestVideoFrameCallback) {
    videoCallback = inputRgb.requestVideoFrameCallback((_now, metadata) => { videoCallback = null; setFrame(Math.round(metadata.mediaTime * example.fps), false); scheduleFrameUpdate(); });
  } else {
    animationFrame = requestAnimationFrame(() => { animationFrame = null; setFrame(Math.round(inputRgb.currentTime * example.fps), false); scheduleFrameUpdate(); });
  }
}
function stopPlayback() { playing = false; inputRgb.pause(); play.textContent = "▶"; cancelFrameUpdates(); }
timeline.addEventListener("input", () => setFrame(Number(timeline.value)));
play.addEventListener("click", () => {
  if (playing) { stopPlayback(); return; }
  if (inputRgb.ended || currentFrame >= example.frameCount - 1) { inputRgb.currentTime = 0; setFrame(0, false, true); }
  playing = true; play.textContent = "❚❚";
  inputRgb.play().then(scheduleFrameUpdate).catch(stopPlayback);
});
inputRgb.addEventListener("ended", () => { setFrame(example.frameCount - 1, false, true); stopPlayback(); });
inputRgb.addEventListener("loadedmetadata", () => setFrame(currentFrame, true, true), { once: true });
document.addEventListener("visibilitychange", () => { if (document.hidden) stopPlayback(); });
window.addEventListener("pagehide", () => { stopPlayback(); preview2d.dispose(); sceneViewer?.dispose(); });
updateBaselineControls();
updateSpider();
setFrame(currentFrame, false, true);
if (isReplay) {
  const goToStage = (value) => {
    const url = new URL(window.location.href);
    url.searchParams.set("stage", selectedStageIndex(value, replay.stages.length));
    url.searchParams.set("frame", currentFrame);
    url.searchParams.set("view", activeTab);
    window.location.assign(url);
  };
  document.querySelectorAll("[data-replay-stage]").forEach((button) => button.addEventListener("click", () => goToStage(button.dataset.replayStage)));
  document.querySelector("#replay-stage-select").addEventListener("change", (event) => goToStage(event.target.value));
  if (pageParams.get("view") === "scene") document.querySelector('[data-tab="scene"]').click();
}

if (hasMesh && pageParams.get("view") === "mesh") document.querySelector('[data-tab="mesh"]').click();
