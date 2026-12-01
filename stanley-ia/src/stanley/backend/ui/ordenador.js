// STANLEY · Ordenador (sin dependencias). Todo el texto se inserta con textContent.
"use strict";

const API = "/api/v1";
const $ = (id) => document.getElementById(id);
const STATE_LABEL = {
  pending: "pendiente", planning: "planificando", running: "en ejecución", waiting_approval: "esperando autorización",
  paused: "en pausa", completed: "completada", failed: "fallida", cancelled: "cancelada", skipped: "omitido",
  ok: "correcta", denied: "rechazada por seguridad", approval_required: "pidió autorización", retry: "reintento",
  interrupted: "interrumpida", starting: "arrancando", stopped: "detenido", exited: "terminado",
};
const LEVEL = { 0: "rechazado", 1: "nivel 1 · autónomo", 2: "nivel 2 · autorización previa", 3: "nivel 3 · autorización explícita" };
const EXAMPLES = [
  "Crea una aplicación de gestión de inventario y déjala funcionando",
  'Crea la carpeta "notas"',
  'Lista los archivos de la carpeta "."',
  'Ejecuta "python --version"',
];
const ui = { selected: null, timer: null };

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function fill(node, ...children) {
  node.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
}

function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("show"), 5000);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", "X-Stanley-Actor": $("actor").value.trim() || "user" };
  const token = $("token").value.trim();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(API + path, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error ? body.error.message : `HTTP ${response.status}`);
  return body.data;
}

const post = (path, body = {}) => api(path, { method: "POST", body: JSON.stringify(body) });
const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");
const state = (s) => el("span", { class: `state s-${s}` }, STATE_LABEL[s] || s);
const level = (n) => el("span", { class: `badge lvl${n}` }, LEVEL[n] || `nivel ${n}`);
const bar = (pct) => el("div", { class: "bar", role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 }, el("span", { style: `width:${pct}%` }));
const yesno = (v) => el("span", { class: v ? "yes" : "no" }, v ? "sí" : "no");

async function loadStats() {
  const st = await api("/computer/status");
  const t = st.tasks;
  const card = (n, label) => el("div", { class: "stat" }, el("b", {}, n), el("span", {}, label));
  fill($("stats"),
    card((t.running || 0) + (t.pending || 0), "en ejecución"), card(t.waiting_approval || 0, "esperando autorización"),
    card(t.completed || 0, "completadas"), card((t.failed || 0) + (t.cancelled || 0), "fallidas o canceladas"),
    card(st.processes_running, "procesos en marcha"), card(st.errors_logged, "errores registrados"),
    card(st.sandbox.network_isolation ? "sí" : "no", "red aislada en comandos"),
    card(st.screen.capture_available ? "sí" : "no", "captura de pantalla"),
  );
  $("approval-count").textContent = st.pending_approvals ? String(st.pending_approvals) : "";
  return st;
}

async function loadTasks() {
  const filter = $("status-filter").value;
  const tasks = await api(`/computer/tasks${filter ? `?status=${filter}` : ""}`);
  fill($("task-list"), ...(tasks.length ? tasks.map((t) => el("li", {
    "aria-selected": String(t.id === ui.selected), tabindex: 0,
    onclick: () => select(t.id), onkeydown: (e) => { if (e.key === "Enter") select(t.id); },
  }, el("p", { class: "name" }, t.objective), state(t.status), " ",
  el("span", { class: "muted" }, `${t.progress.done}/${t.progress.total} pasos · ${date(t.created_at)}`),
  t.current_step ? el("p", { class: "muted" }, `Ahora: ${t.current_step}`) : null, bar(t.progress.percent))) : [el("li", { class: "muted" }, "Aún no hay tareas.")]));
}

async function select(id) {
  ui.selected = id;
  await Promise.all([loadTasks(), showTask(id)]);
}

function control(label, path, enabled, cls = "") {
  return el("button", { class: cls, disabled: !enabled, onclick: async () => {
    try { await post(path); toast(`${label}: hecho`); await refresh(); } catch (e) { toast(e.message); }
  } }, label);
}

function stepView(s) {
  const result = s.result || {};
  return el("div", { class: "task step" },
    el("div", { class: "head" }, el("span", { class: "key" }, s.key), el("b", {}, s.title), state(s.status), level(s.level),
      el("span", { class: "muted" }, s.action), s.duration_ms != null ? el("span", { class: "muted" }, `${Math.round(s.duration_ms)} ms`) : null,
      s.attempts > 1 ? el("span", { class: "badge warn" }, `${s.attempts} intentos`) : null),
    result.summary ? el("div", { class: "out" }, result.summary) : null,
    result.output ? el("div", { class: "out" }, result.output) : null,
    s.error ? el("div", { class: "err" }, s.error) : null);
}

async function showTask(id) {
  const t = await api(`/computer/tasks/${id}`);
  const s = t.status;
  const r = t.result || {};
  fill($("task-detail"),
    el("h2", {}, t.objective),
    el("p", {}, state(s), " ", el("span", { class: "muted" }, `plantilla ${t.template} · pedida por ${t.requested_by} · creada ${date(t.created_at)}`)),
    bar(t.progress.percent),
    el("div", { class: "controls" },
      control("Pausar", `/computer/tasks/${id}/pause`, s === "running"),
      control("Reanudar", `/computer/tasks/${id}/resume`, s === "paused"),
      control(s === "failed" ? "Reintentar" : "Iniciar", `/computer/tasks/${id}/start`, s === "failed" || s === "pending"),
      control("Cancelar", `/computer/tasks/${id}/cancel`, !["completed", "cancelled"].includes(s), "danger")),
    t.approvals.length ? el("p", { class: "note" }, `Esperando tu autorización: ${t.approvals.map((a) => a.explanation).join(" · ")}. Ve a «Autorizaciones».`) : null,
    t.notes.length ? el("ul", { class: "result-list" }, t.notes.map((n) => el("li", {}, n))) : null,
    el("h3", {}, "Pasos"),
    el("div", { class: "plan" }, t.steps.map(stepView)),
    r.summary ? el("section", {},
      el("h3", {}, "Resultado real"),
      el("p", {}, r.summary, " · conseguido: ", yesno(r.achieved)),
      r.running_url ? el("p", {}, "Aplicación en marcha en ", el("code", {}, r.running_url)) : null,
      r.verified && r.verified.length ? el("ul", { class: "result-list" }, r.verified.map((v) => el("li", {}, v))) : null,
      r.not_done && r.not_done.length ? el("div", {}, el("b", {}, "No realizado:"), el("ul", { class: "result-list" }, r.not_done.map((v) => el("li", {}, v)))) : null) : null,
    t.errors.length ? el("section", {}, el("h3", {}, "Errores"), t.errors.map((e) => el("div", { class: "task" },
      el("div", { class: "head" }, el("span", { class: "key" }, e.step || "plan"), el("span", { class: "badge danger" }, e.kind)),
      el("div", { class: "err" }, e.message), e.advice ? el("div", { class: "muted" }, e.advice) : null))) : null,
    el("p", { class: "muted" }, `Herramientas: ${t.tools.join(", ") || "—"} · Permisos: ${t.permissions.join(", ") || "—"} · Límite ${t.timeout_s} s`));
}

async function loadApprovals() {
  const list = await api("/computer/approvals");
  fill($("approvals"), ...(list.length ? list.map((a) => {
    const input = a.confirmation_required ? el("input", { placeholder: a.confirmation_required, "aria-label": "Confirmación", maxlength: 100 }) : null;
    const decide = (approve) => async () => {
      try {
        await post(`/computer/approvals/${a.id}/${approve ? "approve" : "reject"}`, { confirmation: input ? input.value : "" });
        toast(approve ? "Autorizado" : "Rechazado");
        await refresh();
      } catch (e) { toast(e.message); }
    };
    return el("li", { class: "card" }, el("div", {}, level(a.level)), el("div", { class: "body" },
      el("p", { class: "title" }, `${a.action} · paso ${a.step_key}`),
      el("pre", { class: "expl" }, a.explanation),
      el("p", { class: "muted" }, `Tarea ${a.task_id} · caduca ${date(a.expires_at)}`),
      a.confirmation_required ? el("p", { class: "note" }, `Acción irreversible: escribe exactamente «${a.confirmation_required}»`) : null,
      el("div", { class: "actions" }, input, el("button", { class: "primary", onclick: decide(true) }, "Autorizar"), el("button", { class: "danger", onclick: decide(false) }, "Rechazar"))));
  }) : [el("li", { class: "muted" }, "No hay autorizaciones pendientes.")]));
}

async function loadProcesses() {
  const list = await api("/computer/processes");
  fill($("processes"), ...(list.length ? list.map((p) => el("li", { class: "card" }, el("div", {}, state(p.status)), el("div", { class: "body" },
    el("p", { class: "title" }, `${p.name} · PID ${p.pid ?? "—"}`),
    el("p", { class: "muted" }, `${p.argv.join(" ")}`),
    el("p", { class: "muted" }, `Iniciado ${date(p.started_at)} por ${p.started_by}${p.ended_at ? ` · terminó ${date(p.ended_at)} (código ${p.exit_code ?? "—"})` : ""}`),
    p.url ? el("p", {}, "Dirección: ", el("code", {}, p.url)) : null,
    el("div", { class: "actions" },
      el("button", { onclick: async () => {
        try { const d = await api(`/computer/processes/${p.id}/logs?tail=200`); const box = $("logs"); box.hidden = false; box.textContent = d.lines.join("\n") || "(sin salida)"; } catch (e) { toast(e.message); }
      } }, "Ver registro"),
      el("button", { class: "danger", disabled: p.status !== "running", onclick: async () => {
        try { await post(`/computer/processes/${p.id}/stop`); toast("Proceso detenido"); await refresh(); } catch (e) { toast(e.message); }
      } }, "Detener"))))) : [el("li", { class: "muted" }, "No hay procesos gestionados.")]));
}

async function loadHistory() {
  const filter = $("history-filter").value;
  const rows = await api(`/computer/history?limit=200${filter ? `&status=${filter}` : ""}`);
  fill($("history"), ...(rows.length ? rows.map((a) => el("tr", {},
    el("td", {}, date(a.ts)), el("td", {}, a.actor), el("td", {}, a.requested), el("td", {}, a.executed || "—"),
    el("td", {}, a.tool), el("td", {}, String(a.level)), el("td", {}, state(a.status), a.threats.length ? el("span", { class: "badge danger" }, "amenaza") : null),
    el("td", {}, `${Math.round(a.duration_ms)} ms`), el("td", {}, a.error || ""))) : [el("tr", {}, el("td", { colspan: 9, class: "muted" }, "Sin actividad registrada."))]));
}

async function loadSystem() {
  const st = await api("/computer/status");
  const sb = st.sandbox;
  const section = (title, ...items) => el("section", {}, el("h3", {}, title), el("ul", {}, items.flat().map((i) => el("li", {}, i))));
  fill($("system"),
    section("Sandbox (aislamiento real comprobado)",
      ["Límites de recursos: ", sb.resources], ["Red aislada en comandos: ", yesno(sb.network_isolation)],
      ["Sistema de archivos aislado: ", yesno(sb.filesystem_isolation)], sb.filesystem_note, `Entorno: ${sb.env}`),
    section("Carpetas autorizadas", st.roots),
    section("Aplicaciones", st.applications.map((a) => [`${a.name}: `, yesno(a.available), a.reason ? ` (${a.reason})` : ""])),
    section("Pantalla", ["Captura: ", yesno(st.screen.capture_available)], st.screen.reason || `Método: ${st.screen.method}`, st.screen.pending),
    section("Acciones", st.actions),
    section("Dependencias autorizadas", st.authorized_packages.length ? st.authorized_packages : ["ninguna (instalar pide autorización)"]));
}

async function refresh() {
  try {
    await loadStats();
    const view = document.querySelector(".tabs [aria-selected=true]").dataset.view;
    if (view === "tasks") { await loadTasks(); if (ui.selected) await showTask(ui.selected); }
    if (view === "approvals") await loadApprovals();
    if (view === "processes") await loadProcesses();
    if (view === "history") await loadHistory();
    if (view === "system") await loadSystem();
  } catch (e) { toast(e.message); }
}

function init() {
  $("tabs").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-view]");
    if (!button) return;
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b === button)));
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${button.dataset.view}`; });
    refresh();
  });
  $("status-filter").addEventListener("change", () => loadTasks().catch((e) => toast(e.message)));
  $("history-filter").addEventListener("change", () => loadHistory().catch((e) => toast(e.message)));
  fill($("examples"), EXAMPLES.map((text) => el("button", { type: "button", class: "chip", onclick: () => { $("t-objective").value = text; } }, text)));
  $("new-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { objective: $("t-objective").value.trim(), timeout_s: Number($("t-timeout").value) };
    const raw = $("t-steps").value.trim();
    if (raw) {
      try { body.steps = JSON.parse(raw); } catch { toast("Los pasos no son JSON válido"); return; }
    }
    try {
      const task = await post("/computer/tasks", body);
      toast(task.status === "failed" ? `No se pudo planificar: ${task.result.summary}` : "Tarea creada");
      document.querySelector('.tabs [data-view="tasks"]').click();
      await select(task.id);
    } catch (err) { toast(err.message); }
  });
  $("check-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const d = await post("/computer/commands/check", { command: $("c-command").value });
      fill($("check-result"), el("p", {}, d.allowed ? el("span", { class: "yes" }, "Permitido") : el("span", { class: "no" }, "Rechazado"), " · ", level(d.level), " · ", d.reason));
    } catch (err) { fill($("check-result"), el("p", { class: "no" }, err.message)); }
  });
  refresh();
  ui.timer = setInterval(() => { if (!document.hidden) refresh(); }, 3000);
}

init();
