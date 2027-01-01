import "./style.css";

const base = import.meta.env.BASE_URL;
const manifestPath = document.body.dataset.manifest || "data/manifest.json";
const response = await fetch(`${base}${manifestPath}?v=${encodeURIComponent(__BUILD_ID__)}`, { cache: "no-store" });
if (!response.ok) throw new Error(`Could not load manifest: ${response.status}`);
const manifest = await response.json();
const catalog = manifest.catalog || {};
const card = (sample, index) => {
  if (sample.defaultBaseline === "q0185") {
    const metrics = sample.baselines[0].nativeMetrics.columns;
    const score = metrics.find((item) => item.label === "Score").value;
    return `<a class="sample-card" href="${base}${catalog.sampleRoot}/${encodeURIComponent(sample.id)}/">
      <div class="card-number">${String(index + 1).padStart(2, "0")}</div>
      <div class="eyebrow">${sample.dataset} / q0185</div>
      <h2 style="overflow-wrap:anywhere">${sample.label}</h2>
      <div class="sample-meta"><span>${score.toFixed(2)} / 250</span><span>${sample.frameCount} frames</span><span>${sample.fps} fps</span></div>
    </a>`;
  }
  if (sample.directReconstruction) {
    return `<a class="sample-card" href="${base}${catalog.sampleRoot}/${encodeURIComponent(sample.id)}/">
      <div class="card-number">${String(index + 1).padStart(2, "0")}</div>
      <div class="eyebrow">${sample.dataset} / ${sample.split} / ${sample.baselines[0].label}</div>
      <h2>${sample.label}</h2>
      <div class="sample-meta"><span>${sample.frameCount} frames</span><span>${sample.fps} fps</span><span>2D · 3D</span></div>
    </a>`;
  }
  const labelParts = sample.label.split(" / ");
  const [subject, sequence, camera] = labelParts.length >= 3
    ? labelParts
    : [sample.dataset, sample.label, null];
  return `<a class="sample-card" href="${base}${catalog.sampleRoot || "samples"}/${encodeURIComponent(sample.id)}/">
    <div class="card-number">${String(index + 1).padStart(2, "0")}</div>
    <div class="eyebrow">${sample.dataset} / ${sample.split} / ${subject}</div>
    <h2>${sequence}</h2>${camera ? `<p class="camera-id">camera ${camera}</p>` : ""}
    <div class="sample-meta"><span>${sample.objectName}</span><span>${sample.frameCount} frames</span><span>${sample.baselines.length} baselines</span></div>
  </a>`;
};

const sectionConfigs = catalog.sections || [{ title: catalog.sectionTitle || "test" }];
const sections = sectionConfigs.map((section) => {
  const examples = manifest.examples.filter((sample) =>
    (!section.split || sample.split === section.split)
      && (!section.dataset || sample.dataset === section.dataset)
  );
  const id = section.anchor ? ` id="${section.anchor}"` : "";
  return `<section class="catalog-section"${id}><div class="section-title"><h2>${section.title}</h2><span>${examples.length} samples</span></div><div class="sample-grid">${examples.map(card).join("")}</div></section>`;
}).join("");
const reports = sectionConfigs.filter((section) => section.anchor).map((section) =>
  `<a class="catalog-link" href="#${section.anchor}">${section.dataset} ↓</a>`
).join("");
const structureReview = document.body.dataset.manifest ? "" : `<a class="catalog-link" href="${base}experiments/mesh-structure-review/">Mesh · 结构互补候选 ↗</a>`;
const multiReview = document.body.dataset.manifest ? "" : `<a class="catalog-link" href="${base}experiments/recon396-multi/">Recon396 · Multi-hand &amp; multi-object ↗</a>`;
const meshGen = document.body.dataset.manifest ? "" : `<a class="catalog-link" href="${base}experiments/mesh75-gen-q0051/">Mesh Gen R2 · q0051 ↗</a>`;
const related = (catalog.relatedCatalogs || []).map((item) =>
  `<a class="catalog-link" href="${base}${item.url}">${item.label}</a>`
).join("");

document.querySelector("#app").innerHTML = `<main class="catalog">
  <header class="catalog-head"><div class="brand-mark">HL</div><div><div class="eyebrow">${catalog.eyebrow || "DexYCB evaluation"}</div><h1>${catalog.title || "Experiment samples"}</h1><p>${catalog.description || ""}</p><nav class="catalog-links">${structureReview}${multiReview}${reports}${meshGen}${related}</nav></div></header>
  ${sections}
</main>`;
// A direct link may arrive before the async catalog has produced its sections.
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
