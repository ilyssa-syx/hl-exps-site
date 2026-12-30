import data from "../configs/mesh20-occlusion.json";

const root = import.meta.env.VITE_ASSET_BASE_URL + data.release + "/";
const get = id => document.getElementById(id);
const grid = get("grid");
let playing;

function card(c) {
  const url = root + c.id;
  const el = document.createElement("article");
  el.id = "clip-" + c.id;
  el.innerHTML = `
    <header><a href="#${el.id}">#${c.id}</a><h2>${c.name}</h2>
      <span>${c.dataset} · ${c.frames} 帧${c.sparse ? " · 稀疏" : ""}</span></header>
    <div class="pair">
      <figure><img src="${url}-first.jpg" loading="lazy" alt="${c.name}首帧">
        <figcaption>首帧遮挡 <b>${c.firstOcclusion}%</b></figcaption></figure>
      <figure><img src="${url}-later.jpg" loading="lazy" alt="${c.name}对照帧">
        <figcaption>第 ${c.later} 帧遮挡 <small>${c.laterOcclusion}%</small></figcaption></figure>
    </div>
    <video hidden controls playsinline preload="none" aria-label="${c.name} RGB 视频"></video>
    <footer><button class="toggle">▶ 播放 RGB</button><button class="seek">跳至对照帧</button>
      视角 ${c.view}° · 旋转 ${c.rotation}° <a href="${url}.mp4">MP4 ↗</a></footer>
    <code>${c.sequence}</code>`;
  const video = el.querySelector("video");
  const toggle = el.querySelector(".toggle");
  function showVideo(visible) {
    video.hidden = !visible;
    el.querySelector(".pair").hidden = visible;
    toggle.textContent = visible ? "返回对照图" : "▶ 播放 RGB";
    if (visible && !video.src) video.src = url + ".mp4";
    if (!visible) video.pause();
  }
  video.onplay = () => {
    if (playing && playing !== video) playing.pause();
    playing = video;
  };
  toggle.onclick = () => {
    showVideo(video.hidden);
    if (!video.hidden) {
      video.currentTime = 0;
      video.play().catch(() => {}); // Native controls remain available.
    }
  };
  el.querySelector(".seek").onclick = () => {
    showVideo(true);
    video.pause();
    video.currentTime = (c.later + 0.5) / data.fps;
  };
  return el;
}

function render() {
  playing?.pause();
  const dataset = get("dataset").value;
  const key = get("sort").value;
  const heavy = get("heavy").getAttribute("aria-pressed") === "true";
  const clips = data.clips.filter(c => (!dataset || c.dataset === dataset) &&
    (!heavy || c.firstOcclusion >= 40));
  if (key !== "id") clips.sort((a, b) => b[key] - a[key]);
  grid.replaceChildren(...clips.map(card));
  get("count").textContent = clips.length + " / " + data.clips.length;
}
get("heavy").onclick = event => {
  const button = event.currentTarget;
  button.setAttribute("aria-pressed", button.getAttribute("aria-pressed") !== "true");
  render();
};
get("dataset").onchange = get("sort").onchange = render;
render();
if (location.hash) get(location.hash.slice(1))?.scrollIntoView();
