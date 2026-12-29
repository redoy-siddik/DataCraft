// Run detail view (#/runs/{id}): config, manifest, explained warnings, downloads, clean profile.

import { api } from "../api.js";
import { downloadArtifact } from "../downloads.js";
import { icon } from "../icons.js";
import { beginActiveJob, endActiveJob } from "../idle.js";
import { renderReviewSummaryHtml } from "../review_summary.js";
import { navigate, setCleanup } from "../router.js";
import { confirmModal, escapeHtml, formatDate, statusBadge, toast } from "../ui.js";

const WARNING_EXPLAINERS = [
  {
    prefix: "Stratify ignored for regression",
    explain: "Stratification balances discrete classes, which does not apply to continuous numeric targets. A random split was used instead.",
  },
  {
    prefix: "Stratify skipped",
    explain: "Stratified splitting requires at least 2 rows per class and enough rows in both splits to contain every class. DataCraft fell back to an unstratified split.",
  },
  {
    prefix: "Log transform",
    explain: "The training minimum shifted values so log inputs stay strictly positive. Test values below the training minimum were clipped up to prevent leakage and NaN/inf errors.",
  },
  {
    prefix: "Z-score outlier filter",
    explain: "Constant or all-NaN columns have zero variance, so Z-scores are undefined; DataCraft safely skipped them instead of dropping all rows.",
  },
  {
    prefix: "IQR outlier filter",
    explain: "Outlier rows beyond 1.5×IQR on the training split were filtered (or skipped if removing them would empty the dataset). NaN rows were kept.",
  },
  {
    prefix: "One-hot encoding",
    explain: "Categories appearing only in the test split are encoded as all-zero indicator rows so the model never peeks at test data vocabulary.",
  },
  {
    prefix: "Label encoding",
    explain: "Unseen test categories map to -1 because the encoder is fit strictly on the training split. Missing values use the explicit <MISSING> category.",
  },
  {
    prefix: "Feature selection target_count",
    explain: "Your requested feature count exceeded the number of encoded columns, so the engine automatically clamped it to avoid crashing.",
  },
  {
    prefix: "Pruned deleted column",
    explain: "A column listed in Delete Columns was also referenced in another step; DataCraft automatically ignored the stale reference.",
  },
  {
    prefix: "Removed ",
    explain: "Exact duplicate rows were removed before splitting so identical records cannot appear in both train and test sets.",
  },
  {
    prefix: "Missing values",
    explain: "Review which columns were imputed, dropped, or skipped because of non-numeric or all-NaN data.",
  },
  {
    prefix: "PSO feature selection",
    explain: "Feature selection filled temporary NaNs with 0 strictly inside its scoring copy so cross-validation could evaluate candidate subsets.",
  },
  {
    prefix: "RFE feature selection",
    explain: "RFE evaluated features using a temporary fillna(0) copy without modifying your original split values.",
  },
];

function explainWarning(raw) {
  const msg = String(raw || "");
  for (const entry of WARNING_EXPLAINERS) {
    if (msg.startsWith(entry.prefix)) return entry.explain;
  }
  return "Informational notice recorded by the engine for reproducibility and auditability.";
}

const ARTIFACTS = [
  { key: "combined", label: "Combined CSV", desc: "Train + test with _split" },
  { key: "separated", label: "Separated ZIP", desc: "All 4 split CSVs" },
  { key: "X_train", label: "X_train.csv", desc: "Training features" },
  { key: "X_test", label: "X_test.csv", desc: "Test features" },
  { key: "y_train", label: "y_train.csv", desc: "Training target" },
  { key: "y_test", label: "y_test.csv", desc: "Test target" },
];

export async function renderRunDetailView(root, runId) {
  let stopPoll = null;
  setCleanup(() => {
    if (stopPoll) stopPoll();
  });

  async function load() {
    root.innerHTML = `<div class="card flex items-center gap-3"><div class="spinner"></div><span class="text-secondary">Loading run #${runId}…</span></div>`;
    let run;
    try {
      run = await api.get(`/api/runs/${runId}`);
    } catch (err) {
      root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message || "Run not found")}</div><a href="#/runs" class="btn btn-secondary">Back to Runs</a>`;
      return;
    }

    const m = run.manifest || {};
    const libVers = m.library_versions || {};
    const rows = m.rows || {};
    const warnings = Array.isArray(run.warnings) ? run.warnings : [];
    const features = Array.isArray(m.selected_features) ? m.selected_features : [];

    const warningsHtml =
      warnings.length > 0
        ? warnings
            .map(
              (w) => `
            <div class="warning-card">
              <div class="raw-msg">${escapeHtml(w)}</div>
              <div class="explain-msg">${escapeHtml(explainWarning(w))}</div>
            </div>
          `,
            )
            .join("")
        : `<p class="text-muted">No warnings recorded for this run.</p>`;

    const downloadHtml =
      run.status === "completed"
        ? ARTIFACTS.map(
            (a) => `
            <button type="button" class="demo-card download-card" data-download="${escapeHtml(a.key)}">
              <div class="flex items-center justify-between gap-2" style="width:100%;">
                <strong style="color:var(--text-primary);">${escapeHtml(a.label)}</strong>
                ${icon("download", 15)}
              </div>
              <p style="text-align:left;">${escapeHtml(a.desc)}</p>
            </button>
          `,
          ).join("")
        : `<p class="text-muted">Downloads are available once a run completes.</p>`;

    root.innerHTML = `
      <div class="page-header">
        <div>
          <div class="flex items-center gap-2 flex-wrap">
            <h1>Run #${run.id}</h1>
            ${statusBadge(run.status)}
            ${m.detected_task ? statusBadge(m.detected_task) : ""}
          </div>
          <p class="mt-1">${escapeHtml(run.summary || "")}</p>
        </div>
        <div class="flex gap-2 flex-wrap">
          ${run.status === "completed" ? `<button id="btn-clean-profile" type="button" class="btn btn-secondary btn-sm">${icon("chart", 14)} Generate Clean Profile</button>` : ""}
          <button id="btn-delete-run" type="button" class="btn btn-danger btn-sm">${icon("trash", 14)} Delete Run</button>
          <a href="#/runs" class="btn btn-ghost btn-sm">Back to Runs</a>
        </div>
      </div>

      ${run.error_message ? `<div class="alert alert-danger"><strong>Run failed:</strong> ${escapeHtml(run.error_message)}</div>` : ""}

      <div class="grid-4 mb-3">
        <div class="kv-item"><span>Train / Test Rows</span><strong>${run.train_rows != null ? `${run.train_rows} / ${run.test_rows}` : "—"}</strong></div>
        <div class="kv-item"><span>Stratified Split</span><strong>${m.stratify_applied === true ? "Yes" : m.stratify_applied === false ? "No" : "—"}</strong></div>
        <div class="kv-item"><span>Initial → Quality</span><strong>${rows.initial != null ? `${rows.initial} → ${rows.after_quality}` : "—"}</strong></div>
        <div class="kv-item"><span>Duration</span><strong>${m.duration_seconds != null ? `${m.duration_seconds}s` : "—"}</strong></div>
      </div>

      ${
        run.status === "completed"
          ? `
        <section class="card mb-3">
          <div class="card-header card-header-border">
            <h2>ML-Ready Downloads</h2>
          </div>
          <div class="grid-3">${downloadHtml}</div>
        </section>
      `
          : ""
      }

      <div class="grid-2 mb-3">
        <section class="card">
          <div class="card-header card-header-border">
            <h2>Selected Features (${features.length})</h2>
          </div>
          ${
            features.length > 0
              ? `<div class="feature-chips">${features.map((f) => `<span class="badge badge-indigo">${escapeHtml(f)}</span>`).join("")}</div>`
              : `<p class="text-muted">No feature list recorded.</p>`
          }
          ${
            run.feature_selection && run.feature_selection.best_score != null
              ? `<p class="text-muted mt-2" style="font-size:12px;">Selection method: <strong>${escapeHtml(run.feature_selection.method)}</strong> · Best CV score: <strong>${escapeHtml(run.feature_selection.best_score)}</strong></p>`
              : ""
          }
        </section>

        <section class="card">
          <div class="card-header card-header-border">
            <h2>Reproducibility Manifest</h2>
          </div>
          <div class="kv-grid">
            <div class="kv-item"><span>DataCraft</span><strong>${escapeHtml(m.datacraft_version || "—")}</strong></div>
            <div class="kv-item"><span>Python</span><strong>${escapeHtml(m.python_version || "—")}</strong></div>
            <div class="kv-item"><span>Dataset</span><strong>${escapeHtml(m.dataset_filename || "—")}</strong></div>
            <div class="kv-item"><span>Created</span><strong>${escapeHtml(formatDate(run.created_at))}</strong></div>
          </div>
          ${m.dataset_sha256 ? `<div class="kv-item mt-2"><span>Dataset SHA-256</span><strong class="text-mono">${escapeHtml(m.dataset_sha256)}</strong></div>` : ""}
          ${
            Object.keys(libVers).length > 0
              ? `<p class="text-muted mt-2" style="font-size:11.5px;">${Object.entries(libVers)
                  .map(([k, v]) => `${escapeHtml(k)} ${escapeHtml(v)}`)
                  .join(" · ")}</p>`
              : ""
          }
        </section>
      </div>

      <section class="card mb-3">
        <div class="card-header card-header-border">
          <h2>Warnings &amp; Plain-Language Explanations (${warnings.length})</h2>
        </div>
        ${warningsHtml}
      </section>

      <section class="card">
        <div class="card-header card-header-border">
          <h2>Pipeline Configuration</h2>
        </div>
        ${renderReviewSummaryHtml(run.config, [], escapeHtml, m.detected_task || null)}
      </section>
    `;

    root.querySelectorAll("[data-download]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          await downloadArtifact(run.id, btn.getAttribute("data-download"));
        } finally {
          btn.disabled = false;
        }
      });
    });

    root.querySelector("#btn-delete-run")?.addEventListener("click", async () => {
      const ok = await confirmModal({
        title: `Delete run #${run.id}?`,
        message: "This will permanently remove this run record and its exported split files from disk.",
        confirmLabel: "Delete Run",
        danger: true,
      });
      if (!ok) return;
      try {
        await api.delete(`/api/runs/${run.id}`);
        toast(`Deleted run #${run.id}`, "success");
        navigate("/runs");
      } catch (err) {
        toast(err.message || "Failed to delete run", "error");
      }
    });

    root.querySelector("#btn-clean-profile")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const { job_id: jobId } = await api.post(`/api/runs/${run.id}/profile`, {});
        toast("Generating clean dataset profile…", "info");
        let cancelled = false;
        let timer = null;
        let released = false;
        const releaseJob = () => {
          if (!released) {
            released = true;
            endActiveJob();
          }
        };
        beginActiveJob();
        stopPoll = () => {
          cancelled = true;
          releaseJob();
          if (timer) window.clearTimeout(timer);
        };
        const tick = async () => {
          if (cancelled) return;
          try {
            const job = await api.get(`/api/jobs/${jobId}`);
            if (job.status === "completed") {
              releaseJob();
              btn.disabled = false;
              const reportId = job.result?.report_id;
              if (reportId) {
                toast("Clean profile report ready", "success");
                navigate(`/reports/${reportId}`);
              }
              return;
            }
            if (job.status === "failed") {
              releaseJob();
              btn.disabled = false;
              toast(job.error_message || "Profile failed", "error");
              return;
            }
            timer = window.setTimeout(tick, 1400);
          } catch (err) {
            releaseJob();
            btn.disabled = false;
            toast(err.message || "Polling failed", "error");
          }
        };
        timer = window.setTimeout(tick, 500);
      } catch (err) {
        btn.disabled = false;
        toast(err.message || "Failed to start clean profile", "error");
      }
    });
  }

  await load();
}
