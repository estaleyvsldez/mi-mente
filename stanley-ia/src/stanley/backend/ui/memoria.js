// STANLEY · Memoria — sección de la interfaz (sin dependencias).
// Todo el texto de los recuerdos se inserta con textContent: un recuerdo nunca se ejecuta como
// HTML ni como instrucción.
"use strict";

const API = "/api/v1";
const KINDS = {
  personal: ["preference", "instruction", "goal", "fact", "decision", "constraint"],
  episodic: ["conversation", "experience", "solved_problem", "decision", "error", "task_result"],
  semantic: ["concept", "definition", "relation", "technical"],
  project: ["status", "component", "architecture_decision", "pending_task", "known_error", "change"],
};
const SCOPE_LABEL = { personal: "Personal", episodic: "Episódica", semantic: "Semántica", project: "Proyecto" };
const KIND_LABEL = {
  preference: "preferencia", instruction: "instrucción permanente", goal: "objetivo", fact: "dato del usuario",
  decision: "decisión", constraint: "restricción", conversation: "conversación", experience: "experiencia",
  solved_problem: "problema resuelto", error: "error", task_result: "resultado de tarea", concept: "concepto",
  definition: "definición", relation: "relación", technical: "técnica", status: "estado", component: "componente",
  architecture_decision: "decisión de arquitectura", pending_task: "tarea pendiente", known_error: "error conocido",
  change: "modificación",
};
const STATUS_LABEL = { active: "activo", conflict: "en contradicción", superseded: "sustituido" };
const state = { scope: "", query: null, selected: new Set(), projects: [] };
const $ = (id) => document.getElementById(id);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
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
  toast.timer = setTimeout(() => box.classList.remove("show"), 3500);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", "X-Stanley-Actor": $("actor").value.trim() || "user" };
  const token = $("token").value.trim();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(API + path, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = body.error ? body.error.message : `HTTP ${response.status}`;
    throw new Error(message);
  }
  return body;
}

const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");
const stars = (n) => "★".repeat(n) + "☆".repeat(5 - n);

function memoryCard(m, { selectable = true, extra = null } = {}) {
  const check = selectable
    ? el("input", { type: "checkbox", "aria-label": "Seleccionar", onchange: (e) => {
        if (e.target.checked) state.selected.add(m.id); else state.selected.delete(m.id);
        $("delete-selected").disabled = state.selected.size === 0;
      } })
    : el("span");
  if (selectable && state.selected.has(m.id)) check.checked = true;
  const badges = [
    el("span", { class: "badge" }, `${SCOPE_LABEL[m.scope]} · ${KIND_LABEL[m.kind] || m.kind}`),
    el("span", { class: "badge", title: `Importancia ${m.importance}/5` }, stars(m.importance)),
    el("span", { class: "badge" }, `confianza ${Math.round(m.confidence * 100)} %`),
    m.confirmations > 1 ? el("span", { class: "badge ok" }, `confirmado ×${m.confirmations}`) : null,
    m.status !== "active" ? el("span", { class: m.status === "conflict" ? "badge danger" : "badge" }, STATUS_LABEL[m.status]) : null,
    m.sensitive ? el("span", { class: "badge warn" }, "sensible") : null,
    m.untrusted ? el("span", { class: "badge danger", title: "Contiene órdenes sospechosas: se guarda solo como dato" }, "no fiable") : null,
    m.score !== undefined ? el("span", { class: "badge" }, `relevancia ${m.score.toFixed(3)}`) : null,
    el("span", {}, `origen: ${m.source.type}${m.source.ref ? " · " + m.source.ref : ""}`),
    el("span", {}, `actualizado ${date(m.updated_at)}`),
  ];
  const actions = el("div", { class: "actions" },
    el("button", { onclick: () => showDetail(m.id) }, "Ver"),
    el("button", { onclick: () => openEdit(m) }, "Corregir"),
    el("button", { onclick: () => act(`/memory/memories/${m.id}/confirm`, "POST", "Confirmado") }, "Confirmar"),
    el("button", { class: "danger", onclick: () => removeMemories([m.id]) }, "Eliminar"),
    extra,
  );
  return el("li", { class: "card", dataset: { scope: m.scope } }, check,
    el("div", { class: "body" },
      m.title !== m.content ? el("p", { class: "title" }, m.title) : null,
      el("p", { class: "content" }, m.content),
      el("div", { class: "meta" }, badges),
      actions));
}

async function loadStats() {
  const { data } = await api("/memory/stats");
  const box = $("stats");
  fill(box, 
    el("div", { class: "stat" }, el("b", {}, data.total), el("span", {}, "recuerdos")),
    ...Object.keys(SCOPE_LABEL).map((s) => el("div", { class: "stat" }, el("b", {}, data.by_scope[s] || 0), el("span", {}, SCOPE_LABEL[s]))),
    el("div", { class: "stat" }, el("b", {}, data.by_status.conflict || 0), el("span", {}, "en contradicción")),
    el("div", { class: "stat" }, el("b", {}, data.keyword_index), el("span", {}, "índice de palabras")),
    el("div", { class: "stat" }, el("b", {}, data.external_embedding || "local"), el("span", {}, "vectores")),
  );
  $("conflict-count").textContent = data.by_status.conflict ? String(data.by_status.conflict) : "";
}

async function loadMemories() {
  const list = $("list");
  state.selected.clear();
  $("delete-selected").disabled = true;
  let items;
  let info;
  if (state.query) {
    const scopes = state.scope ? [state.scope] : null;
    const body = { query: state.query, mode: $("mode").value, limit: 50, scopes, include_superseded: $("status").value === "superseded" };
    ({ data: items } = await api("/memory/search", { method: "POST", body: JSON.stringify(body) }));
    info = `${items.length} resultado(s) para «${state.query}» · búsqueda ${$("mode").selectedOptions[0].textContent.toLowerCase()}`;
  } else {
    const params = new URLSearchParams({ limit: "100" });
    if (state.scope) params.set("scope", state.scope);
    if ($("kind").value) params.set("kind", $("kind").value);
    if ($("status").value) params.set("status", $("status").value);
    const result = await api(`/memory/memories?${params}`);
    items = result.data;
    info = `${result.meta.total} recuerdo(s)${result.meta.total > items.length ? ` (mostrando ${items.length})` : ""}`;
  }
  $("result-info").textContent = info;
  list.replaceChildren(...(items.length ? items.map((m) => memoryCard(m)) : [el("li", { class: "muted" }, "No hay recuerdos con estos filtros.")]));
}

function fillKinds(select, scope, firstLabel) {
  const kinds = scope ? KINDS[scope] : [...new Set(Object.values(KINDS).flat())];
  select.replaceChildren(el("option", { value: "" }, firstLabel), ...kinds.map((k) => el("option", { value: k }, KIND_LABEL[k] || k)));
}

async function showDetail(id) {
  try {
    const { data: m } = await api(`/memory/memories/${id}`);
    const { data: history } = await api(`/memory/memories/${id}/history`);
    const rows = [
      ["Categoría", `${SCOPE_LABEL[m.scope]} · ${KIND_LABEL[m.kind] || m.kind}`], ["Estado", STATUS_LABEL[m.status]],
      ["Importancia", `${m.importance}/5`], ["Confianza", `${Math.round(m.confidence * 100)} % (×${m.confirmations})`],
      ["Origen", `${m.source.type}${m.source.ref ? " · " + m.source.ref : ""}${m.source.session ? " · sesión " + m.source.session : ""}`],
      ["Creado por", m.created_by], ["Creado", date(m.created_at)], ["Actualizado", date(m.updated_at)],
      ["Usado", `${m.access_count} veces (último: ${date(m.last_accessed_at)})`], ["Proyecto", m.project_id || "—"],
      ["Etiquetas", m.tags.join(", ") || "—"], ["Vector", m.ext_embedding_model || m.embedding_model],
    ];
    fill($("detail-body"), 
      el("h2", {}, m.title),
      m.untrusted ? el("p", { class: "note" }, "Este recuerdo contiene órdenes sospechosas. STANLEY lo trata solo como dato.") : null,
      el("p", { class: "content" }, m.content),
      el("dl", { class: "kv" }, rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      el("h2", {}, "Relaciones"),
      m.links.length ? el("ul", {}, m.links.map((l) => el("li", {}, `${l.relation} (${l.score.toFixed(2)}) → `, el("a", { href: "#", onclick: (e) => { e.preventDefault(); showDetail(l.other); } }, l.other)))) : el("p", { class: "muted" }, "Sin relaciones."),
      el("h2", {}, "Historial"),
      el("ul", { class: "timeline" }, history.map((h) => el("li", {}, `${date(h.ts)} · ${h.action} · ${h.actor}${h.reason ? " · " + h.reason : ""}`))),
    );
    $("detail").showModal();
  } catch (error) { toast(error.message); }
}

function openEdit(m) {
  $("edit-form").dataset.id = m.id;
  $("e-title").value = m.title;
  $("e-content").value = m.content;
  $("e-importance").value = String(m.importance);
  $("e-sensitive").checked = m.sensitive;
  $("e-tags").value = m.tags.join(", ");
  $("e-reason").value = "";
  $("edit").showModal();
}

async function act(path, method, message) {
  try { await api(path, { method }); toast(message); await refresh(); } catch (error) { toast(error.message); }
}

async function removeMemories(ids) {
  if (!ids.length || !confirm(`¿Eliminar ${ids.length} recuerdo(s)? Se borran de verdad, también del historial.`)) return;
  let done = 0;
  for (const id of ids) {
    try { await api(`/memory/memories/${id}`, { method: "DELETE" }); done += 1; } catch (error) { toast(error.message); }
  }
  if (done) toast(`${done} recuerdo(s) eliminado(s)`);
  await refresh();
}

async function loadProjects() {
  const { data } = await api("/projects?limit=200");
  state.projects = data;
  const options = data.map((p) => el("option", { value: p.id }, p.name));
  fill($("project"), el("option", { value: "" }, data.length ? "Elige un proyecto" : "No hay proyectos"), ...options);
  fill($("n-project"), el("option", { value: "" }, "Ninguno"), ...data.map((p) => el("option", { value: p.id }, p.name)));
}

async function showProject(id) {
  const box = $("project-memory");
  if (!id) { fill(box, ); return; }
  try {
    const { data } = await api(`/memory/projects/${id}`);
    const groups = Object.entries(data.memories);
    fill(box, 
      el("h2", {}, `${data.project.name} · ${data.project.status}`),
      el("p", { class: "muted" }, data.project.description || "Sin descripción"),
      el("div", { class: "group" }, el("h3", {}, `Tareas pendientes (${data.pending_tasks.length})`),
        data.pending_tasks.length ? el("ul", {}, data.pending_tasks.map((t) => el("li", {}, `${t.title} · ${t.status} · prioridad ${t.priority}`))) : el("p", { class: "muted" }, "Ninguna.")),
      el("div", { class: "group" }, el("h3", {}, "Recuerdos del proyecto"),
        groups.length ? groups.map(([kind, items]) => el("div", {}, el("h3", {}, KIND_LABEL[kind] || kind), el("ul", { class: "cards" }, items.map((m) => memoryCard(m, { selectable: false }))))) : el("p", { class: "muted" }, "Aún no hay recuerdos de este proyecto.")),
      el("div", { class: "group" }, el("h3", {}, "Historial de modificaciones"),
        el("ul", { class: "timeline" }, data.history.map((h) => el("li", {}, `${date(h.ts)} · ${h.action} ${h.entity} · ${h.actor}`)))),
    );
  } catch (error) { toast(error.message); }
}

async function loadConflicts() {
  const { data } = await api("/memory/conflicts");
  fill($("conflicts"), ...(data.length ? data.map((m) => memoryCard(m, { selectable: false, extra: el("button", { class: "primary", onclick: () => act(`/memory/memories/${m.id}/resolve`, "POST", "Contradicción resuelta") }, "Este vale") })) : [el("li", { class: "muted" }, "No hay contradicciones pendientes.")]));
}

async function loadHistory() {
  const { data } = await api("/memory/history?limit=200");
  fill($("history"), ...data.map((h) => el("li", {}, `${date(h.ts)} · ${h.action} · ${h.actor} · recuerdo ${h.memory_id.slice(0, 8)}${h.reason ? " · " + h.reason : ""}`)));
}

async function refresh() {
  try {
    await loadStats();
    const view = document.querySelector(".tabs [aria-selected=true]").dataset.view;
    if (view === "memories") await loadMemories();
    if (view === "conflicts") await loadConflicts();
    if (view === "history") await loadHistory();
    if (view === "projects") await showProject($("project").value);
  } catch (error) { toast(error.message); }
}

function bind() {
  fillKinds($("kind"), "", "Todas las subcategorías");
  fillKinds($("n-kind"), "", "Automática");
  $("tabs").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-view]");
    if (!button) return;
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b === button)));
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${button.dataset.view}`; });
    refresh();
  });
  $("scope-chips").addEventListener("click", (e) => {
    const chip = e.target.closest("button[data-scope]");
    if (!chip) return;
    state.scope = chip.dataset.scope;
    document.querySelectorAll("#scope-chips .chip").forEach((c) => c.classList.toggle("on", c === chip));
    fillKinds($("kind"), state.scope, "Todas las subcategorías");
    loadMemories().catch((error) => toast(error.message));
  });
  $("kind").addEventListener("change", () => loadMemories().catch((error) => toast(error.message)));
  $("status").addEventListener("change", () => loadMemories().catch((error) => toast(error.message)));
  $("search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    state.query = $("q").value.trim() || null;
    loadMemories().catch((error) => toast(error.message));
  });
  $("clear-search").addEventListener("click", () => { $("q").value = ""; state.query = null; loadMemories().catch((error) => toast(error.message)); });
  $("delete-selected").addEventListener("click", () => removeMemories([...state.selected]));
  $("project").addEventListener("change", (e) => showProject(e.target.value));
  $("n-scope").addEventListener("change", (e) => fillKinds($("n-kind"), e.target.value, "Automática"));
  $("new-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { content: $("n-content").value, tags: $("n-tags").value.split(",").map((t) => t.trim()).filter(Boolean) };
    if ($("n-scope").value) body.scope = $("n-scope").value;
    if ($("n-kind").value) body.kind = $("n-kind").value;
    if ($("n-project").value) body.project_id = $("n-project").value;
    if ($("n-importance").value) body.importance = Number($("n-importance").value);
    if ($("n-sensitive").checked) body.sensitive = true;
    try {
      const { data } = await api("/memory/memories", { method: "POST", body: JSON.stringify(body) });
      const outcome = { created: "Guardado", duplicate: "Ya existía: se confirmó", near_duplicate: "Casi idéntico a uno existente: se confirmó", updated: "Guardado: sustituye a información anterior", conflict: "Guardado, pero contradice a otro recuerdo (revisa Contradicciones)" }[data.outcome];
      $("new-result").textContent = `${outcome} · ${SCOPE_LABEL[data.memory.scope]} / ${KIND_LABEL[data.memory.kind] || data.memory.kind}`;
      $("n-content").value = "";
      await loadStats();
    } catch (error) { $("new-result").textContent = `No se guardó: ${error.message}`; }
  });
  $("edit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = e.target.dataset.id;
    const body = { title: $("e-title").value, content: $("e-content").value, importance: Number($("e-importance").value),
      sensitive: $("e-sensitive").checked, tags: $("e-tags").value.split(",").map((t) => t.trim()).filter(Boolean), reason: $("e-reason").value };
    try { await api(`/memory/memories/${id}`, { method: "PATCH", body: JSON.stringify(body) }); $("edit").close(); toast("Recuerdo corregido"); await refresh(); } catch (error) { toast(error.message); }
  });
  $("edit-cancel").addEventListener("click", () => $("edit").close());
}

bind();
loadProjects().catch(() => {});
refresh();
