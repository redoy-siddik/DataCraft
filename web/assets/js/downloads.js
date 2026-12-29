// Unified artifact and report download helper (desktop pywebview bridge + browser fallback).

import { navigate } from "./router.js";
import { setUser } from "./state.js";
import { toast } from "./ui.js";

const PREF_ASK_KEY = "datacraft_dl_ask";
const PREF_DIR_KEY = "datacraft_dl_dir";

const ARTIFACT_FILENAMES = {
  combined: "combined.csv",
  separated: "separated.zip",
  X_train: "X_train.csv",
  X_test: "X_test.csv",
  y_train: "y_train.csv",
  y_test: "y_test.csv",
};

export function isDesktop() {
  return Boolean(window.pywebview?.api?.save_file);
}

export function getDownloadPrefs() {
  let ask = true;
  let dir = "";
  try {
    const rawAsk = window.localStorage.getItem(PREF_ASK_KEY);
    if (rawAsk === "false") ask = false;
    else if (rawAsk === "true") ask = true;
    dir = window.localStorage.getItem(PREF_DIR_KEY) || "";
  } catch {
    // Ignore storage errors.
  }
  return { ask, dir };
}

export function setDownloadPrefs({ ask, dir }) {
  try {
    if (typeof ask === "boolean") {
      window.localStorage.setItem(PREF_ASK_KEY, String(ask));
    }
    if (typeof dir === "string") {
      window.localStorage.setItem(PREF_DIR_KEY, dir);
    }
  } catch {
    // Ignore storage errors.
  }
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const dataUrl = String(reader.result || "");
      const idx = dataUrl.indexOf(",");
      resolve(idx >= 0 ? dataUrl.slice(idx + 1) : dataUrl);
    };
    reader.onerror = () => reject(new Error("Failed to read downloaded file bytes"));
    reader.readAsDataURL(blob);
  });
}

function browserAnchorDownload(filename, blob) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function saveBytesBlob(suggestedName, blob) {
  if (isDesktop()) {
    const b64 = await blobToBase64(blob);
    const prefs = getDownloadPrefs();
    const targetDir = !prefs.ask && prefs.dir ? prefs.dir : null;
    const res = await window.pywebview.api.save_file(suggestedName, b64, targetDir);
    if (res?.saved) {
      toast(`Saved ${res.path || suggestedName}`, "success");
    } else {
      toast("Save cancelled", "info");
    }
    return res;
  }

  browserAnchorDownload(suggestedName, blob);
  toast(`Downloaded ${suggestedName}`, "success");
  return { saved: true, path: suggestedName };
}

async function fetchAuthorizedBlob(url) {
  const response = await fetch(url, { credentials: "same-origin" });
  if (response.status === 401) {
    setUser(null);
    navigate("/auth");
    throw new Error("Session expired. Please sign in again.");
  }
  if (!response.ok) {
    let msg = `Download failed (${response.status})`;
    const ct = response.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      try {
        const body = await response.json();
        msg = body?.error?.message || msg;
      } catch {
        // Ignore parse failure.
      }
    }
    throw new Error(msg);
  }
  return response.blob();
}

export async function downloadArtifact(runId, artifact) {
  const filename = ARTIFACT_FILENAMES[artifact] || `${artifact}.bin`;
  try {
    const blob = await fetchAuthorizedBlob(
      `/api/runs/${encodeURIComponent(runId)}/download?artifact=${encodeURIComponent(artifact)}`,
    );
    return await saveBytesBlob(filename, blob);
  } catch (err) {
    toast(err.message || `Failed to download ${filename}`, "error", 6000);
    return { saved: false, path: null };
  }
}

export async function saveReportHtml(reportId, suggestedName = null) {
  const filename = suggestedName || `datacraft_report_${reportId}.html`;
  try {
    const blob = await fetchAuthorizedBlob(`/api/reports/${encodeURIComponent(reportId)}`);
    return await saveBytesBlob(filename, blob);
  } catch (err) {
    toast(err.message || "Failed to save report HTML", "error", 6000);
    return { saved: false, path: null };
  }
}
