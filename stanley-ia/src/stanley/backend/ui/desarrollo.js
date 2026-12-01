// STANLEY · Desarrollo (Bloque 13, sin dependencias). Todo el texto se inserta con textContent.
"use strict";

const $ = (id) => document.getElementById(id);
const STAGES = ["analyze", "design", "plan", "generate", "test", "debug", "review", "verify", "deliver"];
const STAGE_LABEL = {
  analyze: "Análisis", design: "Arquitectura", plan: "Plan", generate: "Código", test: "Pruebas",
  debug: "Depuración", review: "Revisión", verify: "Verificación", deliver: "Entrega",
};
const STATUS_LABEL = {
  pending: "pendiente", planning: "planificando", running: "en ejecución", testing: "probando",
  completed: "completado", failed: "fallido", blocked: "esperando", passed: "correcto",
  fixed: "corregido", not_fixed: "sin corregir", needs_model: "requiere modelo", flaky: "no reproducible",
};
const BLOCK_LABEL = {
  questions: "Necesito tus respuestas", design_review: "Revisa y aprueba el diseño",
  conflict: "Archivos modificados por ti", approval: "El ordenador espera tu autorización",
  no_generator: "Sin generador para este tipo de proyecto", interrupted: "Interrumpido",
  tests_failing: "Quedan pruebas fallando", verify_failed: "La verificación falló", error: "Error",
};
const TABS = [
  ["summary", "Resumen"], ["design", "Diseño"], ["tasks", "Tareas"], ["files", "Archivos"],
  ["tests", "Pruebas"], ["issues", "Errores"], ["review", "Revisión"], ["history", "Versiones"],
  ["terminal", "Terminal"], ["memory", "Memoria"],
];
const ui = { selected: null, tab: "summary", file: null, timer: null, project: null };

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}
const fill = (node, ...children) => node.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
const api = (path, options = {}) => window.StanleySession.api(path, options);
const send = (method, path, body = {}) => api(path, { method, body: JSON.stringify(body) });
const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");
const status = (s) => el("span", { class: `state s-${s}` }, STATUS_LABEL[s] || s);
const P = () => `/dev/projects/${ui.selected}`;

function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("show"), 6000);
}

async function guarded(action, busyText) {
  if (busyText) toast(busyText);
  try { return await action(); } catch (error) { toast(error.message); return null; }
}

// --- lista y estadísticas -------------------------------------------------------------------
async function loadProjects() {
  const projects = await api("/dev/projects");
  const count = (fn) => projects.filter(fn).length;
  const card = (n, label) => el("div", { class: "stat" }, el("b", {}, n), el("span", {}, label));
  fill($("stats"),
    card(projects.length, "proyectos"),
    card(count((p) => ["running", "testing", "planning"].includes(p.status)), "trabajando"),
    card(count((p) => p.status === "blocked"), "esperan tu decisión"),
    card(count((p) => p.status === "completed"), "completados"),
    card(count((p) => p.status === "failed"), "con fallos"));
  fill($("project-list"), projects.length ? projects.map((p) => el("li", {
    "aria-selected": String(p.id === ui.selected), tabindex: 0,
    onclick: () => select(p.id), onkeydown: (e) => { if (e.key === "Enter") select(p.id); },
  }, el("p", { class: "name" }, p.name), status(p.status), " ",
  el("span", { class: "muted" }, `${STAGE_LABEL[p.stage] || p.stage} · ${p.origin === "imported" ? "importado" : "generado"}`)))
    : [el("li", { class: "muted" }, "Aún no hay proyectos")]);
  return projects;
}

async function loadCaps() {
  const caps = await api("/dev/capabilities");
  fill($("caps"),
    el("h3", {}, "Tipos de proyecto"),
    el("ul", { class: "result-list" }, caps.kinds.map((k) => el("li", {}, `${k.title}: `,
      el("span", { class: k.generator ? "yes" : "no" }, k.generator ? "con generador" : "sin generador"),
      el("span", { class: "muted" }, ` · ${k.technologies}`)))),
    el("h3", {}, "Modelos por tarea"),
    el("ul", { class: "result-list" }, Object.entries(caps.models).map(([role, m]) => el("li", {}, `${role}: `,
      el("span", { class: m.available ? "yes" : "no" }, m.available ? "disponible" : "no disponible"),
      m.reason ? el("span", { class: "muted" }, ` · ${m.reason}`) : null))),
    el("p", { class: "note" }, "Sin modelos conectados, STANLEY DEV trabaja con reglas y generadores deterministas, y lo indica."));
}

// --- detalle --------------------------------------------------------------------------------
async function select(id) {
  ui.selected = id;
  ui.file = null;
  await refresh();
}

async function refresh() {
  await loadProjects();
  if (!ui.selected) return;
  const p = await api(P());
  ui.project = p;
  const detail = $("detail");
  fill(detail,
    el("h2", {}, p.name), el("p", { class: "muted" }, p.idea || p.path),
    pipeline(p), blockedBox(p),
    el("nav", { class: "tabs", role: "tablist" }, TABS.map(([key, label]) => el("button", {
      role: "tab", "aria-selected": String(ui.tab === key), onclick: () => { ui.tab = key; refresh(); },
    }, label))),
    el("div", { id: "tab" }));
  await renderTab(p);
  clearTimeout(ui.timer);
  if (p.running || ["running", "testing", "planning"].includes(p.status)) {
    ui.timer = setTimeout(() => refresh().catch((e) => toast(e.message)), 2500);
  }
}

function pipeline(p) {
  return el("ol", { class: "pipeline", "aria-label": "Etapas" }, STAGES.map((s) => {
    const done = p.stages_done.includes(s);
    const current = !done && p.stage === s;
    const stop = current && ["blocked", "failed"].includes(p.status);
    return el("li", { class: done ? "done" : stop ? "stop" : current ? "current" : "" }, STAGE_LABEL[s]);
  }));
}

function blockedBox(p) {
  if (!["blocked", "failed", "pending"].includes(p.status) || p.running) return null;
  const box = el("div", { class: `blocked ${p.status === "failed" ? "failed" : ""}` },
    el("b", {}, p.status === "pending" ? "Listo para avanzar" : BLOCK_LABEL[p.blocked_reason] || "Detenido"),
    p.message ? el("p", {}, p.message) : null);
  if (p.blocked_reason === "questions" || p.blocked_reason === "design_review") box.append(questionsForm(p));
  if (p.blocked_reason === "design_review") {
    box.append(el("button", { class: "primary", onclick: () => decide("design") }, "Aprobar diseño y continuar"));
  }
  if (p.blocked_reason === "conflict") {
    box.append(el("button", { class: "primary", onclick: () => decide("overwrite") }, "Autorizar sobrescritura (con checkpoint)"));
  }
  if (["pending", "failed"].includes(p.status) || ["interrupted", "approval"].includes(p.blocked_reason)) {
    box.append(el("button", { onclick: () => run() }, p.status === "pending" ? "Continuar" : "Reanudar"));
  }
  return box;
}

function questionsForm(p) {
  const questions = p.questions || [];
  if (!questions.length) return el("span");
  const form = el("form", { class: "qa" }, el("b", {}, "Preguntas (las respuestas vacías usan el supuesto indicado)"),
    questions.map((q) => el("label", {}, `${q.blocking ? "★ " : ""}${q.text}`,
      el("input", { name: q.id, value: q.answer || "", placeholder: q.default ? `Supuesto: ${q.default}` : "" }))),
    el("button", { type: "submit" }, "Guardar respuestas y volver a analizar"));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const answers = {};
    for (const input of form.querySelectorAll("input")) if (input.value.trim()) answers[input.name] = input.value.trim();
    if (!Object.keys(answers).length) { toast("Escribe al menos una respuesta"); return; }
    if (await guarded(() => send("POST", `${P()}/answers`, { answers }))) await run();
  });
  return form;
}

async function decide(decision) {
  if (await guarded(() => send("POST", `${P()}/approve`, { decision }))) await run();
}

async function run() {
  if (await guarded(() => send("POST", `${P()}/run`), "STANLEY DEV trabajando…")) await refresh();
}

// --- pestañas -------------------------------------------------------------------------------
async function renderTab(p) {
  const target = $("tab");
  const renderers = {
    summary: renderSummary, design: renderDesign, tasks: renderTasks, files: renderFiles, tests: renderTests,
    issues: renderIssues, review: renderReview, history: renderHistory, terminal: renderTerminal, memory: renderMemory,
  };
  try { await renderers[ui.tab](target, p); } catch (error) { fill(target, el("p", { class: "no" }, error.message)); }
}

function kv(pairs) {
  return el("dl", { class: "kv" }, pairs.filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
}

async function renderSummary(target, p) {
  const delivery = (p.report || {}).delivery;
  const tests = delivery && delivery.tests;
  fill(target, kv([
    ["Estado", status(p.status)], ["Etapa", STAGE_LABEL[p.stage] || p.stage], ["Carpeta", p.path],
    ["Tipo", p.kind], ["Archivos generados", String(p.files)], ["Creado", date(p.created_at)], ["Actualizado", date(p.updated_at)],
  ]),
  (p.notes || []).length ? el("ul", { class: "result-list" }, p.notes.map((n) => el("li", {}, n))) : null,
  delivery ? el("div", { class: "note" }, el("b", {}, "Entrega"), kv([
    ["Commit", delivery.commit], ["Pruebas", tests ? `${tests.tests - tests.failing}/${tests.tests} correctas` : "—"],
    ["Revisión", delivery.review ? `${delivery.review.score}/100` : "—"], ["Arrancar", delivery.run], ["Administrador", delivery.admin],
  ])) : null,
  el("div", { class: "row" },
    el("button", { onclick: () => op("test", "Ejecutando pruebas…") }, "Ejecutar pruebas"),
    el("button", { onclick: () => op("debug", "Buscando y corrigiendo errores…") }, "Depurar"),
    el("button", { onclick: () => op("review", "Revisando el código…") }, "Revisar código")));
}

async function op(name, text) {
  const result = await guarded(() => send("POST", `${P()}/${name}`), text);
  if (result) {
    toast("Hecho");
    ui.tab = { test: "tests", debug: "issues", review: "review" }[name];
    await refresh();
  }
}

async function renderDesign(target) {
  const p = await api(P());
  const spec = p.spec || {};
  const d = p.design || {};
  fill(target,
    el("h3", {}, "Especificación"),
    kv([["Nombre", spec.name], ["Resumen", spec.summary], ["Escala", spec.scale], ["Arquetipo", spec.archetype]]),
    el("h4", {}, "Roles"), el("ul", { class: "result-list" }, (spec.roles || []).map((r) => el("li", {}, `${r.label || r.name}${r.admin ? " (administración)" : ""}`))),
    el("h4", {}, "Entidades"), el("ul", { class: "result-list" }, (spec.entities || []).map((e) => el("li", {}, `${e.label || e.name}: `,
      el("span", { class: "muted" }, (e.fields || []).map((f) => `${f.name}${f.required ? "*" : ""} (${f.type})`).join(", "))))),
    (spec.assumptions || []).length ? [el("h4", {}, "Supuestos"), el("ul", { class: "result-list" }, spec.assumptions.map((a) => el("li", {}, a)))] : null,
    (spec.features || []).length ? [el("h4", {}, "Funcionalidades"), el("ul", { class: "result-list" }, spec.features.map((a) => el("li", {}, a)))] : null,
    (spec.pending_features || []).length ? [el("h4", {}, "Pedidas pero fuera del alcance (pendiente)"), el("ul", { class: "result-list" }, spec.pending_features.map((a) => el("li", {}, a)))] : null,
    el("h3", {}, "Arquitectura"),
    d.stack ? kv([["Stack elegido", d.stack.chosen], ["Recomendado", d.stack.recommended], ["Diferencia", d.stack.gap]]) : el("p", { class: "muted" }, "Aún no diseñada"),
    (d.modules || []).length ? el("ul", { class: "result-list" }, d.modules.map((m) => el("li", {}, el("b", {}, m.name), ` — ${m.responsibility}`))) : null,
    (d.decisions || []).length ? [el("h4", {}, "Decisiones (ADR)"), el("ul", { class: "result-list" }, d.decisions.map((x) => el("li", {}, el("b", {}, x.title), ` — ${x.decision}`)))] : null,
    (d.risks || []).length ? [el("h4", {}, "Riesgos"), el("ul", { class: "result-list" }, d.risks.map((x) => el("li", {}, Object.values(x).join(" — "))))] : null);
}

async function renderTasks(target) {
  const tasks = await api(`${P()}/tasks`);
  if (!tasks.length) { fill(target, el("p", { class: "muted" }, "El plan aparece tras la etapa «Plan».")); return; }
  const done = tasks.filter((t) => t.status === "completed").length;
  fill(target, el("p", {}, `${done}/${tasks.length} completadas`),
    el("div", { class: "bar", role: "progressbar", "aria-valuenow": Math.round((100 * done) / tasks.length) }, el("span", { style: `width:${(100 * done) / tasks.length}%` })),
    el("ul", { class: "result-list" }, tasks.map((t) => el("li", { class: `lvl-${t.level}` }, `${t.key} ${t.title} `, status(t.status),
      t.error ? el("div", { class: "no" }, t.error) : null))));
}

async function renderFiles(target) {
  const files = await api(`${P()}/files`);
  const editor = el("textarea", { class: "editor", spellcheck: "false", "aria-label": "Editor" });
  const title = el("b", {}, ui.file || "Elige un archivo");
  const save = el("button", { class: "primary", disabled: !ui.file }, "Guardar (con checkpoint Git)");
  const notice = el("p", { class: "note", hidden: true }, "Este archivo contiene valores ocultos por seguridad (***). Se conservan al guardar; las líneas que los contienen no se pueden modificar desde aquí.");
  let base = null;
  save.addEventListener("click", async () => {
    const r = await guarded(() => send("PUT", `${P()}/file`, { path: ui.file, content: editor.value, base_sha256: base }), "Guardando…");
    if (r) { toast(r.commit ? `Guardado en ${r.commit.slice(0, 8)}` : "Sin cambios"); renderFiles(target); }
  });
  editor.addEventListener("keydown", (e) => {
    if (e.key === "Tab") { e.preventDefault(); editor.setRangeText("    ", editor.selectionStart, editor.selectionEnd, "end"); }
  });
  const tree = el("ul", { class: "tree" }, files.map((f) => el("li", {
    "aria-selected": String(f.path === ui.file), tabindex: 0,
    onclick: () => { ui.file = f.path; renderFiles(target); },
  }, f.path)));
  fill(target, el("div", { class: "ide" }, tree, el("div", {}, title, " ", save, notice, editor)));
  if (ui.file) {
    const file = await guarded(() => api(`${P()}/file?path=${encodeURIComponent(ui.file)}`));
    editor.value = file ? file.content : "";
    base = file ? file.sha256 : null;
    notice.hidden = !(file && file.redacted);
  }
}

async function renderTests(target) {
  const runs = await api(`${P()}/runs?kind=test&limit=10`);
  const last = runs[0];
  const details = last ? last.details : null;
  fill(target, el("div", { class: "row" }, el("button", { onclick: () => op("test", "Ejecutando pruebas…") }, "Ejecutar pruebas")),
    !last ? el("p", { class: "muted" }, "Sin ejecuciones todavía") : [
      el("p", {}, `Última: ${date(last.ts)} · `, status(last.status), ` · ${last.summary.tests - last.summary.failing}/${last.summary.tests} pruebas correctas`),
      (last.summary.regressions || []).length ? el("p", { class: "no" }, `Regresiones: ${last.summary.regressions.join(", ")}`) : null,
      el("h4", {}, "Comprobaciones"),
      el("ul", { class: "result-list" }, (details.checks || []).map((c) => el("li", {}, `${c.name}: `, status(c.status), el("span", { class: "muted" }, ` · ${c.summary || ""}`)))),
      el("h4", {}, "Por tipo"),
      el("ul", { class: "result-list" }, Object.entries(last.summary.by_kind || {}).map(([k, v]) => el("li", {}, `${k}: ${v.passed} correctas, ${v.failed} fallidas`))),
      (details.tests || []).filter((t) => t.status !== "passed").length ? [el("h4", {}, "Fallos"),
        el("ul", { class: "result-list" }, details.tests.filter((t) => t.status !== "passed").map((t) => el("li", {}, t.id, el("pre", { class: "logs" }, t.message || ""))))] : null,
      el("h4", {}, "Historial"),
      el("ul", { class: "result-list" }, runs.map((r) => el("li", {}, `${date(r.ts)} · `, status(r.status), ` · ${r.summary.tests - r.summary.failing}/${r.summary.tests} · ${(r.commit || "").slice(0, 8)}`))),
    ]);
}

async function renderIssues(target) {
  const issues = await api(`${P()}/issues`);
  fill(target, el("div", { class: "row" }, el("button", { onclick: () => op("debug", "Depurando…") }, "Detectar y corregir errores")),
    issues.length ? el("ul", { class: "cards" }, issues.map((i) => el("li", { class: "card" },
      status(i.status), el("div", {}, el("b", {}, `${i.exception || i.category} · ${i.file || "?"}${i.line ? `:${i.line}` : ""}`),
        el("p", {}, i.root_cause), el("p", { class: "muted" }, i.fix), el("p", { class: "muted" }, `${i.test} · ${date(i.ts)}`)))))
      : el("p", { class: "muted" }, "Sin errores registrados"));
}

async function renderReview(target) {
  const runs = await api(`${P()}/runs?kind=review&limit=1`);
  const last = runs[0];
  const findings = last ? last.details.findings || [] : [];
  fill(target, el("div", { class: "row" }, el("button", { onclick: () => op("review", "Revisando…") }, "Revisar ahora")),
    !last ? el("p", { class: "muted" }, "Sin revisiones todavía") : [
      el("p", {}, `Puntuación ${last.summary.score}/100 · ${findings.length} observaciones · ${date(last.ts)}`),
      el("p", { class: "note" }, "La revisión solo recomienda: no modifica código funcional sin una justificación técnica y tu decisión."),
      el("ul", { class: "cards" }, findings.slice(0, 200).map((f) => el("li", { class: "card" },
        el("span", { class: `state s-${f.severity === "high" ? "failed" : "pending"}` }, f.category),
        el("div", {}, el("b", {}, `${f.file}${f.line ? `:${f.line}` : ""}`), el("p", {}, f.message), f.why ? el("p", { class: "muted" }, `Por qué: ${f.why}`) : null, f.recommendation ? el("p", { class: "muted" }, `Recomendación: ${f.recommendation}`) : null)))),
    ]);
}

async function renderHistory(target) {
  const log = await api(`${P()}/git/log`);
  const diff = el("pre", { class: "diff", hidden: true });
  fill(target, !log.length ? el("p", { class: "muted" }, "Sin historial Git") :
    el("ul", { class: "result-list" }, log.map((c) => el("li", {}, el("code", {}, c.short), ` ${c.message} `,
      el("span", { class: "muted" }, `${c.author} · ${date(c.date)}`), " ",
      el("button", { onclick: async () => {
        const r = await guarded(() => api(`${P()}/git/diff?commit=${c.sha}`));
        if (!r) return;
        diff.hidden = false;
        fill(diff, r.diff.split("\n").map((line) => el("span", { class: line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "" }, `${line}\n`)));
      } }, "Ver cambios"), " ",
      el("button", { onclick: async () => {
        const path = prompt("Archivo a recuperar de esta versión (se guarda antes el estado actual):", ui.file || "");
        if (!path) return;
        const r = await guarded(() => send("POST", `${P()}/git/restore`, { commit: c.sha, paths: [path] }), "Recuperando…");
        if (r) toast(`Recuperado; estado anterior guardado en ${(r.saved_before || "").slice(0, 8)}`);
      } }, "Recuperar archivo")))),
  diff);
}

async function renderTerminal(target) {
  const out = el("pre", { class: "logs" }, "Las órdenes se ejecutan sin shell, con la política del COMPUTER ENGINE (las peligrosas piden autorización o se rechazan).");
  const input = el("input", { placeholder: "python -m unittest -q", "aria-label": "Orden" });
  const form = el("form", { class: "term" }, input, el("button", { type: "submit" }, "Ejecutar"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const command = input.value.trim().match(/"[^"]*"|'[^']*'|\S+/g);
    if (!command) return;
    const args = command.map((a) => a.replace(/^["']|["']$/g, ""));
    out.textContent = `$ ${input.value}\n…`;
    const r = await guarded(() => send("POST", `${P()}/terminal`, { command: args }));
    if (r) out.textContent = `$ ${input.value}\n${r.output || ""}${r.error ? `\n[${r.error}]` : ""}\n[código de salida: ${r.exit_code ?? "—"} · ${r.status === "waiting_approval" ? "esperando tu autorización en /ordenador" : r.status}]`;
  });
  fill(target, form, out);
}

async function renderMemory(target) {
  const m = await api(`${P()}/memory`);
  fill(target, !m.available ? el("p", { class: "muted" }, "STANLEY MEMORY no está activa") :
    m.memories.length ? el("ul", { class: "cards" }, m.memories.map((x) => el("li", { class: "card" },
      el("span", { class: "badge" }, x.kind), el("div", {}, el("b", {}, x.title), el("p", { class: "muted" }, x.content)))))
      : el("p", { class: "muted" }, "Aún no hay recuerdos de este proyecto"));
}

// --- formularios ----------------------------------------------------------------------------
$("new-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = { idea: $("n-idea").value.trim(), confirm_design: $("n-confirm").checked };
  if ($("n-name").value.trim()) body.name = $("n-name").value.trim();
  const p = await guarded(() => send("POST", "/dev/projects", body), "Analizando la idea…");
  if (p) { $("n-idea").value = ""; $("new-box").open = false; ui.tab = "summary"; await select(p.id); }
});
$("import-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const p = await guarded(() => send("POST", "/dev/projects/import", { path: $("i-path").value.trim() }), "Importando…");
  if (p) await select(p.id);
});

(async () => {
  if (!(await window.StanleySession.mount())) return;
  await guarded(loadCaps);
  const projects = await guarded(loadProjects);
  if (projects && projects.length) await select(projects[0].id);
})();
