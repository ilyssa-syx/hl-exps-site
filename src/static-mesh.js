import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import { mergeVertices } from "three/addons/utils/BufferGeometryUtils.js";
import latest from "../configs/mesh75-q0085.json";
import "./static-mesh.css";

function scoreRow(label, scores) {
  const cells = scores
    ? scores.map((n, i) => `<td>${n.toFixed(i ? 2 : 4)}${i ? "%" : ""}</td>`).join("")
    : '<td colspan="3">Scoring failed</td>';
  return `<tr><th scope="row">${label}</th>${cells}</tr>`;
}

export async function showMesh(panel, id, data = latest) {
  const query = data.query ?? "q0056";
  const item = data.items[id];
  const url = import.meta.env.VITE_ASSET_BASE_URL + data.release + "/" + id + ".obj";
  panel.innerHTML = `
    <div class="mesh-box">
      <canvas aria-label="Static object mesh. Drag to rotate and scroll to zoom."></canvas>
      <span class="stage-tag">STATIC OBJECT · ${query.toUpperCase()}</span>
      <span class="mesh-status" role="status">Loading mesh…</span>
    </div>
    <div class="mesh-tools">
      <span>Drag to rotate · Scroll to zoom</span>
      <button type="button" aria-pressed="false">Wireframe</button>
      <button type="button">Reset view</button>
      <a href="${url}">OBJ ↗</a>
      ${panel.dataset.panel ? `<a href="${import.meta.env.BASE_URL}experiments/mesh75-${query}/?sample=${id}">All meshes →</a>` : ""}
    </div>
    <table class="mesh-scores">
      <thead><tr><th>Astra 75 · ${query}</th><th>CD (cm²) ↓</th><th>F@5 mm ↑</th><th>F@10 mm ↑</th></tr></thead>
      <tbody>${scoreRow("Surface", item.surface)}${scoreRow("Official", item.official)}</tbody>
    </table>`;
  const status = panel.querySelector(".mesh-status");
  const canvas = panel.querySelector("canvas");
  const [wire, reset] = panel.querySelectorAll("button");
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error("OBJ request failed " + response.status);
    const source = new OBJLoader().parse(await response.text()).children[0].geometry;
    source.deleteAttribute("normal");
    const geometry = mergeVertices(source, 1e-7);
    geometry.computeVertexNormals();
    geometry.center();
    geometry.computeBoundingSphere();
    const scene = new THREE.Scene();
    const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
      color: 0x9cded7, roughness: 0.62, side: THREE.DoubleSide,
    }));
    mesh.scale.setScalar(1 / geometry.boundingSphere.radius);
    scene.add(mesh, new THREE.HemisphereLight(0xf3f8ff, 0x485566, 1.45));
    for (const [x, y, z, power] of [[3, 5, 4, 2.2], [-4, 2, -3, 2.6]]) {
      const light = new THREE.DirectionalLight(0xffffff, power);
      light.position.set(x, y, z);
      scene.add(light);
    }
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 100);
    camera.position.set(1.6, 1.15, 2.9);
    const controls = new OrbitControls(camera, canvas);
    controls.minDistance = 0.25;
    controls.maxDistance = 12;
    const render = () => renderer.render(scene, camera);
    controls.addEventListener("change", render);
    const resize = new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: h } = canvas;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(0.364 / Math.min(camera.aspect, 1)));
      camera.updateProjectionMatrix();
      render();
    });
    resize.observe(canvas);
    wire.onclick = () => {
      mesh.material.wireframe = !mesh.material.wireframe;
      wire.setAttribute("aria-pressed", String(mesh.material.wireframe));
      render();
    };
    reset.onclick = () => controls.reset();
    status.remove();
  } catch (error) {
    console.error(error);
    status.textContent = "Cannot display mesh. Check WebGL or open the OBJ below.";
    wire.disabled = reset.disabled = true;
  }
}
