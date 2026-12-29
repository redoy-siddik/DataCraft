// DataCraft SPA bootstrap and persistent navy-sidebar application shell.

import { api, setUnauthorizedHandler } from "./api.js";
import { icon } from "./icons.js";
import { navigate, registerRoute, setRouteChangeCallback, startRouter } from "./router.js";
import {
  applyTheme,
  setAppVersion,
  setUiVersion,
  setUser,
  state,
  subscribe,
  toggleTheme,
} from "./state.js";
import { escapeHtml, toast } from "./ui.js";
import { UI_VERSION } from "./version.js";
import { renderAuthView } from "./views/auth.js";
import { renderDashboardView } from "./views/dashboard.js";
import { renderDatasetsView } from "./views/datasets.js";
import { renderLearnView } from "./views/learn.js";
import { renderReportViewer } from "./views/report_viewer.js";
import { renderRunDetailView } from "./views/run_detail.js";
import { renderRunsView } from "./views/runs.js";
import { renderSettingsView } from "./views/settings.js";
import { renderWizardView } from "./views/wizard.js";

let shellMounted = false;
let currentPageTitle = "Dashboard";
let currentBreadcrumb = "Home / Dashboard";

const NAV_ITEMS = [
  { section: "Menu" },
  { path: "/dashboard", label: "Dashboard", iconName: "dashboard" },
  { path: "/datasets", label: "Datasets", iconName: "database" },
  { path: "/runs", label: "Runs", iconName: "history" },
  { section: "Education" },
  { path: "/learn", label: "Learn", iconName: "book" },
  { section: "Account" },
  { path: "/settings", label: "Settings", iconName: "settings" },
];

export function setPageMeta(title, breadcrumb) {
  currentPageTitle = title;
  currentBreadcrumb = breadcrumb;
  const titleEl = document.getElementById("topbar-title");
  const crumbEl = document.getElementById("topbar-breadcrumb");
  if (titleEl) titleEl.textContent = title;
  if (crumbEl) crumbEl.textContent = breadcrumb;
}

function getContentRoot() {
  return document.getElementById("view-root");
}

function mountShell() {
  const appRoot = document.getElementById("app");
  if (!appRoot) return;

  const navHtml = NAV_ITEMS.map((item) => {
    if (item.section) {
      return `<div class="nav-section-label">${escapeHtml(item.section)}</div>`;
    }
    return `
      <a class="nav-link" data-nav="${escapeHtml(item.path)}" href="#${escapeHtml(item.path)}">
        ${icon(item.iconName, 17)}
        <span>${escapeHtml(item.label)}</span>
      </a>
    `;
  }).join("");

  appRoot.innerHTML = `
    <div class="app-shell">
      <aside class="sidebar" aria-label="Main navigation">
        <a class="sidebar-brand" href="#/dashboard">
          <div class="brand-logo-tile">
            <img src="/branding/logo.jpg" alt="DataCraft logo" />
          </div>
          <div class="brand-wordmark">
            <strong>DataCraft</strong>
            <span>by Mission-Zero</span>
          </div>
        </a>
        <nav class="sidebar-nav">${navHtml}</nav>
        <div class="sidebar-footer">
          <span>Offline Lab v<span id="sidebar-version">${escapeHtml(state.appVersion)}</span></span>
        </div>
      </aside>
      <div class="main-area">
        <header class="topbar">
          <div class="topbar-left">
            <div class="topbar-title-group">
              <div id="topbar-title" class="topbar-title">${escapeHtml(currentPageTitle)}</div>
              <div id="topbar-breadcrumb" class="topbar-breadcrumb">${escapeHtml(currentBreadcrumb)}</div>
            </div>
          </div>
          <div class="topbar-right">
            <button id="theme-toggle-btn" type="button" class="icon-btn" aria-label="Toggle color theme" title="Toggle theme"></button>
            <div class="user-menu-wrap">
              <button id="user-chip-btn" type="button" class="user-chip" aria-haspopup="menu" aria-expanded="false">
                <span id="user-avatar" class="user-avatar">?</span>
                <span class="user-meta">
                  <strong id="user-name">User</strong>
                  <span>Local account</span>
                </span>
                ${icon("chevronDown", 14)}
              </button>
              <div id="user-dropdown" class="dropdown-menu" role="menu" hidden>
                <button type="button" class="dropdown-item" data-menu="settings" role="menuitem">
                  ${icon("settings", 15)}<span>Settings</span>
                </button>
                <button type="button" class="dropdown-item danger" data-menu="logout" role="menuitem">
                  ${icon("logout", 15)}<span>Logout</span>
                </button>
              </div>
            </div>
          </div>
        </header>
        <main id="view-root" class="content"></main>
      </div>
    </div>
  `;

  shellMounted = true;
  syncHeader();

  document.getElementById("theme-toggle-btn")?.addEventListener("click", () => {
    toggleTheme();
  });

  const chipBtn = document.getElementById("user-chip-btn");
  const dropdown = document.getElementById("user-dropdown");
  chipBtn?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const isHidden = dropdown.hidden;
    dropdown.hidden = !isHidden;
    chipBtn.setAttribute("aria-expanded", String(isHidden));
  });

  document.addEventListener("click", () => {
    if (dropdown && !dropdown.hidden) {
      dropdown.hidden = true;
      chipBtn?.setAttribute("aria-expanded", "false");
    }
  });

  dropdown?.addEventListener("click", async (ev) => {
    const target = ev.target.closest("[data-menu]");
    if (!target) return;
    dropdown.hidden = true;
    chipBtn?.setAttribute("aria-expanded", "false");

    const action = target.getAttribute("data-menu");
    if (action === "settings") {
      navigate("/settings");
    } else if (action === "logout") {
      try {
        await api.post("/api/auth/logout", {}, { suppressAuthRedirect: true });
      } catch {
        // Proceed to auth screen even if session already expired.
      }
      setUser(null);
      shellMounted = false;
      toast("Signed out", "info");
      navigate("/auth");
    }
  });
}

function syncHeader() {
  const themeBtn = document.getElementById("theme-toggle-btn");
  if (themeBtn) {
    themeBtn.innerHTML = icon(state.theme === "dark" ? "sun" : "moon", 16);
    themeBtn.title = state.theme === "dark" ? "Switch to light mode" : "Switch to dark mode";
  }
  const avatar = document.getElementById("user-avatar");
  const uname = document.getElementById("user-name");
  if (state.user) {
    if (avatar) avatar.textContent = (state.user.username || "?")[0].toUpperCase();
    if (uname) uname.textContent = state.user.username || "User";
  }
  const ver = document.getElementById("sidebar-version");
  if (ver) ver.textContent = state.appVersion;
}

function updateActiveNav(path) {
  const links = document.querySelectorAll(".nav-link[data-nav]");
  for (const link of links) {
    const navPath = link.getAttribute("data-nav");
    const isActive =
      path === navPath ||
      (navPath === "/datasets" && path.startsWith("/wizard/")) ||
      (navPath === "/datasets" && path.startsWith("/reports/")) ||
      (navPath === "/runs" && path.startsWith("/runs/"));
    link.classList.toggle("active", isActive);
  }
}

function ensureAuthedShell() {
  if (!state.user) {
    navigate("/auth");
    return false;
  }
  if (!shellMounted) mountShell();
  syncHeader();
  return true;
}

async function init() {
  applyTheme(state.theme);
  setUiVersion(UI_VERSION);
  subscribe(syncHeader);

  setUnauthorizedHandler(() => {
    setUser(null);
    shellMounted = false;
    navigate("/auth");
  });

  setRouteChangeCallback((path) => {
    if (shellMounted) updateActiveNav(path);
  });

  registerRoute(/^\/auth$/, () => {
    shellMounted = false;
    renderAuthView(document.getElementById("app"));
  });

  registerRoute(/^\/dashboard$/, () => {
    if (!ensureAuthedShell()) return;
    setPageMeta("Dashboard", "Home / Dashboard");
    updateActiveNav("/dashboard");
    renderDashboardView(getContentRoot());
  });

  registerRoute(/^\/datasets$/, () => {
    if (!ensureAuthedShell()) return;
    setPageMeta("Datasets", "Workspace / Datasets");
    updateActiveNav("/datasets");
    renderDatasetsView(getContentRoot());
  });

  registerRoute(/^\/wizard\/(\d+)$/, ([datasetId]) => {
    if (!ensureAuthedShell()) return;
    setPageMeta("Preprocessing Wizard", `Workspace / Datasets / #${datasetId}`);
    updateActiveNav("/datasets");
    renderWizardView(getContentRoot(), Number(datasetId));
  });

  registerRoute(/^\/runs$/, () => {
    if (!ensureAuthedShell()) return;
    setPageMeta("Runs", "Workspace / Runs");
    updateActiveNav("/runs");
    renderRunsView(getContentRoot());
  });

  registerRoute(/^\/runs\/(\d+)$/, ([runId]) => {
    if (!ensureAuthedShell()) return;
    setPageMeta(`Run #${runId}`, `Workspace / Runs / #${runId}`);
    updateActiveNav("/runs");
    renderRunDetailView(getContentRoot(), Number(runId));
  });

  registerRoute(/^\/reports\/(\d+)$/, ([reportId]) => {
    if (!ensureAuthedShell()) return;
    setPageMeta(`Report #${reportId}`, `Workspace / Reports / #${reportId}`);
    updateActiveNav("/datasets");
    renderReportViewer(getContentRoot(), Number(reportId));
  });

  registerRoute(/^\/learn(?:\?.*)?$/, () => {
    if (!ensureAuthedShell()) return;
    setPageMeta("Learn", "Education / Concepts & Glossary");
    updateActiveNav("/learn");
    renderLearnView(getContentRoot());
  });

  registerRoute(/^\/settings$/, () => {
    if (!ensureAuthedShell()) return;
    setPageMeta("Settings", "Account / Settings");
    updateActiveNav("/settings");
    renderSettingsView(getContentRoot());
  });

  try {
    const health = await api.get("/api/health", { suppressAuthRedirect: true });
    setAppVersion(health?.version);
    const guardKey = "datacraft_version_reload";
    if (health?.version && health.version !== UI_VERSION) {
      let alreadyTried = null;
      try {
        alreadyTried = window.sessionStorage.getItem(guardKey);
      } catch {
        // Ignore storage errors.
      }
      if (alreadyTried !== health.version) {
        try {
          window.sessionStorage.setItem(guardKey, health.version);
        } catch {
          // Ignore storage errors.
        }
        window.location.replace(
          `/?v=${encodeURIComponent(health.version)}&cb=${Date.now()}`,
        );
        return;
      }
    } else {
      try {
        window.sessionStorage.removeItem(guardKey);
      } catch {
        // Ignore storage errors.
      }
    }
  } catch {
    // Health failure handled lazily on API calls.
  }

  try {
    const me = await api.get("/api/auth/me", { suppressAuthRedirect: true });
    setUser(me);
  } catch {
    setUser(null);
  }

  if (!state.user && window.location.hash !== "#/auth") {
    window.location.hash = "#/auth";
  } else if (state.user && (!window.location.hash || window.location.hash === "#/auth")) {
    window.location.hash = "#/dashboard";
  }

  startRouter();
}

init();
