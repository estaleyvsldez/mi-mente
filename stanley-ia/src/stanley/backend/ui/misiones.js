// STANLEY · Misiones y agentes (sin dependencias). Todo el texto se inserta con textContent.
"use strict";

const API = "/api/v1";
const $ = (id) => document.getElementById(id);
const STATE_LABEL = {
  PLANNED: "planificada", RUNNING: "en ejecución", PAUSED: "en pausa", WAITING_APPROVAL: "esperando autorización",
  COMPLETED: "completada", PARTIAL: "parcial", FAILED: "fallida", CANCELLED: "cancelada", PENDING: "pendiente",
  BLOCKED: "bloqueada", REJECTED: "rechazada", SKIPPED: "omitida",
};
const LEVEL = { 1: "nivel 1 · autónomo", 2: "nivel 2 · autorización previa", 3: "nivel 3 · autorización explícita" };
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

// replaceChildren convertiría null en el texto «null»: se filtran los huecos
function fill(node, ...children) {
  node.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
}

function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("show"), 4000);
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

const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");
const state = (s) => el("span", { class: `state s-${s}` }, STATE_LABEL[s] || s);
const bar = (pct) => el("div", { class: "bar", role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 }, el("span", { style: `width:${pct}%` }));

async function loadStats() {
  const mon = await api("/missions/monitor");
  const by = mon.missions.by_status;
  const card = (n, label) => el("div", { class: "stat" }, el("b", {}, n), el("span", {}, label));
  fill($("stats"), 
    card((by.RUNNING || 0) + (by.WAITING_APPROVAL || 0), "activas"), card(by.PAUSED || 0, "en pausa"),
    card(by.COMPLETED || 0, "completadas"), card((by.PARTIAL || 0) + (by.FAILED || 0), "parciales o fallidas"),
    card(mon.pending_tasks.length, "tareas pendientes"), card(mon.agents_working.length, "agentes trabajando"),
    card(mon.tokens_used, "tokens usados"), card(mon.models_used.length ? mon.models_used.join(", ") : "ninguno", "modelos usados"),
  );
  $("approval-count").textContent = mon.pending_approvals ? String(mon.pending_approvals) : "";
  return mon;
}

async function loadMissions() {
  const filter = $("status-filter").value;
  const missions = await api(`/missions${filter ? `?status=${filter}` : ""}`);
  fill($("mission-list"), ...(missions.length ? missions.map((m) => el("li", {
    "aria-selected": String(m.id === ui.selected), tabindex: 0,
    onclick: () => select(m.id), onkeydown: (e) => { if (e.key === "Enter") select(m.id); },
  }, el("p", { class: "name" }, m.name), state(m.status), " ", el("span", { class: "muted" }, `${m.progress.done}/${m.progress.total} tareas · ${date(m.created_at)}`), bar(m.progress.pct))) : [el("li", { class: "muted" }, "Aún no hay misiones.")]));
}

async function select(id) {
  ui.selected = id;
  await Promise.all([loadMissions(), showMission(id)]);
}

function taskItem(t) {
  const detail = t.output || t.error || t.blocked_reason;
  return el("div", { class: "task" },
    el("div", { class: "head" }, el("span", { class: "key" }, t.key), el("strong", {}, t.title), state(t.status),
      el("span", { class: `badge lvl${t.level}` }, LEVEL[t.level]), el("span", { class: "badge" }, `agente: ${t.agent_id || "—"}`),
      t.depends_on.length ? el("span", { class: "muted" }, `depende de ${t.depends_on.join(", ")}`) : el("span", { class: "muted" }, "sin dependencias"),
      t.model_used ? el("span", { class: "badge" }, `modelo ${t.model_used}`) : null,
      t.attempts > 1 ? el("span", { class: "badge warn" }, `${t.attempts} intentos`) : null,
      ["FAILED", "BLOCKED", "REJECTED"].includes(t.status) ? el("button", { onclick: () => control(`/missions/${ui.selected}/tasks/${t.key}/retry`, "Reintento solicitado") }, "Reintentar") : null),
    el("div", { class: "muted" }, `${t.objective} · acción ${t.action}`),
    detail ? el("div", { class: "out" }, detail) : null);
}

async function showMission(id) {
  const box = $("mission-detail");
  try {
    const m = await api(`/missions/${id}`);
    const history = await api(`/missions/${id}/history`);
    const can = (s) => s.includes(m.status);
    fill(box, 
      el("h2", {}, m.name), state(m.status), " ", el("span", { class: "muted" }, `${m.template} · ${m.complexity} · prioridad ${m.priority}`),
      bar(m.progress.pct),
      el("p", {}, m.objective),
      el("p", { class: "muted" }, `Resultado esperado: ${m.expected_result}`),
      el("div", { class: "controls" },
        can(["PLANNED"]) ? el("button", { class: "primary", onclick: () => control(`/missions/${id}/start`, "Misión iniciada") }, "Iniciar") : null,
        can(["RUNNING", "WAITING_APPROVAL"]) ? el("button", { onclick: () => control(`/missions/${id}/pause`, "Pausa solicitada") }, "Pausar") : null,
        can(["PAUSED", "WAITING_APPROVAL"]) ? el("button", { class: "primary", onclick: () => control(`/missions/${id}/resume`, "Misión reanudada") }, "Reanudar") : null,
        can(["PLANNED", "RUNNING", "PAUSED", "WAITING_APPROVAL"]) ? el("button", { class: "danger", onclick: () => { if (confirm("¿Cancelar la misión?")) control(`/missions/${id}/cancel`, "Misión cancelada"); } }, "Cancelar") : null),
      el("p", { class: "muted" }, `Agentes asignados: ${m.agents.join(", ")} · tokens ${m.tokens_used}/${m.limits.token_budget} · tiempo ${m.run_seconds} s de ${m.limits.max_duration_s} s · modelos: ${m.models_used.join(", ") || "ninguno"}`),
      m.risks.length ? el("div", { class: "note" }, "Riesgos: ", m.risks.map((r) => `${r.label} (nivel ${r.level}: ${r.handling})`).join("; ")) : null,
      el("h3", {}, "Plan de ejecución"),
      el("div", { class: "plan" }, m.tasks.map(taskItem)),
      m.approvals.length ? el("div", {}, el("h3", {}, "Autorizaciones"), m.approvals.map(approvalCard)) : null,
      m.result ? el("div", {}, el("h3", {}, "Resultado"), el("pre", { class: "expl" }, m.result), m.error ? el("p", { class: "badge danger" }, m.error) : null) : null,
      el("h3", {}, "Historial"),
      el("ul", { class: "timeline" }, history.map((h) => el("li", {}, `${date(h.ts)} · ${h.kind}${h.task ? " · " + h.task : ""} · ${h.message}`))),
    );
  } catch (error) { fill(box, el("p", { class: "muted" }, error.message)); }
}

function approvalCard(a) {
  const pending = a.status === "pending";
  const confirmInput = a.level >= 3 ? el("input", { placeholder: a.confirmation_required, "aria-label": "Confirmación" }) : null;
  return el("div", { class: "task" },
    el("div", { class: "head" }, el("strong", {}, a.action), el("span", { class: `badge lvl${a.level}` }, LEVEL[a.level]), state(a.status === "pending" ? "WAITING_APPROVAL" : a.status === "approved" ? "COMPLETED" : "REJECTED"), el("span", { class: "muted" }, `caduca ${date(a.expires_at)}`)),
    el("pre", { class: "expl" }, a.explanation),
    pending ? el("div", { class: "controls" }, confirmInput,
      el("button", { class: "primary", onclick: () => decide(a.id, true, confirmInput ? confirmInput.value : "") }, "Autorizar"),
      el("button", { class: "danger", onclick: () => decide(a.id, false, "") }, "Rechazar")) : el("p", { class: "muted" }, `${a.status} por ${a.decided_by || "—"} ${date(a.decided_at)}`));
}

async function decide(id, approve, confirmation) {
  try {
    await api(`/missions/approvals/${id}/${approve ? "approve" : "reject"}`, { method: "POST", body: JSON.stringify({ confirmation }) });
    toast(approve ? "Autorizado" : "Rechazado");
    await refresh();
  } catch (error) { toast(error.message); }
}

async function control(path, message) {
  try { await api(path, { method: "POST" }); toast(message); await refresh(); } catch (error) { toast(error.message); }
}

async function loadApprovals() {
  const items = await api("/missions/approvals");
  fill($("approvals"), ...(items.length ? items.map((a) => el("li", {}, approvalCard(a))) : [el("li", { class: "muted" }, "No hay autorizaciones pendientes.")]));
}

async function loadAgents() {
  const agents = await api("/agents");
  fill($("agents"), ...agents.map((a) => el("li", { class: "agent" },
    el("h3", {}, a.name), el("div", {}, el("span", { class: `state s-${a.status === "working" ? "RUNNING" : a.status === "disabled" ? "CANCELLED" : "COMPLETED"}` }, a.status === "working" ? "trabajando" : a.status === "disabled" ? "deshabilitado" : "disponible")),
    el("p", {}, a.specialty),
    el("p", { class: "muted" }, `Identidad: ${a.id} · tipo de tarea para el Router: ${a.task_type}`),
    el("p", { class: "muted" }, `Modelo: ${a.model_key || "lo elige el Model Router"} (${a.model_strategy}) · ${a.model_available ? "hay modelo disponible" : "sin modelo disponible ahora"} · último: ${a.last_model_used || "—"}`),
    el("div", { class: "tools" }, a.tools.map((t) => el("span", { class: `badge lvl${t.level}`, title: LEVEL[t.level] }, t.id))),
    el("p", { class: "muted" }, `Límites: ${a.limits.max_tokens} tokens · ${a.limits.max_model_calls} llamadas · ${a.limits.timeout_s} s · memoria privada «${a.private_memory_tag}»`),
    el("p", { class: "muted" }, `Tareas: ${a.tasks_completed} completadas, ${a.tasks_failed} fallidas`),
    a.assigned.length ? el("ul", {}, a.assigned.map((t) => el("li", {}, `${t.task} ${t.title} · ${t.mission}`))) : el("p", { class: "muted" }, "Sin tareas asignadas ahora."),
    el("details", {}, el("summary", {}, "Instrucciones"), el("p", {}, a.instructions)))));
}

async function loadMonitor() {
  const mon = await loadStats();
  const list = (items, fmt, empty) => (items.length ? el("ul", {}, items.map((i) => el("li", {}, fmt(i)))) : el("p", { class: "muted" }, empty));
  fill($("monitor"), el("div", { class: "mon-grid" },
    el("section", {}, el("h3", {}, "Misiones activas"), list(mon.missions.active, (m) => `${m.name} · ${STATE_LABEL[m.status]} · ${m.run_seconds} s · ${m.tokens_used} tokens`, "Ninguna")),
    el("section", {}, el("h3", {}, "Tareas pendientes"), list(mon.pending_tasks, (t) => `${t.task} ${t.title} · ${STATE_LABEL[t.status]} · ${t.agent}`, "Ninguna")),
    el("section", {}, el("h3", {}, "Agentes"), el("p", {}, `Trabajando: ${mon.agents_working.join(", ") || "ninguno"}`), el("p", {}, `Disponibles: ${mon.agents_available.join(", ") || "ninguno"}`)),
    el("section", {}, el("h3", {}, "Errores y bloqueos recientes"), list(mon.errors, (e) => `${e.agent} · ${e.kind} · ${e.error}`, "Ninguno")),
    el("section", {}, el("h3", {}, "Resultados parciales"), list(mon.partial_results, (r) => `${r.mission} · ${r.task} ${r.title}: ${r.output}`, "Ninguno")),
    el("section", {}, el("h3", {}, "Consumo"), el("p", {}, `Tokens: ${mon.tokens_used}`), el("p", {}, `Modelos: ${mon.models_used.join(", ") || "ninguno (no hay proveedores conectados)"}`))));
}

function formBody() {
  return {
    objective: $("m-objective").value.trim(), name: $("m-name").value.trim() || null,
    priority: Number($("m-priority").value), review: $("m-review").value,
    inputs: { paths: $("m-paths").value.split("\n").map((p) => p.trim()).filter(Boolean), data_file: $("m-data").value.trim() || null },
    limits: { max_duration_s: Number($("m-duration").value), token_budget: Number($("m-tokens").value), max_attempts: Number($("m-attempts").value), max_parallel: Number($("m-parallel").value) },
  };
}

async function refresh() {
  try {
    await loadStats();
    const view = document.querySelector(".tabs [aria-selected=true]").dataset.view;
    if (view === "missions") { await loadMissions(); if (ui.selected) await showMission(ui.selected); }
    if (view === "approvals") await loadApprovals();
    if (view === "agents") await loadAgents();
    if (view === "monitor") await loadMonitor();
  } catch (error) { toast(error.message); }
}

function bind() {
  $("tabs").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-view]");
    if (!button) return;
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b === button)));
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${button.dataset.view}`; });
    refresh();
  });
  $("status-filter").addEventListener("change", () => loadMissions().catch((e) => toast(e.message)));
  $("preview-btn").addEventListener("click", async () => {
    try {
      const plan = await api("/missions/plan", { method: "POST", body: JSON.stringify(formBody()) });
      fill($("preview"), el("h3", {}, `Plan «${plan.template}» · ${plan.complexity} · ${plan.tasks.length} tareas`),
        el("p", { class: "muted" }, `Agentes: ${plan.resources.agents.join(", ")} · tareas con modelo: ${plan.resources.model_tasks} · tokens estimados: ${plan.resources.token_estimate}`),
        plan.risks.length ? el("p", { class: "note" }, plan.risks.map((r) => `${r.label}: ${r.handling}`).join("; ")) : null,
        el("ol", {}, plan.tasks.map((t) => el("li", {}, `${t.title} — ${t.agent} · ${t.action}${t.depends_on.length ? " · tras " + t.depends_on.join(", ") : ""}`))));
    } catch (error) { fill($("preview"), el("p", { class: "badge danger" }, error.message)); }
  });
  $("new-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const m = await api("/missions", { method: "POST", body: JSON.stringify({ ...formBody(), auto_start: true }) });
      toast(`Misión creada: ${m.name}`);
      ui.selected = m.id;
      document.querySelector('[data-view="missions"]').click();
    } catch (error) { toast(error.message); }
  });
  ui.timer = setInterval(() => { if (!document.hidden) refresh(); }, 3000);
}

bind();
refresh();
