// Centralized fetch wrapper: CSRF double-submit header, error normalization, 401 redirect.

export class ApiClientError extends Error {
  constructor(status, code, message, fields = null) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

let unauthorizedHandler = null;
let unreachableHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

export function setUnreachableHandler(fn) {
  unreachableHandler = fn;
}

export function getCookie(name) {
  const prefix = `${name}=`;
  const parts = document.cookie ? document.cookie.split(";") : [];
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return "";
}

async function ensureCsrfToken() {
  let token = getCookie("datacraft_csrf");
  if (!token) {
    await fetch("/api/health", { credentials: "same-origin" });
    token = getCookie("datacraft_csrf");
  }
  return token;
}

export async function apiRequest(
  path,
  { method = "GET", json = undefined, formData = undefined, suppressAuthRedirect = false } = {},
) {
  const upperMethod = method.toUpperCase();
  const headers = { Accept: "application/json" };

  if (["POST", "PUT", "PATCH", "DELETE"].includes(upperMethod)) {
    const csrf = await ensureCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  let body;
  if (formData !== undefined) {
    body = formData;
  } else if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }

  let response;
  try {
    response = await fetch(path, {
      method: upperMethod,
      headers,
      body,
      credentials: "same-origin",
    });
    if (unreachableHandler) unreachableHandler(false);
  } catch (networkErr) {
    if (unreachableHandler) unreachableHandler(true);
    throw new ApiClientError(
      0,
      "server_unreachable",
      "Cannot reach the local DataCraft server. Click Retry or restart the app.",
    );
  }

  if (response.status === 401 && !suppressAuthRedirect && unauthorizedHandler) {
    unauthorizedHandler();
  }

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : await response.text();

  if (!response.ok) {
    const errObj = payload && typeof payload === "object" ? payload.error : null;
    const code = errObj?.code || `http_${response.status}`;
    const message = errObj?.message || `Request failed (${response.status})`;
    const fields = Array.isArray(errObj?.fields) ? errObj.fields : null;
    throw new ApiClientError(response.status, code, message, fields);
  }

  return payload;
}

export const api = {
  get: (path, opts = {}) => apiRequest(path, { ...opts, method: "GET" }),
  post: (path, json, opts = {}) => apiRequest(path, { ...opts, method: "POST", json }),
  delete: (path, opts = {}) => apiRequest(path, { ...opts, method: "DELETE" }),
  upload: (path, formData, opts = {}) =>
    apiRequest(path, { ...opts, method: "POST", formData }),
};
