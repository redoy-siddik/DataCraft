// Authentication screen (#/auth): login & register tabs (username + password only).

import { api } from "../api.js";
import { navigate } from "../router.js";
import { setUser } from "../state.js";
import { escapeHtml, toast } from "../ui.js";

export function renderAuthView(root) {
  let mode = "login";

  function render(errorMsg = "") {
    root.innerHTML = `
      <div class="auth-page">
        <div class="auth-card">
          <div class="auth-brand">
            <div class="brand-logo-tile">
              <img src="/branding/logo.jpg" alt="DataCraft logo" />
            </div>
            <div>
              <h1>DataCraft</h1>
              <p>Offline ML preprocessing lab · by Mission-Zero</p>
            </div>
          </div>

          <div class="tabs" role="tablist">
            <button type="button" class="tab-btn ${mode === "login" ? "active" : ""}" data-tab="login" role="tab" aria-selected="${mode === "login"}">Sign In</button>
            <button type="button" class="tab-btn ${mode === "register" ? "active" : ""}" data-tab="register" role="tab" aria-selected="${mode === "register"}">Create Account</button>
          </div>

          ${errorMsg ? `<div class="alert alert-danger" role="alert">${escapeHtml(errorMsg)}</div>` : ""}

          <form id="auth-form" novalidate>
            <div class="field">
              <label for="auth-username">Username</label>
              <input id="auth-username" class="input" type="text" autocomplete="username" placeholder="e.g. student01" required minlength="3" />
              ${mode === "register" ? '<span class="field-hint">At least 3 characters. No email or phone required.</span>' : ""}
            </div>

            <div class="field">
              <label for="auth-password">Password</label>
              <input id="auth-password" class="input" type="password" autocomplete="${mode === "login" ? "current-password" : "new-password"}" placeholder="${mode === "register" ? "At least 8 characters" : "Enter your password"}" required ${mode === "register" ? 'minlength="8"' : ""} />
            </div>

            <button id="auth-submit" type="submit" class="btn btn-primary" style="width:100%; margin-top:6px;">
              ${mode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>

          <p class="text-muted mt-3" style="font-size:12px; text-align:center;">
            Runs 100% locally on this machine · Data stays in your private account
          </p>
        </div>
      </div>
    `;

    root.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        mode = btn.getAttribute("data-tab");
        render("");
      });
    });

    const form = root.querySelector("#auth-form");
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const username = root.querySelector("#auth-username").value.trim();
      const password = root.querySelector("#auth-password").value;

      if (mode === "register") {
        if (username.length < 3) {
          render("Username must be at least 3 characters.");
          return;
        }
        if (password.length < 8) {
          render("Password must be at least 8 characters.");
          return;
        }
      } else if (!username || !password) {
        render("Please enter both your username and password.");
        return;
      }

      const submitBtn = root.querySelector("#auth-submit");
      submitBtn.disabled = true;
      try {
        const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/register";
        const user = await api.post(
          endpoint,
          { username, password },
          { suppressAuthRedirect: true },
        );
        setUser(user);
        toast(
          mode === "login" ? `Welcome back, ${user.username}!` : `Account created for ${user.username}`,
          "success",
        );
        navigate("/dashboard");
      } catch (err) {
        let msg = err.message || "Authentication failed.";
        if (err.code === "invalid_credentials") msg = "Invalid username or password.";
        if (err.code === "username_exists") msg = "That username is already taken. Try another one.";
        render(msg);
      }
    });

    root.querySelector("#auth-username")?.focus();
  }

  render();
}
