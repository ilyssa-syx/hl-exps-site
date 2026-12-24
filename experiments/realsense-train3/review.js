import rows from "./review.json";

const base = import.meta.env.VITE_ASSET_BASE_URL + "experiments/20261224-realsense-train3-v1/";
const grid = document.querySelector("#grid");
const lengthSelect = document.querySelector("#length");
const speed = document.querySelector("#speed");
const fps = 30;

function card(row, i) {
  const node = document.createElement("article");
  const url = base + row.obj + "-" + row.frames.length;
  const size = row.frames.length;
  node.id = row.obj;
  node.innerHTML = `
    <section>
      <div class="eyebrow">${String(i + 1).padStart(2, "0")} · ${row.obj} · ${size} frames</div>
      <h2>${row.name.replaceAll("_", " ")}</h2>
      <a href="#${row.obj}">${size / fps} seconds</a> · Hand tracked in ${row.hand_frames} / ${size} frames
    </section>
    <video controls playsinline muted preload="none" poster="${url}-target.jpg" src="${url}-target.mp4"></video>
    <section>
      <output></output>
      <input aria-label="Frame for ${row.obj}" type="range" min="0" max="${size - 1}" value="0">
      <footer>
        <button type="button" aria-label="Previous frame">−1</button>
        <button type="button" aria-label="Next frame">+1</button>
        <button type="button" aria-pressed="true">Astra overlay</button>
      </footer>
      <small>${row.run}</small>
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

function render() {
  grid.querySelectorAll("video").forEach(video => video.pause());
  const clips = rows[lengthSelect.value];
  grid.replaceChildren(...clips.map(card));
  document.querySelector("#count").textContent = clips.length + " recordings";
  speed.onchange();
}
lengthSelect.onchange = render;
speed.onchange = () => grid.querySelectorAll("video").forEach(video => {
  video.defaultPlaybackRate = video.playbackRate = Number(speed.value);
});
render();
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
