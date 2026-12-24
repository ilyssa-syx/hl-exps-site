import rows from "./review.json";

const base = import.meta.env.VITE_ASSET_BASE_URL + "experiments/20261224-oakink-train20-v1/";
const grid = document.querySelector("#grid");
const action = document.querySelector("#action");
const camera = document.querySelector("#camera");

function card(row, i) {
  const node = document.createElement("article");
  const url = base + row.object_id;
  const size = row.frames.length;
  node.id = row.object_id;
  node.innerHTML = `
    <section>
      <div class="eyebrow">${String(i + 1).padStart(2, "0")} · ${row.object_id} · ${size} frames</div>
      <h2>${row.category.replaceAll("_", " ")}</h2>
      ${row.intent} · ${row.camera.replace("_", " ")}
    </section>
    <video controls playsinline muted preload="none" poster="${url}.jpg" src="${url}.mp4"></video>
    <section>
      <output></output>
      <input aria-label="Frame for ${row.object_id}" type="range" min="0" max="${size - 1}" value="0">
      <footer>
        <button type="button" aria-label="Previous frame">−1</button>
        <button type="button" aria-label="Next frame">+1</button>
        <a href="${url}-first.jpg" target="_blank" rel="noopener">First frame + mask ↗</a>
      </footer>
      <small>${row.sequence_id}</small>
    </section>`;
  const video = node.querySelector("video");
  const slider = node.querySelector("input");
  const output = node.querySelector("output");
  function update(index) {
    slider.value = index;
    output.textContent = `Frame ${index + 1} / ${size}  ·  Source ${row.frames[index]}`;
  }
  function seek(index) {
    video.pause();
    index = Math.max(0, Math.min(index, size - 1));
    video.currentTime = (index + 0.5) / 15;
    update(index);
  }
  update(0);
  slider.oninput = () => seek(Number(slider.value));
  node.querySelectorAll("button").forEach((button, j) => {
    button.onclick = () => seek(Number(slider.value) + (j ? 1 : -1));
  });
  video.ontimeupdate = () => update(Math.min(size - 1, Math.floor(video.currentTime * 15)));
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
    node.hidden = Boolean((action.value && action.value !== row.intent)
      || (camera.value && camera.value !== row.camera));
    if (node.hidden) node.querySelector("video").pause();
    else count++;
  });
  document.querySelector("#count").textContent = `${count} / ${rows.length} clips`;
}
action.onchange = camera.onchange = filter;
filter();
