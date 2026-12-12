import { EditorState, StateField, StateEffect, RangeSet, RangeSetBuilder, Compartment } from "@codemirror/state";
import { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection, dropCursor,
  rectangularSelection, crosshairCursor, gutter, GutterMarker, Decoration, highlightSpecialChars, ViewPlugin } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab, undo, redo, indentMore, indentLess, toggleComment,
  cursorCharLeft, cursorCharRight, cursorLineUp, cursorLineDown, selectAll } from "@codemirror/commands";
import { python, globalCompletion, localCompletionSource } from "@codemirror/lang-python";
import { indentOnInput, bracketMatching, foldGutter, foldKeymap, syntaxHighlighting, HighlightStyle, indentUnit, foldAll, unfoldAll } from "@codemirror/language";
import { autocompletion, closeBrackets, closeBracketsKeymap, completionKeymap, insertBracket, completeFromList } from "@codemirror/autocomplete";
import { searchKeymap, highlightSelectionMatches, openSearchPanel, selectNextOccurrence, search } from "@codemirror/search";
import { linter, lintGutter, forceLinting } from "@codemirror/lint";
import { tags as t } from "@lezer/highlight";
import { LESSONS, SECTIONS } from "./lessons.js";
import { TEMPLATES } from "./templates.js";

const $ = (s) => document.querySelector(s);
const TOUCH = matchMedia("(pointer:coarse)").matches;
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "html") e.innerHTML = v;
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
};
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const LS = {
  get(k, d) { try { const v = localStorage.getItem("stanley." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("stanley." + k, JSON.stringify(v)); } catch {} },
};
let toastT;
function toast(msg, ms = 2200) { const e = $("#toast"); e.textContent = msg; e.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove("on"), ms); }

// ---------------- IndexedDB ----------------
const MemDB = { // respaldo si IndexedDB no está disponible (p. ej. entornos aislados)
  m: LS.get("memdb", {}),
  persist() { LS.set("memdb", this.m); },
  async all() { return Object.values(this.m).map((p) => structuredClone(p)); },
  async get(id) { return this.m[id] && structuredClone(this.m[id]); },
  async put(p) { this.m[p.id] = structuredClone(p); this.persist(); },
  async del(id) { delete this.m[id]; this.persist(); },
};
const DB = {
  db: null,
  async open() {
    try { await this.open2(); } catch (e) { console.warn("IndexedDB no disponible", e); Object.assign(this, MemDB); }
  },
  open2() {
    return new Promise((res, rej) => {
      const r = indexedDB.open("stanley-ide", 1); setTimeout(() => rej(new Error("timeout")), 4000);
      r.onupgradeneeded = () => r.result.createObjectStore("projects", { keyPath: "id" });
      r.onsuccess = () => { this.db = r.result; res(); };
      r.onerror = () => rej(r.error);
    });
  },
  tx(mode, fn) {
    return new Promise((res, rej) => {
      const tx = this.db.transaction("projects", mode); const st = tx.objectStore("projects");
      const r = fn(st); tx.oncomplete = () => res(r && r.result); tx.onerror = () => rej(tx.error);
    });
  },
  all() { return this.tx("readonly", (s) => s.getAll()); },
  get(id) { return this.tx("readonly", (s) => s.get(id)); },
  put(p) { return this.tx("readwrite", (s) => s.put(p)); },
  del(id) { return this.tx("readwrite", (s) => s.delete(id)); },
};

// ---------------- Estado ----------------
const S = {
  proj: null, states: new Map(), active: null, ready: false, running: false, debugging: false, mode: null,
  vars: [], lastError: null, diags: {}, hist: LS.get("hist", []), hIdx: -1, typeahead: [], more: "", pause: null, selFrame: 0,
  settings: Object.assign({ fs: TOUCH ? 16 : 14, wrap: true, jedi: true, keys: false, sig: !TOUCH, panelH: 38, panelW: 42 }, LS.get("settings", {})),
  stats: Object.assign({ runs: 0, errors: 0, done: {}, days: {}, lessons: {} }, LS.get("stats", {})),
  pkgs: LS.get("pkgs", []), view: null,
};
const saveSettings = () => LS.set("settings", S.settings);
// Migración v2: ajuste de línea activado y fuente >=16px en táctil (evita el zoom automático de iOS)
if (!S.settings.v4) { S.settings.sig = !TOUCH; S.settings.v4 = 1; saveSettings(); }
if (!S.settings.v3) { S.settings.keys = false; S.settings.keysAlways = false; S.settings.v3 = 1; saveSettings(); }
if (!S.settings.v2) { S.settings.wrap = true; if (TOUCH && S.settings.fs < 16) S.settings.fs = 16; S.settings.v2 = 1; saveSettings(); }
// El progreso se guarda también en IndexedDB (localStorage puede borrarse dentro de la app de Claude)
const saveStats = () => { LS.set("stats", S.stats); if (S.dbReady) DB.put({ id: "__stats__", meta: true, stats: S.stats }).catch(() => {}); };
async function loadStats() {
  try {
    const a = (await DB.get("__stats__"))?.stats; if (!a) return;
    const t = S.stats;
    for (const k of ["done", "lessons", "days"]) t[k] = { ...(a[k] || {}), ...t[k] };
    t.runs = Math.max(t.runs || 0, a.runs || 0); t.errors = Math.max(t.errors || 0, a.errors || 0);
  } catch {}
}
function bumpDay() { const d = new Date().toISOString().slice(0, 10); S.stats.days[d] = (S.stats.days[d] || 0) + 1; saveStats(); }
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

// ---------------- Intérprete (Web Worker) ----------------
const enc = new TextEncoder();
const Py = {
  w: null, seq: 0, pend: new Map(), sab: null, ctl: null, data: null, irq: null, waiting: null,
  start() {
    S.ready = false; setStatus("cargando…", "busy"); if (S.proj) updButtons();
    if (self.crossOriginIsolated) {
      this.sab = new SharedArrayBuffer(8 + 65536); this.ctl = new Int32Array(this.sab, 0, 2); this.data = new Uint8Array(this.sab, 8);
      this.irqB = new SharedArrayBuffer(1); this.irq = new Uint8Array(this.irqB);
    }
    this.w = new Worker(new URL("src/worker.js", location.href), { type: "module" });
    this.w.onmessage = (e) => this.msg(e.data);
    this.w.onerror = (e) => { con("err", "Error del intérprete: " + (e.message || e) + "\n"); };
    this.w.postMessage({ op: "init", sab: this.sab, irq: this.irqB, packages: S.pkgs, packed: !!document.querySelector('meta[name="stanley-mode"][content="artifact"]') });
    this.t0 = performance.now();
  },
  msg(m) {
    switch (m.t) {
      case "out": con("out", m.s); break;
      case "err": con("err", m.s); break;
      case "sys": con("sys", m.s); break;
      case "ready":
        S.ready = true; S.pyVersion = m.version; S.sab = m.sab; S.mode = m.mode; S.live = m.mode !== "replay";
        setStatus("Python " + m.version, "ok"); updButtons();
        S.loadTime = ((performance.now() - this.t0) / 1000).toFixed(1); // consola limpia al entrar
        if (S.view === "pkg") renderSide();
        lintNow(); break;
      case "fatal": setStatus("error", "bad"); con("err", "No se pudo iniciar Python:\n" + m.s + "\n"); break;
      case "input": this.waiting = "input"; askInput(m.prompt); break;
      case "pause": this.waiting = "pause"; onPause(JSON.parse(m.state)); break;
      case "res": { const p = this.pend.get(m.id); if (p) { this.pend.delete(m.id); m.error ? p.rej(new Error(m.error)) : p.res(m.r); } break; }
    }
  },
  call(op, args = {}) {
    return new Promise((res, rej) => { const id = ++this.seq; this.pend.set(id, { res, rej }); this.w.postMessage({ op, id, ...args }); });
  },
  reply(str) {
    this.waiting = null;
    if (!this.ctl) { this.w.postMessage({ op: "stdin", value: str }); return; } // JSPI: stdin por mensaje
    const b = enc.encode(str).slice(0, 65536); this.data.set(b);
    Atomics.store(this.ctl, 1, b.length); Atomics.store(this.ctl, 0, 1); Atomics.notify(this.ctl, 0);
  },
  interrupt() {
    if (this.irq) this.irq[0] = 2;
    if (this.waiting && this.ctl) { this.waiting = null; Atomics.store(this.ctl, 0, 2); Atomics.notify(this.ctl, 0); }
    else if (this.waiting && S.mode === "jspi") { this.waiting = null; this.w.postMessage({ op: "stdin", value: undefined }); }
  },
  restart(reason) {
    this.w.terminate();
    for (const p of this.pend.values()) p.rej(new Error(reason || "Intérprete reiniciado"));
    this.pend.clear(); this.waiting = null; this.start();
  },
};
function setStatus(txt, cls) { const e = $("#pyStatus"); e.textContent = txt; e.className = "pill " + (cls || ""); }

// ---------------- Consola ----------------
const out = () => $("#outIn"), scr = () => $("#out"); // #outIn: contenido; #out: área con desplazamiento
let lastKind = null, lastNode = null, conChars = 0;
function atBottom() { const o = scr(); return o.scrollHeight - o.scrollTop - o.clientHeight < 40; }
function con(kind, text) {
  const o = out(), stick = atBottom();
  if (lastKind === kind && lastNode && lastNode.parentNode === o) lastNode.data += text;
  else { const sp = h("span", { class: kind }); lastNode = document.createTextNode(text); sp.append(lastNode); o.insertBefore(sp, document.getElementById("ghost")); lastKind = kind; }
  conChars += text.length;
  if (conChars > 400000) { // límite de memoria de la consola
    while (o.childNodes.length > 50 && conChars > 200000) { conChars -= o.firstChild.textContent.length; o.firstChild.remove(); }
  }
  if (stick) scr().scrollTop = scr().scrollHeight;
}
function conNode(node) { const stick = atBottom(); const g = document.getElementById("ghost"); out().insertBefore(node, g); lastKind = null; if (stick) scr().scrollTop = scr().scrollHeight; }
function conError(err) {
  const box = h("span", { class: "tb" });
  let text = err.text;
  box.innerHTML = esc(text).replace(/File &quot;([^&]+)&quot;, line (\d+)/g, (m, f, l) => `File <a data-f="${f}" data-l="${l}">"${f}", line ${l}</a>`);
  if (err.hint) box.append(h("span", { class: "hint" }, "💡 " + err.hint));
  box.querySelectorAll("a").forEach((a) => a.onclick = () => gotoLine(a.dataset.f, +a.dataset.l));
  conNode(box);
}
function askInput(prompt) {
  if (S.typeahead.length) { const v = S.typeahead.shift(); if (S.replayWait) { const f = S.replayWait; S.replayWait = null; Py.waiting = null; f(v); } else Py.reply(v); return; }
  const r = $("#inRow"); r.classList.add("wait"); $("#inPrompt").textContent = "input ›";
  leaveEditor(); fitViewport(); document.body.classList.remove("pmax"); showPanel("console");
  const i = $("#inp"); i.placeholder = "Escribe aquí tu respuesta y pulsa Enter"; i.value = ""; i.disabled = false; i.focus();
  setTimeout(fitViewport, 60); toast("El programa espera tu respuesta en la consola ⌨️");
}
// Cierra el teclado del editor (para mostrar la consola al ejecutar o al pedir input)
function leaveEditor() { if (view && document.activeElement?.closest?.(".cm-editor")) view.contentDOM.blur(); }
// Copiar la consola: método clásico (funciona dentro de marcos en iOS), luego API del portapapeles y,
// si ambos están bloqueados, una ventana con el texto seleccionado para copiarlo a mano.
function copyConsole() {
  const c = out().cloneNode(true); c.querySelector("#ghost")?.remove();
  const txt = (c.innerText || c.textContent).trim();
  if (!txt) return toast("La consola está vacía");
  let ok = false;
  try {
    const ta = h("textarea", { readonly: "", style: "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px" });
    ta.value = txt; document.body.append(ta); ta.select(); ta.setSelectionRange(0, txt.length);
    ok = document.execCommand("copy"); ta.remove();
  } catch {}
  if (ok) return toast("✔ Consola copiada");
  (navigator.clipboard?.writeText(txt) || Promise.reject()).then(() => toast("✔ Consola copiada"), () => {
    const ta = h("textarea", { readonly: "", style: "width:100%;height:45vh;font:13px var(--mono);white-space:pre" }); ta.value = txt;
    modal("Mantén pulsado el texto → Copiar", [ta], ["Cerrar"]); setTimeout(() => { ta.focus(); ta.setSelectionRange(0, txt.length); }, 50);
  });
}
function clearConsole() { out().innerHTML = ""; lastNode = null; conChars = 0; ghost(); }
// Eco en vivo: lo que se escribe/borra en el campo aparece al final de la consola, como en una terminal.
function ghost() {
  const i = $("#inp"), o = out(); let g = document.getElementById("ghost");
  if (!(document.activeElement === i || Py.waiting === "input" || i.value)) { g?.remove(); return; }
  if (!g) g = h("span", { id: "ghost" });
  g.textContent = (Py.waiting === "input" || S.running ? "" : S.more ? "... " : ">>> ") + i.value;
  if (o.lastChild !== g) o.append(g);
  scr().scrollTop = scr().scrollHeight;
}
function resetInputRow() { $("#inRow").classList.remove("wait"); $("#inPrompt").textContent = S.more ? "..." : ">>>"; $("#inp").placeholder = "Python interactivo / calculadora"; ghost(); }
async function submitInput() {
  const i = $("#inp"), v = i.value;
  if (/^\s*(clear|cls|limpiar|clear\(\))\s*$/i.test(v)) { i.value = ""; clearConsole(); if (!S.running) { S.more = ""; resetInputRow(); } return; } // limpia siempre; el programa sigue esperando
  if (S.running && Py.waiting !== "input" && !S.debugging) { i.value = ""; ghost(); con("in", v + "\n"); S.typeahead.push(v); return; } // escrito antes de que lo pida: queda en el búfer de stdin
  if (Py.waiting === "input") {
    i.value = ""; ghost(); con("in", v + "\n"); resetInputRow();
    if (S.replayWait) { const f = S.replayWait; S.replayWait = null; Py.waiting = null; f(v); } else Py.reply(v);
    return;
  }
  if (S.running || !S.ready) { toast(S.running ? "Programa en ejecución" : "Python cargando…"); return; }
  i.value = ""; ghost();
  if (v.trim()) { S.hist = S.hist.filter((x) => x !== v); S.hist.push(v); if (S.hist.length > 200) S.hist.shift(); LS.set("hist", S.hist); }
  S.hIdx = -1;
  con("rp", (S.more ? "... " : ">>> ") + v + "\n");
  const src = S.more ? S.more + "\n" + v : v;
  S.running = true; updButtons();
  try {
    const r = await Py.call("repl", { src });
    if (r.more) S.more = src; else { S.more = ""; if (r.error) conError(r.error); if (r.vars) { S.vars = r.vars; renderVars(); } }
  } catch (e) { con("err", e.message + "\n"); S.more = ""; }
  S.running = false; updButtons(); resetInputRow();
}
function histNav(d) {
  if (!S.hist.length) return;
  S.hIdx = S.hIdx < 0 ? (d < 0 ? S.hist.length - 1 : -1) : S.hIdx + d;
  if (S.hIdx >= S.hist.length) S.hIdx = -1;
  if (S.hIdx < -1) S.hIdx = 0;
  $("#inp").value = S.hIdx < 0 ? "" : S.hist[Math.max(0, S.hIdx)];
}

// ---------------- Editor ----------------
const hl = HighlightStyle.define([
  { tag: t.keyword, color: "#ff7b72" }, { tag: [t.controlKeyword, t.moduleKeyword], color: "#ff7b72", fontWeight: "600" },
  { tag: [t.definition(t.function(t.variableName)), t.function(t.definition(t.variableName))], color: "#d2a8ff" },
  { tag: t.function(t.variableName), color: "#d2a8ff" }, { tag: t.function(t.propertyName), color: "#d2a8ff" },
  { tag: t.definition(t.className), color: "#ffa657", fontWeight: "600" }, { tag: t.className, color: "#ffa657" },
  { tag: [t.string, t.special(t.string)], color: "#a5d6ff" }, { tag: t.number, color: "#79c0ff" },
  { tag: [t.bool, t.null], color: "#79c0ff", fontWeight: "600" }, { tag: t.self, color: "#ffa657", fontStyle: "italic" },
  { tag: t.comment, color: "#6e7a88", fontStyle: "italic" }, { tag: t.operator, color: "#ff9580" },
  { tag: t.propertyName, color: "#7ee0c3" }, { tag: t.variableName, color: "#e6edf3" },
  { tag: [t.punctuation, t.bracket], color: "#9aa5b1" }, { tag: t.meta, color: "#ffd43b" }, { tag: t.docString, color: "#8fbf7f" },
  { tag: t.escape, color: "#ffd43b" }, { tag: t.invalid, color: "#f85149" },
]);
const theme = EditorView.theme({
  "&": { color: "#e6edf3", backgroundColor: "#0d1117", fontSize: "var(--fs)" },
  ".cm-content": { fontFamily: "var(--mono)", caretColor: "#4fb3ff", padding: "6px 0 40vh" },
  ".cm-scroller": { fontFamily: "var(--mono)", lineHeight: "1.55" },
  ".cm-cursor": { borderLeftColor: "#4fb3ff", borderLeftWidth: "2px" },
  "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "#264f78 !important" },
  ".cm-gutters": { backgroundColor: "#0d1117", color: "#4b5563", border: "none", borderRight: "1px solid #1f2630" },
  ".cm-activeLine": { backgroundColor: "#161b2299" }, ".cm-activeLineGutter": { backgroundColor: "#161b22", color: "#c9d1d9" },
  ".cm-matchingBracket": { backgroundColor: "#3a4a5e", outline: "1px solid #4fb3ff66" },
  ".cm-selectionMatch": { backgroundColor: "#3a4a5e80" },
  ".cm-foldPlaceholder": { backgroundColor: "#1f2630", border: "none", color: "#8b96a5" },
  ".cm-tooltip": { backgroundColor: "#161b22", border: "1px solid #262d38", color: "#d6dde6" },
  ".cm-tooltip-autocomplete > ul > li": { padding: "3px 8px !important", fontFamily: "var(--mono)" },
  ".cm-tooltip-autocomplete > ul > li[aria-selected]": { backgroundColor: "#1f4a7a", color: "#fff" },
  ".cm-completionDetail": { color: "#8b96a5", fontStyle: "normal", marginLeft: "8px" },
  ".cm-panels": { backgroundColor: "#161b22", color: "#d6dde6", borderTop: "1px solid #262d38" },
  ".cm-panel.cm-search input, .cm-panel.cm-search button": { fontSize: "15px" },
  ".cm-panel.cm-search": { padding: "6px 8px" },
  ".cm-textfield": { backgroundColor: "#0d1117", border: "1px solid #262d38", color: "#e6edf3", borderRadius: "5px" },
  ".cm-button": { backgroundImage: "none", backgroundColor: "#1f2630", border: "1px solid #262d38", color: "#d6dde6", borderRadius: "5px" },
  ".cm-foldGutter span": { color: "#5c6673", padding: "0 2px" },
  ".cm-lintRange-error": { backgroundImage: "none", textDecoration: "underline wavy #f85149" },
}, { dark: true });

// Breakpoints (se mueven con las ediciones)
const bpEffect = StateEffect.define({ map: (v, m) => ({ pos: m.mapPos(v.pos), on: v.on }) });
const bpMarker = new (class extends GutterMarker { toDOM() { return h("span", { class: "cm-bp" }, "●"); } })();
const bpField = StateField.define({
  create: () => RangeSet.empty,
  update(set, tr) {
    set = set.map(tr.changes);
    for (const e of tr.effects) if (e.is(bpEffect)) {
      set = e.value.on ? set.update({ add: [bpMarker.range(e.value.pos)] }) : set.update({ filter: (from) => from !== e.value.pos });
    }
    return set;
  },
});
function toggleBp(view, pos) {
  const line = view.state.doc.lineAt(pos);
  let has = false; view.state.field(bpField).between(line.from, line.from, () => { has = true; });
  view.dispatch({ effects: bpEffect.of({ pos: line.from, on: !has }) });
  saveBps(); if (Py.waiting === "pause") Py.reply("bps:" + JSON.stringify(allBps()));
}
const bpGutter = [bpField, gutter({
  class: "cm-bpGutter", markers: (v) => v.state.field(bpField), initialSpacer: () => bpMarker,
  domEventHandlers: { mousedown(view, line) { toggleBp(view, line.from); return true; } },
})];
// Línea de depuración / error
const lineFx = StateEffect.define();
const lineField = StateField.define({
  create: () => Decoration.none,
  update(d, tr) { d = d.map(tr.changes); for (const e of tr.effects) if (e.is(lineFx)) d = e.value; return d; },
  provide: (f) => EditorView.decorations.from(f),
});
function markLine(path, line, cls) {
  for (const [p, st] of S.states) {
    let deco = Decoration.none;
    if (p === path && line && line <= st.doc.lines) deco = Decoration.set([Decoration.line({ class: cls }).range(st.doc.line(line).from)]);
    if (p === S.active) view.dispatch({ effects: lineFx.of(deco) });
    else S.states.set(p, st.update({ effects: lineFx.of(deco) }).state);
  }
}

// Autocompletado: jedi (análisis real de Python) + palabras clave/locales como respaldo
const KW = "False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield match case".split(" ");
const BI = "print input len range int float str bool list dict set tuple type isinstance enumerate zip map filter sorted reversed sum min max abs round open help dir id repr format chr ord any all super object property staticmethod classmethod hasattr getattr setattr iter next divmod pow hash vars globals locals callable Exception ValueError TypeError KeyError IndexError ZeroDivisionError".split(" ");
const basic = completeFromList([...KW.map((k) => ({ label: k, type: "keyword" })), ...BI.map((b) => ({ label: b, type: "function" }))]);
const TYPES = { function: "function", class: "class", module: "namespace", keyword: "keyword", statement: "variable", instance: "variable", param: "variable", property: "property", path: "text" };
async function jediSource(ctx) {
  const word = ctx.matchBefore(/[\w.]*/);
  if (!word || (word.from === word.to && !ctx.explicit)) return null;
  if (!S.settings.jedi || !S.ready || S.running) return basic(ctx);
  const line = ctx.state.doc.lineAt(ctx.pos);
  try {
    const res = await Py.call("complete", { files: projFiles(), path: S.active, src: ctx.state.doc.toString(), line: line.number, col: ctx.pos - line.from });
    if (ctx.aborted) return null;
    const from = ctx.matchBefore(/\w*/).from;
    if (!res.length) return basic(ctx);
    return { from, options: res.map((c) => ({ label: c.label, type: TYPES[c.type] || "variable", detail: c.type, boost: c.label.startsWith("_") ? -1 : 0 })), validFor: /^\w*$/ };
  } catch { return basic(ctx); }
}
const pyLint = linter(async (v) => {
  if (!S.ready || S.running || !S.active?.endsWith(".py")) return [];
  try {
    const errs = await Py.call("check", { src: v.state.doc.toString() });
    S.diags[S.active] = errs; renderProblems();
    return errs.map((e) => {
      const ln = v.state.doc.line(Math.min(e.line, v.state.doc.lines));
      const from = Math.min(ln.from + Math.max(0, e.col - 1), ln.to);
      return { from, to: Math.min(Math.max(from + 1, e.end ? ln.from + e.end - 1 : ln.to), ln.to) || from, severity: "error", message: e.msg };
    });
  } catch { return []; }
}, { delay: 700 });
// Comillas del teclado de iPhone (“ ” ‘ ’) → comillas de Python (" ')
const QUOTES = { "\u201C": '"', "\u201D": '"', "\u201E": '"', "\u2018": "'", "\u2019": "'", "\u00AB": '"', "\u00BB": '"' };
const fixQuotes = (t) => t.replace(/[\u201C\u201D\u201E\u2018\u2019\u00AB\u00BB]/g, (c) => QUOTES[c]);
const quoteFilter = EditorState.transactionFilter.of((tr) => {
  if (!tr.docChanged || !(tr.isUserEvent("input") || tr.isUserEvent("paste") || tr.isUserEvent("drop"))) return tr;
  const fixes = [];
  tr.changes.iterChanges((fa, ta, fb, tb, ins) => {
    const txt = ins.toString();
    for (let i = 0; i < txt.length; i++) if (QUOTES[txt[i]]) fixes.push({ from: fb + i, to: fb + i + 1, insert: QUOTES[txt[i]] });
  });
  return fixes.length ? [tr, { changes: fixes, sequential: true }] : tr;
});
const wrapC = new Compartment();
// Sangría colgante: las líneas largas continúan alineadas con su sangría
const wrapIndent = ViewPlugin.fromClass(class {
  constructor(v) { this.decorations = this.build(v); }
  update(u) { if (u.docChanged || u.viewportChanged) this.decorations = this.build(u.view); }
  build(v) {
    const b = new RangeSetBuilder();
    for (const { from, to } of v.visibleRanges) {
      for (let pos = from; pos <= to;) {
        const line = v.state.doc.lineAt(pos), ws = /^[ \t]*/.exec(line.text)[0];
        const n = ws.length + (ws.split("\t").length - 1) * 3;
        if (n && n < line.length) b.add(line.from, line.from, Decoration.line({ attributes: { style: `padding-left:calc(${n}ch + 6px);text-indent:-${n}ch` } }));
        pos = line.to + 1;
      }
    }
    return b.finish();
  }
}, { decorations: (v) => v.decorations });
const wrapExt = () => S.settings.wrap ? [EditorView.lineWrapping, wrapIndent] : [];
function applyWrap() {
  for (const [p, st] of S.states) { const ns = st.update({ effects: wrapC.reconfigure(wrapExt()) }).state; S.states.set(p, ns); if (p === S.active) view.setState(ns); }
}
const extensions = (path) => [
  lineNumbers({ domEventHandlers: { mousedown(view, line, ev) { return false; } } }), bpGutter, foldGutter({ openText: "⌄", closedText: "›" }),
  highlightActiveLineGutter(), highlightSpecialChars(), history(), drawSelection(), dropCursor(),
  EditorState.allowMultipleSelections.of(true), indentOnInput(), syntaxHighlighting(hl), bracketMatching(), closeBrackets(),
  rectangularSelection(), crosshairCursor(), highlightActiveLine(), highlightSelectionMatches(), search({ top: true }),
  indentUnit.of("    "), EditorState.tabSize.of(4), theme, lineField, wrapC.of(wrapExt()),
  ...(path.endsWith(".py") ? [python(), autocompletion({ override: [jediSource], activateOnTyping: true, maxRenderedOptions: 60 }), pyLint, ...(innerWidth > 520 ? [lintGutter()] : [])] : []),
  keymap.of([
    { key: "Mod-Enter", run: () => { runProject(); return true; } }, { key: "Mod-s", run: () => { saveProject(); return true; } },
    { key: "Mod-/", run: toggleComment }, { key: "Mod-d", run: selectNextOccurrence, preventDefault: true },
    { key: "F5", run: () => { debugProject(); return true; } }, { key: "F10", run: () => dbgCmd("over") }, { key: "F11", run: () => dbgCmd("step") },
    ...closeBracketsKeymap, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...foldKeymap, ...completionKeymap, indentWithTab,
  ]),
  EditorView.updateListener.of((u) => { if (u.docChanged) onDocChange(); }),
  quoteFilter,
  EditorView.contentAttributes.of({ autocapitalize: "off", autocorrect: "off", spellcheck: "false" }),
];
let view;
function makeState(path, text) {
  let st = EditorState.create({ doc: text, extensions: extensions(path) });
  const bps = S.proj.bps?.[path] || [];
  const effects = bps.filter((l) => l <= st.doc.lines).map((l) => bpEffect.of({ pos: st.doc.line(l).from, on: true }));
  if (effects.length) st = st.update({ effects }).state;
  return st;
}
function bpLines(st) { const out = []; st.field(bpField).between(0, st.doc.length, (from) => { out.push(st.doc.lineAt(from).number); }); return out; }
function allBps() { const out = []; for (const [p, st] of S.states) for (const l of bpLines(st)) out.push({ file: p, line: l }); for (const [p, ls] of Object.entries(S.proj.bps || {})) if (!S.states.has(p)) for (const l of ls) out.push({ file: p, line: l }); return out; }
function saveBps() { if (!S.proj) return; const st = S.active && S.states.get(S.active) && view.state; if (S.active) { S.proj.bps = S.proj.bps || {}; S.proj.bps[S.active] = bpLines(view.state); } scheduleSave(); }

// ---------------- Proyecto / archivos ----------------
let saveT;
function syncActive() { if (S.active && view && S.states.has(S.active)) { S.states.set(S.active, view.state); S.proj.files[S.active] = view.state.doc.toString(); } }
function onDocChange() { if (!S.proj) return; S.proj.files[S.active] = view.state.doc.toString(); S.proj.dirty = true; renderTabs(); scheduleSave(); clearTimeout(S.sigT); S.sigT = setTimeout(sigHelp, 450); if (S.errMark) { markLine(null); S.errMark = false; } }
function scheduleSave() { clearTimeout(saveT); saveT = setTimeout(saveNow, 600); }
async function saveNow() {
  if (!S.proj) return; clearTimeout(saveT); syncActive();
  S.proj.open = [...S.states.keys()]; S.proj.active = S.active; S.proj.updated = Date.now();
  if (S.active) { S.proj.bps = S.proj.bps || {}; S.proj.bps[S.active] = bpLines(view.state); }
  const { dirty, ...p } = S.proj; await DB.put(p); S.proj.dirty = false; renderTabs(); LS.set("lastProject", S.proj.id);
}
const projFiles = () => { syncActive(); return Object.fromEntries(Object.entries(S.proj.files).filter(([k]) => !k.endsWith("/.keep"))); };
async function openProject(id) {
  if (S.proj) await saveNow();
  const p = await DB.get(id); if (!p) return;
  S.proj = p; S.states.clear(); S.active = null; S.vars = []; S.diags = {};
  $("#projName").textContent = p.name;
  const open = (p.open || []).filter((f) => f in p.files);
  if (!open.length && p.entry in p.files) open.push(p.entry);
  for (const f of open) S.states.set(f, makeState(f, p.files[f]));
  setActive(p.active in p.files ? p.active : open[0] || null);
  LS.set("lastProject", id); renderSide(); renderVars(); renderProblems();
}
const SCRATCH = "scratch";
const emptyScratch = (files = { "main.py": "" }) => ({ id: SCRATCH, name: "Sin guardar", scratch: true, files, entry: "main.py", open: ["main.py"], active: "main.py", created: Date.now(), updated: Date.now(), bps: {} });
// 💾 Guardar: el borrador se convierte en proyecto con nombre; un proyecto ya guardado solo se guarda.
async function saveProject() {
  if (!S.proj) return;
  if (!S.proj.scratch) { await saveNow(); return toast("✔ Guardado: " + S.proj.name); }
  const name = (await ask("Nombre del proyecto", "Mi proyecto"))?.trim(); if (!name) return;
  syncActive();
  const p = { id: uid(), name, files: structuredClone(S.proj.files), bps: structuredClone(S.proj.bps || {}), entry: S.proj.entry, open: [...S.states.keys()], active: S.active, created: Date.now(), updated: Date.now() };
  await DB.put(p); await openProject(p.id); await DB.put(emptyScratch());
  toast("✔ Guardado: " + name + " (carpeta 📁 en el Explorador)");
}
async function createProject(name, tpl = "basic") {
  const T = TEMPLATES[tpl] || TEMPLATES.basic;
  const p = { id: uid(), name, files: { ...T.files }, entry: T.entry || "main.py", open: [T.entry || "main.py"], active: T.entry || "main.py", created: Date.now(), updated: Date.now(), bps: {} };
  await DB.put(p); await openProject(p.id); return p;
}
function setActive(path) {
  syncActive();
  S.active = path;
  if (path && !S.states.has(path)) S.states.set(path, makeState(path, S.proj.files[path] ?? ""));
  $("#welcome").hidden = !!path; $("#editor").style.display = path ? "" : "none";
  if (path) {
    view.setState(S.states.get(path));
    $("#crumb").textContent = S.proj.name + " › " + path.split("/").join(" › ");
  } else renderWelcome();
  updLessonButtons(); renderTabs(); if (S.view === "files") renderSide(); scheduleSave();
}
function openFile(path) { if (!(path in S.proj.files)) return; setActive(path); if (isNarrow()) closeSide(); }
function closeTab(path) {
  syncActive(); const keys = [...S.states.keys()]; const i = keys.indexOf(path);
  S.states.delete(path);
  if (S.active === path) { const k = [...S.states.keys()]; S.active = null; setActive(k[Math.min(i, k.length - 1)] || null); }
  else renderTabs(); scheduleSave();
}
function renderTabs() {
  const el = $("#tabs"); el.innerHTML = "";
  for (const p of S.states.keys()) {
    const tab = h("div", { class: "tab" + (p === S.active ? " on" : "") + (S.proj.dirty && p === S.active ? " dirty" : "") },
      h("span", { onclick: () => setActive(p) }, (p === S.proj.entry ? "▶ " : "") + p.split("/").pop()),
      h("button", { class: "x", onclick: (e) => { e.stopPropagation(); closeTab(p); } }, h("span", {}, "×")));
    tab.onclick = () => setActive(p); el.append(tab);
    if (p === S.active) requestAnimationFrame(() => tab.scrollIntoView({ inline: "nearest", block: "nearest" }));
  }
}
function gotoLine(path, line) {
  if (!(path in S.proj.files)) return;
  if (path !== S.active) setActive(path);
  const ln = view.state.doc.line(Math.max(1, Math.min(line, view.state.doc.lines)));
  view.dispatch({ selection: { anchor: ln.from }, effects: EditorView.scrollIntoView(ln.from, { y: "center" }) });
}
const validPath = (p) => p && !p.startsWith("/") && !p.split("/").some((s) => !s || s === "." || s === "..");
async function fileAction(kind, path) {
  const files = S.proj.files; syncActive();
  const isDir = !(path in files);
  const under = (pre) => Object.keys(files).filter((k) => k.startsWith(pre + "/"));
  if (kind === "new" || kind === "newdir") {
    let name = await ask(kind === "new" ? "Nuevo archivo" : "Nueva carpeta", kind === "new" ? "nuevo.py" : "carpeta");
    if (!name) return; name = (path ? path + "/" : "") + name.trim();
    if (!validPath(name)) return toast("Nombre no válido");
    if (kind === "new") { if (name in files) return toast("Ya existe"); files[name] = name.endsWith(".py") ? "" : ""; openFile(name); }
    else files[name + "/.keep"] = "";
    if (path) S.collapsed?.delete(path);
  } else if (kind === "rename" || kind === "move") {
    const to = (await ask(kind === "move" ? "Mover a (ruta completa)" : "Renombrar", path))?.trim();
    if (!to || to === path) return; if (!validPath(to)) return toast("Ruta no válida");
    const moves = isDir ? under(path).map((k) => [k, to + k.slice(path.length)]) : [[path, to]];
    if (moves.some(([, b]) => b in files)) return toast("El destino ya existe");
    for (const [a, b] of moves) {
      files[b] = files[a]; delete files[a];
      if (S.states.has(a)) { const st = S.states.get(a); S.states.delete(a); S.states.set(b, st); if (S.active === a) S.active = b; }
      if (S.proj.entry === a) S.proj.entry = b;
      if (S.proj.bps?.[a]) { S.proj.bps[b] = S.proj.bps[a]; delete S.proj.bps[a]; }
    }
    setActive(S.active);
  } else if (kind === "dup") {
    if (isDir) return;
    let n = path.replace(/(\.\w+)?$/, (m) => "_copia" + m); while (n in files) n = n.replace(/(\.\w+)?$/, (m) => "_" + m);
    files[n] = files[path]; openFile(n);
  } else if (kind === "del") {
    if (!(await confirmBox(`¿Eliminar ${isDir ? "la carpeta" : ""} "${path}"?`))) return;
    for (const k of isDir ? under(path) : [path]) { delete files[k]; if (S.states.has(k)) closeTab(k); }
  } else if (kind === "entry") { S.proj.entry = path; toast("Archivo principal: " + path); }
  await saveNow(); renderSide(); renderTabs();
}

// ---------------- Ejecutar / depurar ----------------
function updButtons() {
  $("#btnRun").disabled = !S.ready; $("#btnDebug").disabled = S.running || !S.ready;
  $("#btnStop").disabled = !S.running;
}
async function execute({ files, entry, debug = false, label, merge = true, after }) {
  if (!S.ready) return toast("Python aún se está cargando…");
  if (S.running) return toast("Ya hay una ejecución en curso");
  if (!(entry in files)) return toast("No existe " + entry + ". Marca un archivo como principal.");
  leaveEditor(); S.typeahead = []; $("#editorPane .sig")?.remove();
  // iOS solo abre el teclado si el foco se da durante el toque: si el programa usa input(), se enfoca ya la consola
  if (TOUCH && Object.entries(files).some(([k, v]) => k.endsWith(".py") && /\binput\s*\(/.test(v))) { document.body.classList.remove("pmax"); showPanel("console"); const ip = $("#inp"); ip.placeholder = "Escribe aquí cuando el programa lo pida"; ip.focus(); }
  S.running = true; S.debugging = debug; S.lastError = null; S.pause = null; S.trace = null; updButtons(); markLine(null);
  if (!S.settings.keepOut) {}
  const sep = h("div", { class: "sep" }, h("b", {}, debug ? "🐞 DEBUG" : "▶ RUN"), label || entry, h("span", { class: "grow" }), new Date().toLocaleTimeString());
  conNode(sep); showPanel(debug ? "debug" : "console"); renderDebug();
  S.stats.runs++; bumpDay();
  let r;
  const record = debug && !S.live, inputs = [], seed = Math.floor(Math.random() * 1e9);
  let skip = 0;
  try {
    for (;;) {
      r = await Py.call("run", { files, entry, debug: debug && S.live, record, bps: debug ? allBps() : [], inputs: S.live ? [] : inputs, seed: S.live ? null : seed, skip });
      if (!r.res.need_input) break;
      // Modo sin SharedArrayBuffer: pedir el dato y repetir la ejecución de forma determinista
      skip = r.outTotal;
      const v = await new Promise((res) => { S.replayWait = res; Py.waiting = "input"; askInput(r.res.prompt); });
      if (v === null) { r = { res: { ok: false, time: 0, vars: [], error: { type: "KeyboardInterrupt", msg: "", text: "KeyboardInterrupt: entrada cancelada\n", frames: [], hint: HINT_STOP } }, files: {} }; break; }
      inputs.push(v);
    }
  } catch (e) {
    S.running = false; S.debugging = false; updButtons(); renderDebug();
    conNode(h("div", { class: "end bad" }, h("b", {}, "✖ "), e.message)); return null;
  }
  S.running = false; S.debugging = false; S.pause = null; updButtons(); resetInputRow();
  const res = r.res;
  if (res.error) {
    S.lastError = res.error; S.stats.errors++; conError(res.error);
    const fr = res.error.frames.at(-1);
    if (fr && merge) { gotoLine(fr.file, fr.line); markLine(fr.file, fr.line, "cm-errLine"); S.errMark = true; }
  }
  conNode(h("div", { class: "end " + (res.ok ? "ok" : "bad") }, h("b", {}, res.ok ? "✔ Finalizado" : "✖ Terminado con error"), ` · ${fmtTime(res.time)}`));
  S.vars = res.vars; renderVars(); renderProblems(); renderDebug(); saveStats();
  if (merge) mergeFiles(r.files);
  if (res.trace && res.trace.length) startTrace(res.trace);
  if (after) after(res);
  return res;
}
const HINT_STOP = "Ejecución detenida por el usuario.";
// Depurador por grabación (cuando no hay SharedArrayBuffer): se recorre la ejecución ya grabada.
function startTrace(trace) {
  S.trace = trace; S.debugging = true;
  const bps = allBps(), hit = trace.findIndex((t) => bps.some((b) => b.file === t.file && b.line === t.line));
  showTrace(bps.length ? (hit < 0 ? trace.length : hit) : 0);
}
function showTrace(i) {
  if (!S.trace || i >= S.trace.length) { S.trace = null; S.debugging = false; S.pause = null; markLine(null); renderDebug(); toast("Fin de la ejecución grabada"); return; }
  S.tIdx = Math.max(0, i); const st = S.trace[S.tIdx]; onPause(st);
}
function traceCmd(c) {
  const T = S.trace, i = S.tIdx, d = T[i].depth, bps = allBps();
  const find = (f) => { for (let k = i + 1; k < T.length; k++) if (f(T[k])) return k; return T.length; };
  if (c === "back") return showTrace(i - 1);
  if (c === "step") return showTrace(i + 1);
  if (c === "over") return showTrace(find((t) => t.depth <= d));
  if (c === "out") return showTrace(find((t) => t.depth < d));
  if (c === "continue") return showTrace(find((t) => bps.some((b) => b.file === t.file && b.line === t.line)));
  if (c === "stop") return showTrace(T.length);
}
const fmtTime = (s) => s < 1 ? (s * 1000).toFixed(1) + " ms" : s.toFixed(3) + " s";
function mergeFiles(snap) {
  let changed = false;
  for (const [k, v] of Object.entries(snap)) {
    if (S.proj.files[k] === v || k.includes("__pycache__")) continue;
    if (S.states.has(k)) { if (k.endsWith(".py")) continue; const st = S.states.get(k); const ns = st.update({ changes: { from: 0, to: st.doc.length, insert: v } }).state; S.states.set(k, ns); if (k === S.active) view.setState(ns); }
    S.proj.files[k] = v; changed = true;
  }
  if (changed) { saveNow(); if (S.view === "files") renderSide(); }
}
async function runProject() {
  if (!S.proj) return;
  if (S.running) { stopRun(); for (let t = 0; S.running && t < 100; t++) await new Promise((r) => setTimeout(r, 50)); if (S.running) return; } // RUN con un programa activo: lo detiene y vuelve a ejecutar
  saveNow(); execute({ files: projFiles(), entry: S.proj.entry });
}
function runCurrent() { if (!S.active) return; execute({ files: projFiles(), entry: S.active }); }
function debugProject() { if (!S.proj) return; saveNow(); execute({ files: projFiles(), entry: lessonFor(S.active) ? S.active : S.proj.entry, debug: true }); }
let stopT;
function stopRun() {
  if (S.trace) return traceCmd("stop");
  if (S.replayWait) { const f = S.replayWait; S.replayWait = null; Py.waiting = null; resetInputRow(); f(null); return; }
  if (!S.running) return;
  const wasWaiting = !!Py.waiting;
  Py.interrupt(); con("sys", "\n⏹ Deteniendo…\n");
  clearTimeout(stopT);
  stopT = setTimeout(() => { if (S.running) { con("sys", "El proceso no respondió: reiniciando intérprete.\n"); S.running = false; S.debugging = false; updButtons(); Py.restart("Detenido"); } }, S.sab || wasWaiting ? 1800 : 250);
}
function onPause(st) {
  S.pause = st; S.selFrame = 0;
  if (st.file in S.proj.files) { gotoLine(st.file, st.line); markLine(st.file, st.line, "cm-debugLine"); }
  showPanel("debug"); renderDebug();
}
function dbgCmd(c) { if (S.trace) { traceCmd(c); return true; } if (Py.waiting !== "pause") return false; markLine(null); S.pause = null; Py.reply(c); renderDebug(); return true; }

// ---------------- Paneles ----------------
function showPanel(p) {
  document.querySelectorAll("#panelTabs [data-p]").forEach((b) => b.classList.toggle("on", b.dataset.p === p));
  document.querySelectorAll(".pbody").forEach((b) => b.classList.toggle("on", b.id === "p" + p[0].toUpperCase() + p.slice(1)));
}
function varTable(vars, onclick) {
  if (!vars?.length) return h("div", { class: "empty" }, "Sin variables.");
  const tb = h("table", { class: "vt" }, h("tr", {}, h("th", {}, "Nombre"), h("th", {}, "Tipo"), h("th", {}, "Valor")));
  for (const v of vars) {
    const tr = h("tr", { class: "k-" + v.kind }, h("td", { class: "n" }, v.name), h("td", { class: "t" }, v.type + (v.len != null ? `[${v.len}]` : "")), h("td", { class: "v" }, v.repr));
    tr.onclick = () => onclick ? onclick(v) : infoBox(v.name, `<b>${esc(v.type)}</b><pre style="white-space:pre-wrap;word-break:break-all;font:12px var(--mono)">${esc(v.repr)}</pre>`);
    tb.append(tr);
  }
  return tb;
}
function renderVars() {
  const el = $("#pVars"); el.innerHTML = "";
  const all = S.vars || [], [data, defs] = [all.filter((v) => v.kind === "value"), all.filter((v) => v.kind !== "value")];
  el.append(h("div", { class: "sec" }, "Variables globales (última ejecución / consola)"), varTable(data));
  if (defs.length) el.append(h("div", { class: "sec" }, "Funciones, clases y módulos"), varTable(defs));
}
function renderProblems() {
  const el = $("#pProblems"); el.innerHTML = ""; let n = 0;
  for (const [f, errs] of Object.entries(S.diags)) for (const e of errs) { n++; el.append(h("div", { class: "row", onclick: () => gotoLine(f, e.line) }, h("span", { style: "color:var(--err)" }, "⛔"), h("span", { class: "nm" }, e.msg), h("span", { class: "mt" }, `${f}:${e.line}`))); }
  if (S.lastError) { n++; const fr = S.lastError.frames.at(-1); el.append(h("div", { class: "row", onclick: () => fr && gotoLine(fr.file, fr.line) }, h("span", {}, "🔥"), h("span", { class: "nm" }, `${S.lastError.type}: ${S.lastError.msg}`), h("span", { class: "mt" }, fr ? `${fr.file}:${fr.line}` : "")));
    if (S.lastError.hint) el.append(h("div", { class: "pad", style: "color:var(--warn);font-size:12px" }, "💡 " + S.lastError.hint)); }
  if (!n) el.append(h("div", { class: "empty" }, "✔ Sin problemas detectados."));
  $("#probCount").textContent = n ? n : "";
}
function renderDebug() {
  const el = $("#pDebug"); el.innerHTML = ""; const p = S.pause, on = !!p;
  const B = (txt, c, cls, title) => h("button", { class: cls || "", title, disabled: !on && c !== "start", onclick: () => c === "start" ? debugProject() : c === "stop" ? stopRun() : dbgCmd(c) }, txt);
  el.append(h("div", { class: "dbgbar" },
    S.debugging ? null : B("🐞 Iniciar", "start", "c"),
    S.trace ? B("◀ Atrás", "back", "", "Paso anterior") : null, B("▶ Continuar", "continue", "c", "F5"), B("↷ Step over", "over", "", "F10"), B("↓ Step into", "step", "", "F11"), B("↑ Step out", "out"),
    h("button", { class: "s", disabled: !S.running && !S.trace, onclick: stopRun }, "■ Parar")));
  if (S.trace && p) el.append(h("div", { class: "empty", style: "padding:6px 10px" }, `Modo grabación · paso ${S.tIdx + 1} de ${S.trace.length}`));
  if (!S.debugging && !S.lastError) {
    el.append(h("div", { class: "empty", html: "Toca el margen izquierdo del editor (junto al número de línea) para poner <b style='color:var(--err)'>●</b> breakpoints. Pulsa 🐞 DEBUG para ejecutar paso a paso. Sin breakpoints, se detiene en la primera línea." }));
    return;
  }
  if (S.debugging && !p) { el.append(h("div", { class: "empty" }, "Ejecutando… (esperando breakpoint o input)")); return; }
  if (!p && S.lastError) {
    el.append(h("div", { class: "where", style: "color:var(--err)" }, `🔥 ${S.lastError.type}: ${S.lastError.msg}`));
    if (S.lastError.frames.length) { el.append(h("div", { class: "sec" }, "Pila de llamadas (excepción)")); const st = h("div", { class: "stack" }); for (const f of [...S.lastError.frames].reverse()) st.append(h("div", { class: "row", onclick: () => gotoLine(f.file, f.line) }, h("span", { class: "nm" }, f.name), h("span", { class: "mt" }, `${f.file}:${f.line}`))); el.append(st); }
    if (S.lastError.locals) el.append(h("div", { class: "sec" }, `Variables locales en ${S.lastError.where} (post-mortem)`), varTable(S.lastError.locals));
    return;
  }
  el.append(h("div", { class: "where" }, `⏸ Pausado en ${p.file}:${p.line}`));
  el.append(h("div", { class: "sec" }, "Pila de llamadas"));
  const st = h("div", { class: "stack" });
  p.stack.forEach((f, i) => st.append(h("div", { class: "row" + (i === S.selFrame ? " on" : ""), onclick: () => { S.selFrame = i; gotoLine(f.file, f.line); renderDebug(); } }, h("span", { class: "nm" }, (i === 0 ? "➤ " : "  ") + f.name), h("span", { class: "mt" }, `${f.file}:${f.line}`))));
  el.append(st);
  const fr = p.stack[S.selFrame] || p.stack[0];
  el.append(h("div", { class: "sec" }, `Variables locales — ${fr?.name || ""}`), varTable(fr?.locals));
  const inp = h("input", { placeholder: "Inspeccionar expresión (ej. len(lista))", style: "flex:1;font-size:16px", autocapitalize: "off", autocorrect: "off" });
  if (S.trace) return;
  const go = () => { if (inp.value.trim() && Py.waiting === "pause") { S.lastEval = inp.value; Py.reply("eval:" + inp.value); } };
  inp.onkeydown = (e) => { if (e.key === "Enter") go(); };
  el.append(h("div", { class: "sec" }, "Inspección de valores"), h("div", { class: "btnrow" }, inp, h("button", { class: "btn", onclick: go }, "Evaluar")));
  if (p.eval) el.append(h("div", { class: "pad", style: "font:12px var(--mono)" }, h("span", { style: "color:var(--dim)" }, p.eval.expr + " → "), h("span", { style: "color:#a5d6ff;word-break:break-all" }, p.eval.result)));
  if (S.lastEval) inp.value = S.lastEval;
}

// ---------------- Panel lateral ----------------
const isNarrow = () => innerWidth < 900;
function closeSide() { document.body.classList.remove("side"); document.querySelectorAll("#activity button").forEach((b) => b.classList.remove("on")); S.view = null; }
function openView(v) {
  if (S.view === v && document.body.classList.contains("side")) return closeSide();
  S.view = v; document.body.classList.add("side");
  document.querySelectorAll("#activity button").forEach((b) => b.classList.toggle("on", b.dataset.view === v));
  renderSide();
}
function sideHead(title, actions = []) { $("#sideTitle").textContent = title; const a = $("#sideActions"); a.innerHTML = ""; for (const [txt, fn, tip] of actions) a.append(h("button", { class: "ib", title: tip, onclick: fn }, txt)); }
function renderSide() {
  const b = $("#sideBody"); b.innerHTML = ""; b.scrollTop = 0;
  if (!S.view) return;
  ({ files: renderFiles, search: renderSearch, learn: renderLearn, pkg: renderPkg, projects: renderProjects, tools: renderTools, settings: renderSettings })[S.view](b);
}
function renderFiles(b) {
  sideHead(S.proj ? S.proj.name : "Explorador", [["＋", () => fileAction("new", ""), "Nuevo archivo"], ["📁", () => fileAction("newdir", ""), "Nueva carpeta"], ["💾", () => saveNow().then(() => toast("Proyecto guardado")), "Guardar"]]);
  if (!S.proj) return;
  S.collapsed = S.collapsed || new Set();
  const tree = {};
  for (const p of Object.keys(S.proj.files).sort()) { let n = tree; const parts = p.split("/"); parts.forEach((x, i) => { if (i === parts.length - 1) { if (x !== ".keep") n[x] = p; } else n = n[x] = typeof n[x] === "object" ? n[x] : {}; }); }
  const walk = (node, pre, depth) => {
    const ents = Object.entries(node).sort(([a, x], [b2, y]) => (typeof y === "object") - (typeof x === "object") || a.localeCompare(b2));
    for (const [name, v] of ents) {
      const isDir = typeof v === "object", path = isDir ? pre + name : v, col = S.collapsed.has(path);
      const row = h("div", { class: "row" + (path === S.active ? " on" : "") + (path === S.proj.entry ? " entry" : ""), style: `padding-left:${10 + depth * 14}px` },
        h("span", {}, isDir ? (col ? "▸ 📁" : "▾ 📂") : name.endsWith(".py") ? "🐍" : "📄"), h("span", { class: "nm" }, name),
        h("button", { class: "ib more", onclick: (e) => { e.stopPropagation(); fileMenu(path, isDir); } }, "⋯"));
      row.onclick = () => { if (isDir) { col ? S.collapsed.delete(path) : S.collapsed.add(path); renderSide(); } else openFile(path); };
      let lp; row.addEventListener("touchstart", () => { lp = setTimeout(() => fileMenu(path, isDir), 550); }, { passive: true });
      row.addEventListener("touchend", () => clearTimeout(lp)); row.addEventListener("touchmove", () => clearTimeout(lp));
      b.append(row);
      if (isDir && !col) walk(v, path + "/", depth + 1);
    }
  };
  walk(tree, "", 0);
  // Proyectos guardados como carpetas: un toque y se abren
  DB.all().then((ps) => {
    ps = ps.filter((p) => !p.scratch && !p.meta && p.id !== S.proj?.id).sort((a, c) => c.updated - a.updated);
    if (!ps.length || S.view !== "files") return;
    const box = h("div"); box.append(h("div", { class: "sec" }, "Mis proyectos guardados"));
    for (const p of ps) box.append(h("div", { class: "row", onclick: async () => { await openProject(p.id); if (isNarrow()) closeSide(); } }, h("span", {}, "📁"), h("span", { class: "nm" }, p.name), h("span", { class: "mt" }, `${Object.keys(p.files).filter((f) => !f.endsWith(".keep")).length} arch.`)));
    const anchor = b.querySelector(".sec"); anchor ? b.insertBefore(box, anchor) : b.append(box);
  }).catch(() => {});
  const outl = S.active?.endsWith(".py") && S.ready && !S.running;
  if (outl) Py.call("outline", { src: view.state.doc.toString() }).then((items) => {
    if (!items.length || S.view !== "files") return;
    b.append(h("div", { class: "sec" }, "Esquema — " + S.active));
    for (const it of items) b.append(h("div", { class: "row", onclick: () => gotoLine(S.active, it.line) }, h("span", { style: `color:${it.kind === "class" ? "#ffa657" : "#d2a8ff"}` }, it.kind === "class" ? "◆" : "ƒ"), h("span", { class: "nm" }, it.name), h("span", { class: "mt" }, ":" + it.line)));
  }).catch(() => {});
}
function fileMenu(path, isDir) {
  const items = isDir
    ? [["📄 Nuevo archivo aquí", "new"], ["📁 Nueva carpeta aquí", "newdir"], ["✏️ Renombrar", "rename"], ["↪ Mover", "move"], ["🗑 Eliminar", "del"]]
    : [["📂 Abrir", "open"], ["▶ Ejecutar este archivo", "run"], ["⭐ Marcar como principal", "entry"], ["✏️ Renombrar", "rename"], ["⧉ Duplicar", "dup"], ["↪ Mover", "move"], ["🗑 Eliminar", "del"]];
  menu(path, items, (k) => k === "open" ? openFile(path) : k === "run" ? execute({ files: projFiles(), entry: path }) : fileAction(k, path));
}
function renderSearch(b) {
  sideHead("Buscar en archivos");
  const q = h("input", { placeholder: "Texto a buscar…", style: "width:100%", autocapitalize: "off", autocorrect: "off", value: S.searchQ || "" });
  const fileQ = h("input", { placeholder: "Filtrar archivos por nombre…", style: "width:100%;margin-top:6px", autocapitalize: "off", value: S.fileQ || "" });
  const res = h("div");
  const go = () => {
    S.searchQ = q.value; S.fileQ = fileQ.value; res.innerHTML = ""; if (!S.proj) return; syncActive();
    const needle = q.value, fq = fileQ.value.toLowerCase(); let n = 0;
    for (const [p, txt] of Object.entries(S.proj.files)) {
      if (p.endsWith(".keep") || (fq && !p.toLowerCase().includes(fq))) continue;
      if (!needle) { res.append(h("div", { class: "row", onclick: () => openFile(p) }, "📄 ", h("span", { class: "nm" }, p))); continue; }
      txt.split("\n").forEach((line, i) => {
        const k = line.toLowerCase().indexOf(needle.toLowerCase()); if (k < 0 || n > 300) return; n++;
        res.append(h("div", { class: "row", onclick: () => gotoLine(p, i + 1) }, h("span", { class: "nm", html: esc(line.trim().slice(0, 80)).replace(new RegExp(esc(needle).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), (m) => `<mark>${m}</mark>`) }), h("span", { class: "mt" }, `${p}:${i + 1}`)));
      });
    }
    if (needle && !n) res.append(h("div", { class: "empty" }, "Sin resultados."));
  };
  q.oninput = go; fileQ.oninput = go;
  b.append(h("div", { class: "pad" }, q, fileQ), res); go();
}
function renderProjects(b) {
  sideHead("Proyectos", [["＋", newProjectDialog, "Nuevo proyecto"], ["⇪", () => $("#fileIn").click(), "Importar ZIP"]]);
  DB.all().then((ps) => {
    ps = ps.filter((p) => !p.scratch && !p.meta); ps.sort((a, c) => c.updated - a.updated);
    const rec = LS.get("lastScratch");
    if (rec) b.append(h("div", { class: "row", onclick: async () => { if (!(await confirmBox("¿Abrir el último borrador sin guardar? Reemplaza el borrador actual."))) return; await DB.put(emptyScratch(rec)); await openProject(SCRATCH); localStorage.removeItem("stanley.lastScratch"); if (isNarrow()) closeSide(); } }, h("span", {}, "♻"), h("span", { class: "nm" }, "Recuperar último borrador sin guardar")));
    if (!ps.length) b.append(h("div", { class: "empty" }, "Aún no hay proyectos guardados. Usa 💾 Guardar en el editor."));
    for (const p of ps) {
      const n = Object.keys(p.files).filter((f) => !f.endsWith(".keep")).length;
      b.append(h("div", { class: "row" + (p.id === S.proj?.id ? " on" : ""), onclick: () => { openProject(p.id); if (isNarrow()) closeSide(); } },
        h("span", {}, "🗂"), h("span", { class: "nm" }, p.name), h("span", { class: "mt" }, `${n} arch. · ${new Date(p.updated).toLocaleDateString()}`),
        h("button", { class: "ib more", onclick: (e) => { e.stopPropagation(); projMenu(p); } }, "⋯")));
    }
    b.append(h("div", { class: "btnrow" }, h("button", { class: "btn pri", onclick: newProjectDialog }, "＋ Nuevo proyecto"), h("button", { class: "btn", onclick: () => $("#fileIn").click() }, "⇪ Importar ZIP")));
  });
}
function projMenu(p) {
  menu(p.name, [["📂 Abrir", "open"], ["✏️ Renombrar", "ren"], ["⧉ Duplicar", "dup"], ["⇩ Exportar ZIP", "zip"], ["🗑 Eliminar", "del"]], async (k) => {
    if (k === "open") return openProject(p.id);
    if (k === "zip") return exportZip(p);
    if (k === "ren") { const n = await ask("Nuevo nombre", p.name); if (!n) return; p.name = n; await DB.put(p); if (S.proj?.id === p.id) { S.proj.name = n; $("#projName").textContent = n; } }
    if (k === "dup") { const c = { ...structuredClone(p), id: uid(), name: p.name + " (copia)", updated: Date.now() }; await DB.put(c); }
    if (k === "del") { if (!(await confirmBox(`¿Eliminar el proyecto "${p.name}"? No se puede deshacer.`))) return; await DB.del(p.id); if (S.proj?.id === p.id) { S.proj = null; const rest = await DB.all(); rest.length ? await openProject(rest[0].id) : await createProject("Mi proyecto"); } }
    renderSide();
  });
}
async function newProjectDialog() {
  const sel = h("select", {}, Object.entries(TEMPLATES).map(([k, v]) => h("option", { value: k }, v.name)));
  const name = h("input", { value: "Proyecto " + (new Date().toLocaleDateString()), autocapitalize: "off" });
  const ok = await modal("Nuevo proyecto", [h("div", { class: "sec", style: "padding:0 0 4px" }, "Nombre"), name, h("div", { class: "sec", style: "padding:10px 0 4px" }, "Plantilla"), sel], ["Cancelar", "Crear"]);
  if (ok !== 1 || !name.value.trim()) return;
  await createProject(name.value.trim(), sel.value); renderSide(); if (isNarrow()) closeSide();
}
async function exportZip(p) {
  if (!S.ready) return toast("Python cargando…");
  if (S.running) return toast("Espera a que termine la ejecución");
  if (p.id === S.proj?.id) await saveNow();
  const bytes = await Py.call("exportZip", { files: p.files, name: p.name.replace(/[^\w\-]+/g, "_") });
  const blob = new Blob([bytes], { type: "application/zip" }), fname = p.name.replace(/[^\w\-]+/g, "_") + ".zip";
  const file = new File([blob], fname, { type: "application/zip" });
  if (navigator.canShare?.({ files: [file] })) { try { await navigator.share({ files: [file], title: p.name }); return; } catch (e) { if (e.name === "AbortError") return; } }
  const a = h("a", { href: URL.createObjectURL(blob), download: fname }); document.body.append(a); a.click(); a.remove();
  toast("ZIP exportado: " + fname);
}
async function importZip(file) {
  if (!S.ready || S.running) return toast("Python no disponible ahora");
  const buf = new Uint8Array(await file.arrayBuffer());
  try {
    const r = await Py.call("importZip", { bytes: buf });
    const entry = r.files["main.py"] != null ? "main.py" : Object.keys(r.files).find((f) => f.endsWith(".py")) || "main.py";
    const p = { id: uid(), name: r.name, files: r.files, entry, open: [entry], active: entry, created: Date.now(), updated: Date.now(), bps: {} };
    await DB.put(p); await openProject(p.id); toast(`Importado: ${Object.keys(r.files).length} archivos`);
  } catch (e) { toast("ZIP no válido: " + e.message); }
}

// ---------------- Aprendizaje ----------------
function lessonFor(path) { const m = path && path.match(/^tema_(\d+)\/(ejercicio_\d+|reto)\.py$/); if (!m) return null; const L = LESSONS[+m[1] - 1]; if (!L) return null; const ex = m[2] === "reto" ? L.challenge : L.exercises[+m[2].split("_")[1] - 1]; return ex ? { L, ex, key: `${L.id}:${m[2]}` } : null; }
function updLessonButtons() { const l = S.proj?.learning && lessonFor(S.active); $("#btnCheck").hidden = !l; $("#btnHint").hidden = !l?.ex.hint; }
function lessonProgress(L) { const keys = [...L.exercises.map((_, i) => `${L.id}:ejercicio_${i + 1}`), `${L.id}:reto`]; return keys.filter((k) => S.stats.done[k]).length / keys.length; }
async function learningProject() {
  const all = await DB.all(); let p = all.find((x) => x.learning);
  if (!p) { p = { id: uid(), name: "📚 Aprendizaje", learning: true, files: { "README.txt": "Aquí se guardan tus ejercicios. Usa ✔ Comprobar para verificarlos.\n" }, entry: "README.txt", open: [], created: Date.now(), updated: Date.now(), bps: {} }; await DB.put(p); }
  if (S.proj?.id !== p.id) await openProject(p.id);
  return S.proj;
}
async function practice(L, kind, i) {
  await learningProject();
  const n = String(L.n).padStart(2, "0"), path = `tema_${n}/${kind === "reto" ? "reto" : "ejercicio_" + (i + 1)}.py`;
  const ex = kind === "reto" ? L.challenge : L.exercises[i];
  if (!(path in S.proj.files)) S.proj.files[path] = `# ${L.title} — ${kind === "reto" ? "RETO" : "Ejercicio " + (i + 1)}\n# ${ex.q.replace(/\n/g, "\n# ")}\n\n${ex.starter || ""}`;
  S.proj.entry = path; openFile(path); closeSide(); await saveNow();
}
async function checkExercise() {
  const l = lessonFor(S.active); if (!l) return;
  await saveNow();
  const pre = `import runpy, io, contextlib, builtins, sys, os\nsys.path.insert(0, os.path.dirname(os.path.abspath(${JSON.stringify(S.active)})))\n_inputs = ${JSON.stringify(l.ex.inputs || [])}\nif _inputs:\n    builtins.input = lambda p='': (print(p, end=''), _inputs.pop(0))[1]\n_buf = io.StringIO()\nwith contextlib.redirect_stdout(_buf):\n    _g = runpy.run_path(${JSON.stringify(S.active)}, run_name='__main__')\nglobals().update({k: v for k, v in _g.items() if not k.startswith('__')})\nSALIDA = _buf.getvalue()\nprint(SALIDA, end='')\nprint('\\n--- comprobando ---')\n`;
  const files = { ...projFiles(), "__comprobar__.py": pre + l.ex.test + "\nprint('✅ ¡Correcto! Ejercicio superado.')\n" };
  execute({ files, entry: "__comprobar__.py", label: "Comprobar " + S.active, merge: false, after: (res) => {
    if (res.ok) { S.stats.done[l.key] = Date.now(); saveStats(); toast("✅ ¡Correcto!"); }
    else if (res.error?.type === "AssertionError") { $("#out").lastChild?.previousSibling && 0; toast("❌ Aún no: revisa el mensaje de la consola"); }
  } });
}
function md(s) { return esc(s).replace(/```([\s\S]*?)```/g, (m, c) => `<pre>${c.replace(/^\n/, "")}</pre>`).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/\n\n/g, "<br><br>"); }
function renderLearn(b) {
  if (S.lesson != null) return renderLesson(b, LESSONS[S.lesson]);
  sideHead("Aprender Python");
  const total = LESSONS.reduce((a, L) => a + L.exercises.length + 1, 0), done = Object.keys(S.stats.done).length;
  const days = Object.keys(S.stats.days).sort(); let streak = 0; for (let d = new Date(); ; d.setDate(d.getDate() - 1)) { if (S.stats.days[d.toISOString().slice(0, 10)]) streak++; else if (streak || d.toDateString() !== new Date().toDateString()) break; }
  b.append(h("div", { class: "stat" }, h("div", {}, h("b", {}, `${done}/${total}`), h("span", {}, "ejercicios")), h("div", {}, h("b", {}, Object.keys(S.stats.lessons).length + "/40"), h("span", {}, "temas vistos")), h("div", {}, h("b", {}, streak + "🔥"), h("span", {}, "días seguidos"))),
    h("div", { class: "pad" }, h("div", { class: "prog" }, h("i", { style: `width:${(done / total) * 100}%` }))));
  for (const [sec, ids] of SECTIONS) {
    b.append(h("div", { class: "sec" }, sec));
    for (const i of ids) { const L = LESSONS[i], pr = lessonProgress(L);
      b.append(h("div", { class: "row", onclick: () => { S.lesson = i; S.stats.lessons[L.id] = 1; saveStats(); renderSide(); } }, h("span", { class: "mt", style: "width:22px" }, L.n), h("span", { class: "nm" }, L.title), h("span", { class: "mt" }, pr === 1 ? "✅" : pr ? Math.round(pr * 100) + "%" : ""))); }
  }
}
function renderLesson(b, L) {
  sideHead(`Tema ${L.n}`, [["‹", () => { S.lesson = L.n - 2 >= 0 ? L.n - 2 : null; renderSide(); }, "Anterior"], ["☰", () => { S.lesson = null; renderSide(); }, "Índice"], ["›", () => { S.lesson = L.n < 40 ? L.n : null; renderSide(); }, "Siguiente"]]);
  const d = h("div", { class: "lesson" }, h("h2", {}, `${L.n}. ${L.title}`), h("div", { html: md(L.text) }));
  d.append(h("h4", {}, "Ejemplo ejecutable"), h("pre", {}, L.example), h("div", { class: "btnrow", style: "padding:0" },
    h("button", { class: "btn ok", onclick: () => { execute({ files: { "ejemplo.py": L.example }, entry: "ejemplo.py", label: `Ejemplo tema ${L.n}`, merge: false }); if (isNarrow()) closeSide(); } }, "▶ Ejecutar ejemplo"),
    h("button", { class: "btn", onclick: async () => { await learningProject(); const p = `tema_${String(L.n).padStart(2, "0")}/ejemplo.py`; S.proj.files[p] = L.example; openFile(p); closeSide(); saveNow(); } }, "Abrir en el editor")));
  d.append(h("h4", {}, "Ejercicios progresivos"));
  L.exercises.forEach((ex, i) => d.append(exBox(`Ejercicio ${i + 1}`, ex, `${L.id}:ejercicio_${i + 1}`, () => practice(L, "ej", i))));
  d.append(h("h4", {}, "🏆 Reto práctico"), exBox("Reto", L.challenge, `${L.id}:reto`, () => practice(L, "reto")));
  b.append(d);
}
const exBox = (title, ex, key, go) => h("div", { class: "ex" + (S.stats.done[key] ? " done" : "") }, h("div", { class: "et" }, title), h("p", { html: md(ex.q) }), h("button", { class: "btn pri", onclick: go }, S.stats.done[key] ? "Revisar" : "Practicar ✍️"));

// ---------------- Paquetes ----------------
async function renderPkg(b) {
  sideHead("Paquetes y módulos");
  if (!S.ready) { b.append(h("div", { class: "empty" }, "Python se está cargando…")); return; }
  if (S.running) { b.append(h("div", { class: "empty" }, "Espera a que termine la ejecución.")); return; }
  const [inst, avail, std, unsup] = await Promise.all([Py.call("installed"), S.availCache || Py.call("available"), S.stdCache || Py.call("stdlib"), Py.call("unsupported")]);
  S.availCache = avail; S.stdCache = std;
  const q = h("input", { placeholder: "Buscar o nombre de paquete PyPI…", style: "width:100%", autocapitalize: "off", autocorrect: "off" });
  const list = h("div"), instNames = new Set(inst.map(([n]) => n.toLowerCase()));
  const install = async (name) => {
    if (!navigator.onLine) return toast("Sin conexión: instala cuando tengas internet");
    if (S.running) return; con("sys", `[PKG] Instalando ${name}…\n`); showPanel("console");
    try { await Py.call("install", { name }); if (!S.pkgs.includes(name)) { S.pkgs.push(name); LS.set("pkgs", S.pkgs); } con("sys", `[PKG] ✔ ${name} instalado (disponible offline)\n`); toast("✔ " + name + " instalado"); }
    catch (e) { con("err", `[PKG] ✖ ${name}: ${e.message.split("\n").slice(-3).join(" ")}\n`); toast("No compatible: " + name); }
    renderSide();
  };
  const draw = () => {
    list.innerHTML = ""; const s = q.value.trim().toLowerCase();
    list.append(h("div", { class: "sec" }, "Instalados"));
    inst.filter(([n]) => !s || n.toLowerCase().includes(s)).forEach(([n, v]) => list.append(h("div", { class: "row" }, h("span", {}, "✅"), h("span", { class: "nm" }, n), h("span", { class: "mt" }, v),
      S.pkgs.includes(n) ? h("button", { class: "ib", title: "Quitar de la carga automática", onclick: () => { S.pkgs = S.pkgs.filter((x) => x !== n); LS.set("pkgs", S.pkgs); toast("Se quitará al reiniciar"); draw(); } }, "✕") : null)));
    if (s) {
      list.append(h("div", { class: "btnrow" }, h("button", { class: "btn pri", onclick: () => install(q.value.trim()) }, `⇩ Instalar "${q.value.trim()}" (PyPI)`)));
      const u = Object.entries(unsup).filter(([k]) => k.includes(s));
      for (const [k, v] of u) list.append(h("div", { class: "row", style: "white-space:normal" }, h("span", {}, "⚠️"), h("span", { class: "nm", style: "white-space:normal" }, h("b", {}, k + ": "), v)));
    }
    list.append(h("div", { class: "sec" }, `Paquetes compilados para iOS/WASM (${avail.length})`));
    avail.filter((p) => !s || p.name.includes(s)).slice(0, s ? 100 : 40).forEach((p) => list.append(h("div", { class: "row", onclick: () => infoBox(p.name, `Versión ${esc(p.version)}<br>Importa: <code>${esc(p.imports.join(", "))}</code><br>Dependencias: ${esc(p.depends.join(", ") || "ninguna")}`) },
      h("span", {}, instNames.has(p.name) ? "✅" : "📦"), h("span", { class: "nm" }, p.name), h("span", { class: "mt" }, p.version), instNames.has(p.name) ? null : h("button", { class: "ib", onclick: (e) => { e.stopPropagation(); install(p.name); } }, "⇩"))));
    list.append(h("div", { class: "sec" }, `Biblioteca estándar (${std.length}) — siempre offline`));
    std.filter((m) => !s || m.includes(s)).slice(0, s ? 200 : 0).forEach((m) => list.append(h("div", { class: "row" }, h("span", {}, unsup[m] ? "⚠️" : "🐍"), h("span", { class: "nm" }, m), unsup[m] ? h("span", { class: "mt", style: "white-space:normal" }, unsup[m]) : null)));
    if (!s) list.append(h("div", { class: "empty" }, "Escribe para buscar entre los módulos de la biblioteca estándar."));
  };
  q.oninput = draw;
  b.append(h("div", { class: "pad" }, q), h("div", { class: "pad", style: "font-size:12px;color:var(--dim);padding-top:0", html: "Funcionan: biblioteca estándar, paquetes <b>Python puro</b> de PyPI y los paquetes compilados de la lista (numpy, pandas, matplotlib…). No funcionan paquetes con código C no compilado para WebAssembly. Instalar requiere internet una vez; después quedan en caché offline." }), list);
  draw();
}

// ---------------- Herramientas / ajustes ----------------
function renderTools(b) {
  sideHead("Herramientas");
  const T = (icon, name, desc, fn) => b.append(h("div", { class: "row", style: "white-space:normal;min-height:48px", onclick: fn }, h("span", { style: "font-size:20px" }, icon), h("span", { class: "nm", style: "white-space:normal" }, h("b", {}, name), h("br"), h("span", { class: "mt" }, desc))));
  T("🧮", "Calculadora / REPL", "Consola Python interactiva con historial", () => { showPanel("console"); $("#inp").focus(); closeSide(); });
  T("📊", "Explorador de variables", "Variables de la última ejecución", () => { showPanel("vars"); closeSide(); });
  T("⛔", "Panel de errores", "Errores de sintaxis y excepciones", () => { showPanel("problems"); closeSide(); });
  T("▶", "Ejecutar archivo actual", "Ejecuta la pestaña abierta en vez del principal", () => { runCurrent(); closeSide(); });
  T("🧪", "Ejecutar tests (unittest)", "Descubre y ejecuta test_*.py del proyecto", () => { execute({ files: { ...projFiles(), "__tests__.py": "import unittest, sys\nsuite = unittest.defaultTestLoader.discover('.', pattern='test*.py')\nr = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)\nprint('\\nOK' if r.wasSuccessful() else '\\nFALLOS: %d' % (len(r.failures)+len(r.errors)))\n" }, entry: "__tests__.py", label: "Tests", merge: false }); closeSide(); });
  T("🗂", "Plantillas de proyecto", "Crear proyecto desde plantilla", newProjectDialog);
  T("⇩", "Exportar proyecto ZIP", "Compartir o guardar en Archivos", () => exportZip(S.proj));
  T("⇪", "Importar proyecto ZIP", "Desde Archivos / iCloud", () => $("#fileIn").click());
  T("⊞", "Plegar / desplegar todo", "Bloques de código del archivo actual", () => { S.folded = !S.folded; (S.folded ? foldAll : unfoldAll)(view); });
  T("⧉", "Selección múltiple", "Seleccionar siguiente coincidencia (Cmd+D)", () => { selectNextOccurrence(view); view.focus(); });
  const st = S.stats; const errRate = st.runs ? Math.round((st.errors / st.runs) * 100) : 0;
  b.append(h("div", { class: "sec" }, "Estadísticas de aprendizaje"), h("div", { class: "stat" },
    h("div", {}, h("b", {}, st.runs), h("span", {}, "ejecuciones")), h("div", {}, h("b", {}, errRate + "%"), h("span", {}, "con error")),
    h("div", {}, h("b", {}, Object.keys(st.days).length), h("span", {}, "días activos"))));
  const days = Object.entries(st.days).sort().slice(-14);
  if (days.length) b.append(h("div", { class: "pad", style: "display:flex;gap:3px;align-items:flex-end;height:70px" }, days.map(([d, n]) => h("div", { title: d + ": " + n, style: `flex:1;background:var(--acc2);border-radius:2px;height:${Math.min(100, 10 + n * 6)}%` }))));
}
function renderSettings(b) {
  sideHead("Ajustes");
  const s = S.settings;
  const tog = (k, label, fn) => b.append(h("label", { class: "row" }, h("span", { class: "nm" }, label), h("input", { type: "checkbox", checked: s[k], onchange: (e) => { s[k] = e.target.checked; saveSettings(); fn?.(); } })));
  b.append(h("div", { class: "sec" }, "Editor"));
  b.append(h("div", { class: "row" }, h("span", { class: "nm" }, "Tamaño de fuente: " + s.fs + "px"), h("input", { type: "range", min: 10, max: 24, value: s.fs, oninput: (e) => { setFont(+e.target.value); b.querySelector(".nm").textContent = "Tamaño de fuente: " + s.fs + "px"; } })));
  tog("wrap", "Ajuste de línea (sin desplazamiento horizontal)", applyWrap);
  tog("jedi", "Autocompletado inteligente (jedi)");
  tog("sig", "Ayuda de parámetros de funciones");
  tog("keys", "Barra de símbolos al escribir");
  tog("keysAlways", "Barra de símbolos siempre visible", () => document.body.classList.toggle("keysAlways", s.keysAlways));
  b.append(h("div", { class: "sec" }, "Intérprete"), h("div", { class: "pad", style: "font-size:13px;color:var(--dim)", html:
    `Python ${S.pyVersion || "…"} (CPython en WebAssembly, ejecución 100% local)<br>input() interactivo: ${S.live ? "✔" : "✖"} (${S.mode || "…"}) · Depurador en vivo: ${S.live ? "✔" : "grabación"}<br>Modo offline: ${navigator.serviceWorker?.controller ? "✔ activo" : "⏳ preparando"}<br>Conexión: ${navigator.onLine ? "en línea" : "sin conexión"}` }));
  const est = h("div", { class: "pad", style: "font-size:13px;color:var(--dim)" });
  navigator.storage?.estimate?.().then((e) => { est.textContent = `Almacenamiento usado: ${(e.usage / 1048576).toFixed(1)} MB`; });
  b.append(est, h("div", { class: "btnrow" },
    h("button", { class: "btn", onclick: () => { navigator.storage?.persist?.().then((ok) => toast(ok ? "Almacenamiento persistente activado" : "El sistema decidirá la persistencia")); } }, "Proteger datos"),
    h("button", { class: "btn", onclick: () => Py.restart() }, "Reiniciar Python"),
    h("button", { class: "btn danger", onclick: async () => { if (await confirmBox("¿Borrar estadísticas e historial?")) { localStorage.removeItem("stanley.stats"); localStorage.removeItem("stanley.hist"); location.reload(); } } }, "Borrar estadísticas")));
  b.append(h("div", { class: "pad", style: "font-size:12px;color:var(--mut)", html: "<b>Atajos:</b> Cmd+Enter ejecutar · F5 depurar · F10/F11 pasos · Cmd+F buscar/reemplazar · Cmd+D selección múltiple · Cmd+/ comentar · Cmd+Z / Cmd+Shift+Z · Alt+clic/arrastrar: varios cursores" }));
}
function setFont(px) { S.settings.fs = Math.max(10, Math.min(24, px)); document.documentElement.style.setProperty("--fs", S.settings.fs + "px"); saveSettings(); view?.requestMeasure(); }

// ---------------- Firma de funciones (ayuda contextual) ----------------
async function sigHelp() {
  const old = $("#editorPane .sig"); old?.remove();
  if (!S.settings.sig || !view?.hasFocus || !S.ready || S.running || !S.settings.jedi || !S.active?.endsWith(".py")) return;
  const pos = view.state.selection.main.head, line = view.state.doc.lineAt(pos), before = line.text.slice(0, pos - line.from);
  let depth = 0; for (const c of before) depth += c === "(" ? 1 : c === ")" ? -1 : 0;
  if (depth <= 0) return;
  try {
    const r = await Py.call("signature", { src: view.state.doc.toString(), line: line.number, col: pos - line.from });
    if (r && view.hasFocus && view.state.selection.main.head === pos) { const el = h("div", { class: "sig" }, h("b", {}, r.sig.length > 90 ? r.sig.slice(0, 88) + "…" : r.sig)); $("#editorPane").append(el); setTimeout(() => el.remove(), 4000); }
  } catch {}
}

// ---------------- Modales ----------------
function modal(title, body, btns) {
  return new Promise((res) => {
    $("#mTitle").textContent = title; const mb = $("#mBody"); mb.innerHTML = ""; mb.append(...[body].flat());
    const bb = $("#mBtns"); bb.innerHTML = "";
    const close = (v) => { $("#modal").hidden = true; res(v); };
    btns.forEach((t2, i) => bb.append(h("button", { class: "btn" + (i === btns.length - 1 && btns.length > 1 ? " pri" : ""), onclick: () => close(i) }, t2)));
    $("#modal").hidden = false; $("#modal").onclick = (e) => { if (e.target.id === "modal") close(-1); };
    const inp = mb.querySelector("input"); if (inp) { inp.focus(); inp.select?.(); inp.onkeydown = (e) => { if (e.key === "Enter") close(btns.length - 1); }; }
  });
}
async function ask(title, def = "") { const i = h("input", { value: def, autocapitalize: "off", autocorrect: "off", spellcheck: "false" }); const r = await modal(title, i, ["Cancelar", "Aceptar"]); return r === 1 ? i.value : null; }
async function confirmBox(msg) { return (await modal(msg, [], ["Cancelar", "Confirmar"])) === 1; }
function infoBox(title, html) { modal(title, h("div", { html, style: "font-size:13px;max-height:50vh;overflow:auto" }), ["Cerrar"]); }
function menu(title, items, fn) {
  const box = h("div", { class: "menu" }); const p = modal(title, box, ["Cancelar"]);
  for (const [label, k] of items) box.append(h("div", { class: "row", onclick: () => { $("#modal").hidden = true; fn(k); } }, label));
  return p;
}
function renderWelcome() {
  const w = $("#welcome"); w.innerHTML = "";
  w.append(h("div", { class: "lesson" }, h("h2", {}, "STANLEY PYTHON IDE"), h("p", { style: "color:var(--dim)" }, "No hay archivos abiertos."),
    h("div", { class: "btnrow", style: "padding:0" }, h("button", { class: "btn pri", onclick: () => fileAction("new", "") }, "＋ Nuevo archivo"), h("button", { class: "btn", onclick: () => openView("files") }, "📁 Explorador"), h("button", { class: "btn", onclick: () => openView("learn") }, "🎓 Aprender"))));
}

// ---------------- Barra de símbolos para iPhone ----------------
function buildKeys() {
  const K = [["⇥", () => indentMore(view)], ["⇤", () => indentLess(view)], ["(", "("], [")", ")"], ["[", "["], ["]", "]"], ["{", "{"], ["}", "}"], [":", ":"], ["=", "="], ['"', '"'], ["'", "'"], ["#", () => toggleComment(view)],
    ["_", "_"], [".", "."], [",", ","], ["+", "+"], ["-", "-"], ["*", "*"], ["/", "/"], ["<", "<"], [">", ">"], ["←", () => cursorCharLeft(view)], ["→", () => cursorCharRight(view)], ["↶", () => undo(view)], ["↷", () => redo(view)],
    ["↑", () => cursorLineUp(view)], ["↓", () => cursorLineDown(view)], ["⌕", () => openSearchPanel(view)], ["⧉", () => selectNextOccurrence(view)], ["▶", runProject], ["■", stopRun], ["⌄", () => view.contentDOM.blur()]];
  const el = $("#keys");
  for (const [label, act] of K) {
    const b = h("button", { class: ({ "▶": "krun", "■": "kstop", "⌄": "kdown" })[label] || (typeof act === "function" ? "k2" : ""), title: ({ "▶": "Ejecutar", "■": "Detener", "⌄": "Bajar teclado" })[label] || null }, label === "⌄" ? "⌄ ⌨" : label);
    const fire = (e) => {
      e.preventDefault();
      if (typeof act === "function") return act();
      const tr = insertBracket(view.state, act);
      if (tr) view.dispatch(tr); else view.dispatch(view.state.replaceSelection(act), { scrollIntoView: true, userEvent: "input.type" });
    };
    b.addEventListener("touchstart", (e) => e.preventDefault(), { passive: false });
    b.addEventListener("touchend", fire, { passive: false });
    b.addEventListener("mousedown", fire);
    el.append(b);
  }
}

// ---------------- Disposición / viewport ----------------
// La app ocupa exactamente el área visible (encima del teclado). Con teclado abierto:
// editando código → editor a pantalla completa + barra de símbolos; escribiendo en consola → consola completa.
let maxH = { w: 0, h: 0 }, realKb = false;
// Teclado: si el sistema informa su tamaño (Safari/PWA) la app se ajusta al área visible.
// Dentro de un marco (artefacto) no se estima nada: el editor mantiene la línea activa en la mitad superior.
function fitViewport() {
  const vv = window.visualViewport, W = innerWidth, H = vv ? vv.height : innerHeight;
  if (maxH.w !== W) maxH = { w: W, h: 0 };
  maxH.h = Math.max(maxH.h, H);
  realKb = H < maxH.h * 0.78;
  const ae = document.activeElement;
  const inEditor = !!ae?.closest?.(".cm-editor"), inConsole = ae?.id === "inp" || (ae?.tagName === "INPUT" && !!ae.closest("#pDebug"));
  const root = document.documentElement.style;
  root.setProperty("--vh", H + "px"); root.setProperty("--vtop", (vv ? vv.offsetTop : 0) + "px");
  const kb = inEditor && realKb; // solo con teclado confirmado: nunca se ocultan RUN ni la consola por error
  document.body.classList.toggle("kb", kb);
  document.body.classList.toggle("kbkeys", kb && S.settings.keys);
  document.body.classList.toggle("conkb", inConsole && (realKb || (TOUCH && ae.id === "inp")));
  if (!inConsole && !inEditor) window.scrollTo(0, 0);
  if (view && inEditor) requestAnimationFrame(() => view.dispatch({ effects: EditorView.scrollIntoView(view.state.selection.main.head, { y: realKb ? "center" : "nearest" }) }));
  if (inConsole) requestAnimationFrame(() => { scr().scrollTop = scr().scrollHeight; ghost(); });
}
function initSplitter() {
  const sp = $("#splitter"); let drag = false;
  const landscape = () => matchMedia("(orientation:landscape) and (min-width:600px)").matches;
  const apply = () => { document.documentElement.style.setProperty("--panelH", S.settings.panelH + "%"); document.documentElement.style.setProperty("--panelW", S.settings.panelW + "%"); };
  apply();
  sp.addEventListener("pointerdown", (e) => { drag = true; sp.setPointerCapture(e.pointerId); });
  sp.addEventListener("pointermove", (e) => {
    if (!drag) return; const r = $("#work").getBoundingClientRect();
    if (landscape()) S.settings.panelW = Math.max(20, Math.min(75, ((r.right - e.clientX) / r.width) * 100));
    else S.settings.panelH = Math.max(12, Math.min(80, ((r.bottom - e.clientY) / r.height) * 100));
    apply();
  });
  sp.addEventListener("pointerup", () => { drag = false; saveSettings(); });
}

// ---------------- Lint al cargar ----------------
function lintNow() { if (view && S.active) forceLinting(view); }

// ---------------- Arranque ----------------
async function boot() {
  // Aislamiento de origen (necesario para input() y el depurador): el service worker añade COOP/COEP.
  const SS = { get(k) { try { return sessionStorage.getItem(k); } catch { return "1"; } }, set(k, v) { try { sessionStorage.setItem(k, v); } catch {} }, del(k) { try { sessionStorage.removeItem(k); } catch {} } };
  const embedded = !!document.querySelector('meta[name="stanley-mode"][content="artifact"]');
  if ("serviceWorker" in navigator && !embedded) {
    try {
      const reg = await navigator.serviceWorker.register("sw.js");
      if (!self.crossOriginIsolated && !SS.get("coiReload")) {
        await navigator.serviceWorker.ready;
        if (!navigator.serviceWorker.controller) { await new Promise((r) => { navigator.serviceWorker.addEventListener("controllerchange", r, { once: true }); setTimeout(r, 2500); }); }
        SS.set("coiReload", "1"); location.reload(); return;
      }
      reg.update?.();
    } catch (e) { console.warn("SW", e); }
  }
  SS.del("coiReload");
  document.documentElement.style.setProperty("--fs", S.settings.fs + "px");
  document.body.classList.toggle("keysAlways", !!S.settings.keysAlways);
  view = new EditorView({ parent: $("#editor") });
  Py.start();
  await DB.open(); S.dbReady = true; await loadStats(); saveStats();
  const all = (await DB.all()).filter((p) => !p.meta);
  // Siempre se entra a un borrador limpio; lo anterior sin guardar queda recuperable en 🗂 Proyectos.
  const old = all.find((p) => p.id === SCRATCH);
  if (old && Object.entries(old.files).some(([k, v]) => !k.endsWith(".keep") && v.trim())) LS.set("lastScratch", old.files);
  await DB.put(emptyScratch()); await openProject(SCRATCH);
  // eventos de la interfaz
  document.querySelectorAll("#activity button").forEach((b) => b.onclick = () => openView(b.dataset.view));
  $("#btnSide").onclick = () => openView(S.view || "files");
  $("#btnRun").onclick = runProject; $("#btnDebug").onclick = debugProject; $("#btnStop").onclick = stopRun;
  $("#btnClear").onclick = clearConsole;
  $("#btnCopy").onclick = copyConsole;
  $("#btnReset").onclick = async () => { if (await confirmBox("¿Reiniciar el intérprete Python? Se perderán las variables de la consola.")) { S.running = false; updButtons(); S.vars = []; renderVars(); con("sys", "\n⟲ Reiniciando intérprete…\n"); Py.restart(); } };
  $("#btnMax").onclick = () => document.body.classList.toggle("pmax");
  document.querySelectorAll("#panelTabs [data-p]").forEach((b) => b.onclick = () => { showPanel(b.dataset.p); if (b.dataset.p === "debug") renderDebug(); });
  $("#inp").addEventListener("input", (e) => { const i = e.target, v = fixQuotes(i.value); if (v !== i.value) { const c = i.selectionStart; i.value = v; i.setSelectionRange(c, c); } ghost(); });
  for (const ev of ["focus", "blur"]) $("#inp").addEventListener(ev, () => setTimeout(ghost, 0));
  $("#inp").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); submitInput(); } else if (e.key === "ArrowUp") { e.preventDefault(); histNav(-1); } else if (e.key === "ArrowDown") { e.preventDefault(); histNav(1); } };
  $("#btnSend").onclick = submitInput; $("#hUp").onclick = () => histNav(-1); $("#hDn").onclick = () => histNav(1);
  $("#btnSave").onclick = saveProject;
  $("#btnFind").onclick = () => { openSearchPanel(view); }; $("#btnFontUp").onclick = () => setFont(S.settings.fs + 1); $("#btnFontDn").onclick = () => setFont(S.settings.fs - 1);
  $("#btnCheck").onclick = checkExercise; $("#btnHint").onclick = () => { const l = lessonFor(S.active); if (l?.ex.hint) infoBox("💡 Pista", esc(l.ex.hint)); };
  $("#fileIn").onchange = (e) => { const f = e.target.files[0]; if (f) importZip(f); e.target.value = ""; };
  $("#editor").addEventListener("click", () => { if (isNarrow() && document.body.classList.contains("side")) closeSide(); });
  buildKeys(); initSplitter(); renderDebug(); updButtons();
  window.visualViewport?.addEventListener("resize", fitViewport); window.visualViewport?.addEventListener("scroll", fitViewport); addEventListener("resize", fitViewport);
  document.addEventListener("focusin", fitViewport);
  // Ctrl+C detiene el programa en ejecución (si no hay texto seleccionado)
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && !e.metaKey && (e.key === "c" || e.key === "C") && S.running && !String(getSelection())) { e.preventDefault(); con("in", "^C\n"); stopRun(); }
  }, true);
  // Tocar fuera del editor / de la consola baja el teclado
  document.addEventListener("pointerdown", (e) => {
    const ae = document.activeElement, t = e.target;
    if (!ae || ae === document.body || t.closest("#keys") || t.closest("#modal")) return;
    if (ae.closest?.(".cm-editor")) { if (!t.closest("#editor")) view.contentDOM.blur(); }
    else if (ae.id === "inp") { if (!t.closest("#inRow")) ae.blur(); }
    else if (ae.matches?.("input,textarea,select") && t !== ae && !t.closest("label") && !(ae.closest("#pDebug") && t.closest("#pDebug"))) ae.blur();
  }, true); document.addEventListener("focusout", () => { setTimeout(fitViewport, 50); setTimeout(() => { if (!view?.hasFocus) $("#editorPane .sig")?.remove(); }, 60); });
  fitViewport();
  // Guardado ante cierres inesperados
  document.addEventListener("visibilitychange", () => { if (document.hidden) saveNow(); });
  addEventListener("pagehide", () => saveNow());
  addEventListener("online", () => toast("Conexión disponible")); addEventListener("offline", () => toast("Modo offline: todo sigue funcionando"));
  window.__stanley = { S, Py, view: () => view, execute, runProject, openProject, createProject, setActive, checkExercise, practice, dbgCmd, LESSONS, saveNow, fileAction, openView, importZip };
}
boot();
