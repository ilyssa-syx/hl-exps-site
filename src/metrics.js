// Unevaluated baselines must not hide existing columns or compete for best scores.
export function metricValue(metric, baseline) {
  try {
    const value = metric.value(baseline.metrics);
    return Number.isFinite(value) ? value : null;
  } catch {
    return null;
  }
}

export function comparisonMetrics(columns, baselines) {
  return columns.flatMap((metric) => {
    const values = baselines.map((baseline) => metricValue(metric, baseline)).filter(Number.isFinite);
    if (!values.length) return [];
    const best = metric.direction === "max" ? Math.max(...values) : Math.min(...values);
    return [{ ...metric, best }];
  });
}
