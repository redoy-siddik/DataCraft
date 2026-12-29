// Settings view (#/settings): account info, change password, theme, danger zone, About.

import { api } from "../api.js";
import { getDownloadPrefs, isDesktop, setDownloadPrefs } from "../downloads.js";
import { navigate } from "../router.js";
import { applyTheme, setUser, state } from "../state.js";
import { escapeHtml, toast, typedConfirmModal } from "../ui.js";

export function renderSettingsView(root) {
  const username = state.user?.username || "";
  const desktopMode = isDesktop();
  const dlPrefs = getDownloadPrefs();

  const downloadsCard = desktopMode
    ? `
      <section class="card">
        <div class="card-header card-header-border">
          <h2>Downloads</h2>
        </div>
        <div class="toggle-row">
          <div>
            <strong>Ask where to save each file</strong>
            <div class="field-hint">When off, artifacts and reports save directly into the default folder below.</div>
          </div>
          <input id="dl-ask-toggle" type="checkbox" ${dlPrefs.ask ? "checked" : ""} />
        </div>
        <div class="field">
          <label>Default save folder</label>
          <div class="flex gap-2 items-center">
            <input id="dl-dir-input" type="text" class="input" readonly value="${escapeHtml(dlPrefs.dir)}" placeholder="No folder selected" />
            <button id="dl-pick-btn" type="button" class="btn btn-secondary">Choose Folder…</button>
          </div>
        </div>
      </section>
    `
    : "";

  root.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Settings</h1>
        <p>Manage your local DataCraft account, appearance, and application information.</p>
      </div>
    </div>

    <div class="grid-2 mb-3">
      <section class="card">
        <div class="card-header card-header-border">
          <h2>Account</h2>
        </div>
        <div class="kv-item mb-3">
          <span>Username</span>
          <strong>${escapeHtml(username)}</strong>
        </div>

        <h3 class="mb-2">Change Password</h3>
        <form id="pw-form" novalidate>
          <div class="field">
            <label for="cur-pw">Current password</label>
            <input id="cur-pw" type="password" class="input" autocomplete="current-password" required />
          </div>
          <div class="field">
            <label for="new-pw">New password</label>
            <input id="new-pw" type="password" class="input" autocomplete="new-password" minlength="8" placeholder="At least 8 characters" required />
          </div>
          <div id="pw-msg"></div>
          <button type="submit" class="btn btn-primary">Update Password</button>
        </form>
      </section>

      <div class="flex flex-col gap-3">
        <section class="card">
          <div class="card-header card-header-border">
            <h2>Appearance</h2>
          </div>
          <p class="text-secondary mb-3">The navigation sidebar stays navy in both themes; toggle the workspace surface between light and dark.</p>
          <div class="flex gap-2">
            <button id="theme-light" type="button" class="btn ${state.theme === "light" ? "btn-primary" : "btn-secondary"}">Light</button>
            <button id="theme-dark" type="button" class="btn ${state.theme === "dark" ? "btn-primary" : "btn-secondary"}">Dark</button>
          </div>
        </section>

        ${downloadsCard}

        <section class="card">
          <div class="card-header card-header-border">
            <h2>About DataCraft</h2>
          </div>
          <div class="flex items-center gap-3">
            <div class="brand-logo-tile" style="width:52px; height:52px; border:1px solid var(--border-color);">
              <img src="/branding/logo.jpg" alt="DataCraft logo" />
            </div>
            <div>
              <strong>DataCraft</strong>
              <div class="text-muted">by Mission-Zero</div>
              <div class="text-secondary" style="font-size:12px;">
                App version: <strong>${escapeHtml(state.appVersion)}</strong> · UI version: <strong>${escapeHtml(state.uiVersion)}</strong>
              </div>
              ${
                state.appVersion && state.uiVersion && state.appVersion !== state.uiVersion
                  ? `<div class="mt-1"><span class="badge badge-warning">Version mismatch — reload or clear WebView cache</span></div>`
                  : `<div class="text-muted" style="font-size:11.5px;">Fully offline desktop workbench · UI &amp; server in sync</div>`
              }
            </div>
          </div>
        </section>
      </div>
    </div>

    <section class="card" style="border-color: rgba(239,68,68,0.4);">
      <div class="card-header card-header-border">
        <h2 class="text-danger">Danger Zone</h2>
      </div>
      <p class="text-secondary mb-3">Deleting your account permanently removes your login, every uploaded dataset, all pipeline runs, and all generated profiling reports from this computer.</p>
      <button id="delete-account-btn" type="button" class="btn btn-danger">Delete Account</button>
    </section>
  `;

  root.querySelector("#theme-light")?.addEventListener("click", () => {
    applyTheme("light");
    renderSettingsView(root);
  });
  root.querySelector("#theme-dark")?.addEventListener("click", () => {
    applyTheme("dark");
    renderSettingsView(root);
  });

  root.querySelector("#dl-ask-toggle")?.addEventListener("change", (ev) => {
    setDownloadPrefs({ ask: ev.target.checked });
    toast(ev.target.checked ? "Will ask where to save each file" : "Will save directly to default folder", "info");
  });

  root.querySelector("#dl-pick-btn")?.addEventListener("click", async () => {
    try {
      const chosen = await window.pywebview.api.pick_folder();
      if (chosen) {
        setDownloadPrefs({ dir: chosen });
        const input = root.querySelector("#dl-dir-input");
        if (input) input.value = chosen;
        toast(`Default save folder set to ${chosen}`, "success");
      }
    } catch (err) {
      toast(err.message || "Could not open folder picker", "error");
    }
  });

  root.querySelector("#pw-form")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const curPw = root.querySelector("#cur-pw").value;
    const newPw = root.querySelector("#new-pw").value;
    const msgEl = root.querySelector("#pw-msg");

    if (!curPw || newPw.length < 8) {
      msgEl.innerHTML = `<div class="alert alert-danger">Enter your current password and a new password of at least 8 characters.</div>`;
      return;
    }

    try {
      await api.post("/api/auth/password", {
        current_password: curPw,
        new_password: newPw,
      });
      msgEl.innerHTML = `<div class="alert alert-success">Password updated. All other sessions have been signed out.</div>`;
      root.querySelector("#cur-pw").value = "";
      root.querySelector("#new-pw").value = "";
      toast("Password changed", "success");
    } catch (err) {
      msgEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message || "Password update failed")}</div>`;
    }
  });

  root.querySelector("#delete-account-btn")?.addEventListener("click", async () => {
    const ok = await typedConfirmModal({
      title: "Delete account permanently?",
      message: "All datasets, runs, and reports owned by this account will be deleted from disk immediately.",
      requiredText: username,
      confirmLabel: "Delete My Account",
    });
    if (!ok) return;
    try {
      await api.delete("/api/auth/me");
      setUser(null);
      toast("Account deleted", "info");
      navigate("/auth");
    } catch (err) {
      toast(err.message || "Could not delete account", "error");
    }
  });
}
