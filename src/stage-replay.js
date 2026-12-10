export const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));

export function selectedStageIndex(value, count) {
  const parsed = Number(value ?? 0);
  return Number.isInteger(parsed) && parsed >= 0 && parsed < count ? parsed : 0;
}

export function replayExample(source, replay, index) {
  const stage = replay.stages[index];
  if (!stage) throw new Error("Replay stage is unavailable");
  const reference = source.baselines.find((item) => item.id === replay.baselineId);
  if (!reference) throw new Error("Replay baseline is unavailable");
  const rgb = reference.views.overlay2d.rgb;
  const layer = (item, id, label, color) => ({
    id, label, color, metricStatus: "not-evaluated",
    metricNote: "Historical evaluator CD_h is shown in the stage table.",
    views: { overlay2d: { rgb, reconstruction: item.reconstruction },
      scene3d: { reconstruction: item.reconstruction } },
  });
  const baselines = [layer(stage, "replay-current", "Selected stage", "#62e0c5")];
  if (index > 0) baselines.push(layer(replay.stages[index - 1], "replay-previous", "Previous stage", "#ff9d66"));
  baselines.push({ ...reference, id: "replay-original", label: "Original final", color: "#55a7ff" });
  return { ...source, baselines, unavailableBaselines: [], hideMetrics: true,
    description: "Inspect serial reconstruction stages against the previous stage and original final output." };
}

export function replaySidebarLink(example, item, href) {
  if (example.stageReplay?.baselineId !== item.id) return "";
  return `<a class="stage-replay-link" href="${escapeHtml(href)}" aria-label="Inspect stage replay for ${escapeHtml(item.label)}" title="Inspect stage replay">Stage replay</a>`;
}

export function replayPanel(replay, index) {
  const stage = replay.stages[index];
  const fmt = (value) => Number.isFinite(value) ? value.toFixed(2) : "—";
  const delta = (value) => Number.isFinite(value) ? `${value > 0 ? "+" : ""}${value.toFixed(2)}` : "—";
  return `<section class="replay-panel" aria-label="Stage replay results">
    <div class="replay-heading"><div><div class="eyebrow">20 refine parallel · stage replay</div>
      <h2>Reconstruction stages</h2></div><div class="replay-pager">
      <button type="button" data-replay-stage="${index - 1}" ${index === 0 ? "disabled" : ""}>Previous stage</button>
      <button type="button" data-replay-stage="${index + 1}" ${index === replay.stages.length - 1 ? "disabled" : ""}>Next stage</button>
    </div></div>
    <p>Stages follow execution order. Lower CD_h is better. These are reconstruction stages, not video segments.</p>
    <label class="replay-select-label" for="replay-stage-select">Selected stage</label>
    <select id="replay-stage-select">${replay.stages.map((item, i) => `<option value="${i}" ${i === index ? "selected" : ""}>${i + 1}. ${escapeHtml(item.label)} · ${fmt(item.cdH)} cm</option>`).join("")}</select>
    <div class="replay-statistics"><span>CD_h <strong>${fmt(stage.cdH)} cm</strong></span>
      <span>Change from previous <strong>${delta(stage.deltaCdH)} cm</strong></span>
      <span>Eligible frames <strong>${stage.eligibleFrames}</strong></span>
      <span>Current frame CD_h <strong id="replay-frame-cdh">—</strong></span></div>
    <details class="replay-operations"><summary>What ran in this stage</summary>
      <p>One stage may group several calls. A recorded geometry change does not prove a metric improvement.</p>
      ${stage.operations.length ? `<ol>${stage.operations.map((op) => `<li><span>${escapeHtml(op.module || "Geometry update")} · ${op.changed ? "changed geometry" : "no authoritative geometry change"}</span><code>${escapeHtml(op.code)}</code></li>`).join("")}</ol>` : "<p>Input initialization, interpolation and fallback completed before this first evaluable checkpoint.</p>"}
    </details>
    <details class="replay-stage-list"><summary>All ${replay.stages.length} stages and scores</summary>
      <div class="metric-scroll"><table class="metric-table replay-table"><thead><tr><th>Stage</th><th>CD_h · cm</th><th>Change · cm</th><th>Frames</th></tr></thead><tbody>
        ${replay.stages.map((item, i) => `<tr class="${i === index ? "replay-current-row" : ""}"><th><button type="button" data-replay-stage="${i}" ${i === index ? 'aria-current="step"' : ""}>${i + 1}. ${escapeHtml(item.label)}</button></th><td>${fmt(item.cdH)}</td><td class="${item.deltaCdH > 0 ? "replay-worse" : item.deltaCdH < 0 ? "replay-better" : ""}">${delta(item.deltaCdH)}</td><td>${item.eligibleFrames}</td></tr>`).join("")}
      </tbody></table></div>
    </details>
    <p class="replay-protocol">Historical CD_h in <strong>cm</strong>, using prediction-to-GT intrinsics rectification and one wrist-only sequence scale. Do not compare numerically with paper CD_h in cm².</p>
    <p class="replay-protocol">Original final: ${fmt(replay.originalCdH)} cm. Replay final: ${fmt(replay.finalCdH)} cm. ${replay.endpointEqual ? "Final geometry reproduced within 1e−6." : "The replay is numerically close but does not reproduce every geometry field exactly."}</p>
    <p class="replay-protocol">${escapeHtml(replay.inputNote)} Only the selected candidate path is shown.</p>
  </section>`;
}
