const escapeHtml = (value) => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");

// Report pages use one shared metric surface. Geometry selection never hides rows.
export function reportMetricsTable(report) {
  const heading = report.columns.map((column) => `<th>${escapeHtml(column.label)}<small>${column.direction === "max" ? "↑" : "↓"} · ${escapeHtml(column.unit)}</small></th>`).join("");
  const rows = report.rows.map((row) => `<tr style="--baseline:${escapeHtml(row.color)}">
    <th><i></i>${escapeHtml(row.label)}${row.missingReason ? `<small>${escapeHtml(row.missingReason)}</small>` : ""}</th>
    <td>${Number.isInteger(row.evaluatedFrames) ? row.evaluatedFrames : "—"}</td>
    ${report.columns.map((column) => {
      const value = row.values[column.key];
      return Number.isFinite(value)
        ? `<td>${value.toFixed(3)}</td>`
        : `<td title="${escapeHtml(row.missingReason || "Metric unavailable")}">—</td>`;
    }).join("")}</tr>`).join("");
  return `<div class="metric-scroll"><table class="metric-table report-metric-table">
    <thead><tr><th>Method</th><th>Evaluated frames</th>${heading}</tr></thead>
    <tbody>${rows}</tbody></table></div><p class="metric-note">${escapeHtml(report.note)}</p>`;
}
