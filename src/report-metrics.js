const escapeHtml = (value) => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");

const contactColumns = [
  { key: "CA", label: "CA", unit: "%", direction: "max", digits: 2, scale: 100 },
  { key: "Contact_IoU", label: "Contact IoU", unit: "%", direction: "max", digits: 2, scale: 100 },
  { key: "IV_cm3", label: "IV", unit: "cm³", direction: "min" },
  { key: "PD_mm", label: "PD", unit: "mm", direction: "min" },
];

// Report pages use one shared metric surface. Geometry selection never hides rows.
export function reportMetricsTable(report) {
  const headings = (columns) => columns.map((column) => `<th>${escapeHtml(column.label)}<small>${column.direction === "max" ? "↑" : "↓"} · ${escapeHtml(column.unit)}</small></th>`).join("");
  const paperColumns = report.rows.some((row) => row.source?.officialProtocol === "hoi-4dhof/v3")
    ? [...report.columns, ...contactColumns] : report.columns;
  const extra = (report.extraCustomColumns || []).filter(column =>
    report.rows.some(row => Number.isFinite(row.customValues?.[column.key])));
  const customColumns = [...(report.customColumns || []), ...extra];
  const v3Columns = report.customColumnsV3 ? [...report.customColumnsV3, ...extra] : customColumns;
  const isV3 = (row) => row.source?.customProtocol === "custom-test/v3";
  const customFor = (row) => isV3(row) ? v3Columns : customColumns;
  const cells = (columns, values, reasons = {}) => columns.map((column) => {
    const value = values[column.key];
    const reason = reasons[column.key] || "Metric unavailable";
    return Number.isFinite(value)
      ? `<td>${(value * (column.scale ?? 1)).toFixed(column.digits ?? 3)}</td>`
      : `<td title="${escapeHtml(reason)}">${reason.includes("ground truth") ? "N/A" : "—"}</td>`;
  }).join("");
  const rows = report.rows.map((row) => `<tr style="--baseline:${escapeHtml(row.color)}">
    <th><i></i>${escapeHtml(row.label)}${isV3(row) ? '<small class="metric-protocol">Custom v3 · 4D-HOF eval</small>' : ""}${row.missingReason ? `<small>Paper metrics: ${escapeHtml(row.missingReason)}</small>` : ""}</th>
    ${customColumns.length ? `<td>${Number.isInteger(row.customEvaluatedFrames) ? row.customEvaluatedFrames : "—"}</td>${cells(customFor(row), row.customValues, row.customMissingReasons)}` : ""}
    <td>${Number.isInteger(row.evaluatedFrames) ? row.evaluatedFrames : "—"}</td>
    ${cells(paperColumns, row.values, Object.fromEntries(paperColumns.map((column) => [column.key, row.missingReason])))}</tr>`).join("");
  return `<div class="metric-scroll"><table class="metric-table report-metric-table">
    <thead>${customColumns.length ? `<tr><th rowspan="2">Method</th><th colspan="${customColumns.length + 1}" scope="colgroup">Custom metrics</th><th colspan="${paperColumns.length + 1}" scope="colgroup">Paper metrics</th></tr>
      <tr><th>Evaluated frames</th>${headings(v3Columns)}<th>Evaluated frames</th>${headings(paperColumns)}</tr>`
      : `<tr><th>Method</th><th>Evaluated frames</th>${headings(paperColumns)}</tr>`}</thead>
    <tbody>${rows}</tbody></table></div><p class="metric-note">${escapeHtml(report.note)}</p>`;
}
