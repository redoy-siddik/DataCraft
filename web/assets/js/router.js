// Hash-based router (#/...) with automatic cleanup hook to cancel polling timers.

let currentCleanup = null;
const routes = [];
let onRouteResolved = null;

export function registerRoute(pattern, handler) {
  routes.push({ pattern, handler });
}

export function setRouteChangeCallback(fn) {
  onRouteResolved = fn;
}

export function setCleanup(fn) {
  currentCleanup = typeof fn === "function" ? fn : null;
}

export function navigate(hashPath) {
  const target = hashPath.startsWith("#") ? hashPath : `#${hashPath}`;
  if (window.location.hash === target) {
    dispatch();
  } else {
    window.location.hash = target;
  }
}

export function getCurrentPath() {
  const raw = window.location.hash || "#/dashboard";
  return raw.startsWith("#") ? raw.slice(1) : raw;
}

export async function dispatch() {
  if (currentCleanup) {
    try {
      currentCleanup();
    } catch {
      // Ignore cleanup errors during navigation.
    }
    currentCleanup = null;
  }

  const path = getCurrentPath() || "/dashboard";
  for (const route of routes) {
    const match = path.match(route.pattern);
    if (match) {
      if (onRouteResolved) onRouteResolved(path);
      await route.handler(match.slice(1));
      return;
    }
  }

  navigate("/dashboard");
}

export function startRouter() {
  window.addEventListener("hashchange", dispatch);
  if (!window.location.hash) {
    window.location.hash = "#/dashboard";
  } else {
    dispatch();
  }
}
