/* Everything shown here was typed by strangers on the internet, so it is only ever added to the
   page with textContent. There is no innerHTML in this file. */
"use strict";
const PAGE_SIZE = 20;
const $ = (id) => document.getElementById(id);
let offset = 0;

async function api(path, options = {}) {
  const response = await fetch("/api" + path, {
    ...options,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + sessionStorage.getItem("token") },
  });
  if (response.status === 204) return null;
  const body = await response.json();
  if (!response.ok) {
    if (response.status === 401) showLogin();
    throw new Error(body.error.message);
  }
  return body;
}

function fill(tableId, rows, emptyText) {
  const body = $(tableId).tBodies[0];
  body.replaceChildren(
    ...rows.map((cells) => {
      const row = document.createElement("tr");
      for (const { text, className = "", tag } of cells) {
        const cell = row.insertCell();
        cell.className = className;
        const target = tag ? cell.appendChild(document.createElement(tag)) : cell;
        target.textContent = text;
      }
      return row;
    })
  );
  if (!rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = $(tableId).tHead.rows[0].cells.length;
    cell.textContent = emptyText;
  }
}

async function refresh() {
  const widget = $("widget").value;
  const filter = widget ? "&widget_id=" + encodeURIComponent(widget) : "";
  const [{ widgets }, stats, list] = await Promise.all([
    api("/widgets"),
    api(`/stats?days=${$("days").value}${filter}`),
    api(`/submissions?limit=${PAGE_SIZE}&offset=${offset}${filter}`),
  ]);
  const titles = Object.fromEntries(widgets.map((w) => [w.id, w.title]));
  const snippets = Object.fromEntries(widgets.map((w) => [w.id, w.snippet]));

  $("widget").replaceChildren(new Option("All widgets", ""), ...widgets.map((w) => new Option(w.title, w.id)));
  $("widget").value = widget;

  const spam = stats.per_widget.reduce((sum, w) => sum + w.spam_blocked, 0);
  $("summary").textContent =
    `${stats.total} submissions in the last ${stats.days} days, ${spam} spam blocked.` +
    (stats.failed_notifications ? ` ${stats.failed_notifications} notification emails could not be delivered.` : "");

  fill("submissions", list.submissions.map((s) => [
    { text: new Date(s.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }), className: "when" },
    { text: titles[s.widget_id] || s.widget_id },
    { text: Object.entries(s.data).map(([name, value]) => `${name}: ${value}`).join("\n"), className: "answers" },
    { text: [s.city, s.country].filter(Boolean).join(", ") || "Unknown" },
    { text: s.origin && s.origin !== "null" ? s.origin : "Unknown" },
  ]), "No submissions yet. Paste a widget's snippet into a website to start collecting.");
  $("page").textContent = list.total ? `${offset + 1} to ${offset + list.submissions.length} of ${list.total}, all time` : "";
  $("newer").disabled = offset === 0;
  $("older").disabled = offset + PAGE_SIZE >= list.total;

  fill("per-widget", stats.per_widget.map((w) => [
    { text: w.title },
    { text: w.submissions, className: "number" },
    { text: w.spam_blocked, className: "number" },
    { text: snippets[w.widget_id], tag: "code" },
  ]), "No widgets yet.");
  fill("per-country", stats.per_country.map((c) => [{ text: c.country || "Unknown" }, { text: c.submissions, className: "number" }]), "Nothing in this period.");
  fill("per-day", stats.per_day.filter((d) => d.submissions).reverse().map((d) => [{ text: d.day }, { text: d.submissions, className: "number" }]), "Nothing in this period.");
}

function showLogin() {
  sessionStorage.removeItem("token");
  $("dashboard").hidden = true;
  $("login").hidden = false;
}

async function showDashboard() {
  $("login").hidden = true;
  $("dashboard").hidden = false;
  await reload();
}

const reload = () => refresh().catch((error) => ($("summary").textContent = error.message));

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login-error").textContent = "";
  try {
    const { token } = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(event.target))),
    }).then(async (response) => {
      const body = await response.json();
      if (!response.ok) throw new Error(response.status === 422 ? "Wrong email or password." : body.error.message);
      return body;
    });
    sessionStorage.setItem("token", token);
    event.target.reset();
    await showDashboard();
  } catch (error) {
    $("login-error").textContent = error.message;
  }
});
$("logout").addEventListener("click", () => api("/auth/logout", { method: "POST" }).catch(() => {}).then(showLogin));
$("widget").addEventListener("change", () => { offset = 0; reload(); });
$("days").addEventListener("change", reload);
$("newer").addEventListener("click", () => { offset = Math.max(0, offset - PAGE_SIZE); reload(); });
$("older").addEventListener("click", () => { offset += PAGE_SIZE; reload(); });

if (sessionStorage.getItem("token")) showDashboard();
else showLogin();
