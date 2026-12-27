// Dashboard view (#/dashboard): KPI stat cards, recent runs, quick actions, welcome/learn banner.

import { api } from "../api.js";
import { icon } from "../icons.js";
import { navigate } from "../router.js";
import { state } from "../state.js";
import { escapeHtml, formatDate, statusBadge, toast } from "../ui.js";

export async function renderDashboardView(root) {
  root.innerHTML = `<div class="card flex items-center gap-3"><div class="spinner"></div><span class="text-secondary">Loading dashboard…</span></div>`;

  let datasets = [];
  let runsData = { items: [], total: 0 };
  let demos = [];

  try {
    const [dsRes, runRes, demoRes] = await Promise.all([
      api.get("/api/datasets"),
      api.get("/api/runs?page=1&limit=5"),
      api.get("/api/demos"),
    ]);
    datasets = dsRes.items || [];
    runsData = runRes;
    demos = demoRes.items || [];
  } catch (err) {
    toast(err.message || "Failed to load dashboard", "error");
  }

  // Compute completed count across all runs (fetch up to 100 if total > 5).
  let completedCount = (runsData.items || []).filter((r) => r.status === "completed").length;
  let totalRuns = runsData.total || 0;
  if (totalRuns > (runsData.items || []).length) {
    try {
      const allRuns = await api.get("/api/runs?page=1&limit=100");
      completedCount = (allRuns.items || []).filter((r) => r.status === "completed").length;
    } catch {
      // Keep partial count silently.
    }
  }
  const successRate = totalRuns > 0 ? `${Math.round((completedCount / totalRuns) * 100)}%` : "—";

  const recentRows = (runsData.items || [])
    .map(
      (r) => `
      <tr>
        <td><a href="#/runs/${r.id}"><strong>#${r.id}</strong></a></td>
        <td>${statusBadge(r.status)}</td>
        <td style="max-width:380px;">${escapeHtml(r.summary || "")}</td>
        <td>${r.train_rows != null ? `${r.train_rows} / ${r.test_rows}` : "—"}</td>
        <td class="text-muted">${escapeHtml(formatDate(r.created_at))}</td>
      </tr>
    `,
    )
    .join("");

  root.innerHTML = `
    <div class="welcome-banner">
      <div>
        <strong>Welcome to DataCraft, ${escapeHtml(state.user?.username || "student")}!</strong>
        <p>Upload a tabular dataset or import a synthetic teaching dataset to walk through a leakage-safe 9-step ML preprocessing pipeline.</p>
      </div>
      <div class="flex gap-2 flex-wrap">
        <a class="btn btn-primary btn-sm" href="#/datasets">${icon("upload", 14)} Upload Dataset</a>
        <button id="dash-try-demo" type="button" class="btn btn-success btn-sm">${icon("spark", 14)} Try a Demo Dataset</button>
      </div>
    </div>

    <div class="grid-4 mb-3">
      <div class="stat-card">
        <div>
          <div class="stat-label">Datasets</div>
          <div class="stat-value">${datasets.length}</div>
          <div class="stat-sub">Uploaded &amp; demo files</div>
        </div>
        <div class="stat-chip indigo">${icon("database", 21)}</div>
      </div>

      <div class="stat-card">
        <div>
          <div class="stat-label">Pipeline Runs</div>
          <div class="stat-value">${totalRuns}</div>
          <div class="stat-sub">Total experiments</div>
        </div>
        <div class="stat-chip amber">${icon("sliders", 21)}</div>
      </div>

      <div class="stat-card">
        <div>
          <div class="stat-label">Completed Runs</div>
          <div class="stat-value">${completedCount}</div>
          <div class="stat-sub">ML-ready exports</div>
        </div>
        <div class="stat-chip green">${icon("checkCircle", 21)}</div>
      </div>

      <div class="stat-card">
        <div>
          <div class="stat-label">Success Rate</div>
          <div class="stat-value">${escapeHtml(successRate)}</div>
          <div class="stat-sub">Completed / total runs</div>
        </div>
        <div class="stat-chip red">${icon("chart", 21)}</div>
      </div>
    </div>

    <div class="grid-2">
      <section class="card">
        <div class="card-header card-header-border">
          <h2>Recent Runs</h2>
          <a href="#/runs" class="btn btn-ghost btn-sm">View all</a>
        </div>
        ${
          recentRows
            ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Status</th>
                  <th>Summary</th>
                  <th>Train / Test</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>${recentRows}</tbody>
            </table>
          </div>
        `
            : `
          <div class="empty-state">
            <strong>No pipeline runs yet</strong>
            <p>Import a teaching dataset or upload your own CSV to run your first preprocessing pipeline.</p>
          </div>
        `
        }
      </section>

      <section class="card">
        <div class="card-header card-header-border">
          <h2>Quick Start &amp; Learn</h2>
          <a href="#/learn" class="btn btn-ghost btn-sm">Open Learn</a>
        </div>
        <p class="text-secondary mb-3">
          New to tabular ML preprocessing? DataCraft enforces strict train/test separation so your metrics stay honest.
        </p>
        <div class="flex flex-col gap-2">
          <a class="demo-card" href="#/learn" style="text-decoration:none;">
            <div class="flex items-center gap-2">
              <span class="badge badge-indigo">Guide</span>
              <strong style="color:var(--text-primary);">Why Split Before Transform?</strong>
            </div>
            <p>Learn how fitting scalers, encoders, and outlier bounds on training data prevents data leakage.</p>
          </a>
          <div class="demo-card">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="badge badge-success">Teaching dataset</span>
                <strong>Start with Student Performance</strong>
              </div>
              <button id="dash-import-student" type="button" class="btn btn-primary btn-sm">Import</button>
            </div>
            <p>Includes missing values, duplicates, and mixed-case categories to practice the full 9-step wizard.</p>
          </div>
        </div>
      </section>
    </div>
  `;

  async function importDemo(demoId) {
    try {
      const ds = await api.post("/api/datasets/demo", { demo_id: demoId });
      toast(`Imported teaching dataset: ${ds.original_name}`, "success");
      navigate(`/wizard/${ds.id}`);
    } catch (err) {
      toast(err.message || "Failed to import demo dataset", "error");
    }
  }

  root.querySelector("#dash-try-demo")?.addEventListener("click", () => {
    const first = demos[0]?.id || "student_performance";
    importDemo(first);
  });

  root.querySelector("#dash-import-student")?.addEventListener("click", () => {
    importDemo("student_performance");
  });
}
