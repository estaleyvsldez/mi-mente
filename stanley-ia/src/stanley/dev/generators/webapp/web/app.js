// Aplicación generada por STANLEY DEV. Sin dependencias; todo el texto con textContent.
"use strict";

const $ = (id) => document.getElementById(id);
const state = { meta: null, token: null, user: null, view: null, timer: null };
const KEY = "app.token";

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

// replaceChildren convertiría null en el texto «null»: se filtran los huecos
function fill(node, ...children) {
  node.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
}

function say(text) {
  const box = $("msg");
  box.textContent = text;
  box.classList.add("show");
  clearTimeout(say.t);
  say.t = setTimeout(() => box.classList.remove("show"), 4000);
}

async function api(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const r = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  const data = r.status === 204 ? null : await r.json().catch(() => ({}));
  if (r.status === 401 && state.token) { logout(false); throw new Error("Tu sesión ha caducado"); }
  if (!r.ok) throw new Error((data && data.error) || `Error ${r.status}`);
  return data;
}

const can = (roles) => state.user && roles.includes(state.user.rol);
const label = (e, name) => (e.fields.find((f) => f.name === name) || e.computed.find((c) => c.name === name) || { label: name }).label;

function show(section) {
  $("auth").hidden = section !== "auth";
  $("view").hidden = section === "auth";
  $("nav").hidden = section === "auth";
}

function nav() {
  const items = [["panel", "Panel"]];
  for (const e of state.meta.entities) if (state.user.rol in e.visibility) items.push([e.plural, e.label_plural]);
  const role = state.meta.roles.find((r) => r.name === state.user.rol);
  if (role && role.admin) items.push(["usuarios", "Usuarios"]);
  fill($("nav"), ...items.map(([id, text]) => el("button", {
    type: "button", "aria-current": state.view === id ? "page" : false, onclick: () => open(id),
  }, text)));
  fill($("who"), el("span", { class: "muted" }, `${state.user.nombre} · ${role ? role.label : state.user.rol} `),
    el("button", { type: "button", onclick: () => logout(true) }, "Salir"));
}

async function open(id) {
  state.view = id;
  nav();
  clearInterval(state.timer);
  try {
    if (id === "panel") await panel();
    else if (id === "usuarios") await users();
    else {
      await entityView(state.meta.entities.find((e) => e.plural === id));
      state.timer = setInterval(() => { if (!document.hidden && state.view === id) entityView(state.meta.entities.find((e) => e.plural === id), true); }, 10000);
    }
  } catch (err) { say(err.message); }
}

async function panel() {
  const stats = await api("GET", "/api/stats");
  const cards = [];
  for (const e of state.meta.entities) {
    const s = stats[e.plural];
    if (!s) continue;
    const lines = [el("span", { class: "muted" }, e.label_plural), el("b", {}, s.total)];
    for (const [st, n] of Object.entries(s.por_estado || {})) lines.push(el("div", { class: "muted" }, `${st.replace("_", " ")}: ${n}`));
    for (const [name, total] of Object.entries(s.sumas || {})) lines.push(el("div", {}, `${label(e, name)}: ${total}`));
    cards.push(el("div", { class: "card stat" }, lines));
  }
  if (stats.usuarios) cards.push(el("div", { class: "card stat" }, el("span", { class: "muted" }, "Usuarios por rol"),
    Object.entries(stats.usuarios).map(([r, n]) => el("div", {}, `${r}: ${n}`))));
  fill($("view"), el("h2", {}, "Panel"), el("div", { class: "grid" }, cards));
}

function input(f, value) {
  const common = { id: `f-${f.name}`, name: f.name, required: f.required };
  if (f.type === "choice") return el("select", common, el("option", { value: "" }, "—"), f.choices.map((c) => el("option", { value: c, selected: value === c }, c)));
  if (f.type === "longtext") { const t = el("textarea", { ...common, rows: 3, maxlength: 5000 }); t.value = value ?? ""; return t; }
  if (f.type === "boolean") return el("input", { ...common, type: "checkbox", checked: Boolean(value), required: false });
  const types = { integer: "number", decimal: "number", date: "date", datetime: "datetime-local", email: "email" };
  const i = el("input", { ...common, type: types[f.type] || "text", step: f.type === "decimal" ? "any" : (f.type === "integer" ? "1" : undefined), maxlength: f.type === "text" ? 500 : undefined });
  if (value !== undefined && value !== null) i.value = value;
  return i;
}

function read(form, e) {
  const data = {};
  for (const f of e.fields) {
    const node = form.elements.namedItem(f.name);
    if (!node) continue;
    if (f.type === "boolean") { data[f.name] = node.checked; continue; }
    const raw = node.value.trim();
    if (raw === "") { if (f.required) throw new Error(`${f.label} es obligatorio`); continue; }
    if (f.type === "integer") { if (!/^-?\d+$/.test(raw)) throw new Error(`${f.label}: número entero`); data[f.name] = parseInt(raw, 10); }
    else if (f.type === "decimal" || f.type === "reference") { const n = Number(raw); if (Number.isNaN(n)) throw new Error(`${f.label}: número`); data[f.name] = n; }
    else data[f.name] = raw;
  }
  return data;
}

async function formFor(e, record) {
  const fields = e.fields.filter((f) => !f.auto && f.type !== "user");
  const nodes = [];
  for (const f of fields) {
    let control = input(f, record ? record[f.name] : undefined);
    if (f.type === "reference") {
      const target = state.meta.entities.find((x) => x.name === f.reference);
      const options = await api("GET", `/api/${target.plural}?limit=500`).catch(() => []);
      const display = (r) => r[target.fields[0].name] ?? `#${r.id}`;
      control = el("select", { id: `f-${f.name}`, name: f.name, required: f.required }, el("option", { value: "" }, "—"),
        options.map((r) => el("option", { value: r.id, selected: record && record[f.name] === r.id }, display(r))));
    }
    nodes.push(el("label", { for: `f-${f.name}` }, f.label + (f.required ? " *" : ""), control));
  }
  const form = el("form", { class: "card", novalidate: true }, el("h2", {}, record ? `Modificar ${e.label}` : `Nuevo ${e.label}`), el("div", { class: "grid" }, nodes),
    el("div", { class: "actions" }, el("button", { class: "primary", type: "submit" }, record ? "Guardar" : "Crear"),
      record ? el("button", { type: "button", onclick: () => entityView(e) }, "Cancelar") : null));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const data = read(form, e);
      if (record) await api("PATCH", `/api/${e.plural}/${record.id}`, data);
      else await api("POST", `/api/${e.plural}`, data);
      say(record ? "Guardado" : "Creado");
      await entityView(e);
    } catch (err) { say(err.message); }
  });
  return form;
}

async function entityView(e, quiet = false) {
  const filter = $("estado-filter") ? $("estado-filter").value : "";
  const rows = await api("GET", `/api/${e.plural}${filter ? `?estado=${filter}` : ""}`);
  if (quiet && state.view !== e.plural) return;
  const columns = e.fields.filter((f) => f.type !== "longtext").slice(0, 6);
  const head = el("tr", {}, columns.map((f) => el("th", { scope: "col" }, f.label)), e.computed.map((c) => el("th", { scope: "col" }, c.label)),
    e.states.length ? el("th", { scope: "col" }, "Estado") : null, el("th", { scope: "col" }, "Acciones"));
  const body = rows.map((r) => el("tr", {},
    columns.map((f) => el("td", {}, f.type === "user" ? (r[`${f.name}_nombre`] ?? "—") : (r[f.name] ?? "—"))),
    e.computed.map((c) => el("td", {}, r[c.name] ?? "—")),
    e.states.length ? el("td", {}, el("span", { class: "state" }, r.estado.replace("_", " "))) : null,
    el("td", { class: "actions" },
      e.transitions.filter((t) => can(t.roles) && t.from_states.includes(r.estado)).map((t) => el("button", { type: "button", onclick: async () => {
        try { await api("POST", `/api/${e.plural}/${r.id}/${t.name}`); say(t.label); await entityView(e); } catch (err) { say(err.message); }
      } }, t.label)),
      can(e.edit_roles) ? el("button", { type: "button", onclick: async () => { fill($("view"), await formFor(e, r)); } }, "Modificar") : null,
      can(e.delete_roles) ? el("button", { type: "button", class: "danger", onclick: async () => {
        if (!confirm(`¿Eliminar este ${e.label.toLowerCase()}?`)) return;
        try { await api("DELETE", `/api/${e.plural}/${r.id}`); say("Eliminado"); await entityView(e); } catch (err) { say(err.message); }
      } }, "Eliminar") : null)));
  const filterBox = e.states.length ? el("label", {}, "Estado", el("select", { id: "estado-filter", onchange: () => entityView(e) },
    el("option", { value: "" }, "Todos"), e.states.map((s) => el("option", { value: s, selected: s === filter }, s.replace("_", " "))))) : null;
  const card = el("div", { class: "card", id: "rows-card" }, filterBox, el("div", { class: "table-wrap" }, el("table", {}, el("thead", {}, head),
    el("tbody", {}, rows.length ? body : el("tr", {}, el("td", { colspan: 20, class: "muted" }, "No hay registros."))))));
  // Actualización periódica: solo la tabla (no se borra lo que se está escribiendo en el formulario)
  if (quiet && $("rows-card")) { $("rows-card").replaceWith(card); return; }
  fill($("view"), el("h2", {}, e.label_plural), can(e.create_roles) ? await formFor(e) : null, card);
}

async function users() {
  const rows = await api("GET", "/api/users");
  fill($("view"), el("h2", {}, "Usuarios"), el("div", { class: "card table-wrap" }, el("table", {},
    el("thead", {}, el("tr", {}, ["Nombre", "Correo", "Rol", "Activo", ""].map((h) => el("th", { scope: "col" }, h)))),
    el("tbody", {}, rows.map((u) => el("tr", {}, el("td", {}, u.nombre), el("td", {}, u.email), el("td", {}, u.rol), el("td", {}, u.activo ? "sí" : "no"),
      el("td", {}, u.id === state.user.id ? "" : el("button", { type: "button", onclick: async () => {
        try { await api("PATCH", `/api/users/${u.id}`, { activo: !u.activo }); await users(); } catch (err) { say(err.message); }
      } }, u.activo ? "Desactivar" : "Activar"))))))));
}

async function enter(token) {
  state.token = token;
  try { sessionStorage.setItem(KEY, token); } catch { /* sin almacenamiento */ }
  state.user = await api("GET", "/api/me");
  show("app");
  await open("panel");
  $("main").focus();
}

function logout(remote) {
  if (remote && state.token) api("POST", "/api/auth/logout").catch(() => {});
  state.token = null; state.user = null;
  try { sessionStorage.removeItem(KEY); } catch { /* sin almacenamiento */ }
  clearInterval(state.timer);
  fill($("who"), );
  show("auth");
}

async function init() {
  state.meta = await api("GET", "/api/meta");
  document.title = state.meta.name;
  $("app-name").textContent = state.meta.name;
  $("r-role").replaceChildren(...state.meta.roles.filter((r) => r.self_register && !r.admin).map((r) => el("option", { value: r.name }, r.label)));
  $("login-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!ev.target.checkValidity()) { say("Revisa el correo y la contraseña (mínimo 10 caracteres)"); return; }
    try { const r = await api("POST", "/api/auth/login", { email: $("l-email").value, password: $("l-pass").value }); await enter(r.token); } catch (err) { say(err.message); }
  });
  $("register-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!ev.target.checkValidity()) { say("Completa todos los campos (contraseña: mínimo 10 caracteres)"); return; }
    const body = { nombre: $("r-name").value, email: $("r-email").value, password: $("r-pass").value, rol: $("r-role").value };
    try { await api("POST", "/api/auth/register", body); const r = await api("POST", "/api/auth/login", body); await enter(r.token); } catch (err) { say(err.message); }
  });
  let saved = null;
  try { saved = sessionStorage.getItem(KEY); } catch { /* sin almacenamiento */ }
  if (saved) { try { await enter(saved); return; } catch { logout(false); } }
  show("auth");
}

init().catch((err) => say(err.message));
