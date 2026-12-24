import rows from "./review.json";

const base = import.meta.env.VITE_ASSET_BASE_URL + "experiments/20261224-dexhoi-train12-v1/";
const grid = document.querySelector("#grid");
const action = document.querySelector("#action");
const camera = document.querySelector("#camera");
const speed = document.querySelector("#speed");
const fps = 30;
for (const id of [...new Set(rows.map(row => row.camera))].sort()) {
  camera.add(new Option(id, id));
}

function card(row, i) {
  const node = document.createElement("article");
  const url = base + row.obj;
  const size = row.frames.length;
  node.id = row.obj;
  node.innerHTML = `
    <section>
      <div class="eyebrow">${String(i + 1).padStart(2, "0")} · ${row.obj} · ${size} frames</div>
      <h2>${row.name.replaceAll("_", " ")}</h2>
      ${row.action} · ${row.hand} hand
      <div><a href="#${row.obj}">Camera ${row.camera}</a> · ${(size / fps).toFixed(2)} s
      ${row.edge_frames ? ` · <b>At edge in ${row.edge_frames} frames</b>` : ""}</div>
    </section>
    <video controls playsinline muted preload="none" poster="${url}-target.jpg" src="${url}-target.mp4"></video>
    <section>
      <output></output>
      <input aria-label="Frame for ${row.obj}" type="range" min="0" max="${size - 1}" value="0">
      <footer>
        <button type="button" aria-label="Previous frame">−1</button>
        <button type="button" aria-label="Next frame">+1</button>
        <button type="button" aria-pressed="true">Target overlay</button>
      </footer>
      <small>${row.subject} / ${row.recording}</small>
    </section>`;
  const video = node.querySelector("video");
  const slider = node.querySelector("input");
  const output = node.querySelector("output");
  const [prev, next, toggle] = node.querySelectorAll("button");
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
    node.hidden = Boolean((action.value && action.value !== row.action)
      || (camera.value && camera.value !== row.camera)
    );
    if (node.hidden) node.querySelector("video").pause();
    else count++;
  });
  document.querySelector("#count").textContent = `${count} / ${rows.length} clips`;
}
action.onchange = camera.onchange = filter;
speed.onchange = () => grid.querySelectorAll("video").forEach(video => {
  video.defaultPlaybackRate = video.playbackRate = Number(speed.value);
});
filter();
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
