"use strict";

const state = {
  csrf: "",
  user: null,
  dashboard: null,
};

const $ = (selector) => document.querySelector(selector);

function show(element, visible) {
  element.hidden = !visible;
}

function setError(element, message) {
  element.textContent = message || "";
  show(element, Boolean(message));
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.csrf && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = state.csrf;
  }
  const response = await fetch(path, { ...options, headers });
  let payload = null;
  const text = await response.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { error: text };
    }
  }
  if (!response.ok) {
    const error = new Error(payload?.error || `HTTP ${response.status}`);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }
  return payload;
}

function renderSummary(summary) {
  const grid = $("#summary-grid");
  grid.replaceChildren();
  const cards = [
    ["OK", summary?.ok || 0, "ok"],
    ["Warnings", summary?.warning || 0, "warning"],
    ["Errors", summary?.error || 0, "error"],
    ["Skipped", summary?.skipped || 0, "skipped"],
  ];
  for (const [label, value, status] of cards) {
    const card = document.createElement("div");
    card.className = `summary-card ${status}`;
    card.innerHTML = `<span class="summary-value">${value}</span><span class="summary-label">${label}</span>`;
    grid.appendChild(card);
  }
}

function renderSections(sections) {
  const grid = $("#section-grid");
  grid.replaceChildren();
  for (const [key, result] of Object.entries(sections || {})) {
    const card = document.createElement("article");
    card.className = `section-card ${result.status}`;
    const title = document.createElement("div");
    title.className = "section-title";
    title.innerHTML = `<span class="status-dot"></span><h3>${escapeHtml(result.label)}</h3>`;
    const message = document.createElement("p");
    message.className = "section-message";
    message.textContent = result.message;
    card.append(title, message);
    if (result.details && Object.keys(result.details).length) {
      const pre = document.createElement("pre");
      pre.className = "details";
      pre.textContent = JSON.stringify(result.details, null, 2);
      card.appendChild(pre);
    }
    grid.appendChild(card);
  }
}

function renderAudit(events) {
  const body = $("#audit-body");
  body.replaceChildren();
  if (!events || !events.length) {
    const row = document.createElement("tr");
    row.innerHTML = '<td colspan="5" class="muted">No audit events yet.</td>';
    body.appendChild(row);
    return;
  }
  for (const event of events) {
    const row = document.createElement("tr");
    const values = [
      new Date(event.ts).toLocaleString(),
      event.actor,
      event.action,
      event.target,
      event.outcome,
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.appendChild(cell);
    }
    body.appendChild(row);
  }
}

function renderDashboard(dashboard) {
  state.dashboard = dashboard;
  renderSummary(dashboard.summary);
  renderSections(dashboard.sections);
  renderAudit(dashboard.audit?.recent || []);
  $("#generated-at").textContent = dashboard.generated_at
    ? `Last collection: ${new Date(dashboard.generated_at).toLocaleString()}`
    : "No collection yet";
  $("#mode-badge").textContent = dashboard.mode === "development" ? "development" : "production";
}

async function loadDashboard() {
  const dashboard = await api("/api/dashboard");
  renderDashboard(dashboard);
}

async function handleLogin(event) {
  event.preventDefault();
  const error = $("#login-error");
  setError(error, "");
  const username = $("#username").value.trim();
  const password = $("#password").value;
  try {
    const result = await api("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    state.user = result.user;
    state.csrf = result.csrf_token;
    $("#password").value = "";
    $("#session-area").hidden = false;
    $("#user-chip").textContent = `${result.user.username} · ${result.user.role}`;
    show($("#login-view"), false);
    show($("#app-view"), true);
    await loadDashboard();
  } catch (err) {
    setError(error, err.message);
  }
}

async function handleRefresh() {
  const button = $("#refresh-button");
  button.disabled = true;
  try {
    await api("/api/diagnostics/refresh", { method: "POST" });
    await loadDashboard();
  } catch (err) {
    alert(err.message);
  } finally {
    button.disabled = false;
  }
}

async function handleLogout() {
  try {
    await api("/api/logout", { method: "POST" });
  } catch {
    // The session may already have expired; the login view is still correct.
  }
  state.csrf = "";
  state.user = null;
  show($("#app-view"), false);
  show($("#login-view"), true);
  $("#session-area").hidden = true;
}

async function handleSettings(event) {
  event.preventDefault();
  const error = $("#settings-error");
  setError(error, "");
  const form = event.currentTarget;
  const payload = {};
  for (const input of form.querySelectorAll("input[name]")) {
    payload[input.name] = input.value;
  }
  try {
    await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    await loadDashboard();
  } catch (err) {
    setError(error, err.message);
  }
}

function populateSettings(settings) {
  const form = $("#settings-form");
  if (!settings || !form) return;
  for (const input of form.querySelectorAll("input[name]")) {
    if (settings[input.name] !== undefined) {
      input.value = settings[input.name];
    }
  }
}

async function bootstrap() {
  $("#login-form").addEventListener("submit", handleLogin);
  $("#refresh-button").addEventListener("click", handleRefresh);
  $("#logout-button").addEventListener("click", handleLogout);
  $("#settings-form").addEventListener("submit", handleSettings);
  try {
    const session = await api("/api/session");
    state.user = session.user;
    $("#session-area").hidden = false;
    $("#user-chip").textContent = `${session.user.username} · ${session.user.role}`;
    show($("#login-view"), false);
    show($("#app-view"), true);
    const dashboard = await api("/api/dashboard");
    renderDashboard(dashboard);
    populateSettings(dashboard.settings);
  } catch {
    show($("#login-view"), true);
    show($("#app-view"), false);
    $("#session-area").hidden = true;
  }
}

bootstrap();
