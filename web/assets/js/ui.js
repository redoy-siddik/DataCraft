// Safe DOM / HTML escaping helpers, toasts, modals, confirm dialogs, badges.

import { icon } from "./icons.js";

const ESCAPE_MAP = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ESCAPE_MAP[ch]);
}

export function formatBytes(bytes) {
  const num = Number(bytes || 0);
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDate(iso) {
  if (!iso) return "—";
  const normalized = String(iso).includes("T") ? String(iso) : `${String(iso).replace(" ", "T")}Z`;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function statusBadge(status) {
  const map = {
    completed: ["badge-success", "Completed"],
    running: ["badge-info", "Running"],
    queued: ["badge-warning", "Queued"],
    failed: ["badge-danger", "Failed"],
    classification: ["badge-indigo", "Classification"],
    regression: ["badge-info", "Regression"],
  };
  const [cls, label] = map[status] || ["badge-neutral", status || "Unknown"];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

export function toast(message, kind = "info", durationMs = 4200) {
  const root = document.getElementById("toast-root");
  if (!root) return;

  const el = document.createElement("div");
  el.className = `toast ${escapeHtml(kind)}`;
  el.setAttribute("role", kind === "error" ? "alert" : "status");

  const text = document.createElement("span");
  text.textContent = message;

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn-ghost btn-sm";
  closeBtn.setAttribute("aria-label", "Dismiss notification");
  closeBtn.innerHTML = icon("close", 14);
  closeBtn.addEventListener("click", () => el.remove());

  el.append(text, closeBtn);
  root.appendChild(el);

  if (durationMs > 0) {
    window.setTimeout(() => {
      el.remove();
    }, durationMs);
  }
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) root.innerHTML = "";
}

export function showModal({ title, bodyEl, footerButtons = [], maxWidth = null }) {
  const root = document.getElementById("modal-root");
  if (!root) return null;
  root.innerHTML = "";

  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) closeModal();
  });

  const modal = document.createElement("div");
  modal.className = "modal";
  modal.setAttribute("role", "dialog");
  modal.setAttribute("aria-modal", "true");
  if (maxWidth) modal.style.maxWidth = maxWidth;

  const header = document.createElement("div");
  header.className = "modal-header";
  const heading = document.createElement("h2");
  heading.textContent = title;
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn-ghost btn-sm";
  closeBtn.setAttribute("aria-label", "Close modal");
  closeBtn.innerHTML = icon("close", 16);
  closeBtn.addEventListener("click", closeModal);
  header.append(heading, closeBtn);

  const body = document.createElement("div");
  body.className = "modal-body";
  if (bodyEl instanceof Node) {
    body.appendChild(bodyEl);
  } else {
    body.textContent = String(bodyEl ?? "");
  }

  modal.append(header, body);

  if (footerButtons.length > 0) {
    const footer = document.createElement("div");
    footer.className = "modal-footer";
    for (const btnSpec of footerButtons) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `btn ${btnSpec.className || "btn-secondary"}`;
      btn.textContent = btnSpec.label;
      if (btnSpec.disabled) btn.disabled = true;
      btn.addEventListener("click", () => btnSpec.onClick?.(btn, backdrop));
      footer.appendChild(btn);
    }
    modal.appendChild(footer);
  }

  backdrop.appendChild(modal);
  root.appendChild(backdrop);

  const onKey = (ev) => {
    if (ev.key === "Escape") {
      closeModal();
      document.removeEventListener("keydown", onKey);
    }
  };
  document.addEventListener("keydown", onKey);
  return modal;
}

export function confirmModal({ title, message, confirmLabel = "Confirm", danger = false }) {
  return new Promise((resolve) => {
    const p = document.createElement("p");
    p.className = "text-secondary";
    p.textContent = message;

    showModal({
      title,
      bodyEl: p,
      footerButtons: [
        {
          label: "Cancel",
          className: "btn-secondary",
          onClick: () => {
            closeModal();
            resolve(false);
          },
        },
        {
          label: confirmLabel,
          className: danger ? "btn-danger" : "btn-primary",
          onClick: () => {
            closeModal();
            resolve(true);
          },
        },
      ],
    });
  });
}

export function typedConfirmModal({ title, message, requiredText, confirmLabel = "Delete" }) {
  return new Promise((resolve) => {
    const wrap = document.createElement("div");
    const p = document.createElement("p");
    p.className = "text-secondary mb-2";
    p.textContent = message;

    const field = document.createElement("div");
    field.className = "field";
    const lbl = document.createElement("label");
    lbl.textContent = `Type "${requiredText}" to confirm`;
    const input = document.createElement("input");
    input.type = "text";
    input.className = "input";
    input.placeholder = requiredText;
    field.append(lbl, input);
    wrap.append(p, field);

    const modal = showModal({
      title,
      bodyEl: wrap,
      footerButtons: [
        {
          label: "Cancel",
          className: "btn-secondary",
          onClick: () => {
            closeModal();
            resolve(false);
          },
        },
        {
          label: confirmLabel,
          className: "btn-danger",
          disabled: true,
          onClick: () => {
            if (input.value === requiredText) {
              closeModal();
              resolve(true);
            }
          },
        },
      ],
    });

    const confirmBtn = modal?.querySelector(".modal-footer .btn-danger");
    input.addEventListener("input", () => {
      if (confirmBtn) confirmBtn.disabled = input.value !== requiredText;
    });
    input.focus();
  });
}
