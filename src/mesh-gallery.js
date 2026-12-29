import "./style.css";
import previous from "../configs/mesh75-q0056.json";
import latest from "../configs/mesh75-q0085.json";
import { showMesh } from "./static-mesh.js";

const data = location.pathname.includes("/mesh75-q0056/") ? previous : latest;
const ids = Object.keys(data.items);
const requested = new URLSearchParams(location.search).get("sample");
const index = Math.max(0, ids.indexOf(requested));
const id = ids[index];
const select = document.querySelector("#sequence");
ids.forEach((key, i) => {
  const dataset = key.startsWith("dexycb") ? "DexYCB" : "HO3D";
  const name = data.items[key].object.replaceAll("_", " ");
  select.add(new Option(`${i + 1} / ${ids.length} · ${dataset} · ${name} · ${key.split("--")[1]}`, key));
});
select.value = id;
select.onchange = () => location.assign("?sample=" + encodeURIComponent(select.value));
document.querySelector("#prev").href = "?sample=" + ids[(index + ids.length - 1) % ids.length];
document.querySelector("#next").href = "?sample=" + ids[(index + 1) % ids.length];
document.querySelector("#sample").href = import.meta.env.BASE_URL + "samples/" + id + "/?view=mesh";
showMesh(document.querySelector("#viewer"), id, data);
