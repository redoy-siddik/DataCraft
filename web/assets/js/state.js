// Client application state: current user and persisted theme.

const THEME_KEY = "datacraft_theme";

function initialTheme() {
  try {
    const stored = window.localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // Ignore storage errors in restricted contexts.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export const state = {
  user: null,
  theme: initialTheme(),
  appVersion: "unknown",
  uiVersion: "unknown",
};

const listeners = new Set();

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function notify() {
  for (const fn of listeners) fn(state);
}

export function applyTheme(theme) {
  const resolved = theme === "dark" ? "dark" : "light";
  state.theme = resolved;
  document.documentElement.setAttribute("data-theme", resolved);
  try {
    window.localStorage.setItem(THEME_KEY, resolved);
  } catch {
    // Ignore storage errors.
  }
  notify();
}

export function toggleTheme() {
  applyTheme(state.theme === "dark" ? "light" : "dark");
}

export function setUser(user) {
  state.user = user || null;
  notify();
}

export function setAppVersion(version) {
  if (version) state.appVersion = String(version);
}

export function setUiVersion(version) {
  if (version) state.uiVersion = String(version);
}
