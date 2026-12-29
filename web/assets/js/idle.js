// Shared-lab idle auto-logout controller (paused automatically while jobs poll).

const ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "click"];

let activeJobCount = 0;

export function beginActiveJob() {
  activeJobCount += 1;
}

export function endActiveJob() {
  activeJobCount = Math.max(0, activeJobCount - 1);
}

export function hasActiveJobs() {
  return activeJobCount > 0;
}

/**
 * Pure timer controller (unit-testable with custom clocks/callbacks).
 * Calls `onWarn` `warnLeadMs` before expiry, and `onLogout` at `timeoutMs`
 * unless `isBusy()` returns true (in which case expiry is deferred/reset).
 */
export function createIdleController({
  timeoutMs = 30 * 60 * 1000,
  warnLeadMs = 60 * 1000,
  onWarn = () => {},
  onLogout = () => {},
  isBusy = hasActiveJobs,
  now = () => Date.now(),
} = {}) {
  let lastActivityAt = now();
  let warned = false;
  let stopped = false;
  let timer = null;

  function resetActivity() {
    lastActivityAt = now();
    warned = false;
  }

  function evaluate() {
    if (stopped) return;
    if (isBusy()) {
      resetActivity();
      return;
    }
    const elapsed = now() - lastActivityAt;
    const warnAt = Math.max(0, timeoutMs - warnLeadMs);
    if (elapsed >= timeoutMs) {
      stop();
      onLogout();
      return;
    }
    if (!warned && elapsed >= warnAt) {
      warned = true;
      onWarn();
    }
  }

  function start(checkIntervalMs = 5000) {
    stopped = false;
    resetActivity();
    if (typeof window !== "undefined") {
      for (const evt of ACTIVITY_EVENTS) {
        window.addEventListener(evt, resetActivity, { passive: true });
      }
      timer = window.setInterval(evaluate, checkIntervalMs);
    }
  }

  function stop() {
    stopped = true;
    if (typeof window !== "undefined") {
      for (const evt of ACTIVITY_EVENTS) {
        window.removeEventListener(evt, resetActivity);
      }
      if (timer !== null) {
        window.clearInterval(timer);
        timer = null;
      }
    }
  }

  return { start, stop, resetActivity, evaluate };
}
