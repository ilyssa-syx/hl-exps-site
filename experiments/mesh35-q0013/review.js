// The Mesh42 release adds a single mesh to the archived Mesh35 case.
const previous = document.body.dataset.previous;
const [left, right] = previous ? ["q0013", "q0032"] : ["q0011", "q0013"];
const [older, newer] = previous ? ["Mesh35", "Mesh42"] : ["Mesh20", "Mesh35"];
const root = new URL(document.body.dataset.assets, document.baseURI);
const $ = (id) => document.getElementById(id);
let items = [], photoViews = [], request;
const catalogHash = document.body.dataset.catalogHash || "f1be198462d099c526267406047a2ab54ee5aba422804544ad30aa8421c54ec8";
async function loadAsset(path, digest, signal) {
  const bytes = digest.match(/../g).map((s) => parseInt(s, 16));
  const integrity = "sha256-" + btoa(String.fromCharCode(...bytes));
  const result = await fetch(new URL(path, root), { integrity, signal, credentials: "omit" });
  if (!result.ok) throw new Error(path + " HTTP " + result.status);
  return result.json();
}
function message(text, retry = null) {
  const status = $("notice");
  status.hidden = !text;
  status.textContent = text;
  if (retry) {
    const b = mk("button", "retry", "重试");
    b.onclick = retry;
    status.append(b);
  }
}
async function loadCase(r) {
  request?.abort();
  const controller = new AbortController();
  request = controller;
  meshes = [];
  photoViews = [];
  $("photos").replaceChildren();
  for (const p of panels) {
    p.getContext("2d").clearRect(0, 0, p.width, p.height);
    delete p.dataset.drawn;
  }
  $("geometry").setAttribute("aria-busy", "true");
  message("正在加载 " + r.short_id + " 的三份网格和原始帧…");
  try {
    const path = "cases/" + r.short_id + ".json";
    const [data, current] = await Promise.all([
      loadAsset(previous ? new URL(path, new URL(previous, document.baseURI)) : path,
        previous ? r.previous_sha256 : r.asset_sha256, controller.signal),
      previous ? loadAsset(path, r.asset_sha256, controller.signal) : null
    ]);
    if (request !== controller) return;
    if (data.key !== r.short_id || (current && current.key !== r.short_id)) throw new Error("Sequence mismatch");
    meshes = r.keys.map((k) => decode(data.models[k]));
    if (current) meshes.splice(1, 0, decode(current.model));
    photoViews = data.views;
    $("photos").classList.toggle("five", photoViews.length > 3);
    photoViews.forEach(([id, img], idx) => {
      const p = mk("button", "photo"), el = new Image();
      el.alt = "输入帧 " + id;
      el.src = "data:image/jpeg;base64," + img;
      p.append(el, mk("span", "", idx === 0 ? "首帧 " + id : id));
      p.onclick = () => openPhoto(idx);
      $("photos").append(p);
    });
    message("");
    requestDraw();
  } catch (error) {
    if (request !== controller) return;
    console.error(error);
    message("当前序列的资源暂时无法读取。评分仍可查看。", () => loadCase(r));
  } finally {
    if (request === controller) $("geometry").setAttribute("aria-busy", "false");
  }
}
async function start() {
  try {
    const data = await loadAsset("catalog.json", catalogHash);
    items = data.items;
    if (previous) items.forEach(describe);
    $("splash").hidden = true;
    $("workspace").hidden = false;
    byHash();
    window.addEventListener("hashchange", byHash);
  } catch (error) {
    console.error(error);
    $("workspace").hidden = true;
    $("splash").hidden = false;
    const reload = mk("button", "retry", "重新加载");
    reload.onclick = () => location.reload();
    $("splash").replaceChildren("案例目录暂时无法加载。", reload);
  }
}
const panels = Array.from(document.querySelectorAll("canvas")), colors = [[140, 168, 193], [56, 171, 156], [188, 179, 157]];
const slots = Array.from(document.querySelectorAll(".dim"));
let yaw = 0, pitch = 0, scale = 1, meshes = [], frameReq = 0;
function decode([n, str]) {
  const raw = atob(str), buf = new Uint8Array(raw.length);
  for (let i = 0; i < buf.length; i++) buf[i] = raw.charCodeAt(i);
  const geom = { v: new Float32Array(buf.buffer, 0, n * 3), faces: new Uint16Array(buf.buffer, n * 12), screen: new Float32Array(n * 3) };
  return geom;
}
// Orthographic projection; all three meshes share a scale and view rotation.
function project(m) {
  const y = yaw * Math.PI / 180, x = pitch * Math.PI / 180, cy = Math.cos(y), sy = Math.sin(y), cx = Math.cos(x), sx = Math.sin(x);
  const a = m.v, p = m.screen;
  let u = 9, v2 = 9, U = -9, V = -9;
  for (let i = 0; i < a.length; i += 3) {
    const X = a[i], Y = a[i + 1], Z = a[i + 2], z = -sy * X + cy * Z;
    const nx = cy * X + sy * Z, ny = -(cx * Y - sx * z);
    p[i] = nx;
    p[i + 1] = ny;
    p[i + 2] = sx * Y + cx * z;
    u = Math.min(u, nx);
    U = Math.max(U, nx);
    v2 = Math.min(v2, ny);
    V = Math.max(V, ny);
  }
  m.ox = (u + U) * 0.5;
  m.oy = (v2 + V) * 0.5;
  m.dx = U - u;
  m.dy = V - v2;
}
// Rasterize the original triangles with a per-pixel depth buffer.
function draw(m, c, color, pix) {
  const w = c.width, h = c.height, g = c.getContext("2d");
  if (!m.buf || m.buf.width !== w || m.buf.height !== h) {
    m.buf = g.createImageData(w, h);
    m.depth = new Float32Array(w * h);
  }
  const img = m.buf.data, f = m.faces, a = m.screen, zbuf = m.depth;
  img.fill(0);
  zbuf.fill(-Infinity);
  for (let i = 0; i < a.length; i += 3) {
    a[i] = (a[i] - m.ox) * pix + w / 2;
    a[i + 1] = (a[i + 1] - m.oy) * pix + h / 2;
    a[i + 2] *= pix;
  }
  let drawn = 0;
  for (let i = 0; i < f.length; i += 3) {
    const A = 3 * f[i], B = 3 * f[i + 1], C = 3 * f[i + 2];
    let x0 = a[A], y0 = a[A + 1], z0 = a[A + 2], x1 = a[B], y1 = a[B + 1], x2 = a[C], y2 = a[C + 1];
    let e1 = x1 - x0, e2 = y1 - y0, e3 = a[B + 2] - z0, h1 = x2 - x0, h2 = y2 - y0, h3 = a[C + 2] - z0;
    const nz = e1 * h2 - e2 * h1;
    if (Math.abs(nz) < 1e-7) continue;
    let left = Math.max(0, Math.ceil(Math.min(x0, x1, x2))), right = Math.min(w - 1, Math.floor(Math.max(x0, x1, x2)));
    let top = Math.max(0, Math.ceil(Math.min(y0, y1, y2))), bot = Math.min(h - 1, Math.floor(Math.max(y0, y1, y2)));
    if (left > right || top > bot) continue;
    const nx = e2 * h3 - e3 * h2, ny = e3 * h1 - e1 * h3;
    const lit = Math.max(0, Math.sign(nz) * (-0.39 * nx - 0.54 * ny + 0.745 * nz) / Math.sqrt(nx * nx + ny * ny + nz * nz));
    const gain = 0.49 + 0.68 * lit, shine = 10 * Math.pow(lit, 12);
    const r = color[0] * gain + shine, gr = color[1] * gain + shine, b = color[2] * gain + shine;
    const ia = h2 / nz, ib = -h1 / nz, ic = -e2 / nz, id = e1 / nz;
    for (let y = top; y <= bot; y++) {
      let t = (left - x0) * ia + (y - y0) * ib, u = (left - x0) * ic + (y - y0) * id;
      for (let x = left, k = w * y + left; x <= right; x++, k++, t += ia, u += ic) {
        if (t < -1e-5 || u < -1e-5 || t + u > 1.00001) continue;
        const z = z0 + e3 * t + h3 * u;
        if (z <= zbuf[k]) continue;
        zbuf[k] = z;
        let j = k * 4;
        img[j] = r;
        img[j + 1] = gr;
        img[j + 2] = b;
        img[j + 3] = 255;
        drawn++;
      }
    }
  }
  g.putImageData(m.buf, 0, 0);
  c.dataset.drawn = String(drawn);
}
function render() {
  frameReq = 0;
  if (!meshes.length || $("main").hidden) return;
  for (let canvas of panels) {
    const factor = Math.min(2.5, Math.max(1.5, window.devicePixelRatio || 1));
    let w = Math.max(2, Math.round(canvas.clientWidth * factor)), h = Math.max(2, Math.round(canvas.clientHeight * factor));
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
  }
  meshes.forEach(project);
  const pix = 0.88 * scale * Math.min(...meshes.map((m, i) => Math.min(panels[i].width / m.dx, panels[i].height / m.dy)));
  meshes.forEach((m, i) => draw(m, panels[i], colors[i], pix));
}
function requestDraw() {
  if (!frameReq) frameReq = requestAnimationFrame(render);
}
function pose(y, x, reset = false) {
  yaw = y;
  pitch = x;
  if (reset) {
    scale = 1;
    $("zoom").value = "100";
  }
  for (const b of $("angles").children) b.classList.toggle("chosen", +b.dataset.y === yaw && +b.dataset.x === pitch);
  requestDraw();
}
for (const c of panels) {
  let start2 = null;
  c.onpointerdown = (e) => {
    if (e.button !== 0) return;
    c.setPointerCapture(e.pointerId);
    start2 = [e.clientX, e.clientY, yaw, pitch];
  };
  c.onpointermove = (e) => {
    if (start2) pose(start2[2] + 0.65 * (e.clientX - start2[0]), start2[3] + 0.65 * (e.clientY - start2[1]));
  };
  c.onlostpointercapture = c.onpointerup = c.onpointercancel = () => {
    start2 = null;
  };
  c.ondblclick = () => pose(0, 0, true);
  c.onkeydown = (e) => {
    const k = e.key;
    if (k.startsWith("Arrow")) {
      e.stopPropagation();
      e.preventDefault();
      pose(yaw + ({ "ArrowLeft": -12, "ArrowRight": 12 }[k] || 0), pitch + ({ "ArrowUp": -12, "ArrowDown": 12 }[k] || 0));
    }
    if (k === "Home") pose(0, 0, true);
  };
}
for (const b of $("angles").children) b.onclick = () => pose(+b.dataset.y, +b.dataset.x, +b.dataset.y === 0 && +b.dataset.x === 0);
$("zoom").oninput = () => {
  scale = +$("zoom").value / 100;
  requestDraw();
};
new ResizeObserver(requestDraw).observe(panels[0]);
const v = (r) => r[right + "_surface_score"], chg = (r) => r.delta_surface_score, cd = (r) => r[right + "_surface_cd_cm2"], absnum = (x, n = 2) => x.toFixed(n), sign = (x) => (x > 0 ? "+" : "") + x.toFixed(2).replace("-", "−");
const modes = [
  previous ? ["三条难例", (r) => r.primary, "糖盒 111209 的厚度最接近真值。切换侧视，比较另外两条仍未达标的方盒。"] :
  ["优先检查", (r) => r.primary, "Surface 低于 60 分或比上轮下降至少 10 分。两个条件有 2 条重叠。"],
  ["低于 60 分", (r) => v(r) < 60, "按绝对得分排查，包含比上轮有所改善但仍然偏低的序列。"],
  ["下降 ≥ 10 分", (r) => chg(r) <= -10, "只看较大退步。默认按下降幅度排序。"],
  ["所有退步", (r) => chg(r) < 0, "包含高分区间的小幅回落。比较时同时看绝对分数与形状。"],
  ["CD 未达标", (r) => cd(r) > 0.25, "Surface CD 超过 0.25 cm²，按 CD 从大到小排查。"],
  ["4D-HOF 失败", (r) => !!r[right + "_4dhof_error"], "这些序列的原始预测和 Surface 评分都可读取。4D-HOF 数值失败，不能直接判为重建失败。"],
  ["全部", (r) => true, "同一批 38 条序列。可通过物体名称旁的编号找到对应的原始输入。"]
];
if (previous) modes.push(["所有提升", (r) => chg(r) > 0, "按 Surface 提升幅度排列，分差由未舍入的得分计算。"]);
function defaultSort(i) {
  if (previous && (i === 0 || i === 7)) return "gain";
  return [2, 3].includes(i) ? "drop" : i === 4 ? "cd" : "low";
}
function describe(r) {
  const score = r[right + "_surface_score"];
  const oldCD = r[left + "_surface_cd_cm2"];
  const change = oldCD > 0.25 && cd(r) <= 0.25 ? "本轮 CD 达标" :
    oldCD <= 0.25 && cd(r) > 0.25 ? "本轮 CD 超过达标线" :
    score < 60 ? "本轮低于 60 分" : chg(r) > 0 ? "Surface 提升" : "Surface 下降";
  const details = {
    "111209": "厚度从 53.7 降至 27.1，接近真值 25.7。两轮 4D-HOF 也都成功评分。",
    "142940": "宽度从 62.8 增至 68.8，真值为 76.7。厚度仍偏大。本轮 4D-HOF 数值失败。",
    "113441": "厚度从 38.1 降至 36.7，仍高于真值 25.7。可与另一条糖盒 111209 对照。"
  };
  r.title = change;
  r.why = details[r.short_id] || `Surface CD 从 ${oldCD.toFixed(3)} 变为 ${cd(r).toFixed(3)} cm²，F@5mm 从 ${r[left + "_surface_f5_percent"].toFixed(2)}% 变为 ${r[right + "_surface_f5_percent"].toFixed(2)}%。`;
}
let mode = 0, visible = [], active = null, photoIdx = 0;
const mk = (tag, cls, text = "") => {
  let e = document.createElement(tag);
  e.className = cls;
  e.textContent = text;
  return e;
};
const set = (id, value) => {
  $(id).textContent = value;
};
function menubar() {
  const nav = $("tabs");
  nav.replaceChildren();
  modes.forEach(([name, test], i) => {
    const b = mk("button", mode === i ? "on" : "", name);
    b.append(mk("b", "", String(items.filter(test).length)));
    b.dataset.tab = i;
    b.setAttribute("aria-pressed", mode === i ? "true" : "false");
    b.onclick = () => {
      mode = i;
      $("sort").value = defaultSort(i);
      $("dataset").value = "";
      filter();
    };
    nav.append(b);
  });
  const save = mk("button", "export", "导出当前 CSV ↓");
  save.id = "export";
  save.onclick = exportCSV;
  save.disabled = !visible.length;
  nav.append(save);
  set("hint", modes[mode][2]);
}
function filter(id, bootstrap = false) {
  const group = $("dataset").value, sort = $("sort").value;
  visible = items.filter((r2) => (!group || r2.dataset === group) && modes[mode][1](r2));
  visible.sort({ gain: (a,b) => chg(b) - chg(a), low: (a, b) => v(a) - v(b), drop: (a, b) => chg(a) - chg(b), cd: (a, b) => cd(b) - cd(a) }[sort]);
  menubar();
  $("list").replaceChildren();
  visible.forEach((r2, i) => {
    let b = mk("button", "row");
    b.dataset.key = r2.short_id;
    let f = mk("div", "");
    f.append(mk("strong", "", r2.obj), mk("span", "rank", r2.short_id), mk("small", "", r2.dataset + (r2[right + "_4dhof_error"] ? " · 4D-HOF 失败" : "")));
    b.append(f, mk("b", "", v(r2).toFixed(2)), mk("span", chg(r2) < 0 ? "red" : "green", sign(chg(r2))));
    b.onclick = () => {
      activate(r2);
      if (innerWidth < 781) $("main").scrollIntoView();
    };
    $("list").append(b);
  });
  set("counter", "序列 · " + visible.length + " 条");
  $("main").hidden = visible.length === 0;
  if (!visible.length) {
    request?.abort();
    $("list").append(mk("div", "empty", "没有符合条件的序列。"));
    return;
  }
  let r = visible.find((row) => row.short_id === id) || visible[0];
  activate(r, bootstrap);
}
function metrics(r) {
  let out = "";
  for (const m of ["surface", "4dhof"]) {
    for (const q of [left, right]) {
      const a = q + "_" + m + "_", b = q === right, err = r[a + "error"];
      const val = (key, n = 2, unit = "") => absnum(r[a + key], n) + unit;
      out += '<tr class="' + (b ? "now" : "") + '"><td>' + (m === "surface" ? "Surface" : "4D-HOF") + "</td><td>" + (b ? newer : older) + "</td>";
      out += err ? '<td colspan="3" class="red">数值失败</td>' : "<td>" + val("cd_cm2", 3) + "</td><td>" + val("f5_percent", 2, "%") + "</td><td>" + val("f10_percent", 2, "%") + "</td>";
      out += "<td>" + (m === "surface" ? val("score") : "—") + "</td></tr>";
    }
  }
  $("values").innerHTML = out;
  set("metricNote", (r[left + "_4dhof_error"] || r[right + "_4dhof_error"] ? "4D-HOF 出现非有限值错误，原始结果留空，不用零分代替。" : "4D-HOF 单独报告 CD 和 F 值。") + "两种协议的数值分别比较。");
}
function activate(r, bootstrap = false) {
  active = r;
  let k = visible.indexOf(r);
  set("position", k + 1 + " / " + visible.length);
  $("prev").disabled = k === 0;
  $("next").disabled = k + 1 === visible.length;
  for (const b of $("list").children) {
    const on = b.dataset.key === r.short_id;
    b.classList.toggle("active", on);
    b.setAttribute("aria-current", on ? "true" : "false");
    if (on) {
      const L = $("list"), br = b.getBoundingClientRect(), lr = L.getBoundingClientRect();
      if (br.bottom > lr.bottom) L.scrollTop += br.bottom - lr.bottom;
      else if (br.top < lr.top) L.scrollTop -= lr.top - br.top;
    }
  }
  set("title", r.obj + " " + r.short_id + "　" + r.title);
  set("ds", r.dataset);
  set("old", r[left + "_surface_score"].toFixed(2));
  set("current", v(r).toFixed(2));
  set("delta", sign(chg(r)));
  $("delta").className = chg(r) < 0 ? "red" : "green";
  $("flags").replaceChildren();
  if (v(r) < 60) $("flags").append(mk("span", "pill warn", "低于 60 分"));
  if (chg(r) <= -10) $("flags").append(mk("span", "pill warn", "下降 ≥ 10 分"));
  if (cd(r) > 0.25) $("flags").append(mk("span", "pill", "CD 未达标"));
  if (r[right + "_4dhof_error"]) $("flags").append(mk("span", "pill warn", "4D-HOF 失败"));
  set("diagnosis", r.why);
  set("caseMeta", r.sequence_id + "　·　输入 " + r.input_frames + " 帧　·　本轮形状尝试 " + r.attempts[1].shape + " 次，补图尝试 " + r.attempts[1].image + " 次");
  pose(0, 0, true);
  loadCase(r);
  r.dims.forEach((d, i) => {
    slots[i].textContent = "100 × " + d[1].toFixed(1) + " × " + d[2].toFixed(1);
  });
  metrics(r);
  if ($("sugar")) {
    $("sugar").hidden = r.short_id !== "111209";
    $("sugar").open = !$("sugar").hidden;
  }
  if (!bootstrap || location.hash) {
    try {
      history.replaceState(null, "", "#" + r.short_id);
    } catch {
    }
  }
}
function move(n) {
  const r = visible[visible.indexOf(active) + n];
  if (r) activate(r);
}
$("prev").onclick = () => move(-1);
$("next").onclick = () => move(1);
$("dataset").onchange = () => filter();
$("sort").onchange = () => filter();
const dlg = $("photoDialog");
function openPhoto(idx) {
  const seq = photoViews;
  if (idx < 0 || idx >= seq.length) return;
  photoIdx = idx;
  $("bigPhoto").src = "data:image/jpeg;base64," + seq[idx][1];
  set("photoTitle", active.obj + " " + active.short_id + " · " + seq[idx][0]);
  $("backPic").disabled = idx === 0;
  $("nextPic").disabled = idx === seq.length - 1;
  if (!dlg.open) dlg.showModal();
}
$("backPic").onclick = () => openPhoto(photoIdx - 1);
$("nextPic").onclick = () => openPhoto(photoIdx + 1);
$("xbtn").onclick = () => dlg.close();
dlg.onclick = (e) => {
  if (e.target === dlg) dlg.close();
};
document.onkeydown = (e) => {
  if (!active || !["ArrowLeft", "ArrowRight"].includes(e.key) || ["INPUT", "SELECT", "CANVAS"].includes(e.target.tagName)) return;
  e.preventDefault();
  const d = e.key === "ArrowLeft" ? -1 : 1;
  if (dlg.open) openPhoto(photoIdx + d);
  else move(d);
};
function exportCSV() {
  const cols = ["dataset", "sequence_id", "short_id", "obj", "title", "why", "delta_surface_score",
    ...[left, right].flatMap(q => ["surface_score","surface_cd_cm2","surface_f5_percent","surface_f10_percent",
      "4dhof_cd_cm2","4dhof_f5_percent","4dhof_f10_percent","4dhof_error"].map(field => q + "_" + field))];
  const csv = [cols, ...visible.map((r) => cols.map((k) => r[k]))].map((row) => row.map((v2) => '"' + String(v2 ?? "").replace(/"/g, '""') + '"').join(",")).join("\r\n");
  const a = mk("a", "");
  a.download = newer + "-" + modes[mode][0] + "-" + visible.length + ".csv";
  a.href = URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1e3);
}
function byHash() {
  let id = location.hash.slice(1), r = items.find((x) => x.short_id === id);
  mode = r && !r.primary ? 6 : 0;
  $("dataset").value = "";
  $("sort").value = defaultSort(mode);
  filter(id, true);
}
start();
