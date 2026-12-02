// STANLEY · Media (Bloque 15, sin dependencias). Todo el texto se inserta con textContent.
"use strict";

const $ = (id) => document.getElementById(id);
const ui = { view: "dashboard", project: null, content: null, projects: [], contents: [], status: null };

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}
const fill = (node, ...c) => node.replaceChildren(...c.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false));
const api = (path, options = {}) => window.StanleySession.api(path, options);
const send = (method, path, body) => api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
const raw = (path, body, type) => window.StanleySession.raw(path, { method: "POST", body, headers: { "Content-Type": type || "application/octet-stream" } }).then((r) => r.data);
const fmt = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? "—" : typeof v === "number" ? v.toLocaleString("es", { maximumFractionDigits: d }) : String(v));
const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");
const P = () => `/media/projects/${ui.project}`;
const C = () => `/media/contents/${ui.content}`;

function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => box.classList.remove("show"), 7000);
}
async function guarded(action, busy) {
  if (busy) toast(busy);
  try { return await action(); } catch (e) { toast(e.message); return null; }
}
function table(headers, rows) {
  return el("div", { class: "wrap" }, el("table", { class: "tbl" },
    el("thead", {}, el("tr", {}, headers.map((h) => el("th", {}, h)))),
    el("tbody", {}, rows.map((r) => el("tr", {}, r.map((c) => el("td", {}, c instanceof Node ? c : fmt(c))))))));
}
const metric = (label, value, d) => el("div", { class: "metric" }, el("b", {}, fmt(value, d)), el("span", {}, label));
const metrics = (pairs) => el("div", { class: "metrics" }, pairs.map(([l, v, d]) => metric(l, v, d)));
const pill = (text, cls) => el("span", { class: `status-pill ${cls}` }, text);
const field = (label, input) => el("label", {}, label, input);
const input = (name, attrs = {}) => el("input", { name, ...attrs });
const select = (name, options, value) => el("select", { name }, options.map((o) => {
  const [v, t] = Array.isArray(o) ? o : [o, o];
  return el("option", { value: v, selected: v === value }, t);
}));
const formData = (form) => Object.fromEntries(new FormData(form).entries());
const list = (text) => String(text || "").split(",").map((x) => x.trim()).filter(Boolean);
function checks(items) {
  return el("ul", { class: "result-list" }, items.map((c) => el("li", { class: `check-${c.status}` },
    `${c.status === "ok" ? "✔" : c.status === "warn" ? "⚠" : "✖"} ${c.check}: ${c.detail} (${c.basis})`)));
}
const needProject = (box) => (ui.project ? false : (fill(box, el("p", { class: "muted" }, "Crea o elige un proyecto en «Media Dashboard».")), true));
const needContent = (box) => (needProject(box) ? true : ui.content ? false : (fill(box, el("p", { class: "muted" }, "Elige o crea una pieza en «Content Planner».")), true));

// --- reproducción de recursos (con la sesión: <video src> no puede enviar cabeceras) ----------
const blobs = new Map();
async function mediaUrl(id) {
  if (blobs.has(id)) return blobs.get(id);
  const res = await fetch(`/api/v1/media/assets/${id}/file`, { headers: window.StanleySession.headers() });
  if (!res.ok) throw new Error(`No se pudo leer el recurso (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  blobs.set(id, url);
  return url;
}
function player(asset) {
  const tag = asset.kind === "video" ? "video" : asset.kind === "audio" ? "audio" : asset.kind === "image" ? "img" : null;
  if (!tag) return el("p", { class: "muted" }, asset.kind);
  const node = el(tag, tag === "img" ? { alt: asset.name } : { controls: true, preload: "metadata" });
  mediaUrl(asset.id).then((u) => { node.src = u; }).catch((e) => toast(e.message));
  return node;
}
function assetCard(a, extra) {
  const m = a.meta || {};
  const facts = [a.kind, m.duration_s !== undefined ? `${fmt(m.duration_s)} s` : null, m.width ? `${m.width}×${m.height}` : null,
    `${(a.size / 1024 / 1024).toFixed(2)} MB`, `origen: ${a.origin}`, `v${a.version}`, `licencia: ${a.license}`].filter(Boolean);
  return el("div", { class: "media-card" }, player(a), el("b", {}, a.name), el("span", { class: "meta" }, facts.join(" · ")),
    a.tags.length ? el("span", { class: "meta" }, `#${a.tags.join(" #")}`) : null, extra || null);
}

// --- carga de proyecto y pieza -----------------------------------------------------------------
async function loadProjects() {
  ui.projects = await api("/media/projects");
  if (!ui.projects.some((p) => p.id === ui.project)) ui.project = (ui.projects[0] || {}).id || null;
  fill($("project"), ui.projects.length ? ui.projects.map((p) => el("option", { value: p.id, selected: p.id === ui.project }, p.name)) : el("option", { value: "" }, "Sin proyectos"));
  ui.contents = ui.project ? await api(`${P()}/contents`) : [];
  if (!ui.contents.some((c) => c.id === ui.content)) ui.content = (ui.contents[0] || {}).id || null;
  fill($("content"), ui.contents.length ? ui.contents.map((c) => el("option", { value: c.id, selected: c.id === ui.content }, `${c.title} · ${c.platform} · ${c.status}`)) : el("option", { value: "" }, "Sin piezas"));
  const c = ui.contents.find((x) => x.id === ui.content);
  $("ctinfo").textContent = c ? `${c.format} · ${c.language} · estado «${c.status}»` : "";
}

const VIEWS = {};

// 1. Media Dashboard ------------------------------------------------------------------------------
VIEWS.dashboard = async (box) => {
  const st = ui.status || (ui.status = await api("/media/status"));
  const caps = Object.entries(st.tools.capabilities);
  const create = el("form", { class: "form inline-grid" },
    field("Nombre", input("name", { required: true, placeholder: "Canal de IA" })),
    field("Descripción", input("description")),
    field("Objetivos (coma)", input("goals", { placeholder: "publicar a diario, monetizar" })),
    field("Plataformas (coma)", input("platforms", { value: "youtube,youtube_shorts" })),
    field("Publicaciones/semana", input("per_week", { type: "number", value: 3, min: 1, max: 21 })),
    field("Zona horaria", input("timezone", { value: "Europe/Madrid" })),
    field("Idioma", input("language", { value: "es" })),
    el("button", { class: "primary", type: "submit" }, "Crear proyecto"));
  create.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(create);
    const p = await guarded(() => send("POST", "/media/projects", { name: f.name, description: f.description, goals: list(f.goals), platforms: list(f.platforms), language: f.language, frequency: { per_week: Number(f.per_week), timezone: f.timezone } }));
    if (p) { ui.project = p.id; toast("Proyecto creado"); refresh(); }
  });
  const parts = [
    el("h3", {}, "Lo que puede hacer este equipo"),
    el("p", { class: "caption" }, st.tools.version || "ffmpeg no instalado"),
    table(["Capacidad", "Estado", "Detalle"], caps.map(([k, v]) => [k, pill(v.available ? "operativo" : "no disponible", v.available ? "ok" : "no"), v.available ? v.description : `Falta: ${v.missing.join(", ")}`])),
    el("h3", {}, "Proveedores externos"),
    table(["Servicio", "Tipo", "Estado", "Detalle", "Necesita"], st.providers.map((p) => [p.name, p.kind, pill(p.status === "available" ? "operativo" : p.status === "unavailable" ? "no disponible" : "pendiente", p.status === "available" ? "ok" : "pending"), p.detail, p.needs])),
    el("p", { class: "note" }, `${st.text_model.note}. ${st.voice_rights}`),
    el("h3", {}, "Nuevo proyecto"), create,
  ];
  if (ui.project) {
    const p = await api(`${P()}`);
    const counts = {};
    p.contents.forEach((c) => { counts[c.status] = (counts[c.status] || 0) + 1; });
    const jobs = await api(`${P()}/jobs`);
    parts.unshift(el("h2", {}, p.name), el("p", {}, p.description || ""),
      metrics([["Piezas", p.contents.length, 0], ["Recursos", p.assets, 0], ["Campañas", p.campaigns.length, 0], ["Recuerdos", p.context.memories.length, 0], ...Object.entries(counts).map(([k, v]) => [k, v, 0])]),
      el("p", { class: "caption" }, `Objetivos: ${p.goals.join(", ") || "—"} · plataformas: ${p.platforms.join(", ") || "—"} · frecuencia: ${p.frequency.per_week}/semana (${p.frequency.timezone})`),
      brandForm(p.brand),
      el("h3", {}, "Trabajos recientes"),
      table(["Fecha", "Operación", "Estado", "Duración", "Error"], jobs.slice(0, 10).map((j) => [date(j.created_at), j.operation, pill(j.status, j.status === "done" ? "ok" : "no"), `${fmt(j.duration_s)} s`, j.error.slice(0, 120)])),
      el("h3", {}, "Memoria del proyecto"),
      table(["Tipo", "Recuerdos"], Object.entries(p.context.by_kind).map(([k, v]) => [k, v.slice(0, 4).join(" · ")])));
  }
  fill(box, parts);
};

function brandForm(brand) {
  const b = brand || {};
  const form = el("form", { class: "form inline-grid" },
    field("Marca", input("name", { required: true, value: b.name || "" })),
    field("Paleta (#RRGGBB, coma)", input("palette", { value: (b.palette || ["#101828", "#FFFFFF", "#FFD400"]).join(",") })),
    field("Tipografías (coma)", input("fonts", { value: (b.fonts || ["DejaVu Sans"]).join(",") })),
    field("Estilo visual", input("visual_style", { value: b.visual_style || "" })),
    field("Tono de voz", input("tone", { value: (b.voice || {}).tone || "" })),
    field("Llamada a la acción", input("cta", { value: (b.voice || {}).cta || "" })),
    field("Palabras a evitar (coma)", input("avoid", { value: ((b.voice || {}).avoid || []).join(",") })),
    el("button", { type: "submit" }, b.id ? "Guardar marca" : "Crear identidad de marca"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(form);
    const body = { name: f.name, palette: list(f.palette), fonts: list(f.fonts), visual_style: f.visual_style, voice: { tone: f.tone, cta: f.cta, avoid: list(f.avoid) } };
    const path = b.id ? `/media/brands/${b.id}?project_id=${ui.project}` : `/media/brands?project_id=${ui.project}`;
    if (await guarded(() => send(b.id ? "PUT" : "POST", path, body))) { toast("Marca guardada"); refresh(); }
  });
  return [el("h3", {}, "Identidad de marca"), form,
    b.contrast ? table(["Color A", "Color B", "Contraste", "WCAG"], b.contrast.slice(0, 6).map((c) => [c.a, c.b, `${c.ratio}:1`, c.rating])) : null,
    b.fonts_installed ? el("p", { class: "caption" }, Object.entries(b.fonts_installed).map(([f, ok]) => `${f}: ${ok ? "instalada" : "NO instalada (se usará otra)"}`).join(" · ")) : null];
}

// 2. Content Planner ------------------------------------------------------------------------------
VIEWS.planner = async (box) => {
  if (needProject(box)) return;
  const cal = await api(`${P()}/calendar?days=31`);
  const form = el("form", { class: "form inline-grid" },
    field("Título", input("title", { required: true })), field("Descripción", input("description")),
    field("Plataforma", select("platform", ["youtube", "youtube_shorts", "tiktok", "instagram_reels", "instagram_post", "instagram_carousel", "facebook", "x", "linkedin", "podcast", "blog", "other"])),
    field("Formato", select("format", ["video_long", "short", "reel", "tiktok", "post", "carousel", "thread", "podcast", "article", "ad", "documentary", "tutorial"])),
    field("Fecha prevista", input("scheduled_at", { type: "datetime-local" })), field("Objetivo", input("objective")),
    field("Palabras clave (coma)", input("keywords")), field("Idioma", input("language", { value: "es" })),
    el("button", { class: "primary", type: "submit" }, "Añadir pieza"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(form);
    const body = { title: f.title, description: f.description, platform: f.platform, format: f.format, objective: f.objective, keywords: list(f.keywords), language: f.language };
    if (f.scheduled_at) body.scheduled_at = new Date(f.scheduled_at).toISOString();
    const c = await guarded(() => send("POST", `${P()}/contents`, body));
    if (c) { ui.content = c.id; toast("Pieza creada"); refresh(); }
  });
  const rows = ui.contents.map((c) => [c.title, c.platform, c.format, pill(c.status, c.status === "published" ? "ok" : c.status === "failed" ? "no" : "pending"), date(c.scheduled_at),
    el("span", { class: "flow" }, c.allowed_transitions.filter((t) => t !== "published").map((t) => el("button", { onclick: () => transition(c.id, t) }, `→ ${t}`)))]);
  const camp = el("form", { class: "form inline-grid" }, field("Campaña", input("name", { required: true })), field("Objetivo", input("objective")), el("button", { type: "submit" }, "Crear campaña"));
  camp.addEventListener("submit", async (e) => { e.preventDefault(); const f = formData(camp); if (await guarded(() => send("POST", `${P()}/campaigns`, f))) { toast("Campaña creada"); refresh(); } });
  fill(box, el("h3", {}, "Piezas"), table(["Título", "Plataforma", "Formato", "Estado", "Fecha", "Cambiar estado"], rows),
    el("p", { class: "caption" }, "«published» solo con evidencia: la publicación por API o la URL que registras en «Social Media»."),
    el("h3", {}, "Nueva pieza"), form,
    el("h3", {}, `Calendario (${cal.from} → ${cal.to})`),
    table(["Fecha", "Pieza", "Estado"], cal.items.map((c) => [date(c.scheduled_at), c.title, c.status])),
    el("p", { class: "caption" }, `Huecos libres según la frecuencia: ${cal.suggested_free_slots.slice(0, 8).map(date).join(" · ") || "—"}`),
    cal.warnings.length ? el("ul", { class: "result-list" }, cal.warnings.map((w) => el("li", { class: "check-warn" }, w))) : null,
    el("h3", {}, "Campañas"), camp);
};
async function transition(id, to) {
  const note = to === "failed" ? prompt("Motivo del fallo") : "";
  if (to === "failed" && !note) return;
  if (await guarded(() => send("POST", `/media/contents/${id}/status`, { to, note: note || "" }))) refresh();
}

// 3. Research -------------------------------------------------------------------------------------
VIEWS.research = async (box) => {
  if (needProject(box)) return;
  const [sources, report] = await Promise.all([api(`${P()}/sources`), api(`${P()}/research`)]);
  const src = el("form", { class: "form inline-grid" }, field("Título", input("title", { required: true })), field("URL", input("url")), field("Autor", input("author")),
    field("Publicado", input("published", { placeholder: "2025-03" })), field("Tipo", select("kind", ["articulo", "estudio", "fuente_oficial", "video", "libro", "entrevista", "datos", "nota_propia"])),
    field("Fiabilidad", select("reliability", ["alta", "media", "baja", "desconocida"], "desconocida")), field("Extracto", input("excerpt")), el("button", { type: "submit" }, "Registrar fuente"));
  src.addEventListener("submit", async (e) => { e.preventDefault(); if (await guarded(() => send("POST", `${P()}/sources`, formData(src)))) { toast("Fuente registrada"); refresh(); } });
  const claim = el("form", { class: "form inline-grid" }, field("Tema", input("topic")), field("Afirmación", input("text", { required: true })),
    field("Tipo", select("kind", [["fact", "hecho"], ["opinion", "opinión"], ["hypothesis", "hipótesis"]])),
    field("Fuente", select("source_id", [["", "— sin fuente —"], ...sources.map((s) => [s.id, s.title])])), el("button", { type: "submit" }, "Registrar"));
  claim.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(claim);
    if (!f.source_id) delete f.source_id;
    if (await guarded(() => send("POST", `${P()}/claims`, f))) { toast("Afirmación registrada"); refresh(); }
  });
  const aud = el("form", { class: "form" }, field("Comentarios del público (uno por línea)", el("textarea", { name: "comments", rows: 5 })),
    field("Competidores (CSV: title,channel,published,views)", el("textarea", { name: "competitors_csv", rows: 4 })), el("button", { type: "submit" }, "Analizar"));
  const audOut = el("div");
  aud.addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await guarded(() => send("POST", `${P()}/audience`, formData(aud)));
    if (r) fill(audOut, metrics([["Comentarios", r.questions.comments, 0], ["Preguntas", r.questions.questions, 0], ["Vídeos de competidores", r.competitors.videos, 0]]),
      table(["Pregunta del público", "Veces"], r.questions.top_questions.map((q) => [q.question, q.times])),
      table(["Oportunidad", "Evidencia", "Tipo"], r.opportunities.map((o) => [o.topic, o.evidence, o.kind])), el("p", { class: "caption" }, r.trends));
  });
  const facts = report.facts.map((f) => [f.text, (f.source || {}).title || "—", f.verification,
    el("span", { class: "flow" }, el("button", { onclick: () => verify(f.id, "verificado") }, "Verificar"), el("button", { onclick: () => verify(f.id, "refutado") }, "Refutar"))]);
  fill(box, el("h3", {}, "Hechos (con fuente)"), table(["Hecho", "Fuente", "Verificación", ""], facts),
    el("h3", {}, "Opiniones e hipótesis"), table(["Tipo", "Texto"], [...report.opinions.map((o) => ["opinión", o.text]), ...report.hypotheses.map((h) => ["hipótesis", h.text])]),
    report.gaps.length ? el("ul", { class: "result-list" }, report.gaps.map((g) => el("li", { class: "check-warn" }, g))) : null,
    el("p", { class: "caption" }, Object.values(report.not_available).join(" · ")),
    el("h3", {}, "Registrar fuente"), src, el("h3", {}, "Registrar afirmación"), claim,
    el("h3", {}, "Fuentes"), table(["Título", "Tipo", "Fiabilidad", "Publicado", "URL"], sources.map((s) => [s.title, s.kind, s.reliability, s.published, s.url])),
    el("h3", {}, "Público y competidores"), aud, audOut);
};
async function verify(id, v) { if (await guarded(() => send("POST", `/media/claims/${id}/verify`, { verification: v }))) refresh(); }

// 4. Script Editor --------------------------------------------------------------------------------
VIEWS.script = async (box) => {
  if (needContent(box)) return;
  const content = await api(C());
  const [scripts, report] = await Promise.all([api(`${C()}/scripts`), api(`${P()}/research`)]);
  const current = scripts[scripts.length - 1];
  const verified = report.facts.filter((f) => f.verification === "verificado");
  const form = el("form", { class: "form inline-grid" },
    field("Formato", select("format", ["youtube", "short", "tiktok", "reel", "narration", "documentary", "tutorial", "ad", "podcast", "educational"])),
    field("Tono", select("tone", ["informativo", "cercano", "entusiasta", "serio", "humoristico", "inspirador", "didactico"])),
    field("Idioma", select("language", ["es", "en"], content.language === "en" ? "en" : "es")), field("Duración objetivo (s)", input("target_seconds", { type: "number", min: 5 })),
    field("Hook", select("hook", [["promise", "promesa"], ["question", "pregunta"], ["problem", "problema"], ["fact", "dato verificado"], ["none", "sin hook"]])),
    field("Pregunta o problema del hook", input("hook_text")),
    field("Dato del hook (solo hechos verificados)", select("fact_id", [["", verified.length ? "—" : "— no hay hechos verificados —"], ...verified.map((f) => [f.id, f.text.slice(0, 80)])])),
    field("Llamada a la acción", input("cta")),
    el("label", { class: "wide" }, "Puntos (uno por línea: «Título: texto»)", el("textarea", { name: "points", rows: 6, required: true })),
    el("button", { class: "primary", type: "submit" }, "Escribir guion"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(form);
    const points = f.points.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const i = l.indexOf(":"); return i > 0 ? { heading: l.slice(0, i).trim(), text: l.slice(i + 1).trim() } : { heading: l, text: "" }; });
    const body = { format: f.format, title: content.title, tone: f.tone, language: f.language, hook: f.hook, hook_text: f.hook_text, cta: f.cta, points, fact_ids: f.fact_id ? [f.fact_id] : [] };
    if (f.target_seconds) body.target_seconds = Number(f.target_seconds);
    if (await guarded(() => send("POST", `${C()}/scripts`, body))) { toast("Guion escrito"); refresh(); }
  });
  const parts = [el("h3", {}, `Nuevo guion para «${content.title}»`), form];
  if (current) {
    const edits = current.sections.map((s) => el("div", { class: "section-edit", "data-type": s.type },
      el("b", {}, `${s.heading || s.type.toUpperCase()} · ~${s.seconds_est} s`), el("input", { value: s.heading, "data-k": "heading" }),
      el("textarea", { "data-k": "text" }, s.text), s.visual_notes ? el("p", { class: "caption" }, `Visual: ${s.visual_notes}`) : null));
    const save = el("button", { onclick: async () => {
      const sections = edits.map((n) => ({ type: n.dataset.type, heading: n.querySelector("[data-k=heading]").value, text: n.querySelector("[data-k=text]").value }));
      if (await guarded(() => send("PUT", `/media/scripts/${current.id}`, { sections }))) { toast("Nueva versión guardada"); refresh(); }
    } }, "Guardar como versión nueva");
    const seoOut = el("div");
    const seo = el("form", { class: "form inline-grid" }, field("Etiquetas (coma)", input("tags")), el("button", { type: "submit" }, "Comprobar SEO"));
    seo.addEventListener("submit", async (e) => { e.preventDefault(); const r = await guarded(() => send("POST", `${C()}/seo`, { tags: list(formData(seo).tags) })); if (r) fill(seoOut, metrics([["Correctas", r.ok, 0], ["Avisos", r.warn, 0], ["Fallos", r.fail, 0]]), checks(r.checks), el("p", { class: "caption" }, `${r.note}. ${r.not_available}`)); });
    const lang = el("form", { class: "form inline-grid" }, field("Idioma", select("language", ["en", "es", "pt", "fr", "de", "it"])), field("Título traducido", input("title")), el("button", { type: "submit" }, "Crear versión en otro idioma"));
    const langOut = el("div");
    lang.addEventListener("submit", async (e) => { e.preventDefault(); const r = await guarded(() => send("POST", `${C()}/languages`, formData(lang))); if (r) { fill(langOut, el("p", { class: "note" }, r.translation.note), table(["Adaptar", "Texto", "Cómo"], r.adaptation_points.map((x) => [x.kind, x.text, x.advice]))); loadProjects(); } });
    parts.push(el("h3", {}, `Versión ${current.version} (${current.origin}) · ~${fmt(current.meta.estimated_seconds)} s de ${current.target_seconds} s · ${current.meta.wpm_basis || ""}`),
      current.meta.calibrated_wpm ? el("p", { class: "caption" }, `Ritmo medido en la narración: ${current.meta.calibrated_wpm} palabras/min (${fmt(current.meta.measured_narration_s)} s)`) : null,
      (current.meta.warnings || []).length ? el("ul", { class: "result-list" }, current.meta.warnings.map((w) => el("li", { class: "check-warn" }, w))) : null,
      edits, save, el("h3", {}, "SEO"), seo, seoOut, el("h3", {}, "Idiomas"), lang, langOut,
      el("h3", {}, "Versiones"), table(["Versión", "Origen", "Fecha"], scripts.map((s) => [s.version, s.origin, date(s.created_at)])));
  }
  fill(box, parts);
};

// 5. Image Studio ---------------------------------------------------------------------------------
VIEWS.image = async (box) => {
  if (needContent(box)) return;
  const images = await api(`${P()}/assets?kind=image`);
  const linked = (await api(C())).assets.filter((a) => a.kind === "image");
  const form = el("form", { class: "form inline-grid" }, field("Texto de la miniatura", input("text", { required: true, maxlength: 200 })),
    field("Imagen de fondo (opcional)", select("image", [["", "— color de la marca —"], ...images.map((i) => [i.id, i.name])])),
    el("button", { class: "primary", type: "submit" }, "Componer 3 variantes"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(form);
    const variants = [{}, { text_color: "#FFD400", box: "#000000" }, { position: "bottom", text_size: 84 }];
    const r = await guarded(() => send("POST", `${C()}/thumbnails`, { text: f.text, variants, image_asset_id: f.image || null }), "Componiendo…");
    if (r) { toast(`${r.length} miniaturas`); refresh(); }
  });
  fill(box, el("p", { class: "note" }, "Las miniaturas se componen en este equipo (fondo, imagen, texto y marca). La generación de imágenes por IA está pendiente de un proveedor."),
    form, el("button", { onclick: async () => { if (await guarded(() => send("POST", `${C()}/carousel`), "Creando el carrusel…")) refresh(); } }, "Crear carrusel desde el guion"),
    el("h3", {}, "Miniaturas y diapositivas de la pieza"),
    el("div", { class: "media-grid" }, linked.map((a) => assetCard(a, a.operation && a.operation.text_color ? el("span", { class: "meta" }, `Texto ${a.operation.text_color} sobre ${a.operation.box || a.operation.background}`) : null))));
};

// 6. Video Studio ---------------------------------------------------------------------------------
VIEWS.video = async (box) => {
  if (needContent(box)) return;
  const [videos, images, audios, content] = await Promise.all([api(`${P()}/assets?kind=video`), api(`${P()}/assets?kind=image`), api(`${P()}/assets?kind=audio`), api(C())]);
  const opts = (xs) => xs.map((a) => [a.id, `${a.name} (${fmt((a.meta || {}).duration_s)} s)`]);
  const builder = el("form", { class: "form inline-grid" },
    field("Clip 1", select("v1", opts(videos))), field("Clip 2 (opcional)", select("v2", [["", "—"], ...opts(videos)])),
    field("Transición", select("tr", [["", "corte"], "fade", "dissolve", "wipeleft", "slideleft", "circleopen"])),
    field("Narración o audio", select("a1", [["", "—"], ...opts(audios)])), field("Logo superpuesto", select("logo", [["", "—"], ...images.map((i) => [i.id, i.name])])),
    field("Título en pantalla", input("title", { value: content.title })), field("Subtítulos", select("sub", [["", "—"], ...content.subtitles.map((s) => [s.id, `${s.language} v${s.version}`])])),
    field("Formato", select("size", [["1920x1080", "1920×1080 (16:9)"], ["1280x720", "1280×720 (16:9)"], ["1080x1920", "1080×1920 (9:16)"], ["1080x1080", "1080×1080 (1:1)"]])),
    el("button", { type: "submit" }, "Crear línea de tiempo"));
  const editor = el("textarea", { class: "code", rows: 14 });
  builder.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = formData(builder);
    const [w, h] = f.size.split("x").map(Number);
    const t = { width: w, height: h, fps: 30, video: [{ asset_id: f.v1 }], texts: f.title ? [{ text: f.title, start: 0, end: 3, position: "top" }] : [], audio: [], overlays: [] };
    if (f.v2) t.video.push({ asset_id: f.v2, ...(f.tr ? { transition: { type: f.tr, duration: 0.5 } } : {}) });
    if (f.a1) t.audio.push({ asset_id: f.a1, role: "narration", start: 0 });
    if (f.logo) t.overlays.push({ asset_id: f.logo, start: 0, end: 4, position: "top-right", width: 200 });
    if (f.sub) t.subtitles = { subtitle_id: f.sub, burn: true };
    editor.value = JSON.stringify(t, null, 2);
  });
  const saveTl = el("button", { class: "primary", onclick: async () => {
    let t; try { t = JSON.parse(editor.value); } catch { toast("JSON no válido"); return; }
    const r = await guarded(() => send("POST", `${C()}/timelines`, { timeline: t }));
    if (r) { toast(`Versión ${r.version}: ${r.plan.total_s} s${r.plan.warnings.length ? " · " + r.plan.warnings.join("; ") : ""}`); refresh(); }
  } }, "Guardar versión");
  const tls = content.timelines.map((t) => [`v${t.version}`, el("span", { class: "flow" },
    el("button", { onclick: () => render(t.id, true) }, "Vista previa"), el("button", { onclick: () => render(t.id, false) }, "Renderizar"),
    el("button", { onclick: async () => { editor.value = JSON.stringify((await api(`/media/timelines/${t.id}`)).data, null, 2); } }, "Abrir"))]);
  const proc = el("form", { class: "form inline-grid" }, field("Vídeo", select("asset", opts(videos))),
    field("Operación", select("op", [["cut", "cortar"], ["reframe", "reencuadrar"], ["speed", "velocidad"], ["frame", "fotograma"], ["extract_audio", "extraer audio"]])),
    field("Parámetros (JSON)", input("params", { value: '{"start": 0, "end": 5}' })), el("button", { type: "submit" }, "Procesar (crea un derivado)"));
  proc.addEventListener("submit", async (e) => { e.preventDefault(); const f = formData(proc); let p; try { p = JSON.parse(f.params || "{}"); } catch { toast("Parámetros: JSON"); return; } if (await guarded(() => send("POST", `/media/assets/${f.asset}/process`, { operation: f.op, params: p }), "Procesando…")) { toast("Derivado creado"); refresh(); } });
  const rep = el("form", { class: "form inline-grid" }, field("Vídeo de origen", select("video", opts(videos))),
    field("Destinos (coma)", input("targets", { value: "youtube_shorts,tiktok" })), field("Inicio (s)", input("start", { type: "number", step: "any", value: 0 })),
    field("Fin (s)", input("end", { type: "number", step: "any", value: 30 })), field("Título del clip", input("title")), field("CTA", input("cta", { value: "Sígueme" })),
    field("Hashtags (coma)", input("hashtags")), el("button", { type: "submit" }, "Reutilizar"));
  rep.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(rep);
    const r = await guarded(() => send("POST", `${C()}/repurpose`, { video_asset_id: f.video, targets: list(f.targets), segments: [{ start: Number(f.start), end: Number(f.end), title: f.title || content.title }], cta: f.cta, hashtags: list(f.hashtags) }), "Adaptando…");
    if (r) { toast(`${r.created.length} piezas nuevas`); refresh(); }
  });
  fill(box, el("p", { class: "note" }, "Edición no destructiva con ffmpeg: los originales no se tocan. La generación de vídeo por IA está pendiente de un proveedor."),
    el("h3", {}, "Vídeos de la pieza"), el("div", { class: "media-grid" }, content.assets.filter((a) => a.kind === "video").map((a) => assetCard(a, el("span", { class: "meta" }, `rol: ${a.role}`)))),
    el("h3", {}, "Línea de tiempo"), builder, editor, saveTl, table(["Versión", "Acciones"], tls),
    el("h3", {}, "Procesar un vídeo"), proc, el("h3", {}, "Reutilizar en clips verticales"), rep);
};
async function render(id, preview) {
  const r = await guarded(() => send("POST", `/media/timelines/${id}/render`, { preview }), preview ? "Vista previa…" : "Renderizando…");
  if (r) { toast(`${preview ? "Vista previa" : "Render"}: ${fmt(r.meta.duration_s)} s`); refresh(); }
}

// 7. Audio Studio ---------------------------------------------------------------------------------
VIEWS.audio = async (box) => {
  if (needContent(box)) return;
  const [audios, scripts] = await Promise.all([api(`${P()}/assets?kind=audio`), api(`${C()}/scripts`)]);
  const st = ui.status || (ui.status = await api("/media/status"));
  const narr = el("form", { class: "form inline-grid" }, field("Guion", select("script", scripts.map((s) => [s.id, `v${s.version} (${s.language})`]).reverse())),
    field("Voz", select("voice", st.tools.voices.local.map((v) => [v.replace("flite:", ""), v]))), field("Pausa entre párrafos (s)", input("pause_s", { type: "number", step: "0.1", value: 0.8 })),
    field("Velocidad", input("rate", { type: "number", step: "0.05", value: 1 })), field("Tono", input("pitch", { type: "number", step: "0.05", value: 1 })),
    el("label", { class: "inline" }, el("input", { type: "checkbox", name: "allow" }), " Usar la voz inglesa aunque el guion no esté en inglés (solo prueba)"),
    el("button", { class: "primary", type: "submit" }, "Narrar"));
  narr.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(narr);
    const r = await guarded(() => send("POST", `/media/scripts/${f.script}/narrate`, { voice: f.voice, pause_s: Number(f.pause_s), rate: Number(f.rate), pitch: Number(f.pitch), allow_language_mismatch: Boolean(f.allow) }), "Sintetizando…");
    if (r) { toast(`Narración: ${fmt(r.measured_seconds)} s (estimado ${fmt(r.estimated_seconds)} s) · ${r.calibrated_wpm} palabras/min`); refresh(); }
  });
  const proc = el("form", { class: "form inline-grid" }, field("Audio", select("asset", audios.map((a) => [a.id, a.name]))),
    field("Operación", select("op", [["normalize", "normalizar (EBU R128)"], ["denoise", "limpiar ruido"], ["convert_audio", "convertir"], ["trim_audio", "recortar"], ["voice_shape", "velocidad y tono"], ["waveform", "forma de onda"]])),
    field("Parámetros (JSON)", input("params", { value: "{}" })), el("button", { type: "submit" }, "Procesar"));
  proc.addEventListener("submit", async (e) => { e.preventDefault(); const f = formData(proc); let p; try { p = JSON.parse(f.params || "{}"); } catch { toast("Parámetros: JSON"); return; } if (await guarded(() => send("POST", `/media/assets/${f.asset}/process`, { operation: f.op, params: p }), "Procesando…")) refresh(); });
  fill(box, el("p", { class: "note" }, `${st.voice_rights}. Voces locales: solo inglés (flite). Español y otras voces: pendiente de un proveedor. Transcripción automática: pendiente.`),
    el("h3", {}, "Narración desde un guion"), scripts.length ? narr : el("p", { class: "muted" }, "Escribe antes un guion."),
    el("h3", {}, "Procesar audio"), proc,
    el("h3", {}, "Audios del proyecto"), el("div", { class: "media-grid" }, audios.map((a) => assetCard(a, el("button", { onclick: async () => {
      const s = await guarded(() => send("POST", `/media/assets/${a.id}/silences`));
      if (s) toast(`${s.length} silencios: ${s.slice(0, 6).map((x) => `${fmt(x.start)}–${fmt(x.end)} s`).join(", ")}`);
    } }, "Detectar silencios")))));
};

// 8. Subtitle Editor ------------------------------------------------------------------------------
VIEWS.subtitles = async (box) => {
  if (needContent(box)) return;
  const content = await api(C());
  const audios = content.assets.filter((a) => a.kind === "audio");
  const scripts = await api(`${C()}/scripts`);
  const sync = el("form", { class: "form inline-grid" }, field("Narración", select("audio", audios.map((a) => [a.id, a.name]))),
    field("Guion", select("script", scripts.map((s) => [s.id, `v${s.version}`]).reverse())), el("button", { class: "primary", type: "submit" }, "Sincronizar con la narración"));
  sync.addEventListener("submit", async (e) => { e.preventDefault(); const f = formData(sync); const r = await guarded(() => send("POST", `${C()}/subtitles/from-narration`, { narration_asset_id: f.audio, script_id: f.script }), "Sincronizando…"); if (r) { toast(`${r.cues.length} subtítulos · ${r.silences_found} silencios detectados`); refresh(); } });
  const imp = el("form", { class: "form" }, field("Idioma", input("language", { value: content.language })), field("SRT o VTT", el("textarea", { name: "text", rows: 5 })), el("button", { type: "submit" }, "Importar"));
  imp.addEventListener("submit", async (e) => { e.preventDefault(); if (await guarded(() => send("POST", `${C()}/subtitles`, formData(imp)))) refresh(); });
  const out = el("div");
  const tracks = content.subtitles;
  fill(box, el("p", { class: "note" }, "Transcripción automática pendiente (sin Whisper/STT). La sincronización con una narración real usa su duración medida y sus silencios."),
    audios.length && scripts.length ? sync : null, el("h3", {}, "Importar"), imp,
    el("h3", {}, "Pistas"), table(["Idioma", "Versión", "Origen", ""], tracks.map((t) => [t.language, t.version, t.origin, el("button", { onclick: () => openTrack(t.id, out) }, "Editar")])), out);
  if (tracks.length) openTrack(tracks[tracks.length - 1].id, out);
};
async function openTrack(id, out) {
  const t = await api(`/media/subtitles/${id}`);
  const rows = t.cues.map((c) => el("tr", {}, el("td", {}, el("input", { value: c.start, "data-k": "start" })), el("td", {}, el("input", { value: c.end, "data-k": "end" })), el("td", {}, el("textarea", { "data-k": "text", rows: 2 }, c.text))));
  const save = el("button", { class: "primary", onclick: async () => {
    const cues = rows.map((r) => ({ start: Number(r.querySelector("[data-k=start]").value), end: Number(r.querySelector("[data-k=end]").value), text: r.querySelector("[data-k=text]").value }));
    if (await guarded(() => send("PUT", `/media/subtitles/${id}`, { cues }))) { toast("Versión nueva guardada"); refresh(); }
  } }, "Guardar corrección");
  const exp = (f) => el("button", { onclick: async () => { if (await guarded(() => send("POST", `/media/subtitles/${id}/export`, { format: f }))) toast(`${f.toUpperCase()} exportado a la biblioteca`); } }, `Exportar ${f.toUpperCase()}`);
  const r = t.readability;
  fill(out, el("h3", {}, `Pista ${t.language} v${t.version} (${t.origin})`),
    el("p", { class: r.too_fast.length ? "check-warn" : "check-ok" }, `${r.too_fast.length} subtítulos demasiado rápidos y ${r.long_lines.length} líneas largas · ${r.basis}`),
    el("div", { class: "wrap" }, el("table", { class: "tbl cue-table" }, el("thead", {}, el("tr", {}, ["Inicio (s)", "Fin (s)", "Texto"].map((h) => el("th", {}, h)))), el("tbody", {}, rows))),
    el("span", { class: "flow" }, save, exp("srt"), exp("vtt")));
}

// 9. Asset Manager --------------------------------------------------------------------------------
VIEWS.assets = async (box) => {
  if (needProject(box)) return;
  const search = el("form", { class: "form inline-grid" }, field("Tipo", select("kind", [["", "todos"], "video", "audio", "image", "subtitle", "text", "font"])), field("Etiqueta", input("tag")), field("Texto", input("q")), el("button", { type: "submit" }, "Buscar"));
  const results = el("div");
  const run = async () => { const f = formData(search); const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v)); const rows = await api(`${P()}/assets?${q}`); fill(results, el("div", { class: "media-grid" }, rows.map((a) => assetCard(a, assetActions(a))))); };
  search.addEventListener("submit", (e) => { e.preventDefault(); guarded(run); });
  const file = el("input", { type: "file" });
  const up = el("form", { class: "form inline-grid" }, field("Archivo (subida)", file), field("…o ruta en este ordenador (archivos grandes)", input("path")), field("Etiquetas (coma)", input("tags")), el("button", { class: "primary", type: "submit" }, "Añadir a la biblioteca"));
  up.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(up);
    let r;
    if (f.path) r = await guarded(() => send("POST", `${P()}/assets/import-file`, { path: f.path, tags: list(f.tags) }), "Importando…");
    else if (file.files[0]) r = await guarded(() => raw(`${P()}/assets?filename=${encodeURIComponent(file.files[0].name)}&tags=${encodeURIComponent(f.tags || "")}`, file.files[0]), "Subiendo y validando…");
    else { toast("Elige un archivo o escribe su ruta"); return; }
    if (r) { toast(`Añadido: ${r.name}`); run(); }
  });
  fill(box, el("p", { class: "note" }, "Los originales son de solo lectura y nunca se borran automáticamente. Cada operación crea un derivado con su historial. Se validan por su contenido y con ffprobe."),
    el("h3", {}, "Añadir"), up, el("h3", {}, "Biblioteca"), search, results);
  await run();
};
function assetActions(a) {
  const lic = select("license", ["desconocida", "propia", "cc0", "cc-by", "cc-by-sa", "licencia-comercial", "uso-autorizado"], a.license);
  const holder = input("holder", { value: a.rights_holder, placeholder: "titular" });
  return el("span", { class: "flow" }, lic, holder,
    el("button", { onclick: async () => { if (await guarded(() => send("PUT", `/media/assets/${a.id}`, { rights: { license: lic.value, rights_holder: holder.value, attribution: a.attribution } }))) toast("Derechos guardados"); } }, "Guardar derechos"),
    ui.content ? el("button", { onclick: async () => { if (await guarded(() => send("POST", `/media/assets/${a.id}/link`, { content_id: ui.content, role: a.kind }))) toast("Relacionado con la pieza"); } }, "Usar en la pieza") : null,
    el("button", { onclick: async () => { const l = await guarded(() => api(`/media/assets/${a.id}/lineage`)); if (l) toast(`Historial: ${[l.asset, ...l.ancestors].map((x) => `${x.name} (v${x.version}, ${x.origin})`).join(" ← ")}`); } }, "Historial"),
    el("button", { onclick: async () => { const c = prompt(`Para ocultarlo escribe exactamente: OCULTAR ${a.name}`); if (c && await guarded(() => send("POST", `/media/assets/${a.id}/hide`, { confirm: c }))) refresh(); } }, "Ocultar"));
}

// 10. Social Media --------------------------------------------------------------------------------
VIEWS.social = async (box) => {
  if (needContent(box)) return;
  const content = await api(C());
  const boxes = content.assets.map((a) => el("label", { class: "inline" }, el("input", { type: "checkbox", value: a.id }), ` ${a.name} (${a.kind}${a.role ? ", " + a.role : ""})`));
  const form = el("form", { class: "form inline-grid" }, field("Plataforma", select("platform", ["youtube", "youtube_shorts", "tiktok", "instagram_reels", "instagram_post", "facebook", "x", "linkedin"], content.platform)),
    field("Título", input("title", { value: content.title })), field("Texto", el("textarea", { name: "text", rows: 3 }, content.description)), field("Hashtags (coma)", input("hashtags", { value: content.keywords.join(",") })),
    el("div", { class: "wide" }, el("b", {}, "Archivos"), boxes), el("button", { class: "primary", type: "submit" }, "Preparar publicación"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formData(form);
    const ids = boxes.map((b) => b.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
    const r = await guarded(() => send("POST", `${C()}/posts`, { platform: f.platform, title: f.title, text: f.text, hashtags: list(f.hashtags), asset_ids: ids }));
    if (r) { toast(`Preparada en ${r.text.export_folder}`); refresh(); }
  });
  fill(box, el("p", { class: "note" }, "Ninguna red social está conectada: la publicación por API está pendiente (adaptador, OAuth y permisos de cada plataforma). Prepara el paquete, publícalo a mano y registra la URL."),
    form, el("h3", {}, "Publicaciones"), content.posts.map((p) => el("div", { class: "section-edit" },
      el("b", {}, `${p.platform} · ${p.status} · ${date(p.created_at)}`), el("p", { class: "caption" }, `Carpeta: ${p.text.export_folder || "—"}`), checks(p.checks),
      p.status === "published" ? el("p", { class: "check-ok" }, `Publicada: ${p.api_response.url || ""}`) : el("span", { class: "flow" },
        el("button", { onclick: async () => { await guarded(() => send("POST", `/media/posts/${p.id}/publish`)); } }, "Publicar por API"),
        el("button", { onclick: async () => { const url = prompt("URL https de la publicación que hiciste"); if (url && await guarded(() => send("POST", `/media/posts/${p.id}/manual`, { url }))) { toast("Publicación registrada"); refresh(); } } }, "Registrar publicación manual")))));
};

// 11. Analytics -----------------------------------------------------------------------------------
VIEWS.analytics = async (box) => {
  if (needProject(box)) return;
  const a = await api(`${P()}/analytics`);
  const file = el("input", { type: "file", accept: ".csv" });
  const up = el("form", { class: "form inline-grid" }, field("Exportación CSV (p. ej. YouTube Studio)", file), field("Plataforma", select("platform", ["youtube", "youtube_shorts", "tiktok", "instagram_reels", "facebook", "x"])), el("button", { class: "primary", type: "submit" }, "Importar métricas"));
  up.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!file.files[0]) { toast("Elige el archivo"); return; }
    const r = await guarded(() => raw(`${P()}/metrics?platform=${formData(up).platform}&file_name=${encodeURIComponent(file.files[0].name)}`, file.files[0], "text/csv"));
    if (r) { toast(`${r.rows} filas importadas`); refresh(); }
  });
  const parts = [el("p", { class: "note" }, `Con datos importados o introducidos. ${a.pending}. Las recomendaciones citan sus datos y no garantizan resultados.`), up];
  if (a.contents) {
    parts.push(metrics(Object.entries(a.totals).map(([k, v]) => [k, v])),
      el("div", { class: "grid2" }, el("div", {}, el("h3", {}, "Más vistos"), table(["Pieza", "Visualizaciones"], a.top_by_views.map((x) => [x.title, x.views]))),
        el("div", {}, el("h3", {}, "Mejor CTR (≥ 500 impresiones)"), table(["Pieza", "CTR %"], a.top_by_ctr.map((x) => [x.title, x.ctr_pct])))),
      el("h3", {}, "Retención"), a.retention.median_pct_viewed !== undefined ? [el("p", {}, `Mediana del canal: ${a.retention.median_pct_viewed} % visto`), table(["Pieza bajo el 75 % de la mediana", "% visto"], a.retention.below_75pct_of_median.map((x) => [x.title, x.avg_pct_viewed]))] : el("p", { class: "muted" }, a.retention.note),
      el("h3", {}, "Temas de los títulos con mejor rendimiento"), table(["Término", "En el cuartil alto", "En el cuartil bajo"], a.topics.map((t) => [t.term, t.in_top_quartile, t.in_bottom_quartile])),
      el("h3", {}, "Día de publicación"), table(["Día", "Piezas", "Visualizaciones (mediana)"], Object.entries(a.publishing).map(([d, v]) => [d, v.contents, v.median_views])),
      a.change ? el("p", {}, `Últimos 28 días: ${fmt(a.change.views_last_28d, 0)} visualizaciones frente a ${fmt(a.change.views_previous_28d, 0)} (${fmt(a.change.change_pct)} %)`) : null,
      el("h3", {}, "Recomendaciones (con su evidencia)"), table(["Pieza", "Sugerencia", "Evidencia"], a.recommendations.map((r) => [r.content, r.suggestion, r.evidence])),
      el("p", { class: "caption" }, a.basis));
  } else parts.push(el("p", { class: "muted" }, a.note));
  fill(box, parts);
};

// 12. Monetization --------------------------------------------------------------------------------
VIEWS.money = async (box) => {
  if (needProject(box)) return;
  const known = el("form", { class: "form inline-grid" }, field("Suscriptores actuales", input("subscribers", { type: "number" })), field("Subidas públicas (90 días)", input("public_uploads_90d", { type: "number" })),
    field("Horas de visualización (365 días)", input("watch_hours_365d", { type: "number" })), field("Visualizaciones de Shorts (90 días)", input("shorts_views_90d", { type: "number" })), el("button", { type: "submit" }, "Calcular progreso"));
  const q = new URLSearchParams(Object.entries(ui.known || {}).filter(([, v]) => v !== ""));
  const [m, entries] = await Promise.all([api(`${P()}/monetization?${q}`), api(`${P()}/ledger`)]);
  known.addEventListener("submit", (e) => { e.preventDefault(); ui.known = formData(known); refresh(); });
  const led = el("form", { class: "form inline-grid" }, field("Fecha", input("date", { type: "date", required: true })), field("Tipo", select("kind", [["income", "ingreso"], ["expense", "gasto"]])),
    field("Categoría", select("category", ["publicidad", "patrocinio", "afiliados", "productos_digitales", "membresias", "donaciones", "servicios", "otros_ingresos", "equipo", "software", "musica_licencias", "freelance", "publicidad_pagada", "formacion", "otros_gastos"])),
    field("Importe", input("amount", { type: "number", step: "any", required: true })), field("Divisa", input("currency", { value: "EUR", maxlength: 3 })), field("Fuente", input("source")),
    field("Pieza", select("content_id", [["", "—"], ...ui.contents.map((c) => [c.id, c.title])])), el("button", { class: "primary", type: "submit" }, "Registrar"));
  led.addEventListener("submit", async (e) => { e.preventDefault(); const f = formData(led); f.amount = Number(f.amount); if (!f.content_id) delete f.content_id; if (await guarded(() => send("POST", `${P()}/ledger`, f))) refresh(); });
  const req = m.youtube_requirements;
  fill(box, el("p", { class: "note" }, m.note),
    el("h3", {}, "Ingresos y gastos"), led,
    table(["Divisa", "Ingresos", "Gastos", "Neto"], Object.entries(m.summary.by_currency).map(([c, v]) => [c, v.income, v.expense, v.net])),
    table(["Fecha", "Tipo", "Categoría", "Importe", "Divisa", "Fuente", ""], entries.map((x) => [x.date, x.kind, x.category, x.amount, x.currency, x.source,
      el("button", { onclick: async () => { if (confirm("¿Borrar el movimiento?") && await guarded(() => send("DELETE", `/media/ledger/${x.id}`))) refresh(); } }, "Borrar")])),
    el("h3", {}, "Requisitos de YouTube"), el("p", { class: "caption" }, `${req.source}. ${req.verification}`), known,
    req.tiers.map((t) => [el("h4", {}, t.name), table(["Requisito", "Objetivo", "Valor", "Estado"], [...t.requirements, ...t.one_of.map((x) => ({ ...x, metric: `una de: ${x.metric}` }))].map((x) => [x.metric, x.target, x.value, x.status]))]),
    el("h3", {}, "Fuentes de ingresos"), table(["Fuente", "Qué datos hacen falta"], Object.entries(m.sources)));
};

// --- navegación --------------------------------------------------------------------------------
async function refresh() {
  await loadProjects();
  for (const b of $("tabs").querySelectorAll("button")) b.setAttribute("aria-selected", String(b.dataset.view === ui.view));
  const box = $("view");
  fill(box, el("p", { class: "muted" }, "Cargando…"));
  try { await VIEWS[ui.view](box); } catch (e) { fill(box, el("p", { class: "no" }, e.message)); }
}

$("tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { ui.view = b.dataset.view; refresh(); } });
$("project").addEventListener("change", (e) => { ui.project = e.target.value; ui.content = null; refresh(); });
$("content").addEventListener("change", (e) => { ui.content = e.target.value; refresh(); });

(async () => {
  if (!(await window.StanleySession.mount())) return;
  ui.status = await guarded(() => api("/media/status"));
  if (ui.status) {
    const ok = Object.values(ui.status.tools.capabilities).filter((c) => c.available).length;
    fill($("notice"), `Procesamiento local: ${ok} de ${Object.keys(ui.status.tools.capabilities).length} capacidades (${ui.status.tools.version || "ffmpeg no instalado"}). Generación por IA, voz en español, transcripción y publicación en redes: pendientes de proveedores. ${ui.status.text_model.note}.`);
  }
  await refresh();
})();
