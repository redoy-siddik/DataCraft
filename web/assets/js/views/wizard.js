// 9-step Preprocessing Wizard (#/wizard/{datasetId}) + Review & Run + Job Polling.

import { api } from "../api.js";
import { downloadArtifact } from "../downloads.js";
import { icon } from "../icons.js";
import { beginActiveJob, endActiveJob } from "../idle.js";
import { renderReviewSummaryHtml } from "../review_summary.js";
import { navigate, setCleanup } from "../router.js";
import { escapeHtml, statusBadge, toast } from "../ui.js";

const STEPS = [
  { key: "quality", title: "Quality" },
  { key: "delete", title: "Delete Columns" },
  { key: "target", title: "Target Column" },
  { key: "split", title: "Train / Test Split" },
  { key: "outliers", title: "Outliers" },
  { key: "encoding", title: "Encoding" },
  { key: "scaling", title: "Scaling" },
  { key: "selection", title: "Feature Selection" },
  { key: "target_handling", title: "Target Handling" },
  { key: "review", title: "Review & Run" },
];

const EDU_COPY = {
  quality: "Cleaning missing values, removing duplicate rows, and normalizing text casing prevents crashes and keeps identical records out of both splits.",
  delete: "Remove IDs, timestamps, or leaky columns (like post-outcome notes) that would cause models to memorize instead of generalize.",
  target: "The target is the column your model learns to predict. DataCraft detects classification vs regression automatically on the server.",
  split: "Splitting BEFORE outlier removal, encoding, and scaling is essential to avoid data leakage. Stratification keeps class ratios balanced for classification.",
  outliers: "Outliers are processed in deterministic order: IQR → Z-score → Winsorize. Row drops run on train only; NaN rows are kept; Winsorize clips both splits using train bounds.",
  encoding: "One-hot encoding creates 0/1 columns (unseen test categories become all zeros). Label encoding assigns integers with <MISSING> sentinel and maps unseen test values to -1.",
  scaling: "Scalers fit strictly on training data and transform both splits. One-hot source columns expand into multiple columns and cannot be scaled by original name.",
  selection: "Post-encoding feature selection reduces noise. target_count is auto-clamped to the available encoded feature count with a manifest warning if too large.",
  target_handling: "Optionally log-transform skewed numeric regression targets (train-fitted shift) or label-encode categorical classification targets.",
  review: "Confirm your canonical PipelineConfig JSON before running. The engine guarantees zero NaN or inf values remain across exported splits.",
};

const STAGE_HINTS = [
  "Loading dataset and running Stage 1 quality checks…",
  "Splitting into train and test before fitting transforms…",
  "Applying outlier guards and fitting encoders/scalers on train…",
  "Running feature selection and final ML-readiness gate…",
  "Writing deterministic CSV splits, ZIP archive, and manifest…",
];

function draftKey(datasetId) {
  return `datacraft_wizard_draft_${datasetId}`;
}

function defaultDraft(columns) {
  return {
    missing_values: {},
    remove_duplicates: true,
    case_normalization: {},
    delete_columns: [],
    target_column: columns.length > 0 ? columns[columns.length - 1].name : "",
    train_percent: 80,
    stratify: true,
    random_state: 42,
    outlier_iqr: [],
    outlier_zscore: [],
    outlier_winsor: [],
    onehot_columns: [],
    label_encode_columns: [],
    minmax_columns: [],
    standard_columns: [],
    log_transform_columns: [],
    feature_selection: {
      enabled: false,
      method: "hybrid",
      particles: 20,
      iterations: 30,
      target_count: 10,
      rfe_step: 1,
      rfe_estimator: "rf",
    },
    target_handling: "none",
  };
}

function loadDraft(datasetId, columns) {
  const base = defaultDraft(columns);
  try {
    const raw = window.localStorage.getItem(draftKey(datasetId));
    if (!raw) return base;
    const saved = JSON.parse(raw);
    return {
      ...base,
      ...saved,
      feature_selection: { ...base.feature_selection, ...(saved.feature_selection || {}) },
    };
  } catch {
    return base;
  }
}

function saveDraft(datasetId, cfg) {
  try {
    window.localStorage.setItem(draftKey(datasetId), JSON.stringify(cfg));
  } catch {
    // Ignore quota errors.
  }
}

function clearDraft(datasetId) {
  try {
    window.localStorage.removeItem(draftKey(datasetId));
  } catch {
    // Ignore storage errors.
  }
}

function toggleInList(list, value, checked) {
  const set = new Set(list);
  if (checked) set.add(value);
  else set.delete(value);
  return Array.from(set);
}

function validateConfig(cfg, columns) {
  const errors = [];
  const colNames = new Set(columns.map((c) => c.name));
  const deleted = new Set(cfg.delete_columns);

  if (!cfg.target_column || !String(cfg.target_column).trim()) {
    errors.push("Select a target column.");
  } else if (!colNames.has(cfg.target_column)) {
    errors.push(`Target column "${cfg.target_column}" does not exist in this dataset.`);
  }
  if (deleted.has(cfg.target_column)) {
    errors.push(`Target column "${cfg.target_column}" cannot also be in Delete Columns.`);
  }

  const tp = Number(cfg.train_percent);
  if (Number.isNaN(tp) || tp < 50 || tp > 95) {
    errors.push("Train split percentage must be between 50 and 95.");
  }

  const onehotSet = new Set(cfg.onehot_columns);
  for (const c of cfg.label_encode_columns) {
    if (onehotSet.has(c)) {
      errors.push(`Column "${c}" cannot be in both One-Hot and Label Encoding.`);
    }
  }

  const seenScale = new Map();
  for (const [group, arr] of [
    ["MinMax", cfg.minmax_columns],
    ["Standard", cfg.standard_columns],
    ["Log", cfg.log_transform_columns],
  ]) {
    for (const c of arr) {
      if (seenScale.has(c)) {
        errors.push(`Column "${c}" cannot be in both ${seenScale.get(c)} and ${group} scaling.`);
      } else {
        seenScale.set(c, group);
      }
    }
  }

  const fs = cfg.feature_selection;
  if (fs.enabled) {
    if (fs.method !== "rfe") {
      if (fs.particles < 5 || fs.particles > 50) errors.push("PSO particles must be between 5 and 50.");
      if (fs.iterations < 5 || fs.iterations > 100) errors.push("PSO iterations must be between 5 and 100.");
    } else if (fs.rfe_step < 1) {
      errors.push("RFE step must be at least 1.");
    }
    if (fs.target_count < 1) errors.push("Target feature count must be at least 1.");
  }

  return errors;
}

function estimateEncodedFeatureCount(cfg, columns) {
  const deleted = new Set(cfg.delete_columns);
  const onehot = new Set(cfg.onehot_columns);
  let total = 0;
  for (const col of columns) {
    if (col.name === cfg.target_column || deleted.has(col.name)) continue;
    if (onehot.has(col.name)) {
      total += Math.max(1, col.nunique || 1);
    } else {
      total += 1;
    }
  }
  return total;
}

function buildCanonicalPayload(cfg, columns) {
  const deleted = new Set(cfg.delete_columns);
  const cleanDict = (obj) => {
    const out = {};
    for (const [k, v] of Object.entries(obj || {})) {
      if (v && v !== "none" && !deleted.has(k)) out[k] = v;
    }
    return out;
  };
  const cleanList = (arr) => (arr || []).filter((c) => !deleted.has(c));

  const validMissing = cleanDict(cfg.missing_values);
  const validCase = cleanDict(cfg.case_normalization);
  const validNames = new Set(columns.map((c) => c.name));

  return {
    missing_values: Object.fromEntries(Object.entries(validMissing).filter(([k]) => validNames.has(k))),
    remove_duplicates: Boolean(cfg.remove_duplicates),
    case_normalization: Object.fromEntries(Object.entries(validCase).filter(([k]) => validNames.has(k))),
    delete_columns: (cfg.delete_columns || []).filter((c) => validNames.has(c)),
    target_column: cfg.target_column,
    train_percent: Number(cfg.train_percent),
    stratify: Boolean(cfg.stratify),
    random_state: Number.parseInt(cfg.random_state, 10) || 42,
    outlier_iqr: cleanList(cfg.outlier_iqr),
    outlier_zscore: cleanList(cfg.outlier_zscore),
    outlier_winsor: cleanList(cfg.outlier_winsor),
    onehot_columns: cleanList(cfg.onehot_columns),
    label_encode_columns: cleanList(cfg.label_encode_columns),
    minmax_columns: cleanList(cfg.minmax_columns),
    standard_columns: cleanList(cfg.standard_columns),
    log_transform_columns: cleanList(cfg.log_transform_columns),
    feature_selection: {
      enabled: Boolean(cfg.feature_selection.enabled),
      method: cfg.feature_selection.method,
      particles: Number(cfg.feature_selection.particles),
      iterations: Number(cfg.feature_selection.iterations),
      target_count: Number(cfg.feature_selection.target_count),
      rfe_step: Number(cfg.feature_selection.rfe_step),
      rfe_estimator: cfg.feature_selection.rfe_estimator,
    },
    target_handling: cfg.target_handling,
  };
}

export async function renderWizardView(root, datasetId) {
  let stopPolling = null;
  setCleanup(() => {
    if (stopPolling) stopPolling();
  });

  root.innerHTML = `<div class="card flex items-center gap-3"><div class="spinner"></div><span class="text-secondary">Loading dataset schema…</span></div>`;

  let dataset;
  let info;
  try {
    [dataset, info] = await Promise.all([
      api.get(`/api/datasets/${datasetId}`),
      api.get(`/api/datasets/${datasetId}/info`),
    ]);
  } catch (err) {
    root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message || "Failed to load dataset")}</div><a href="#/datasets" class="btn btn-secondary">Back to Datasets</a>`;
    return;
  }

  const columns = info.columns || [];
  let cfg = loadDraft(datasetId, columns);
  let stepIdx = 0;
  let deleteSearch = "";
  let serverErrors = [];
  let runningState = null; // null | {jobId, runId, status, startedAt, error, run}

  function updateDraft() {
    saveDraft(datasetId, cfg);
  }

  function featureColumns() {
    const deleted = new Set(cfg.delete_columns);
    return columns.filter((c) => c.name !== cfg.target_column && !deleted.has(c.name));
  }

  function eduBox(stepKey) {
    return `
      <details class="edu-box">
        <summary>${icon("info", 14)} Why this matters</summary>
        <div class="edu-body">
          ${escapeHtml(EDU_COPY[stepKey] || "")}
          <a href="#/learn" style="margin-left:6px; font-weight:600;">Read more in Learn →</a>
        </div>
      </details>
    `;
  }

  function renderStepBody(stepKey) {
    const feats = featureColumns();
    const numFeats = feats.filter((c) => c.type === "numerical");
    const catFeats = feats.filter((c) => c.type === "categorical");
    const onehotSet = new Set(cfg.onehot_columns);

    if (stepKey === "quality") {
      const rows = columns
        .map((c) => {
          const isNum = c.type === "numerical";
          const mv = cfg.missing_values[c.name] || "none";
          const cn = cfg.case_normalization[c.name] || "none";
          return `
            <tr>
              <td>
                <strong>${escapeHtml(c.name)}</strong>
                <span class="badge ${isNum ? "badge-indigo" : "badge-info"}" style="margin-left:6px;">${escapeHtml(c.type)}</span>
              </td>
              <td>${c.missing > 0 ? `<span class="badge badge-warning">${c.missing} missing</span>` : '<span class="text-muted">0</span>'}</td>
              <td>
                <select class="select select-sm" data-missing="${escapeHtml(c.name)}">
                  <option value="none" ${mv === "none" ? "selected" : ""}>None</option>
                  <option value="delete" ${mv === "delete" ? "selected" : ""}>Delete rows</option>
                  <option value="flag" ${mv === "flag" ? "selected" : ""}>Flag only (leaves NaN)</option>
                  ${isNum ? `<option value="mean" ${mv === "mean" ? "selected" : ""}>Mean</option>` : ""}
                  ${isNum ? `<option value="median" ${mv === "median" ? "selected" : ""}>Median</option>` : ""}
                  <option value="mode" ${mv === "mode" ? "selected" : ""}>Mode</option>
                </select>
              </td>
              <td>
                ${
                  !isNum
                    ? `<select class="select select-sm" data-case="${escapeHtml(c.name)}">
                        <option value="none" ${cn === "none" ? "selected" : ""}>None</option>
                        <option value="lower" ${cn === "lower" ? "selected" : ""}>lowercase</option>
                        <option value="upper" ${cn === "upper" ? "selected" : ""}>UPPERCASE</option>
                      </select>`
                    : '<span class="text-muted">—</span>'
                }
              </td>
            </tr>
          `;
        })
        .join("");

      return `
        <div class="toggle-row">
          <div>
            <strong>Remove duplicate rows</strong>
            <div class="field-hint">Drops exact duplicate rows before splitting (keeps first occurrence).</div>
          </div>
          <input id="opt-dedup" type="checkbox" ${cfg.remove_duplicates ? "checked" : ""} />
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Column</th><th>Missing</th><th>Missing Strategy</th><th>Case Normalization</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      `;
    }

    if (stepKey === "delete") {
      const term = deleteSearch.toLowerCase();
      const filtered = columns.filter((c) => c.name.toLowerCase().includes(term));
      const deletedSet = new Set(cfg.delete_columns);
      return `
        <div class="field">
          <label for="delete-search">Filter columns</label>
          <input id="delete-search" class="input" type="text" placeholder="Search column name…" value="${escapeHtml(deleteSearch)}" />
        </div>
        <div class="checkbox-grid">
          ${filtered
            .map(
              (c) => `
              <label class="check-tile">
                <input type="checkbox" data-del="${escapeHtml(c.name)}" ${deletedSet.has(c.name) ? "checked" : ""} />
                <span><strong>${escapeHtml(c.name)}</strong> <span class="text-muted">(${escapeHtml(c.type)})</span></span>
              </label>
            `,
            )
            .join("")}
        </div>
      `;
    }

    if (stepKey === "target") {
      const targetCol = columns.find((c) => c.name === cfg.target_column);
      let taskHint = "classification";
      if (targetCol && targetCol.type === "numerical" && targetCol.nunique > 20) {
        taskHint = "regression";
      }
      return `
        <div class="field" style="max-width:420px;">
          <label for="target-select">Target column (what you want to predict)</label>
          <select id="target-select" class="select">
            ${columns
              .map(
                (c) => `<option value="${escapeHtml(c.name)}" ${c.name === cfg.target_column ? "selected" : ""}>${escapeHtml(c.name)} (${escapeHtml(c.type)}, ${c.nunique} unique)</option>`,
              )
              .join("")}
          </select>
        </div>
        <div class="alert alert-info">
          <strong>Client task-type hint:</strong> Likely ${statusBadge(taskHint)} — the Python engine makes the authoritative check (integer-valued &amp; ≤ 20 unique values for numeric classification).
        </div>
      `;
    }

    if (stepKey === "split") {
      const pct = Number(cfg.train_percent);
      const estTrain = Math.floor((info.row_count * pct) / 100);
      const estTest = info.row_count - estTrain;
      return `
        <div class="field">
          <label for="split-range">Train Split Percentage: <strong id="split-pct-label">${pct}%</strong> (Test: <span id="split-test-label">${100 - pct}%</span>)</label>
          <div class="range-row">
            <span class="text-muted">50%</span>
            <input id="split-range" type="range" min="50" max="95" step="1" value="${pct}" />
            <span class="text-muted">95%</span>
            <input id="split-num" type="number" class="input" min="50" max="95" step="1" value="${pct}" aria-label="Train split percentage" style="width:84px;" />
          </div>
          <div class="split-bar">
            <div id="split-bar-train" class="split-bar-train" style="width:${pct}%"></div>
            <div id="split-bar-test" class="split-bar-test" style="width:${100 - pct}%"></div>
          </div>
          <div class="flex justify-between text-secondary" style="font-size:12.5px;">
            <span>Estimated Train: <strong id="split-est-train">${estTrain} rows</strong></span>
            <span>Estimated Test: <strong id="split-est-test">${estTest} rows</strong></span>
          </div>
        </div>

        <div class="toggle-row">
          <div>
            <strong>Stratify split</strong>
            <div class="field-hint">Preserves class proportions for classification. Automatically skipped with a warning for regression targets.</div>
          </div>
          <input id="opt-stratify" type="checkbox" ${cfg.stratify ? "checked" : ""} />
        </div>

        <div class="field" style="max-width:240px;">
          <label for="opt-seed">Random state (advanced)</label>
          <input id="opt-seed" type="number" class="input" value="${escapeHtml(cfg.random_state)}" />
          <span class="field-hint">Same seed + config produces byte-identical outputs.</span>
        </div>
      `;
    }

    if (stepKey === "outliers") {
      if (numFeats.length === 0) {
        return `<p class="text-muted">No numerical feature columns available after column deletion.</p>`;
      }
      const iqrSet = new Set(cfg.outlier_iqr);
      const zSet = new Set(cfg.outlier_zscore);
      const wSet = new Set(cfg.outlier_winsor);
      return `
        <div class="alert alert-info">
          Overlaps are allowed. Execution order is always <strong>IQR → Z-score → Winsorize</strong>. Row filters run on <strong>train only</strong>, NaN rows are kept, and Winsorize clips <strong>both</strong> train and test using training bounds.
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Numeric Column</th><th>IQR (drop)</th><th>Z-score (drop)</th><th>Winsorize (clip 5/95%)</th></tr></thead>
            <tbody>
              ${numFeats
                .map(
                  (c) => `
                  <tr>
                    <td><strong>${escapeHtml(c.name)}</strong></td>
                    <td><input type="checkbox" data-out-iqr="${escapeHtml(c.name)}" ${iqrSet.has(c.name) ? "checked" : ""} /></td>
                    <td><input type="checkbox" data-out-z="${escapeHtml(c.name)}" ${zSet.has(c.name) ? "checked" : ""} /></td>
                    <td><input type="checkbox" data-out-w="${escapeHtml(c.name)}" ${wSet.has(c.name) ? "checked" : ""} /></td>
                  </tr>
                `,
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    if (stepKey === "encoding") {
      if (catFeats.length === 0) {
        return `<p class="text-muted">No categorical feature columns available.</p>`;
      }
      const oh = new Set(cfg.onehot_columns);
      const lb = new Set(cfg.label_encode_columns);
      return `
        <div class="alert alert-info">
          Unseen categories in the test split become <strong>all zeros</strong> (one-hot) or <strong>-1</strong> (label) with a warning. Missing values use the explicit <code>&lt;MISSING&gt;</code> sentinel.
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Categorical Column</th><th>Unique</th><th>Encoding Strategy</th></tr></thead>
            <tbody>
              ${catFeats
                .map((c) => {
                  const cur = oh.has(c.name) ? "onehot" : lb.has(c.name) ? "label" : "none";
                  return `
                    <tr>
                      <td><strong>${escapeHtml(c.name)}</strong></td>
                      <td>${c.nunique}</td>
                      <td>
                        <div class="radio-group">
                          <label class="radio-pill"><input type="radio" name="enc_${escapeHtml(c.name)}" data-enc="${escapeHtml(c.name)}" value="none" ${cur === "none" ? "checked" : ""} /> None</label>
                          <label class="radio-pill"><input type="radio" name="enc_${escapeHtml(c.name)}" data-enc="${escapeHtml(c.name)}" value="onehot" ${cur === "onehot" ? "checked" : ""} /> One-Hot</label>
                          <label class="radio-pill"><input type="radio" name="enc_${escapeHtml(c.name)}" data-enc="${escapeHtml(c.name)}" value="label" ${cur === "label" ? "checked" : ""} /> Label</label>
                        </div>
                      </td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    if (stepKey === "scaling") {
      const mm = new Set(cfg.minmax_columns);
      const st = new Set(cfg.standard_columns);
      const lg = new Set(cfg.log_transform_columns);
      const scaleCandidates = feats.filter(
        (c) => c.type === "numerical" || cfg.label_encode_columns.includes(c.name),
      );
      if (scaleCandidates.length === 0) {
        return `<p class="text-muted">No scalable columns available.</p>`;
      }
      return `
        <div class="alert alert-info">
          Each column may belong to at most one scaling group. Columns expanded via <strong>one-hot encoding</strong> cannot be scaled by their original source name.
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Column</th><th>Scaling / Transform</th></tr></thead>
            <tbody>
              ${scaleCandidates
                .map((c) => {
                  const cur = mm.has(c.name) ? "minmax" : st.has(c.name) ? "standard" : lg.has(c.name) ? "log" : "none";
                  const note = onehotSet.has(c.name) ? ' <span class="badge badge-warning">one-hot source</span>' : "";
                  return `
                    <tr>
                      <td><strong>${escapeHtml(c.name)}</strong>${note}</td>
                      <td>
                        <div class="radio-group">
                          <label class="radio-pill"><input type="radio" name="sc_${escapeHtml(c.name)}" data-scale="${escapeHtml(c.name)}" value="none" ${cur === "none" ? "checked" : ""} /> None</label>
                          <label class="radio-pill"><input type="radio" name="sc_${escapeHtml(c.name)}" data-scale="${escapeHtml(c.name)}" value="minmax" ${cur === "minmax" ? "checked" : ""} /> Min-Max</label>
                          <label class="radio-pill"><input type="radio" name="sc_${escapeHtml(c.name)}" data-scale="${escapeHtml(c.name)}" value="standard" ${cur === "standard" ? "checked" : ""} /> Standard</label>
                          <label class="radio-pill"><input type="radio" name="sc_${escapeHtml(c.name)}" data-scale="${escapeHtml(c.name)}" value="log" ${cur === "log" ? "checked" : ""} /> Log</label>
                        </div>
                      </td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    if (stepKey === "selection") {
      const fs = cfg.feature_selection;
      const estCols = estimateEncodedFeatureCount(cfg, columns);
      return `
        <div class="toggle-row">
          <div>
            <strong>Enable feature selection</strong>
            <div class="field-hint">Runs strictly on the training split after encoding &amp; scaling.</div>
          </div>
          <input id="fs-enabled" type="checkbox" ${fs.enabled ? "checked" : ""} />
        </div>
        ${
          fs.enabled
            ? `
          <div class="grid-2 mt-2">
            <div class="field">
              <label for="fs-method">Method</label>
              <select id="fs-method" class="select">
                <option value="hybrid" ${fs.method === "hybrid" ? "selected" : ""}>Hybrid PSO (MI-guided)</option>
                <option value="standard" ${fs.method === "standard" ? "selected" : ""}>Standard PSO</option>
                <option value="rfe" ${fs.method === "rfe" ? "selected" : ""}>RFE (Recursive Feature Elimination)</option>
              </select>
            </div>
            <div class="field">
              <label for="fs-target-count">Target feature count</label>
              <input id="fs-target-count" type="number" min="1" class="input" value="${escapeHtml(fs.target_count)}" />
              <span class="field-hint">Estimated post-encoding features: ~${estCols}. Engine auto-clamps if higher.</span>
            </div>
          </div>
          ${
            fs.method === "rfe"
              ? `
            <div class="grid-2">
              <div class="field">
                <label for="fs-rfe-step">RFE step</label>
                <input id="fs-rfe-step" type="number" min="1" class="input" value="${escapeHtml(fs.rfe_step)}" />
              </div>
              <div class="field">
                <label for="fs-rfe-est">RFE estimator</label>
                <select id="fs-rfe-est" class="select">
                  <option value="rf" ${fs.rfe_estimator === "rf" ? "selected" : ""}>Random Forest</option>
                  <option value="linear" ${fs.rfe_estimator === "linear" ? "selected" : ""}>Linear / Logistic</option>
                </select>
              </div>
            </div>
          `
              : `
            <div class="grid-2">
              <div class="field">
                <label for="fs-particles">Particles (5–50)</label>
                <input id="fs-particles" type="number" min="5" max="50" class="input" value="${escapeHtml(fs.particles)}" />
              </div>
              <div class="field">
                <label for="fs-iterations">Iterations (5–100)</label>
                <input id="fs-iterations" type="number" min="5" max="100" class="input" value="${escapeHtml(fs.iterations)}" />
              </div>
            </div>
          `
          }
        `
            : `<p class="text-muted">Feature selection is disabled — all encoded features will be kept.</p>`
        }
      `;
    }

    if (stepKey === "target_handling") {
      const targetCol = columns.find((c) => c.name === cfg.target_column);
      const isNum = targetCol?.type === "numerical";
      return `
        <div class="flex flex-col gap-2">
          <label class="check-tile">
            <input type="radio" name="tgt_h" value="none" ${cfg.target_handling === "none" ? "checked" : ""} />
            <div><strong>None</strong><div class="field-hint">Keep target values unchanged.</div></div>
          </label>
          <label class="check-tile">
            <input type="radio" name="tgt_h" value="log" ${cfg.target_handling === "log" ? "checked" : ""} />
            <div><strong>Log transform ${!isNum ? '<span class="badge badge-warning">numeric only</span>' : ""}</strong><div class="field-hint">Single train-fitted shift + natural log (ideal for skewed prices).</div></div>
          </label>
          <label class="check-tile">
            <input type="radio" name="tgt_h" value="label" ${cfg.target_handling === "label" ? "checked" : ""} />
            <div><strong>Label encode</strong><div class="field-hint">Map class labels to integers with &lt;MISSING&gt; sentinel; unseen test → -1.</div></div>
          </label>
        </div>
      `;
    }

    // review
    const payload = buildCanonicalPayload(cfg, columns);
    const valErrors = validateConfig(cfg, columns);
    return `
      ${
        valErrors.length > 0
          ? `<div class="alert alert-danger"><strong>Fix these validation errors before running:</strong><ul style="margin:6px 0 0 18px;">${valErrors.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}</ul></div>`
          : `<div class="alert alert-success">Configuration looks valid and matches the canonical <code>PipelineConfig</code> contract.</div>`
      }
      ${
        serverErrors.length > 0
          ? `<div class="alert alert-danger"><strong>Server rejected configuration (422):</strong><ul style="margin:6px 0 0 18px;">${serverErrors.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}</ul></div>`
          : ""
      }
      ${renderReviewSummaryHtml(payload, columns, escapeHtml)}
    `;
  }

  function renderProgressPanel() {
    const elapsed = Math.max(0, Math.floor((Date.now() - runningState.startedAt) / 1000));
    const hint = STAGE_HINTS[Math.min(STAGE_HINTS.length - 1, Math.floor(elapsed / 2))];

    if (runningState.status === "completed") {
      const r = runningState.run || {};
      const m = r.manifest || {};
      const warnCount = (r.warnings || []).length;
      root.innerHTML = `
        <div class="card progress-panel">
          <div class="stat-chip green" style="width:56px; height:56px;">${icon("check", 28)}</div>
          <h2>Pipeline Run #${runningState.runId} Completed!</h2>
          <p class="text-secondary">
            Task: <strong>${escapeHtml(m.detected_task || "—")}</strong> ·
            Train / Test: <strong>${r.train_rows} / ${r.test_rows}</strong> ·
            Stratified: <strong>${m.stratify_applied ? "Yes" : "No"}</strong> ·
            Warnings: <strong>${warnCount}</strong>
          </p>
          <div class="flex gap-2 mt-2 flex-wrap justify-between">
            <a class="btn btn-primary" href="#/runs/${runningState.runId}">Open Run Details &amp; Downloads</a>
            <button id="wiz-dl-combined" type="button" class="btn btn-secondary">${icon("download", 14)} combined.csv</button>
            <button id="wiz-dl-separated" type="button" class="btn btn-secondary">${icon("download", 14)} separated.zip</button>
            <a class="btn btn-ghost" href="#/runs">View All Runs</a>
          </div>
        </div>
      `;
      root.querySelector("#wiz-dl-combined")?.addEventListener("click", (ev) => {
        const b = ev.currentTarget;
        b.disabled = true;
        downloadArtifact(runningState.runId, "combined").finally(() => {
          b.disabled = false;
        });
      });
      root.querySelector("#wiz-dl-separated")?.addEventListener("click", (ev) => {
        const b = ev.currentTarget;
        b.disabled = true;
        downloadArtifact(runningState.runId, "separated").finally(() => {
          b.disabled = false;
        });
      });
      return;
    }

    if (runningState.status === "failed") {
      root.innerHTML = `
        <div class="card progress-panel">
          <div class="stat-chip red" style="width:56px; height:56px;">${icon("alert", 26)}</div>
          <h2>Run #${runningState.runId} Failed</h2>
          <div class="alert alert-danger" style="max-width:600px; text-align:left;">${escapeHtml(runningState.error || "Unknown error")}</div>
          <div class="flex gap-2 mt-2">
            <button id="wiz-back-edit" type="button" class="btn btn-primary">Adjust Settings &amp; Retry</button>
            <a class="btn btn-secondary" href="#/runs/${runningState.runId}">Inspect Run Record</a>
          </div>
        </div>
      `;
      root.querySelector("#wiz-back-edit")?.addEventListener("click", () => {
        runningState = null;
        render();
      });
      return;
    }

    root.innerHTML = `
      <div class="card progress-panel">
        <div class="spinner"></div>
        <h2>Running Pipeline #${runningState.runId}…</h2>
        <p class="text-secondary">${escapeHtml(hint)}</p>
        <p class="text-muted text-mono">Status: ${escapeHtml(runningState.status)} · Elapsed: ${elapsed}s</p>
      </div>
    `;
  }

  function startJobPolling(jobId, runId) {
    let cancelled = false;
    let pollTimer = null;
    let clockTimer = null;
    let delay = 1200;
    let released = false;

    const releaseJob = () => {
      if (!released) {
        released = true;
        endActiveJob();
      }
    };

    beginActiveJob();
    runningState = { jobId, runId, status: "queued", startedAt: Date.now(), error: null, run: null };
    renderProgressPanel();

    clockTimer = window.setInterval(() => {
      if (!cancelled && runningState && !["completed", "failed"].includes(runningState.status)) {
        renderProgressPanel();
      }
    }, 1000);

    stopPolling = () => {
      cancelled = true;
      releaseJob();
      if (pollTimer) window.clearTimeout(pollTimer);
      if (clockTimer) window.clearInterval(clockTimer);
    };

    async function tick() {
      if (cancelled) return;
      try {
        const job = await api.get(`/api/jobs/${jobId}`);
        if (cancelled) return;
        runningState.status = job.status;
        if (job.status === "completed") {
          stopPolling();
          clearDraft(datasetId);
          const runDetail = await api.get(`/api/runs/${runId}`);
          runningState.run = runDetail;
          renderProgressPanel();
          return;
        }
        if (job.status === "failed") {
          stopPolling();
          runningState.error = job.error_message || "Pipeline run failed";
          renderProgressPanel();
          return;
        }
        delay = Math.min(3000, Math.round(delay * 1.2));
        pollTimer = window.setTimeout(tick, delay);
      } catch (err) {
        if (!cancelled) {
          stopPolling();
          runningState.status = "failed";
          runningState.error = err.message || "Lost connection while polling job";
          renderProgressPanel();
        }
      }
    }

    pollTimer = window.setTimeout(tick, 600);
  }

  function render() {
    if (runningState) {
      renderProgressPanel();
      return;
    }

    const current = STEPS[stepIdx];
    const errors = validateConfig(cfg, columns);
    const isLast = stepIdx === STEPS.length - 1;

    const railHtml = STEPS.map(
      (s, idx) => `
      <button type="button" class="stepper-item ${idx === stepIdx ? "active" : idx < stepIdx ? "done" : ""}" data-step="${idx}">
        <span class="stepper-num">${idx + 1}</span>
        <span>${escapeHtml(s.title)}</span>
      </button>
    `,
    ).join("");

    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1>Preprocessing Wizard</h1>
          <p>Dataset: <strong>${escapeHtml(dataset.original_name)}</strong> · ${info.row_count} rows · ${columns.length} columns · Draft auto-saved</p>
        </div>
        <div class="flex gap-2">
          <button id="wiz-reset" type="button" class="btn btn-ghost btn-sm">Reset Draft</button>
          <a href="#/datasets" class="btn btn-secondary btn-sm">Back to Datasets</a>
        </div>
      </div>

      <div class="wizard-layout">
        <aside class="stepper-rail" aria-label="Wizard steps">${railHtml}</aside>
        <section class="wizard-main">
          <div class="wizard-header">
            <h2>Step ${stepIdx + 1}: ${escapeHtml(current.title)}</h2>
            ${errors.length > 0 ? `<span class="badge badge-danger">${errors.length} validation issue(s)</span>` : '<span class="badge badge-success">Valid so far</span>'}
          </div>
          <div class="wizard-body">
            ${eduBox(current.key)}
            ${renderStepBody(current.key)}
          </div>
          <div class="wizard-footer">
            <button id="wiz-prev" type="button" class="btn btn-secondary" ${stepIdx === 0 ? "disabled" : ""}>Previous</button>
            ${
              isLast
                ? `<button id="wiz-run" type="button" class="btn btn-success" ${errors.length > 0 ? "disabled" : ""}>${icon("play", 15)} Run Pipeline</button>`
                : `<button id="wiz-next" type="button" class="btn btn-primary">Next Step</button>`
            }
          </div>
        </section>
      </div>
    `;

    // Stepper navigation.
    root.querySelectorAll("[data-step]").forEach((btn) => {
      btn.addEventListener("click", () => {
        stepIdx = Number(btn.getAttribute("data-step"));
        serverErrors = [];
        render();
      });
    });

    root.querySelector("#wiz-prev")?.addEventListener("click", () => {
      if (stepIdx > 0) {
        stepIdx -= 1;
        render();
      }
    });
    root.querySelector("#wiz-next")?.addEventListener("click", () => {
      if (stepIdx < STEPS.length - 1) {
        stepIdx += 1;
        render();
      }
    });
    root.querySelector("#wiz-reset")?.addEventListener("click", () => {
      clearDraft(datasetId);
      cfg = defaultDraft(columns);
      serverErrors = [];
      toast("Draft reset to defaults", "info");
      render();
    });

    // Step 1: Quality.
    root.querySelector("#opt-dedup")?.addEventListener("change", (e) => {
      cfg.remove_duplicates = e.target.checked;
      updateDraft();
    });
    root.querySelectorAll("[data-missing]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const col = sel.getAttribute("data-missing");
        if (sel.value === "none") delete cfg.missing_values[col];
        else cfg.missing_values[col] = sel.value;
        updateDraft();
      });
    });
    root.querySelectorAll("[data-case]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const col = sel.getAttribute("data-case");
        if (sel.value === "none") delete cfg.case_normalization[col];
        else cfg.case_normalization[col] = sel.value;
        updateDraft();
      });
    });

    // Step 2: Delete columns.
    root.querySelector("#delete-search")?.addEventListener("input", (e) => {
      deleteSearch = e.target.value;
      render();
      const input = root.querySelector("#delete-search");
      if (input) {
        input.focus();
        input.setSelectionRange(deleteSearch.length, deleteSearch.length);
      }
    });
    root.querySelectorAll("[data-del]").forEach((cb) => {
      cb.addEventListener("change", () => {
        cfg.delete_columns = toggleInList(cfg.delete_columns, cb.getAttribute("data-del"), cb.checked);
        updateDraft();
        render();
      });
    });

    // Step 3: Target.
    root.querySelector("#target-select")?.addEventListener("change", (e) => {
      cfg.target_column = e.target.value;
      updateDraft();
      render();
    });

    // Step 4: Split (two-way slider + numeric input sync, clamp on blur).
    function syncSplitDom(val) {
      const clamped = Math.max(50, Math.min(95, Math.round(val)));
      const estTrain = Math.floor((info.row_count * clamped) / 100);
      const estTest = info.row_count - estTrain;
      const pctLbl = root.querySelector("#split-pct-label");
      const testLbl = root.querySelector("#split-test-label");
      const barTrain = root.querySelector("#split-bar-train");
      const barTest = root.querySelector("#split-bar-test");
      const estTrainEl = root.querySelector("#split-est-train");
      const estTestEl = root.querySelector("#split-est-test");
      if (pctLbl) pctLbl.textContent = `${clamped}%`;
      if (testLbl) testLbl.textContent = `${100 - clamped}%`;
      if (barTrain) barTrain.style.width = `${clamped}%`;
      if (barTest) barTest.style.width = `${100 - clamped}%`;
      if (estTrainEl) estTrainEl.textContent = `${estTrain} rows`;
      if (estTestEl) estTestEl.textContent = `${estTest} rows`;
    }

    root.querySelector("#split-range")?.addEventListener("input", (e) => {
      const val = Math.max(50, Math.min(95, Number(e.target.value) || 80));
      cfg.train_percent = val;
      const numEl = root.querySelector("#split-num");
      if (numEl) numEl.value = String(val);
      syncSplitDom(val);
      updateDraft();
    });
    root.querySelector("#split-num")?.addEventListener("input", (e) => {
      const parsed = Number(e.target.value);
      if (!Number.isNaN(parsed) && parsed >= 50 && parsed <= 95) {
        cfg.train_percent = Math.round(parsed);
        const rangeEl = root.querySelector("#split-range");
        if (rangeEl) rangeEl.value = String(cfg.train_percent);
        syncSplitDom(cfg.train_percent);
        updateDraft();
      }
    });
    root.querySelector("#split-num")?.addEventListener("blur", (e) => {
      const parsed = Number(e.target.value);
      const clamped = Number.isNaN(parsed) ? 80 : Math.max(50, Math.min(95, Math.round(parsed)));
      cfg.train_percent = clamped;
      e.target.value = String(clamped);
      const rangeEl = root.querySelector("#split-range");
      if (rangeEl) rangeEl.value = String(clamped);
      syncSplitDom(clamped);
      updateDraft();
    });
    root.querySelector("#opt-stratify")?.addEventListener("change", (e) => {
      cfg.stratify = e.target.checked;
      updateDraft();
    });
    root.querySelector("#opt-seed")?.addEventListener("change", (e) => {
      cfg.random_state = Number.parseInt(e.target.value, 10) || 42;
      updateDraft();
    });

    // Step 5: Outliers.
    root.querySelectorAll("[data-out-iqr]").forEach((cb) => {
      cb.addEventListener("change", () => {
        cfg.outlier_iqr = toggleInList(cfg.outlier_iqr, cb.getAttribute("data-out-iqr"), cb.checked);
        updateDraft();
      });
    });
    root.querySelectorAll("[data-out-z]").forEach((cb) => {
      cb.addEventListener("change", () => {
        cfg.outlier_zscore = toggleInList(cfg.outlier_zscore, cb.getAttribute("data-out-z"), cb.checked);
        updateDraft();
      });
    });
    root.querySelectorAll("[data-out-w]").forEach((cb) => {
      cb.addEventListener("change", () => {
        cfg.outlier_winsor = toggleInList(cfg.outlier_winsor, cb.getAttribute("data-out-w"), cb.checked);
        updateDraft();
      });
    });

    // Step 6: Encoding.
    root.querySelectorAll("[data-enc]").forEach((radio) => {
      radio.addEventListener("change", () => {
        const col = radio.getAttribute("data-enc");
        cfg.onehot_columns = toggleInList(cfg.onehot_columns, col, radio.value === "onehot");
        cfg.label_encode_columns = toggleInList(cfg.label_encode_columns, col, radio.value === "label");
        updateDraft();
        render();
      });
    });

    // Step 7: Scaling.
    root.querySelectorAll("[data-scale]").forEach((radio) => {
      radio.addEventListener("change", () => {
        const col = radio.getAttribute("data-scale");
        cfg.minmax_columns = toggleInList(cfg.minmax_columns, col, radio.value === "minmax");
        cfg.standard_columns = toggleInList(cfg.standard_columns, col, radio.value === "standard");
        cfg.log_transform_columns = toggleInList(cfg.log_transform_columns, col, radio.value === "log");
        updateDraft();
        render();
      });
    });

    // Step 8: Feature selection.
    root.querySelector("#fs-enabled")?.addEventListener("change", (e) => {
      cfg.feature_selection.enabled = e.target.checked;
      updateDraft();
      render();
    });
    root.querySelector("#fs-method")?.addEventListener("change", (e) => {
      cfg.feature_selection.method = e.target.value;
      updateDraft();
      render();
    });
    root.querySelector("#fs-target-count")?.addEventListener("change", (e) => {
      cfg.feature_selection.target_count = Number.parseInt(e.target.value, 10) || 1;
      updateDraft();
      render();
    });
    root.querySelector("#fs-particles")?.addEventListener("change", (e) => {
      cfg.feature_selection.particles = Number.parseInt(e.target.value, 10) || 20;
      updateDraft();
      render();
    });
    root.querySelector("#fs-iterations")?.addEventListener("change", (e) => {
      cfg.feature_selection.iterations = Number.parseInt(e.target.value, 10) || 30;
      updateDraft();
      render();
    });
    root.querySelector("#fs-rfe-step")?.addEventListener("change", (e) => {
      cfg.feature_selection.rfe_step = Number.parseInt(e.target.value, 10) || 1;
      updateDraft();
      render();
    });
    root.querySelector("#fs-rfe-est")?.addEventListener("change", (e) => {
      cfg.feature_selection.rfe_estimator = e.target.value;
      updateDraft();
    });

    // Step 9: Target handling.
    root.querySelectorAll('input[name="tgt_h"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        cfg.target_handling = radio.value;
        updateDraft();
      });
    });

    // Run button.
    root.querySelector("#wiz-run")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      serverErrors = [];
      const payload = buildCanonicalPayload(cfg, columns);
      try {
        const res = await api.post("/api/runs", { dataset_id: datasetId, config: payload });
        startJobPolling(res.job_id, res.run_id);
      } catch (err) {
        btn.disabled = false;
        if (err.fields && err.fields.length > 0) {
          serverErrors = err.fields.map((f) => `${(f.loc || []).join(".")}: ${f.msg}`);
        } else {
          serverErrors = [err.message || "Run submission failed"];
        }
        toast(err.message || "Could not start run", "error", 6000);
        render();
      }
    });
  }

  render();
}
