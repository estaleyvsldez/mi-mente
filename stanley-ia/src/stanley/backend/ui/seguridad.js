// STANLEY · Security Monitor (sin dependencias). Todo el texto se inserta con textContent.
"use strict";

const $ = (id) => document.getElementById(id);
const S = window.StanleySession;
const LEVELS = ["NONE", "READ", "WRITE", "EXECUTE", "ADMIN"];
const MODULES = ["system", "users", "projects", "runs", "configuration", "cyber", "core", "model_router", "memory", "missions", "computer", "security"];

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
const fill = (node, ...c) => node.replaceChildren(...c.flat().filter((x) => x !== null && x !== undefined && x !== false));
const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");
const post = (path, body = {}, method = "POST") => S.api(path, { method, body: JSON.stringify(body) });
const yesno = (v) => el("span", { class: v ? "yes" : "no" }, v ? "sí" : "no");
function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => box.classList.remove("show"), 4000);
}

async function loadSummary() {
  const st = await S.api("/security/status");
  const d = st.last_24h;
  const card = (n, label) => el("div", { class: "stat" }, el("b", {}, n), el("span", {}, label));
  fill($("stats"),
    card(st.auth.active_sessions, "sesiones activas"), card(d.login_failed, "inicios fallidos (24 h)"),
    card(st.auth.locked_accounts.length, "cuentas bloqueadas"), card(d.access_denied, "accesos denegados (24 h)"),
    card(d.tool_denied, "acciones rechazadas (24 h)"), card(d.threats_detected, "amenazas detectadas (24 h)"));
  const section = (title, lines) => el("section", {}, el("h3", {}, title), el("ul", {}, lines.map((line) => el("li", {}, line))));
  const p = st.auth.policy;
  fill($("summary"),
    section("Autenticación", [`Contraseñas: hash ${p.password_hash}`, `Sesión: ${p.session_hours} h máximo, ${p.idle_minutes} min de inactividad`,
      `Bloqueo: ${p.max_failed} intentos → ${p.lockout_minutes} min`, ...st.auth.locked_accounts.map((a) => `Bloqueada: ${a.username} hasta ${date(a.locked_until)}`)]),
    section("Amenazas por tipo (24 h)", Object.keys(d.threats_by_category).length ? Object.entries(d.threats_by_category).map(([k, v]) => `${k}: ${v}`) : ["ninguna"]),
    section("Sandbox (aislamiento comprobado)", [["Límites de recursos: ", st.sandbox.resources], ["Red aislada: ", yesno(st.sandbox.network_isolation)],
      ["Sistema de archivos aislado: ", yesno(st.sandbox.filesystem_isolation)], st.sandbox.filesystem_note]),
    section("Secretos configurados (solo nombres)", st.secrets.length ? st.secrets.map((s) => [`${s.name}: `, yesno(s.configured)]) : ["ninguno"]),
    section("Últimos eventos", st.recent.map((e) => `${date(e.ts)} · ${e.actor} · ${e.event} · ${e.result}`)));
}

async function loadEvents() {
  const params = new URLSearchParams({ limit: "200" });
  if ($("f-event").value) params.set("event", $("f-event").value);
  if ($("f-severity").value) params.set("severity", $("f-severity").value);
  const rows = await S.api(`/security/events?${params}`);
  fill($("events"), rows.length ? rows.map((e) => el("tr", {},
    el("td", {}, date(e.ts)), el("td", {}, e.actor), el("td", {}, e.event), el("td", {}, e.module), el("td", {}, e.operation),
    el("td", {}, e.permission), el("td", {}, e.tool), el("td", {}, e.result), el("td", { class: `sev-${e.severity}` }, e.severity),
    el("td", {}, e.threats.map((t) => `${t.category}/${t.rule}`).join(", ")))) : [el("tr", {}, el("td", { colspan: 10, class: "muted" }, "Sin eventos."))]);
}

async function loadSessions() {
  const rows = await S.api("/security/sessions");
  fill($("sessions"), rows.map((s) => el("li", { class: "card" }, el("div", {}, el("span", { class: "badge" }, s.role)), el("div", { class: "body" },
    el("p", { class: "title" }, s.username), el("p", { class: "muted" }, `Desde ${date(s.created_at)} · última actividad ${date(s.last_seen_at)} · caduca ${date(s.expires_at)} · ${s.client || "—"}`),
    el("div", { class: "actions" }, el("button", { class: "danger", onclick: async () => {
      try { await post(`/security/sessions/${s.id}/revoke`); toast("Sesión cerrada"); loadSessions(); } catch (e) { toast(e.message); }
    } }, "Cerrar sesión"))))));
}

async function loadUsers() {
  const users = await S.api("/security/users");
  const header = el("tr", {}, el("th", {}, "Usuario"), el("th", {}, "Rol"), MODULES.map((m) => el("th", {}, m)), el("th", {}, "Acciones"));
  const rows = users.map((u) => el("tr", {},
    el("td", {}, u.username, u.is_service ? el("span", { class: "badge warn" }, "servicio") : null, u.locked_until ? el("span", { class: "badge danger" }, "bloqueada") : null),
    el("td", {}, u.role),
    MODULES.map((m) => {
      const select = el("select", { "aria-label": `${u.username} ${m}`, class: m in u.overrides ? "override" : "" }, LEVELS.map((l) => el("option", { value: l, selected: u.effective[m] === l }, l)));
      select.addEventListener("change", async () => {
        try { await post(`/security/users/${u.user_id}/permissions`, { module: m, level: select.value }, "PUT"); toast(`${u.username}: ${m} = ${select.value}`); loadUsers(); } catch (e) { toast(e.message); loadUsers(); }
      });
      return el("td", {}, select);
    }),
    el("td", {},
      el("button", { onclick: async () => {
        const pw = prompt(`Nueva contraseña para ${u.username} (mínimo 12 caracteres)`);
        if (!pw) return;
        try { await post(`/security/users/${u.user_id}/password`, { password: pw }); toast("Contraseña establecida"); loadUsers(); } catch (e) { toast(e.message); }
      } }, "Contraseña"),
      u.locked_until ? el("button", { onclick: async () => { try { await post(`/security/users/${u.user_id}/unlock`); toast("Desbloqueada"); loadUsers(); } catch (e) { toast(e.message); } } }, "Desbloquear") : null,
      Object.keys(u.overrides).map((m) => el("button", { onclick: async () => { try { await S.api(`/security/users/${u.user_id}/permissions/${m}`, { method: "DELETE" }); loadUsers(); } catch (e) { toast(e.message); } } }, `Restablecer ${m}`)))));
  fill($("users"), el("p", { class: "muted" }, "Niveles acumulativos: ADMIN ⊃ EXECUTE ⊃ WRITE ⊃ READ. Un nivel marcado sustituye al del rol en ese módulo."),
    el("div", { class: "table-wrap" }, el("table", { class: "perm-grid" }, el("thead", {}, header), el("tbody", {}, rows))));
}

async function refresh() {
  try {
    const view = document.querySelector(".tabs [aria-selected=true]").dataset.view;
    await loadSummary();
    if (view === "events") await loadEvents();
    if (view === "sessions") await loadSessions();
    if (view === "users") await loadUsers();
  } catch (e) { toast(e.message); }
}

async function init() {
  const me = await S.mount();
  if (!me) return;
  $("tabs").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-view]");
    if (!button) return;
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b === button)));
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${button.dataset.view}`; });
    refresh();
  });
  $("f-event").addEventListener("change", () => loadEvents().catch((e) => toast(e.message)));
  $("f-severity").addEventListener("change", () => loadEvents().catch((e) => toast(e.message)));
  $("scan-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await post("/security/scan", { text: $("scan-text").value, kind: $("scan-kind").value });
      fill($("scan-result"), el("p", {}, r.detected ? el("span", { class: "no" }, `Amenaza detectada (${r.max_severity})`) : el("span", { class: "yes" }, "Sin patrones conocidos")),
        el("ul", {}, r.threats.map((t) => el("li", {}, `${t.category} · ${t.rule} · ${t.severity}${t.excerpt ? ` · «${t.excerpt}»` : ""}`))));
    } catch (err) { toast(err.message); }
  });
  $("service-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await post("/security/service-accounts", { username: $("svc-name").value.trim() });
      const box = $("svc-result");
      box.hidden = false;
      box.textContent = `Cuenta ${r.actor} creada. Contraseña (se muestra una sola vez): ${r.password}`;
      loadUsers();
    } catch (err) { toast(err.message); }
  });
  $("pw-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await post("/auth/password", { current_password: $("pw-current").value, new_password: $("pw-new").value });
      toast("Contraseña cambiada: vuelve a iniciar sesión");
      setTimeout(() => S.logout(), 1200);
    } catch (err) { toast(err.message); }
  });
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 5000);
}

init();
