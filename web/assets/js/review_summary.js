// Pure builder for human-readable Wizard Review summary cards (zero DOM dependency).

const FS_LABELS = {
  hybrid: "Hybrid PSO (MI-guided)",
  standard: "Standard PSO",
  rfe: "RFE (Recursive Feature Elimination)",
};

export function inferTaskHint(columns, targetColumn) {
  const col = (columns || []).find((c) => c.name === targetColumn);
  if (!col) return "unknown";
  if (col.type !== "numerical") return "classification";
  return Number(col.nunique) <= 20 ? "classification (if integer-valued)" : "regression";
}

export function buildReviewSections(payload, columns = [], detectedTask = null) {
  const p = payload || {};
  const missingEntries = Object.entries(p.missing_values || {}).filter(([, v]) => v && v !== "none");
  const caseEntries = Object.entries(p.case_normalization || {}).filter(([, v]) => v && v !== "none");

  const qualityLines = [
    `Duplicates: ${p.remove_duplicates ? "Remove exact duplicates (keep first)" : "Keep duplicates"}`,
  ];
  if (missingEntries.length > 0) {
    qualityLines.push(...missingEntries.map(([col, mode]) => `Missing (${col}): ${mode}`));
  } else {
    qualityLines.push("Missing values: none configured");
  }
  if (caseEntries.length > 0) {
    qualityLines.push(...caseEntries.map(([col, mode]) => `Case (${col}): ${mode}`));
  }

  const deletedCols = p.delete_columns || [];
  const deleteLines =
    deletedCols.length > 0 ? deletedCols.map((c) => `Drop: ${c}`) : ["No columns dropped"];

  const targetCol = p.target_column || "—";
  const taskDisplay = detectedTask
    ? `${detectedTask} (authoritative)`
    : `${inferTaskHint(columns, targetCol)} (engine decides authoritatively)`;
  const targetLines = [
    `Column: ${targetCol}`,
    `Task: ${taskDisplay}`,
  ];

  const trainPct = Number(p.train_percent ?? 80);
  const splitLines = [
    `Split: ${trainPct}% train / ${100 - trainPct}% test`,
    `Stratify: ${p.stratify ? "Enabled (classification only)" : "Disabled"}`,
    `Random state: ${p.random_state ?? 42}`,
  ];

  const outlierLines = [];
  if ((p.outlier_iqr || []).length > 0) outlierLines.push(`IQR: ${p.outlier_iqr.join(", ")}`);
  if ((p.outlier_zscore || []).length > 0) outlierLines.push(`Z-score: ${p.outlier_zscore.join(", ")}`);
  if ((p.outlier_winsor || []).length > 0) outlierLines.push(`Winsorize: ${p.outlier_winsor.join(", ")}`);
  if (outlierLines.length === 0) outlierLines.push("None configured");

  const encodingLines = [];
  if ((p.onehot_columns || []).length > 0) encodingLines.push(`One-hot: ${p.onehot_columns.join(", ")}`);
  if ((p.label_encode_columns || []).length > 0) encodingLines.push(`Label: ${p.label_encode_columns.join(", ")}`);
  if (encodingLines.length === 0) encodingLines.push("None configured");

  const scalingLines = [];
  if ((p.minmax_columns || []).length > 0) scalingLines.push(`Min-Max: ${p.minmax_columns.join(", ")}`);
  if ((p.standard_columns || []).length > 0) scalingLines.push(`Standard: ${p.standard_columns.join(", ")}`);
  if ((p.log_transform_columns || []).length > 0) scalingLines.push(`Log: ${p.log_transform_columns.join(", ")}`);
  if (scalingLines.length === 0) scalingLines.push("None configured");

  const fs = p.feature_selection || {};
  const selectionLines = [];
  if (fs.enabled) {
    selectionLines.push(`Method: ${FS_LABELS[fs.method] || fs.method}`);
    selectionLines.push(`Target count (k): ${fs.target_count} (auto-clamped post-encoding)`);
    if (fs.method === "rfe") {
      selectionLines.push(`Step: ${fs.rfe_step} · Estimator: ${fs.rfe_estimator}`);
    } else {
      selectionLines.push(`Particles: ${fs.particles} · Iterations: ${fs.iterations}`);
    }
  } else {
    selectionLines.push("Disabled (keep all encoded features)");
  }

  const targetHandlingLabels = {
    none: "None (keep target unchanged)",
    log: "Log transform (single train-fitted shift)",
    label: "Label encode (<MISSING> sentinel, unseen → -1)",
  };
  const thMode = p.target_handling || "none";
  const targetHandlingLines = [targetHandlingLabels[thMode] || thMode];

  return [
    { title: "1. Quality", lines: qualityLines },
    { title: "2. Deleted Columns", lines: deleteLines },
    { title: "3. Target Column", lines: targetLines },
    { title: "4. Train / Test Split", lines: splitLines },
    { title: "5. Outliers (IQR → Z → Winsor)", lines: outlierLines },
    { title: "6. Encoding", lines: encodingLines },
    { title: "7. Scaling", lines: scalingLines },
    { title: "8. Feature Selection", lines: selectionLines },
    { title: "9. Target Handling", lines: targetHandlingLines },
  ];
}

export function renderReviewSummaryHtml(payload, columns, escapeFn, detectedTask = null) {
  const sections = buildReviewSections(payload, columns, detectedTask);
  const cards = sections
    .map(
      (sec) => `
      <div class="review-card">
        <h3>${escapeFn(sec.title)}</h3>
        <ul>
          ${sec.lines.map((line) => `<li>${escapeFn(line)}</li>`).join("")}
        </ul>
      </div>
    `,
    )
    .join("");

  return `
    <div class="review-grid">${cards}</div>
    <details class="raw-json-box">
      <summary>Raw JSON (advanced)</summary>
      <pre class="code-block">${escapeFn(JSON.stringify(payload, null, 2))}</pre>
    </details>
  `;
}
