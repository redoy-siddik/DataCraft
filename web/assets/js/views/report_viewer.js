// In-app sandboxed HTML report viewer (#/reports/{id}).

import { api } from "../api.js";
import { saveReportHtml } from "../downloads.js";
import { icon } from "../icons.js";
import { escapeHtml, formatDate, toast } from "../ui.js";

export async function renderReportViewer(root, reportId) {
  root.innerHTML = `<div class="card flex items-center gap-3"><div class="spinner"></div><span class="text-secondary">Loading report #${reportId}…</span></div>`;

  let meta = null;
  try {
    const list = await api.get("/api/reports");
    meta = (list.items || []).find((item) => Number(item.id) === Number(reportId)) || null;
  } catch (err) {
    toast(err.message || "Could not load report metadata", "error");
  }

  if (!meta) {
    root.innerHTML = `
      <div class="alert alert-danger">Report #${reportId} was not found.</div>
      <a href="#/datasets" class="btn btn-secondary">Back to Datasets</a>
    `;
    return;
  }

  const isClean = meta.kind === "clean";
  const backHref = isClean && meta.run_id ? `#/runs/${meta.run_id}` : "#/datasets";
  const backLabel = isClean && meta.run_id ? `Back to Run #${meta.run_id}` : "Back to Datasets";
  const kindLabel = isClean ? "Clean Dataset Profile" : "Raw Dataset Profile";
  const filename = `datacraft_${meta.kind}_report_${reportId}.html`;

  root.innerHTML = `
    <div class="report-viewer">
      <div class="report-viewer-bar">
        <div class="flex items-center gap-2 flex-wrap">
          <a href="${escapeHtml(backHref)}" class="btn btn-secondary btn-sm">${escapeHtml(backLabel)}</a>
          <strong>${escapeHtml(kindLabel)} #${reportId}</strong>
          <span class="badge ${isClean ? "badge-success" : "badge-indigo"}">${escapeHtml(meta.kind)}</span>
          <span class="text-muted" style="font-size:12px;">Dataset #${meta.dataset_id}${meta.run_id ? ` · Run #${meta.run_id}` : ""} · ${escapeHtml(formatDate(meta.created_at))}</span>
        </div>
        <button id="btn-save-report" type="button" class="btn btn-primary btn-sm">${icon("download", 14)} Save Report HTML</button>
      </div>
      <iframe
        id="report-iframe"
        class="report-iframe"
        title="${escapeHtml(kindLabel)}"
        src="/api/reports/${encodeURIComponent(reportId)}"
      ></iframe>
    </div>
  `;

  root.querySelector("#btn-save-report")?.addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    btn.disabled = true;
    try {
      await saveReportHtml(reportId, filename);
    } finally {
      btn.disabled = false;
    }
  });
}
