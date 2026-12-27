// Runs history view (#/runs): paginated table with status badges, summary, rows, created.

import { api } from "../api.js";
import { icon } from "../icons.js";
import { escapeHtml, formatDate, statusBadge, toast } from "../ui.js";

export async function renderRunsView(root) {
  let page = 1;
  const limit = 15;

  async function loadPage() {
    root.innerHTML = `<div class="card flex items-center gap-3"><div class="spinner"></div><span class="text-secondary">Loading runs…</span></div>`;
    let data = { items: [], total: 0, page: 1, limit };
    try {
      data = await api.get(`/api/runs?page=${page}&limit=${limit}`);
    } catch (err) {
      toast(err.message || "Failed to load runs", "error");
    }

    const totalPages = Math.max(1, Math.ceil((data.total || 0) / limit));
    const rowsHtml = (data.items || [])
      .map(
        (r) => `
        <tr>
          <td><a href="#/runs/${r.id}"><strong>#${r.id}</strong></a></td>
          <td>${statusBadge(r.status)}</td>
          <td style="max-width:440px;">${escapeHtml(r.summary || "")}</td>
          <td>${r.train_rows != null ? `${r.train_rows} / ${r.test_rows}` : "—"}</td>
          <td class="text-muted">${escapeHtml(formatDate(r.created_at))}</td>
          <td>
            <a class="btn btn-secondary btn-sm" href="#/runs/${r.id}">View Details</a>
          </td>
        </tr>
      `,
      )
      .join("");

    root.innerHTML = `
      <div class="page-header">
        <div>
          <h1>Pipeline Runs</h1>
          <p>Review every preprocessing experiment, manifest, warning, and downloadable split.</p>
        </div>
        <a class="btn btn-primary btn-sm" href="#/datasets">${icon("sliders", 14)} New Run</a>
      </div>

      <section class="card">
        ${
          rowsHtml
            ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Status</th>
                  <th>Configuration Summary</th>
                  <th>Train / Test</th>
                  <th>Created</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
          <div class="pagination">
            <span>Page ${page} of ${totalPages} (${data.total} total)</span>
            <div class="flex gap-2">
              <button id="runs-prev" type="button" class="btn btn-secondary btn-sm" ${page <= 1 ? "disabled" : ""}>Previous</button>
              <button id="runs-next" type="button" class="btn btn-secondary btn-sm" ${page >= totalPages ? "disabled" : ""}>Next</button>
            </div>
          </div>
        `
            : `
          <div class="empty-state">
            <strong>No pipeline runs yet</strong>
            <p>Go to Datasets and click Configure on a file to launch your first run.</p>
          </div>
        `
        }
      </section>
    `;

    root.querySelector("#runs-prev")?.addEventListener("click", () => {
      if (page > 1) {
        page -= 1;
        loadPage();
      }
    });
    root.querySelector("#runs-next")?.addEventListener("click", () => {
      if (page < totalPages) {
        page += 1;
        loadPage();
      }
    });
  }

  await loadPage();
}
