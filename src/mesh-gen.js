import "./mesh-gen.css";
import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import run from "../configs/mesh75-gen-q0051.json";
import r1 from "../configs/mesh75-q0056.json";

const $ = s => document.querySelector(s);
const params = new URLSearchParams(location.search);
const base = import.meta.env.VITE_ASSET_BASE_URL;
const dataset = key => key.startsWith("ho3d-") ? "HO3D" : "DexYCB";
const chosen = params.get("sample");
const datasetPicker = $("#dataset");
datasetPicker.value = run.items[chosen] ? dataset(chosen) : params.get("dataset")==="HO3D" ? "HO3D" : "DexYCB";
const ids = Object.keys(run.items).filter(key => dataset(key)===datasetPicker.value);
datasetPicker.onchange = () => location.assign("?" + new URLSearchParams({
  dataset:datasetPicker.value,sort:$("#sort").value,mode:$("#mode").value,
  compare:Number($("#compare").checked),sync:Number($("#sync").checked)
}));
const name = key => r1.items[key].object.replace(/^\d+_/, "").replaceAll("_", " ");
const cd = key => run.items[key].surface?.[0] ?? null;
const url = key => "?" + new URLSearchParams({sample:key, sort:$("#sort").value,
  mode:$("#mode").value, compare:Number($("#compare").checked), sync:Number($("#sync").checked)});
$("#compare").checked = params.get("compare") === "1";
$("#sync").checked = params.get("sync") !== "0";
for (const key of ["mode","sort"]) {
  const el = $("#"+key);
  if ([...el.options].some(o => o.value === params.get(key))) el.value = params.get(key);
}
const first = ids.find(key => !run.items[key].missingMesh) ?? ids[0];
const id = ids.includes(chosen) ? chosen : ids.reduce((a,b)=>(cd(b)??-1)>(cd(a)??-1)?b:a,first);
const item = run.items[id], ref = r1.items[id], sid = id.split("--")[1];
const prefix = base + run.release + "/" + sid;
const remember = () => history.replaceState(null, "", url(id));
function order() {
  const sort = $("#sort").value;
  ids.sort((a,b) => sort === "name" ? name(a).localeCompare(name(b)) : Number(cd(a)===null)-Number(cd(b)===null) || (cd(a)-cd(b))*(sort==="high"?-1:1));
  $("#seq").replaceChildren(...ids.map((key,i) => new Option(
    `${i+1} / ${ids.length} · ${name(key)} · ${cd(key)===null?"Unscored":"CD "+cd(key).toFixed(3)} · ${key.split("--")[1]}`,key)));
  $("#seq").value = id;
  remember();
}
order();
$("#sort").onchange = order;
$("#seq").onchange = e => location.assign(url(e.target.value));
for (const [button,delta] of [["#prev",-1],["#next",1]]) {
  $(button).onclick = () => location.assign(url(ids[(ids.indexOf(id)+delta+ids.length)%ids.length]));
}
$("h1").textContent = name(id);
$("#sid").textContent = dataset(id) + " · Test / " + sid + (item.note ? " · "+item.note : "");
$("#metrics").innerHTML = !item.surface ? (item.missingMesh ? "Reconstruction incomplete" : "Surface pending") : ["CD (cm²) ↓","F@5 mm ↑","F@10 mm ↑"].map((title,i)=>
  `<div><small>${title}</small><b>${item.surface[i].toFixed(i?2:4)}${i?"%":""}</b></div>`).join("");
$("video").src = base + item.rgb;
if (!item.views) {
  $("#zoom").remove();
  $("#sheet").remove();
  $("#views").textContent = "Generated image unavailable";
} else {
$("img").src = $("#sheet").href = $("#zoom").href = prefix+".png";
$("#views").textContent = "Selected views (replayed) · " + item.views.join(" / ");
}
const cameras = [];
function syncFrom(source) {
  if (!$("#sync").checked) return;
  for (const view of cameras) if (view !== source) {
    view.camera.position.copy(source.camera.position);
    view.camera.quaternion.copy(source.camera.quaternion);
    view.controls.target.copy(source.controls.target);
    view.draw();
  }
}
async function show(title, file, color, links) {
  const panel = document.createElement("article");
  panel.innerHTML = `<h2>${title}<span>${links}</span></h2><canvas aria-label="${title}"></canvas><output>Loading…</output>`;
  $("#models").append(panel);
  const canvas = panel.querySelector("canvas"), status = panel.querySelector("output");
  try {
    const renderer = new T.WebGLRenderer({canvas, alpha:true, antialias:true});
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    const scene = new T.Scene(), camera = new T.PerspectiveCamera(40,1,.01,100);
    camera.position.set(1.6,1.15,2.9);
    const controls = new OrbitControls(camera,canvas);
    controls.minDistance=.25;
    controls.maxDistance=12;
    const draw = () => renderer.render(scene,camera);
    const view = {camera,controls,draw};
    cameras.push(view);
    controls.addEventListener("change", () => {draw();syncFrom(view)});
    syncFrom(cameras[0]);
    new ResizeObserver(() => {
      const w=canvas.clientWidth,h=canvas.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w,h,false);
      camera.aspect=w/h;
      camera.fov=T.MathUtils.radToDeg(2*Math.atan(.364/Math.min(1,w/h)));
      camera.updateProjectionMatrix();
      draw();
    }).observe(canvas);
    scene.add(new T.HemisphereLight(0xffffff,0x687687,1.65));
    const key = new T.DirectionalLight(0xffffff,2.1);
    key.position.set(3,5,4);
    scene.add(key);
    const glb = file.endsWith(".glb");
    const model = glb ? (await new GLTFLoader().loadAsync(file)).scene : await new OBJLoader().loadAsync(file);
    const sphere = new T.Box3().setFromObject(model).getBoundingSphere(new T.Sphere());
    model.position.sub(sphere.center);
    const group = new T.Group();
    group.add(model);
    group.scale.setScalar(1/sphere.radius);
    scene.add(group);
    const matte = new T.MeshStandardMaterial({color,roughness:.76,side:T.DoubleSide});
    const parts = [];
    model.traverse(child => {
      if (!child.isMesh) return;
      if (!child.geometry.hasAttribute("normal")) child.geometry.computeVertexNormals();
      if (glb && child.material.map) {
        child.material.metalness = 0;
        child.material.roughness = .8;
      }
      parts.push([child,child.material]);
    });
    if (!parts.length) throw Error("Empty model");
    view.update = () => {
      const mode = $("#mode").value;
      matte.wireframe = mode==="wire";
      for (const [mesh,original] of parts) mesh.material = glb && mode==="texture" ? original : matte;
      draw();
    };
    view.update();
    status.remove();
  } catch (err) {
    console.error(err);
    status.textContent="Viewer unavailable. Use the download link above.";
  }
  return panel;
}
const link = (file,label) => `<a href="${file}" target="_blank" rel="noopener">${label} ↗</a>`;
if (!item.missingMesh) show("Final · q0051",prefix+".glb",0xf4a363,link(prefix+".obj","OBJ")+" · "+link(prefix+".glb","GLB"));
else $("#models").innerHTML = "<article><h2>Final · q0051</h2><output>No completed mesh</output></article>";
show("Ground truth",prefix+".gt.obj",0x66c7c4,link(prefix+".gt.obj","OBJ"));
let baseline;
function compare() {
  const enabled=$("#compare").checked;
  $("#models").classList.toggle("triple",enabled);
  if (enabled && !baseline) {
    const file=base+r1.release+"/"+id+".obj";
    show("R1 · q0056",file,0x9eabda,"CD "+ref.surface[0].toFixed(4)+" · "+link(file,"OBJ"));
    baseline=$("#models").lastElementChild;
  }
  if (baseline) baseline.hidden=!enabled;
  remember();
}
compare();
$("#compare").onchange=compare;
$("#sync").onchange=()=>{syncFrom(cameras[0]);remember()};
$("#mode").onchange=()=>{cameras.forEach(v=>v.update?.());remember()};
$("#reset").onclick=()=>cameras.forEach(v=>v.controls.reset());
