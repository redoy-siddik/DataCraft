// Datasets view (#/datasets): drag-drop upload, teaching demos, table, info/profile/delete actions.

import { api } from "../api.js";
import { icon } from "../icons.js";
import { beginActiveJob, endActiveJob } from "../idle.js";
import { navigate, setCleanup } from "../router.js";
import {
  closeModal,
  confirmModal,
  escapeHtml,
  formatBytes,
  formatDate,
  showModal,
  statusBadge,
  toast,
} from "../ui.js";

function pollJob(jobId, onUpdate, onDone, onError) {
  let cancelled = false;
  let timer = null;
  let delay = 1000;
  let released = false;

  const releaseJob = () => {
    if (!released) {
      released = true;
      endActiveJob();
    }
  };

  beginActiveJob();

  async function tick() {
    if (cancelled) return;
    try {
      const job = await api.get(`/api/jobs/${jobId}`);
      if (cancelled) return;
      onUpdate(job);
      if (job.status === "completed") {
        releaseJob();
        onDone(job);
        return;
      }
      if (job.status === "failed") {
        releaseJob();
        onError(job.error_message || "Job failed");
        return;
      }
      delay = Math.min(3000, Math.round(delay * 1.25));
      timer = window.setTimeout(tick, delay);
    } catch (err) {
      releaseJob();
      if (!cancelled) onError(err.message || "Failed to poll job status");
    }
  }

  timer = window.setTimeout(tick, 400);
  return () => {
    cancelled = true;
    releaseJob();
    if (timer) window.clearTimeout(timer);
  };
}

export async function renderDatasetsView(root) {
  let activeStopPoll = null;
  let lastAdded = null; // {id, name}
  setCleanup(() => {
    if (activeStopPoll) activeStopPoll();
  });

  async function loadAndRender() {
    root.innerHTML = `<div class="card flex items-center gap-3"><div class="spinner"></div><span class="text-secondary">Loading datasets…</span></div>`;

    let datasets = [];
    let demos = [];
    try {
      const [dsRes, demoRes] = await Promise.all([
        api.get("/api/datasets"),
        api.get("/api/demos"),
      ]);
      datasets = dsRes.items || [];
      demos = demoRes.items || [];
    } catch (err) {
      toast(err.message || "Failed to load datasets", "error");
    }

    const demoCards = demos
      .map(
        (d) => `
        <div class="demo-card">
          <div>
            <div class="flex items-center justify-between gap-2 mb-2">
              <span class="badge badge-success">Teaching dataset</span>
              ${statusBadge(d.task)}
            </div>
            <h3>${escapeHtml(d.name)}</h3>
            <p class="mt-1">${escapeHtml(d.description)}</p>
            <p class="text-muted mt-1" style="font-size:11.5px;">${d.rows} synthetic rows · target: <code>${escapeHtml(d.target_column)}</code></p>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-import-demo="${escapeHtml(d.id)}">
            ${icon("download", 13)} Import Dataset
          </button>
        </div>
      `,
      )
      .join("");

    const rowsHtml = datasets
      .map(
        (ds) => `
        <tr class="${lastAdded && Number(lastAdded.id) === Number(ds.id) ? "row-highlight" : ""}">
          <td>
            <strong>${escapeHtml(ds.original_name)}</strong>
            <div class="text-muted text-mono" style="font-size:11px;">sha256: ${escapeHtml((ds.sha256 || "").slice(0, 12))}…</div>
          </td>
          <td><span class="badge badge-neutral">${escapeHtml(String(ds.file_type).toUpperCase())}</span></td>
          <td>${escapeHtml(formatBytes(ds.size_bytes))}</td>
          <td class="text-muted">${escapeHtml(formatDate(ds.uploaded_at))}</td>
          <td>
            <div class="actions-cell">
              <a class="btn btn-primary btn-sm" href="#/wizard/${ds.id}">${icon("sliders", 13)} Configure</a>
              <button type="button" class="btn btn-secondary btn-sm" data-action="info" data-id="${ds.id}" data-name="${escapeHtml(ds.original_name)}">${icon("info", 13)} Info</button>
              <button type="button" class="btn btn-secondary btn-sm" data-action="profile" data-id="${ds.id}" data-name="${escapeHtml(ds.original_name)}">${icon("chart", 13)} Profile</button>
              <button type="button" class="btn btn-ghost btn-sm text-danger" data-action="delete" data-id="${ds.id}" data-name="${escapeHtml(ds.original_name)}" aria-label="Delete ${escapeHtml(ds.original_name)}">${icon("trash", 14)}</button>
            </div>
          </td>
        </tr>
      `,
      )
      .join("");

    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1>Datasets</h1>
          <p>Upload CSV, JSON, XLSX, TXT, or Parquet files, or start from a synthetic teaching dataset.</p>
        </div>
      </div>

      ${
        lastAdded
          ? `
        <div class="upload-success-panel" role="status">
          <div>
            <strong>Ready: ${escapeHtml(lastAdded.name)}</strong>
            <div class="text-secondary" style="font-size:12.5px; margin-top:2px;">Dataset added successfully. Configure your preprocessing pipeline or inspect a raw profile.</div>
          </div>
          <div class="flex gap-2 items-center flex-wrap">
            <a class="btn btn-primary btn-sm" href="#/wizard/${lastAdded.id}">Configure pipeline →</a>
            <button id="banner-profile-btn" type="button" class="btn btn-secondary btn-sm">${icon("chart", 13)} Generate profile</button>
            <button id="banner-dismiss-btn" type="button" class="btn btn-ghost btn-sm">View all datasets</button>
          </div>
        </div>
      `
          : ""
      }

      <section class="card mb-3">
        <div id="upload-dropzone" class="dropzone" tabindex="0" role="button" aria-label="Upload a dataset file">
          <div class="dropzone-icon">${icon("upload", 20)}</div>
          <h3 id="dropzone-title">Drop a dataset file here, or click to browse</h3>
          <p class="text-muted mt-1" style="font-size:12.5px;">Supported: .csv, .json, .xlsx, .txt, .parquet (legacy .xls is not supported)</p>
          <input id="file-input" type="file" accept=".csv,.json,.xlsx,.txt,.parquet" hidden />
        </div>
      </section>

      <section class="card mb-3">
        <div class="card-header">
          <h2>Teaching Datasets <span class="text-muted" style="font-weight:400; font-size:12.5px;">(synthetic, bundled offline)</span></h2>
        </div>
        <div class="grid-3">${demoCards}</div>
      </section>

      <section class="card">
        <div class="card-header card-header-border">
          <h2>Your Datasets (${datasets.length})</h2>
        </div>
        ${
          rowsHtml
            ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Size</th>
                  <th>Uploaded</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        `
            : `
          <div class="empty-state">
            <strong>No datasets uploaded yet</strong>
            <p>Drop a file above or click Import Dataset on any teaching dataset card.</p>
          </div>
        `
        }
      </section>
    `;

    // Upload dropzone handlers.
    const dropzone = root.querySelector("#upload-dropzone");
    const fileInput = root.querySelector("#file-input");

    async function handleFile(file) {
      if (!file) return;
      const titleEl = root.querySelector("#dropzone-title");
      const prev = titleEl.textContent;
      titleEl.textContent = `Uploading ${file.name}…`;
      const fd = new FormData();
      fd.append("file", file);
      try {
        const created = await api.upload("/api/datasets", fd);
        lastAdded = { id: created.id, name: created.original_name };
        toast(`Uploaded ${created.original_name}`, "success");
        await loadAndRender();
      } catch (err) {
        titleEl.textContent = prev;
        toast(err.message || "Upload failed", "error", 6000);
      }
    }

    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        fileInput.click();
      }
    });
    fileInput.addEventListener("change", () => handleFile(fileInput.files?.[0]));
    dropzone.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (ev) => {
      ev.preventDefault();
      dropzone.classList.remove("dragover");
      handleFile(ev.dataTransfer?.files?.[0]);
    });

    // Demo import buttons.
    root.querySelectorAll("[data-import-demo]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        const demoId = btn.getAttribute("data-import-demo");
        try {
          const ds = await api.post("/api/datasets/demo", { demo_id: demoId });
          lastAdded = { id: ds.id, name: ds.original_name };
          toast(`Imported ${ds.original_name}`, "success");
          await loadAndRender();
        } catch (err) {
          toast(err.message || "Demo import failed", "error");
          btn.disabled = false;
        }
      });
    });

    // Success panel actions.
    root.querySelector("#banner-dismiss-btn")?.addEventListener("click", () => {
      lastAdded = null;
      loadAndRender();
    });
    root.querySelector("#banner-profile-btn")?.addEventListener("click", async (ev) => {
      if (!lastAdded) return;
      const btn = ev.currentTarget;
      btn.disabled = true;
      const { id, name } = lastAdded;
      try {
        const { job_id: jobId } = await api.post(`/api/datasets/${id}/profile`, {});
        toast(`Generating profile report for ${name}…`, "info");
        activeStopPoll = pollJob(
          jobId,
          () => {},
          (job) => {
            btn.disabled = false;
            const reportId = job.result?.report_id;
            if (reportId) {
              toast("Raw profile report ready", "success");
              navigate(`/reports/${reportId}`);
            }
          },
          (errMsg) => {
            btn.disabled = false;
            toast(`Profile failed: ${errMsg}`, "error", 6000);
          },
        );
      } catch (err) {
        btn.disabled = false;
        toast(err.message || "Could not start profile job", "error");
      }
    });

    // Row actions.
    root.querySelectorAll("[data-action]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const action = btn.getAttribute("data-action");
        const id = Number(btn.getAttribute("data-id"));
        const name = btn.getAttribute("data-name") || `Dataset #${id}`;

        if (action === "info") {
          try {
            const info = await api.get(`/api/datasets/${id}/info`);
            const body = document.createElement("div");
            body.innerHTML = `
              <div class="kv-grid mb-3">
                <div class="kv-item"><span>Rows</span><strong>${info.row_count}</strong></div>
                <div class="kv-item"><span>Columns</span><strong>${info.columns.length}</strong></div>
                <div class="kv-item"><span>Missing Values</span><strong>${info.has_missing ? "Yes" : "None"}</strong></div>
              </div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Unique</th></tr></thead>
                  <tbody>
                    ${info.columns
                      .map(
                        (c) => `
                        <tr>
                          <td><strong>${escapeHtml(c.name)}</strong></td>
                          <td><span class="badge ${c.type === "numerical" ? "badge-indigo" : "badge-info"}">${escapeHtml(c.type)}</span></td>
                          <td>${c.missing > 0 ? `<span class="badge badge-warning">${c.missing}</span>` : "0"}</td>
                          <td>${c.nunique}</td>
                        </tr>
                      `,
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
            `;
            showModal({
              title: `Dataset Info — ${name}`,
              bodyEl: body,
              maxWidth: "680px",
              footerButtons: [
                {
                  label: "Configure Pipeline",
                  className: "btn-primary",
                  onClick: () => {
                    closeModal();
                    navigate(`/wizard/${id}`);
                  },
                },
                { label: "Close", className: "btn-secondary", onClick: closeModal },
              ],
            });
          } catch (err) {
            toast(err.message || "Failed to inspect dataset", "error");
          }
        } else if (action === "profile") {
          btn.disabled = true;
          try {
            const { job_id: jobId } = await api.post(`/api/datasets/${id}/profile`, {});
            toast(`Generating profile report for ${name}…`, "info");
            activeStopPoll = pollJob(
              jobId,
              () => {},
              (job) => {
                btn.disabled = false;
                const reportId = job.result?.report_id;
                if (reportId) {
                  toast("Raw profile report ready", "success");
                  navigate(`/reports/${reportId}`);
                }
              },
              (errMsg) => {
                btn.disabled = false;
                toast(`Profile failed: ${errMsg}`, "error", 6000);
              },
            );
          } catch (err) {
            btn.disabled = false;
            toast(err.message || "Could not start profile job", "error");
          }
        } else if (action === "delete") {
          const ok = await confirmModal({
            title: "Delete dataset?",
            message: `This will permanently delete "${name}", all runs created from it, and all associated profile reports.`,
            confirmLabel: "Delete Dataset",
            danger: true,
          });
          if (!ok) return;
          try {
            await api.delete(`/api/datasets/${id}`);
            toast(`Deleted ${name}`, "success");
            await loadAndRender();
          } catch (err) {
            toast(err.message || "Failed to delete dataset", "error");
          }
        }
      });
    });
  }

  await loadAndRender();
}
