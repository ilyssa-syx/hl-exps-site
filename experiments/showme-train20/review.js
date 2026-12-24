import rows from "./review.json";

const base = import.meta.env.VITE_ASSET_BASE_URL + "experiments/20261224-showme-train20-";
const v2 = new Set(["20220705173214", "20220812180133", "20220811154947"]);
const grid = document.querySelector("#grid");
const object = document.querySelector("#object");
const edge = document.querySelector("#edge");
const fps = 8;
rows.forEach(row => object.add(new Option(row.name.replaceAll("_", " "), row.obj)));

function card(row, i) {
  const node = document.createElement("article");
  const url = base + (v2.has(row.obj) ? "v2/" : "v1/") + row.obj;
  const size = row.frames.length;
  node.id = row.obj;
  node.innerHTML = `
    <section>
      <div class="eyebrow">${String(i + 1).padStart(2, "0")} · ${row.obj} · ${size} frames</div>
      <h2>${row.name.replaceAll("_", " ")}</h2>
      <div><a href="#${row.obj}">Permalink</a>
      ${row.edge_frames ? ` · <b>At edge in ${row.edge_frames} frames</b>` : ""}</div>
    </section>
    <video controls playsinline muted preload="none" poster="${url}-target.jpg" src="${url}-target.mp4"></video>
    <section>
      <output></output>
      <input aria-label="Frame for ${row.obj}" type="range" min="0" max="${size - 1}" value="0">
      <footer>
        <button type="button" aria-label="Previous frame">−1</button>
        <button type="button" aria-label="Next frame">+1</button>
        <button type="button">Low occlusion</button>
        <button type="button" aria-pressed="true">Target overlay</button>
      </footer>
    </section>`;
  const video = node.querySelector("video");
  const slider = node.querySelector("input");
  const output = node.querySelector("output");
  const [prev, next, best, toggle] = node.querySelectorAll("button");
  function update(index) {
    slider.value = index;
    output.textContent = `Frame ${index + 1} / ${size}  ·  Source ${row.frames[index]}`;
  }
  function seek(index) {
    video.pause();
    index = Math.max(0, Math.min(index, size - 1));
    video.currentTime = (index + 0.5) / fps;
    update(index);
  }
  update(Math.floor(size / 2));
  best.onclick = () => seek(row.best_index);
  slider.oninput = () => seek(Number(slider.value));
  prev.onclick = () => seek(Number(slider.value) - 1);
  next.onclick = () => seek(Number(slider.value) + 1);
  toggle.onclick = () => {
    const enabled = toggle.getAttribute("aria-pressed") !== "true";
    toggle.setAttribute("aria-pressed", String(enabled));
    const path = url + (enabled ? "-target" : "");
    const time = video.currentTime;
    const resume = !video.paused;
    video.poster = path + ".jpg";
    video.src = path + ".mp4";
    video.load();
    video.currentTime = time;
    if (resume) video.play().catch(() => {});
  };
  video.ontimeupdate = () => update(Math.min(size - 1, Math.floor(video.currentTime * fps)));
  video.onplay = () => grid.querySelectorAll("video").forEach(v => {
    if (v !== video) v.pause();
  });
  return node;
}

grid.append(...rows.map(card));
function filter() {
  let count = 0;
  rows.forEach((row, i) => {
    const node = grid.children[i];
    node.hidden = Boolean((object.value && object.value !== row.obj)
      || (edge.value && !row.edge_frames));
    if (node.hidden) node.querySelector("video").pause();
    else count++;
  });
  document.querySelector("#count").textContent = `${count} / ${rows.length} clips`;
}
object.onchange = edge.onchange = filter;
filter();
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
