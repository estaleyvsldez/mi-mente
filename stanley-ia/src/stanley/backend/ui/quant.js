// STANLEY · Quant (Bloque 14, sin dependencias). Todo el texto se inserta con textContent.
"use strict";

const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const ui = { view: "overview", datasets: [], dataset: null, lastRun: null };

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
const fmt = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? "—" : typeof v === "number" ? v.toLocaleString("es", { maximumFractionDigits: d }) : String(v));
const date = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");

function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => box.classList.remove("show"), 6000);
}
async function guarded(action, busy) {
  if (busy) toast(busy);
  try { return await action(); } catch (e) { toast(e.message); return null; }
}
const metric = (label, value, d) => el("div", { class: "metric" }, el("b", {}, fmt(value, d)), el("span", {}, label));
const metrics = (pairs) => el("div", { class: "metrics" }, pairs.map(([l, v, d]) => metric(l, v, d)));
const synthBanner = (flag) => (flag ? el("div", { class: "synthetic" }, "DATOS SINTÉTICOS — generados para pruebas; no representan ningún mercado") : null);
function caption(ds, extra = "") {
  if (!ds) return null;
  return el("p", { class: "caption" }, `${ds.symbol || ""} ${ds.timeframe || ds.kind} · ${date(ds.start)} → ${date(ds.end)} · fuente: ${ds.source} · conjunto ${ds.id.slice(0, 8)} (SHA-256 ${ds.sha256.slice(0, 12)}…) · ${ds.freshness}${extra}`);
}
function table(headers, rows) {
  return el("div", { class: "wrap" }, el("table", { class: "tbl" },
    el("thead", {}, el("tr", {}, headers.map((h) => el("th", {}, h)))),
    el("tbody", {}, rows.map((r) => el("tr", {}, r.map((c) => el("td", {}, c instanceof Node ? c : fmt(c))))))));
}

// --- gráficos SVG ----------------------------------------------------------------------------------
function svg(w, h) { const s = document.createElementNS(SVG, "svg"); s.setAttribute("viewBox", `0 0 ${w} ${h}`); s.setAttribute("class", "chart"); return s; }
function sv(tag, attrs) { const n = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); return n; }
function scale(values, lo, hi) {
  const finite = values.filter((v) => v !== null && Number.isFinite(v));
  const min = Math.min(...finite), max = Math.max(...finite);
  const span = max - min || 1;
  return { min, max, y: (v) => hi - ((v - min) / span) * (hi - lo) };
}
function axis(s, sc, w, x0) {
  for (const v of [sc.min, (sc.min + sc.max) / 2, sc.max]) {
    const t = sv("text", { x: w - x0 + 4, y: sc.y(v) + 3 });
    t.textContent = fmt(v, 2);
    s.append(t);
  }
}
function lineChart(seriesList, { height = 220, zero = false } = {}) {
  const w = 900, x0 = 60, s = svg(w, height);
  const all = seriesList.flatMap((x) => x.values).concat(zero ? [0] : []);
  const sc = scale(all, 10, height - 10);
  const n = Math.max(...seriesList.map((x) => x.values.length));
  const X = (i) => (i / Math.max(1, n - 1)) * (w - x0 - 10);
  if (zero) s.append(sv("line", { x1: 0, x2: w - x0, y1: sc.y(0), y2: sc.y(0), stroke: "currentColor", "stroke-opacity": 0.3 }));
  for (const ser of seriesList) {
    let d = "";
    ser.values.forEach((v, i) => { if (v !== null && Number.isFinite(v)) d += `${d && !d.endsWith("M") ? "L" : "M"}${X(i).toFixed(1)},${sc.y(v).toFixed(1)}`; else if (d) d += " M"; });
    s.append(sv("path", { d: d.replace(/ M$/, "").replace(/M(?=M)/g, ""), fill: "none", stroke: ser.color || "var(--accent)", "stroke-width": ser.width || 1.5 }));
  }
  axis(s, sc, w, x0);
  return s;
}
function candles(bars, profile) {
  const w = 900, h = 320, x0 = 60, pw = profile ? 120 : 0, s = svg(w, h);
  const sc = scale(bars.flatMap((b) => [b.h, b.l]), 10, h - 10);
  const cw = (w - x0 - pw - 10) / Math.max(1, bars.length);
  bars.forEach((b, i) => {
    const x = pw + i * cw + cw / 2, cls = b.c >= b.o ? "up" : "down";
    s.append(sv("line", { x1: x, x2: x, y1: sc.y(b.h), y2: sc.y(b.l), class: cls }));
    s.append(sv("rect", { x: x - Math.max(cw * 0.35, 0.5), width: Math.max(cw * 0.7, 1), y: sc.y(Math.max(b.o, b.c)), height: Math.max(1, Math.abs(sc.y(b.o) - sc.y(b.c))), class: cls }));
  });
  if (profile && profile.levels.length) {
    const maxV = Math.max(...profile.levels.map((l) => l.volume));
    for (const l of profile.levels) {
      const inVA = l.price >= profile.val && l.price <= profile.vah;
      s.append(sv("rect", { x: 0, y: sc.y(l.price) - 1, height: 2, width: (l.volume / maxV) * (pw - 6), fill: l.price === profile.poc ? "var(--warn)" : "var(--accent)", "fill-opacity": inVA ? 0.8 : 0.35 }));
    }
  }
  axis(s, sc, w, x0);
  return s;
}
function histogram(values, bins = 30) {
  const w = 900, h = 200, s = svg(w, h);
  if (!values.length) return s;
  const min = Math.min(...values), max = Math.max(...values), step = (max - min || 1) / bins;
  const counts = Array(bins).fill(0);
  values.forEach((v) => { counts[Math.min(bins - 1, Math.floor((v - min) / step))] += 1; });
  const top = Math.max(...counts), bw = (w - 70) / bins;
  counts.forEach((c, i) => {
    const center = min + (i + 0.5) * step;
    s.append(sv("rect", { x: i * bw, y: h - 15 - (c / top) * (h - 30), width: bw - 1, height: (c / top) * (h - 30), class: center >= 0 ? "up" : "down" }));
  });
  const lab = sv("text", { x: w - 4, y: h - 4, "text-anchor": "end" }); lab.textContent = `${fmt(min)} … ${fmt(max)}`; s.append(lab);
  return s;
}
function heatmap(rows, cols, value) {
  const w = 900, cell = Math.min(40, (w - 90) / cols.length), h = rows.length * 22 + 30, s = svg(w, h);
  const vals = rows.flatMap((r) => cols.map((c) => value(r, c))).filter((v) => v !== null);
  const m = Math.max(1e-9, ...vals.map(Math.abs));
  rows.forEach((r, i) => {
    const t = sv("text", { x: 0, y: 20 + i * 22 + 14 }); t.textContent = r; s.append(t);
    cols.forEach((c, j) => {
      const v = value(r, c);
      s.append(sv("rect", { x: 80 + j * cell, y: 20 + i * 22, width: cell - 2, height: 20, fill: v === null ? "transparent" : v >= 0 ? "var(--ok)" : "var(--danger)", "fill-opacity": v === null ? 0 : 0.15 + 0.85 * Math.abs(v) / m, stroke: "var(--line)" }));
    });
  });
  cols.forEach((c, j) => { const t = sv("text", { x: 80 + j * cell + 2, y: 12 }); t.textContent = c; s.append(t); });
  return s;
}

// --- datos ------------------------------------------------------------------------------------------
async function loadDatasets() {
  ui.datasets = await api("/quant/datasets");
  const sel = $("dataset");
  const keep = ui.dataset;
  fill(sel, ui.datasets.length ? ui.datasets.map((d) => el("option", { value: d.id, selected: d.id === keep }, `${d.synthetic ? "[SINTÉTICO] " : ""}${d.symbol || d.kind} · ${d.kind} ${d.timeframe} · ${d.rows} filas · ${d.source}`)) : el("option", { value: "" }, "Sin datos: importa un archivo en «Market Data»"));
  ui.dataset = ui.datasets.some((d) => d.id === keep) ? keep : (ui.datasets[0] || {}).id || null;
  const ds = current();
  fill($("dsinfo"), ds ? `${ds.freshness} · calidad ${ds.quality && ds.quality.score !== undefined && ds.quality.score !== null ? ds.quality.score + "/100" : "n/d"}` : "");
}
const current = () => ui.datasets.find((d) => d.id === ui.dataset) || null;
const byKind = (kind) => ui.datasets.filter((d) => d.kind === kind);
const options = (list, label) => list.map((d) => el("option", { value: d.id }, label(d)));

// --- vistas -----------------------------------------------------------------------------------------
const VIEWS = {};

VIEWS.overview = async (box) => {
  const ds = current();
  if (!ds || ds.kind !== "bars") { fill(box, el("p", { class: "muted" }, "Elige un conjunto de barras (o importa uno en «Market Data»).")); return; }
  const [ov, bars, tech] = await Promise.all([api(`/quant/datasets/${ds.id}/overview`), api(`/quant/datasets/${ds.id}/bars?limit=300`), api(`/quant/datasets/${ds.id}/technical?last=300`)]);
  const t = ov.trend, v = ov.volatility, m = ov.momentum, r = ov.range, l = ov.liquidity;
  fill(box, synthBanner(ds.synthetic),
    el("h2", {}, `${ov.instrument.symbol} · ${ov.instrument.name}`),
    candles(bars.bars, tech.volume_profile),
    caption(ds, ` · últimas ${bars.bars.length} barras · Volume Profile: POC ${fmt(tech.volume_profile.poc)}, VA ${fmt(tech.volume_profile.val)}–${fmt(tech.volume_profile.vah)} (${tech.volume_profile.method})`),
    metrics([["Último cierre", ov.last.close], ["Tendencia", t.label], ["p (deriva de rendimientos)", t.p, 4], ["Estructura", ov.structure.bias], ["ATR", v.atr], ["Vol. realizada anual %", v.realized_vol_annual_pct], ["RSI 14", m.rsi14], ["ROC 10 %", m.roc_pct], ["Posición en rango %", r.position_pct], ["Volumen relativo", l.relative_volume]]),
    el("p", { class: "caption" }, `Tendencia: ${t.criterion}. Estructura: ${ov.structure.criterion}. Anualización: ${v.annualization}. Volumen relativo: ${l.relative_basis}.`),
    el("h3", {}, "Rupturas de estructura recientes"),
    table(["Tipo", "Dirección", "Instante", "Cierre", "Nivel roto"], ov.structure.events.slice(-8).reverse().map((e) => [e.type, e.direction, date(e.ts), e.close, e.level])));
};

VIEWS.data = async (box) => {
  const [providers, status] = await Promise.all([api("/quant/providers"), api("/quant/status")]);
  // la tabla se vuelve a dibujar tras importar o descargar (antes se quedaba con la lista inicial)
  const datasetsBox = el("div");
  const showDatasets = () => fill(datasetsBox, table(["Símbolo", "Tipo", "Temp.", "Filas", "Desde", "Hasta", "Fuente", "Frescura", "Calidad", "Sintético"], ui.datasets.map((d) => [d.symbol || "—", d.kind, d.timeframe, d.rows, date(d.start), date(d.end), d.source, d.freshness, d.quality && d.quality.score, d.synthetic ? "SÍ" : "no"])));
  showDatasets();
  const file = el("input", { type: "file", accept: ".csv,.txt" });
  const localPath = el("input", { name: "path", placeholder: "C:\\datos\\ES_1m.csv o ~/datos/ES_1m.csv" });
  const form = el("form", { class: "form inline-grid" },
    el("label", {}, "Tipo", el("select", { name: "kind" }, ["bars", "ticks", "options", "macro"].map((k) => el("option", { value: k }, k)))),
    el("label", {}, "Símbolo / subyacente", el("input", { name: "symbol", placeholder: "ES, NQ, EURUSD, AAPL…" })),
    el("label", {}, "Zona horaria de la fuente", el("input", { name: "timezone", required: true, value: "America/New_York" })),
    el("label", {}, "Fuente (proveedor, plataforma)", el("input", { name: "source", required: true, placeholder: "NinjaTrader export, Kinetick…" })),
    el("label", {}, "Marca de tiempo de la barra", el("select", { name: "label" }, el("option", { value: "start" }, "inicio"), el("option", { value: "end" }, "cierre (NinjaTrader)"))),
    el("label", {}, "Temporalidad (opcional)", el("input", { name: "timeframe", placeholder: "1m, 5m, 1d" })),
    el("label", {}, "Archivo CSV (subida; hasta el límite del servidor, 1 MB por defecto)", file),
    el("label", {}, "…o ruta en este ordenador (archivos grandes, hasta 200 MB; solo carpetas autorizadas)", localPath),
    el("button", { class: "primary", type: "submit" }, "Importar y validar"));
  const report = el("div");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const path = String(f.get("path") || "").trim();
    if (!path && !file.files[0]) { toast("Elige un archivo o escribe su ruta"); return; }
    const meta = { kind: f.get("kind"), timezone: f.get("timezone"), source: f.get("source"), label: f.get("label") };
    if (f.get("symbol")) meta.symbol = f.get("symbol");
    if (f.get("timeframe")) meta.timeframe = f.get("timeframe");
    let res;
    if (path) {
      res = await guarded(() => send("POST", "/quant/data/import-file", { ...meta, path }), "Validando…");
    } else {
      const q = new URLSearchParams({ ...meta, file_name: file.files[0].name });
      const body = await file.files[0].arrayBuffer();
      res = await guarded(() => window.StanleySession.raw(`/quant/data/import?${q}`, { method: "POST", body, headers: { "Content-Type": "text/csv" } }).then((r) => r.data), "Validando…");
    }
    if (!res) return;
    fill(report, el("h3", {}, "Informe de calidad"), el("pre", { class: "logs" }, JSON.stringify(res.quality || res, null, 2)));
    await loadDatasets();
    showDatasets();
  });
  const fetchForm = el("form", { class: "form inline-grid" },
    el("label", {}, "Proveedor", el("select", { name: "provider" },
      el("option", { value: "yahoo" }, "Yahoo Finance · barras (retrasadas)"),
      el("option", { value: "dukascopy" }, "Dukascopy · ticks FX (histórico)"))),
    el("label", {}, "Símbolo en STANLEY", el("input", { name: "symbol", required: true, placeholder: "SPY, ES, EURUSD…" })),
    el("label", {}, "Símbolo del proveedor (si difiere)", el("input", { name: "remote_symbol", placeholder: "Yahoo: ES=F, EURUSD=X, ^GSPC" })),
    el("label", {}, "Desde (UTC)", el("input", { name: "start", type: "datetime-local", required: true })),
    el("label", {}, "Hasta (UTC)", el("input", { name: "end", type: "datetime-local", required: true })),
    el("label", {}, "Temporalidad (Yahoo)", el("select", { name: "timeframe" }, ["1d", "1h", "30m", "15m", "5m", "2m", "1m"].map((k) => el("option", { value: k }, k)))),
    el("label", {}, "Escala de precio (Dukascopy, solo si no es una divisa)", el("input", { name: "price_scale", type: "number", min: 1, placeholder: "p. ej. 1000" })),
    el("button", { class: "primary", type: "submit" }, "Descargar y validar"));
  const fetchReport = el("div");
  fetchForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(fetchForm);
    const body = { provider: f.get("provider"), symbol: f.get("symbol"), start: `${f.get("start")}:00Z`, end: `${f.get("end")}:00Z`, timeframe: f.get("timeframe") };
    if (f.get("remote_symbol")) body.remote_symbol = f.get("remote_symbol");
    if (f.get("price_scale")) body.price_scale = Number(f.get("price_scale"));
    const res = await guarded(() => send("POST", "/quant/data/fetch", body), "Descargando del proveedor…");
    if (!res) return;
    fill(fetchReport, el("h3", {}, `Descargado: ${res.rows} ${res.kind === "bars" ? "barras" : "ticks"} · ${res.source}`), el("pre", { class: "logs" }, JSON.stringify(res.quality, null, 2)));
    await loadDatasets();
    showDatasets();
  });
  const synth = el("form", { class: "form inline-grid" },
    el("label", {}, "Símbolo", el("input", { name: "symbol", value: "ES" })),
    el("label", {}, "Semilla", el("input", { name: "seed", type: "number", value: 1 })),
    el("label", {}, "Barras", el("input", { name: "count", type: "number", value: 5000 })),
    el("label", {}, "Precio inicial", el("input", { name: "price", type: "number", value: 5000 })),
    el("button", { type: "submit" }, "Crear conjunto SINTÉTICO (solo pruebas)"));
  synth.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(synth);
    if (await guarded(() => send("POST", "/quant/data/synthetic", { kind: "bars", symbol: f.get("symbol"), seed: Number(f.get("seed")), count: Number(f.get("count")), price: Number(f.get("price")) }))) { toast("Conjunto sintético creado"); await loadDatasets(); refresh(); }
  });
  fill(box,
    el("p", { class: "note" }, status.realtime_note),
    el("h3", {}, "Descargar datos reales de un proveedor"),
    el("p", { class: "muted" }, "Se validan igual que un archivo y se guarda su procedencia. Yahoo: API no oficial, uso personal; los rangos por temporalidad los fija Yahoo. Dukascopy: cotizaciones bid/ask, no operaciones (hasta 72 h por descarga)."),
    fetchForm, fetchReport,
    el("h3", {}, "Importar datos reales (exportación de tu plataforma o broker)"), form, report,
    el("h3", {}, "Conjuntos de datos"), datasetsBox,
    el("h3", {}, "Proveedores de datos"),
    table(["Proveedor", "Datos", "Estado", "Frescura", "Necesita"], providers.map((p) => [p.name, p.kinds.join(", "), p.status === "available" ? "operativo" : "pendiente", p.freshness, p.needs])),
    el("details", { class: "box" }, el("summary", {}, "Datos sintéticos para pruebas"), el("p", { class: "muted" }, "Se marcan como sintéticos en todo resultado y nunca deben interpretarse como mercado real."), synth));
};

VIEWS.technical = async (box) => {
  const ds = current();
  if (!ds || ds.kind !== "bars") { fill(box, el("p", { class: "muted" }, "Elige un conjunto de barras.")); return; }
  const t = await api(`/quant/datasets/${ds.id}/technical?last=400`);
  const s = t.series;
  const closes = await api(`/quant/datasets/${ds.id}/bars?limit=400`);
  const out = el("div");
  const form = el("form", { class: "form" },
    el("label", {}, "Indicador personalizado (lenguaje seguro)", el("input", { name: "expr", value: "(close - lowest(low, 20)) / (highest(high, 20) - lowest(low, 20)) * 100" })),
    el("button", { type: "submit" }, "Calcular"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await guarded(() => send("POST", "/quant/analysis/indicator", { dataset_id: ds.id, name: "personalizado", expression: new FormData(form).get("expr") }));
    if (r) fill(out, lineChart([{ values: r.values, color: "var(--accent)" }], { height: 160 }), el("p", { class: "caption" }, r.expression));
  });
  fill(box, synthBanner(ds.synthetic),
    el("h3", {}, "Precio, EMA 20, SMA 50, Bollinger y VWAP"),
    lineChart([{ values: closes.bars.map((b) => b.c), color: "currentColor", width: 1 }, { values: s.ema20, color: "var(--accent)" }, { values: s.sma50, color: "var(--warn)" }, { values: s.bb_upper, color: "var(--muted)", width: 0.8 }, { values: s.bb_lower, color: "var(--muted)", width: 0.8 }, { values: s.vwap, color: "var(--ok)" }], { height: 260 }),
    caption(ds, ` · ${t.period.bars} barras`),
    el("div", { class: "grid2" },
      el("div", {}, el("h3", {}, "RSI 14"), lineChart([{ values: s.rsi14 }], { height: 140 })),
      el("div", {}, el("h3", {}, "MACD (histograma)"), lineChart([{ values: s.macd_histogram, color: "var(--warn)" }, { values: s.macd_macd }, { values: s.macd_signal, color: "var(--muted)" }], { height: 140, zero: true }))),
    el("h3", {}, "Volume Profile"),
    metrics([["POC", t.volume_profile.poc], ["VAL", t.volume_profile.val], ["VAH", t.volume_profile.vah], ["% en Value Area", t.volume_profile.value_area_pct], ["HVN", t.volume_profile.hvn.length, 0], ["LVN", t.volume_profile.lvn.length, 0]]),
    el("p", { class: "caption" }, `Método: ${t.volume_profile.method}`),
    form, out);
};

VIEWS.orderflow = async (box) => {
  const ticks = byKind("ticks");
  if (!ticks.length) { fill(box, el("p", { class: "muted" }, "El order flow necesita ticks (con bid/ask y, si es posible, lado agresor). Importa un archivo de ticks en «Market Data».")); return; }
  const sel = el("select", {}, options(ticks, (d) => `${d.synthetic ? "[SINTÉTICO] " : ""}${d.symbol} · ${d.rows} ticks · ${d.source}`));
  const out = el("div");
  const load = async () => {
    const ds = ticks.find((d) => d.id === sel.value);
    const of = await api(`/quant/datasets/${sel.value}/orderflow?bar_seconds=60`);
    const basis = of.delta.basis;
    const last = of.footprint.bars.slice(-1)[0];
    fill(out, synthBanner(ds.synthetic),
      el("p", {}, "Lado agresor: ", el("span", { class: `tag ${basis.label === "observado" ? "observed" : "inferred"}` }, `${basis.label} (${basis.observed_pct} % observado)`)),
      el("h3", {}, "Delta acumulado"), lineChart([{ values: of.delta.bars.map((b) => b.cumulative_delta) }], { height: 180, zero: true }), caption(ds),
      last ? [el("h3", {}, `Footprint de la última barra (${date(last.ts)})`), el("div", { class: "wrap" }, el("table", { class: "tbl fp" }, el("thead", {}, el("tr", {}, ["Venta (bid)", "Precio", "Compra (ask)", "Delta"].map((h) => el("th", {}, h)))),
        el("tbody", {}, last.levels.map((lv) => el("tr", {}, el("td", { class: last.imbalances.some((i) => i.price === lv.price && i.side === "sell") ? "imb-sell" : "" }, fmt(lv.bid)), el("td", {}, fmt(lv.price, 5)), el("td", { class: last.imbalances.some((i) => i.price === lv.price && i.side === "buy") ? "imb-buy" : "" }, fmt(lv.ask)), el("td", {}, fmt(lv.delta))))))),
        el("p", { class: "caption" }, `${of.footprint.criterion}; apilados: ${last.stacked.map((x) => `${x.side} ${x.from}–${x.to}`).join(", ") || "ninguno"}`)] : null,
      el("h3", {}, "Operaciones grandes"), el("p", { class: "caption" }, of.large_trades.criterion),
      table(["Instante", "Precio", "Tamaño", "Lado", "Origen del lado"], of.large_trades.trades.slice(-15).reverse().map((t) => [date(t.ts), t.price, t.size, t.side || "—", t.side_origin])),
      el("h3", {}, "Posible absorción ", el("span", { class: "tag inferred" }, "inferencia")), el("p", { class: "caption" }, `${of.absorption.criterion}. ${of.absorption.warning || ""}`),
      table(["Instante", "Lado", "Volumen ×mediana", "Delta/vol.", "Δ precio"], of.absorption.candidates.slice(-10).map((c) => [date(c.ts), c.side, c.volume_vs_median, c.delta_share, c.price_change])),
      el("h3", {}, "No disponible con los datos actuales"), el("ul", { class: "result-list" }, Object.entries(of.unavailable).map(([k, v]) => el("li", {}, `${k}: ${v}`))));
  };
  sel.addEventListener("change", () => guarded(load));
  fill(box, el("label", {}, "Conjunto de ticks ", sel), out);
  await load();
};

VIEWS.options = async (box) => {
  const sets = byKind("options");
  if (!sets.length) { fill(box, el("p", { class: "muted" }, "Importa una cadena de opciones (CSV con timestamp, expiration, strike, right, bid, ask, volume, open_interest, underlying_price…) en «Market Data».")); return; }
  const sel = el("select", {}, options(sets, (d) => `${d.rows} contratos · ${d.source} · ${date(d.start)}`));
  const out = el("div");
  const load = async () => {
    const c = await api(`/quant/options/${sel.value}`);
    fill(out, metrics([["Contratos", c.contracts, 0], ["Volumen calls", c.call_volume, 0], ["Volumen puts", c.put_volume, 0], ["Put/Call volumen", c.put_call_volume_ratio, 3], ["Put/Call OI", c.put_call_oi_ratio, 3], ["Con apertura/cierre conocido", c.open_close_known, 0]]),
      el("p", { class: "note" }, c.interpretation), el("p", { class: "caption" }, c.model),
      el("h3", {}, "Vencimientos"), table(["Vencimiento", "Contratos", "Volumen", "OI", "Strike ATM", "IV ATM"], c.expirations.map((x) => [x.expiration, x.contracts, x.volume, x.open_interest, x.atm_strike, x.atm_iv, 4])),
      el("h3", {}, "Actividad inusual"), table(["Venc.", "Strike", "Tipo", "Volumen", "OI", "Vol/OI", "IV fuente", "IV calculada", "Motivo"], c.unusual_activity.map((u) => [u.expiration, u.strike, u.right, u.volume, u.open_interest, u.volume_oi, u.iv_source, u.iv_computed, u.reason])),
      el("h3", {}, "Operaciones grandes"), table(["Venc.", "Strike", "Tipo", "Tamaño", "Prima", "Apertura/cierre"], c.large_trades.map((u) => [u.expiration, u.strike, u.right, u.trade_size, u.notional, u.open_close || "desconocido"])));
  };
  sel.addEventListener("change", () => guarded(load));
  fill(box, el("label", {}, "Cadena ", sel), out);
  await load();
};

VIEWS.macro = async (box) => {
  const cal = await api("/quant/macro");
  const out = el("div");
  const bars = byKind("bars");
  const form = el("form", { class: "form inline-grid" },
    el("label", {}, "Barras", el("select", { name: "ds" }, options(bars, (d) => `${d.symbol} ${d.timeframe} · ${d.source}`))),
    el("label", {}, "Eventos (códigos, coma)", el("input", { name: "codes", placeholder: "CPI, NFP" })),
    el("button", { type: "submit" }, "Estudiar la reacción"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const r = await guarded(() => send("POST", "/quant/macro/reaction", { dataset_id: f.get("ds"), codes: String(f.get("codes")).split(",").map((x) => x.trim()).filter(Boolean), horizons: [5, 15, 60] }));
    if (r) fill(out, table(["Horizonte", "Eventos", "Media pb", "Media |pb|", "Base |pb|", "p (|reacción| vs base)"], Object.entries(r.summary).map(([k, v]) => [k, v.events, v.mean_ret_bps, v.mean_abs_ret_bps, v.baseline_mean_abs_bps, v.p_value_abs_vs_baseline])), el("ul", { class: "result-list" }, r.limitations.map((x) => el("li", {}, x))));
  });
  fill(box, el("p", { class: "note" }, cal.note),
    el("h3", {}, "Próximos 7 días"), table(["Fecha", "Evento", "País", "Previsto", "Anterior", "Fuente"], cal.upcoming.map((x) => [date(x.ts), x.title, x.country, x.forecast, x.previous, x.source])),
    el("h3", {}, "Calendario importado"), table(["Fecha", "Código", "Real", "Previsto", "Sorpresa", "Fuente"], cal.events.slice(-50).reverse().map((x) => [date(x.ts), x.code, x.actual, x.forecast, x.surprise, x.source])),
    el("h3", {}, "Reacción histórica"), bars.length ? form : el("p", { class: "muted" }, "Hace falta un conjunto de barras."), out);
};

VIEWS.strategy = async (box) => {
  const list = await api("/quant/strategies");
  const form = el("form", { class: "form" },
    el("label", {}, "Nombre", el("input", { name: "name", required: true, value: "Cruce EMA 9/21" })),
    el("label", {}, "Entrada larga", el("textarea", { name: "entry_long", class: "code", rows: 2 }, "crosses_above(ema(close, 9), ema(close, 21))")),
    el("label", {}, "Entrada corta (opcional)", el("textarea", { name: "entry_short", class: "code", rows: 2 })),
    el("label", {}, "Salida larga (opcional)", el("textarea", { name: "exit_long", class: "code", rows: 2 }, "crosses_below(ema(close, 9), ema(close, 21))")),
    el("label", {}, "Filtro (opcional)", el("input", { name: "filter", placeholder: "rsi(close, 14) < 70" })),
    el("div", { class: "form inline-grid" },
      el("label", {}, "Stop", el("select", { name: "stop_type" }, ["atr", "points", "percent", "none"].map((x) => el("option", {}, x)))), el("label", {}, "Valor del stop", el("input", { name: "stop_value", type: "number", step: "any", value: 2 })),
      el("label", {}, "Objetivo", el("select", { name: "target_type" }, ["r_multiple", "atr", "points", "percent", "none"].map((x) => el("option", {}, x)))), el("label", {}, "Valor del objetivo", el("input", { name: "target_value", type: "number", step: "any", value: 2 })),
      el("label", {}, "Comisión por lado", el("input", { name: "commission", type: "number", step: "any", value: 2.5 })), el("label", {}, "Deslizamiento (ticks)", el("input", { name: "slippage", type: "number", step: "any", value: 1 })),
      el("label", {}, "Spread (ticks)", el("input", { name: "spread", type: "number", step: "any", value: 0 })), el("label", {}, "Latencia (barras)", el("input", { name: "latency", type: "number", value: 0 })),
      el("label", {}, "Tamaño", el("select", { name: "sizing" }, el("option", { value: "fixed" }, "fijo"), el("option", { value: "risk" }, "por riesgo"))), el("label", {}, "Cantidad / % riesgo", el("input", { name: "qty", type: "number", step: "any", value: 1 })),
      el("label", {}, "Sesiones (coma)", el("input", { name: "sessions", placeholder: "new_york_rth" }))),
    el("button", { class: "primary", type: "submit" }, "Guardar estrategia"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await guarded(() => send("POST", "/quant/strategies", specFrom(new FormData(form))))) { toast("Estrategia guardada"); refresh(); }
  });
  fill(box, el("p", { class: "note" }, "Las reglas se escriben con el lenguaje seguro: open, high, low, close, volume, delta, hour, minute, weekday; sma, ema, rsi, atr, vwap, bb_upper, bb_lower, macd, highest, lowest, shift (solo al pasado), crosses_above/below. Señal al cierre de la barra; ejecución en la apertura siguiente."),
    form, el("h3", {}, "Estrategias guardadas"),
    table(["Nombre", "Entrada larga", "Stop", "Objetivo", "Huella"], list.map((s) => [s.name, s.spec.entry_long || "—", `${s.spec.stop.type} ${s.spec.stop.value}`, `${s.spec.target.type} ${s.spec.target.value}`, s.spec_hash.slice(0, 12)])));
};

function specFrom(f) {
  const opt = (k) => (String(f.get(k) || "").trim() || null);
  const sizing = f.get("sizing");
  return {
    name: f.get("name"), entry_long: opt("entry_long"), entry_short: opt("entry_short"), exit_long: opt("exit_long"),
    filters: opt("filter") ? [opt("filter")] : [], sessions: String(f.get("sessions") || "").split(",").map((x) => x.trim()).filter(Boolean),
    stop: { type: f.get("stop_type"), value: Number(f.get("stop_value")) || 1 }, target: { type: f.get("target_type"), value: Number(f.get("target_value")) || 1 },
    costs: { commission_per_side: Number(f.get("commission")), slippage_ticks: Number(f.get("slippage")), spread_ticks: Number(f.get("spread")), latency_bars: Number(f.get("latency")) },
    sizing: sizing === "risk" ? { mode: "risk", risk_pct: Number(f.get("qty")) } : { mode: "fixed", quantity: Number(f.get("qty")) },
  };
}

function runView(run) {
  const res = run.result;
  if (run.kind === "walkforward") {
    const o = res.oos_combined;
    return [synthBanner(run.synthetic), el("h3", {}, run.title),
      metrics([["OOS operaciones", o.trades, 0], ["OOS neto", o.net_profit], ["OOS acierto %", o.win_rate_pct], ["Eficiencia OOS/IS", res.efficiency, 3], ["Ventanas OOS positivas", res.oos_positive_windows], ["Parámetro más elegido", JSON.stringify(res.parameter_stability.most_common)]]),
      res.overfitting_flags.length ? el("ul", { class: "result-list" }, res.overfitting_flags.map((f) => el("li", { class: "no" }, f))) : el("p", { class: "yes" }, "Sin señales claras de sobreoptimización"),
      table(["Ventana IS", "Neto IS", "Ventana OOS", "Neto OOS", "Ops. OOS", "Parámetros"], res.windows.map((w) => [`${date(w.in_sample.from)} → ${date(w.in_sample.to)}`, w.in_sample.metrics.net_profit, `${date(w.out_of_sample.from)} → ${date(w.out_of_sample.to)}`, w.out_of_sample.metrics.net_profit, w.out_of_sample.metrics.trades, JSON.stringify(w.chosen)])),
      el("ul", { class: "result-list" }, run.warnings.map((w) => el("li", {}, w)))];
  }
  if (run.kind === "study") {
    const st = res.steps;
    return [synthBanner(run.synthetic), el("h3", {}, st["1_hypothesis"].title), el("ol", { class: "steps" },
      el("li", {}, "Hipótesis: ", st["1_hypothesis"].question), el("li", {}, "Variables: ", JSON.stringify(st["2_variables"])),
      el("li", {}, `Datos: ${date(st["3_data"].from)} → ${date(st["3_data"].to)} (${st["3_data"].bars} barras)`), el("li", {}, "Diseño: ", st["4_design"]),
      el("li", {}, `Ejecución: ${st["5_execution"].events_detected} eventos detectados, ${st["5_execution"].events_used} usados`),
      el("li", {}, "Estadística:", table(["Horizonte", "n", "Media pb", "Base pb", "IC 95 %", "p Welch", "p permutación", "d", "Significativo"], Object.entries(st["6_statistics"]).map(([k, v]) => [k, v.n, v.mean_bps, v.baseline_mean_bps, v.ci95_mean_bps ? `${fmt(v.ci95_mean_bps[0])} … ${fmt(v.ci95_mean_bps[1])}` : "—", v.p_welch, v.p_permutation, v.cohen_d, v.significant ? "sí" : "no"]))),
      el("li", {}, `Significancia: α = ${st["7_significance"].alpha}; Bonferroni ${fmt(st["7_significance"].bonferroni_alpha, 4)}`),
      el("li", {}, "Limitaciones:", el("ul", {}, st["8_limitations"].map((x) => el("li", {}, x)))),
      el("li", {}, el("b", {}, st["9_conclusion"])))];
  }
  const part = run.kind === "train_test" ? res.test : res;
  const m = part.metrics;
  const eq = part.equity_curve.map((p) => p.equity);
  let peak = -Infinity;
  const dd = eq.map((v) => { peak = Math.max(peak, v); return v - peak; });
  return [synthBanner(run.synthetic), el("h3", {}, `${run.title}${run.kind === "train_test" ? " · VALIDACIÓN (fuera de muestra)" : ""}`),
    metrics([["Beneficio neto", m.net_profit], ["Beneficio bruto", m.gross_profit], ["Pérdida bruta", m.gross_loss], ["Operaciones", m.trades, 0], ["Acierto %", m.win_rate_pct], ["Profit factor", m.profit_factor], ["Expectancy", m.expectancy], ["Expectancy (R)", m.expectancy_r], ["Drawdown máx.", m.max_drawdown], ["Drawdown máx. %", m.max_drawdown_pct], ["Ganancia media", m.avg_win], ["Pérdida media", m.avg_loss], ["Beneficio/riesgo", m.risk_reward], ["Sharpe", m.sharpe], ["Sortino", m.sortino], ["Minutos en operación", m.avg_time_in_trade_minutes], ["Comisiones", m.commissions], ["Coste deslizamiento", m.slippage_cost]]),
    run.kind === "train_test" ? el("p", {}, `Entrenamiento: ${res.train.metrics.trades} operaciones, neto ${fmt(res.train.metrics.net_profit)} · corte en ${date(res.split_at)}`) : null,
    el("p", { class: "caption" }, `${m.ratio_basis} · periodo ${date(m.period.from)} → ${date(m.period.to)} · look-ahead: ${res.lookahead_check && res.lookahead_check.ok ? "comprobado, sin diferencias" : "¡diferencias!"} · versión ${run.code_version} · datos ${run.datasets.map((d) => `${d.id.slice(0, 8)} (SHA ${d.sha256.slice(0, 10)}…, ${d.source})`).join(", ")}`),
    el("h4", {}, "Curva de capital"), lineChart([{ values: eq }], { height: 200 }),
    el("h4", {}, "Drawdown"), lineChart([{ values: dd, color: "var(--danger)" }], { height: 120, zero: true }),
    el("h4", {}, "Distribución de resultados por operación"), histogram(part.trades.map((t) => t.pnl)),
    el("ul", { class: "result-list" }, run.warnings.map((w) => el("li", {}, w))),
    el("h4", {}, "Operaciones"), table(["Entrada", "Dir.", "Precio", "Stop", "Objetivo", "Salida", "Motivo", "P&L", "R"], part.trades.slice(-40).reverse().map((t) => [date(t.entry_ts), t.direction > 0 ? "largo" : "corto", t.entry, t.stop, t.target, t.exit, t.exit_reason, t.pnl, t.r_multiple]))];
}

VIEWS.backtest = async (box) => {
  const [strategies, runs] = await Promise.all([api("/quant/strategies"), api("/quant/runs")]);
  const bars = byKind("bars");
  const out = el("div");
  const show = async (id) => {
    const run = await api(`/quant/runs/${id}`);
    ui.lastRun = id;
    const interp = el("div");
    fill(out, runView(run), el("button", { onclick: async () => { const r = await guarded(() => send("POST", `/quant/runs/${id}/interpret`, { question: "" })); if (r) fill(interp, el("p", { class: "note" }, `${r.source}: ${r.text}`), r.verification.unverified.length ? el("p", { class: "no" }, `Cifras no verificadas: ${r.verification.unverified.join(", ")}`) : el("p", { class: "yes" }, `${r.verification.checked} cifras comprobadas con los datos calculados`)); } }, "Interpretar (cifras verificadas)"), interp);
  };
  const form = el("form", { class: "form inline-grid" },
    el("label", {}, "Datos", el("select", { name: "ds" }, options(bars, (d) => `${d.synthetic ? "[SINTÉTICO] " : ""}${d.symbol} ${d.timeframe} · ${d.rows} barras`))),
    el("label", {}, "Estrategia", el("select", { name: "st" }, strategies.map((s) => el("option", { value: s.id }, s.name)))),
    el("label", {}, "Validación", el("select", { name: "split" }, el("option", { value: "" }, "todo el periodo"), el("option", { value: "0.7" }, "70 % entrenamiento / 30 % validación"))),
    el("button", { class: "primary", type: "submit" }, "Ejecutar backtest"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const body = { dataset_id: f.get("ds"), strategy_id: f.get("st") };
    if (f.get("split")) body.train_fraction = Number(f.get("split"));
    const r = await guarded(() => send("POST", "/quant/backtests", body), "Ejecutando…");
    if (r) await show(r.id);
  });
  const wf = el("form", { class: "form inline-grid" },
    el("label", {}, "Datos", el("select", { name: "ds" }, options(bars, (d) => `${d.symbol} ${d.timeframe} · ${d.rows}`))),
    el("label", {}, "EMA rápida (valores)", el("input", { name: "f", value: "5,9,13" })), el("label", {}, "EMA lenta (valores)", el("input", { name: "s", value: "21,34" })),
    el("label", {}, "Barras IS", el("input", { name: "is", type: "number", value: 2000 })), el("label", {}, "Barras OOS", el("input", { name: "oos", type: "number", value: 1000 })),
    el("button", { type: "submit" }, "Walk-forward (cruce de EMAs)"));
  wf.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(wf);
    const nums = (k) => String(f.get(k)).split(",").map(Number).filter((x) => x > 0);
    const template = { name: "Cruce EMA", entry_long: "crosses_above(ema(close, {f}), ema(close, {s}))", exit_long: "crosses_below(ema(close, {f}), ema(close, {s}))", stop: { type: "atr", value: 2 }, costs: { commission_per_side: 2.5, slippage_ticks: 1 } };
    const r = await guarded(() => send("POST", "/quant/walkforward", { dataset_id: f.get("ds"), template, params: { f: nums("f"), s: nums("s") }, train_bars: Number(f.get("is")), test_bars: Number(f.get("oos")) }), "Optimizando y validando…");
    if (r) await show(r.id);
  });
  const compareBox = el("div");
  const checks = runs.filter((r) => r.kind !== "study").map((r) => el("label", { class: "inline" }, el("input", { type: "checkbox", value: r.id }), ` ${r.synthetic ? "[S] " : ""}${r.title} · ${r.kind} · ${date(r.created_at)}`));
  const cmp = el("button", { onclick: async () => {
    const ids = checks.map((c) => c.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
    const r = await guarded(() => send("POST", "/quant/runs/compare", { run_ids: ids }));
    if (r) fill(compareBox, table(["Ejecución", "Neto", "Ops.", "Acierto %", "PF", "Expectancy", "Drawdown", "Sharpe"], r.runs.map((x) => [x.title, x.metrics.net_profit, x.metrics.trades, x.metrics.win_rate_pct, x.metrics.profit_factor, x.metrics.expectancy, x.metrics.max_drawdown, x.metrics.sharpe])), el("p", { class: "caption" }, r.note));
  } }, "Comparar seleccionadas");
  fill(box, bars.length && strategies.length ? form : el("p", { class: "muted" }, "Hace falta un conjunto de barras y una estrategia guardada."), bars.length ? wf : null, out,
    el("h3", {}, "Ejecuciones anteriores"), el("ul", { class: "result-list" }, runs.map((r) => el("li", {}, el("a", { href: "#", onclick: (e) => { e.preventDefault(); guarded(() => show(r.id)); } }, `${r.synthetic ? "[SINTÉTICO] " : ""}${r.title}`), ` · ${r.kind} · ${date(r.created_at)}`))),
    el("details", { class: "box" }, el("summary", {}, "Comparar estrategias"), checks, cmp, compareBox));
  if (ui.lastRun) await guarded(() => show(ui.lastRun));
};

VIEWS.research = async (box) => {
  const bars = byKind("bars");
  const [mem, runs] = await Promise.all([api("/quant/memory"), api("/quant/runs?kind=study")]);
  const out = el("div");
  const form = el("form", { class: "form" },
    el("label", {}, "Datos", el("select", { name: "ds" }, options(bars, (d) => `${d.synthetic ? "[SINTÉTICO] " : ""}${d.symbol} ${d.timeframe} · ${d.rows}`))),
    el("label", {}, "Título", el("input", { name: "title", value: "Apertura con desplazamiento y volumen" })),
    el("label", {}, "Pregunta", el("input", { name: "question", value: "¿Qué sucede tras una apertura con fuerte desplazamiento y aumento de volumen?" })),
    el("label", {}, "Evento (expresión)", el("textarea", { name: "event", class: "code", rows: 2 }, "hour == 9 and minute == 35 and abs(close - shift(open, 5)) > 1.5 * atr(14) and volume > 1.5 * sma(volume, 20)")),
    el("label", {}, "Horizontes (barras, coma)", el("input", { name: "h", value: "5,15,30" })),
    el("button", { class: "primary", type: "submit" }, "Estudiar"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const hyp = { title: f.get("title"), question: f.get("question"), event: f.get("event"), horizons: String(f.get("h")).split(",").map(Number).filter((x) => x > 0) };
    const r = await guarded(() => send("POST", "/quant/research", { dataset_id: f.get("ds"), hypothesis: hyp }), "Estudiando…");
    if (r) fill(out, runView(r));
  });
  fill(box, bars.length ? form : el("p", { class: "muted" }, "Hace falta un conjunto de barras."), out,
    el("h3", {}, "Estudios anteriores"), el("ul", { class: "result-list" }, runs.map((r) => el("li", {}, el("a", { href: "#", onclick: async (e) => { e.preventDefault(); const run = await api(`/quant/runs/${r.id}`); fill(out, runView(run)); } }, r.title), ` · ${date(r.created_at)}`))),
    el("h3", {}, "Memoria de investigación"), mem.memories.length ? el("ul", { class: "cards" }, mem.memories.slice(0, 20).map((m) => el("li", { class: "card" }, el("span", { class: "badge" }, m.kind), el("div", {}, el("b", {}, m.title), el("pre", { class: "logs" }, m.content))))) : el("p", { class: "muted" }, "Aún no hay recuerdos de investigación."));
};

VIEWS.journal = async (box) => {
  const [rows, stats] = await Promise.all([api("/quant/journal"), api("/quant/journal/stats")]);
  const form = el("form", { class: "form inline-grid" },
    el("label", {}, "Instrumento", el("input", { name: "instrument", required: true, value: "ES" })), el("label", {}, "Fecha y hora", el("input", { name: "ts", type: "datetime-local", required: true })),
    el("label", {}, "Dirección", el("select", { name: "direction" }, el("option", { value: "long" }, "largo"), el("option", { value: "short" }, "corto"))),
    el("label", {}, "Entrada", el("input", { name: "entry", type: "number", step: "any", required: true })), el("label", {}, "Stop", el("input", { name: "stop_loss", type: "number", step: "any" })),
    el("label", {}, "Objetivo", el("input", { name: "take_profit", type: "number", step: "any" })), el("label", {}, "Salida", el("input", { name: "exit_price", type: "number", step: "any" })),
    el("label", {}, "Cantidad", el("input", { name: "quantity", type: "number", step: "any", value: 1 })), el("label", {}, "Valor del punto", el("input", { name: "point_value", type: "number", step: "any", value: 50 })),
    el("label", {}, "Estrategia", el("input", { name: "strategy" })), el("label", {}, "Temporalidad", el("input", { name: "timeframe" })), el("label", {}, "Tipo de entrada", el("input", { name: "entry_type" })),
    el("label", {}, "Condición de mercado", el("input", { name: "market_condition" })), el("label", {}, "Emociones (coma)", el("input", { name: "emotions" })), el("label", {}, "Errores (coma)", el("input", { name: "mistakes" })),
    el("label", {}, "Comentarios", el("input", { name: "comments" })), el("label", {}, "Captura (PNG/JPEG)", el("input", { name: "shot", type: "file", accept: "image/png,image/jpeg" })),
    el("button", { class: "primary", type: "submit" }, "Registrar"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    const num = (k) => (f.get(k) === "" ? null : Number(f.get(k)));
    const list = (k) => String(f.get(k) || "").split(",").map((x) => x.trim()).filter(Boolean);
    const shots = [];
    const file = form.querySelector("input[name=shot]").files[0];
    if (file) { const r = await guarded(() => window.StanleySession.raw("/quant/journal/screenshots", { method: "POST", body: file, headers: { "Content-Type": file.type } }).then((x) => x.data)); if (!r) return; shots.push(r.name); }
    const body = { instrument: f.get("instrument"), ts: new Date(f.get("ts")).toISOString(), direction: f.get("direction"), entry: Number(f.get("entry")), stop_loss: num("stop_loss"), take_profit: num("take_profit"), exit_price: num("exit_price"), quantity: Number(f.get("quantity")), point_value: Number(f.get("point_value")), strategy: f.get("strategy"), timeframe: f.get("timeframe"), entry_type: f.get("entry_type"), market_condition: f.get("market_condition"), emotions: list("emotions"), mistakes: list("mistakes"), comments: f.get("comments"), screenshots: shots };
    if (await guarded(() => send("POST", "/quant/journal", body))) { toast("Operación registrada"); refresh(); }
  });
  const dim = el("select", {}, Object.keys(stats.by).map((d) => el("option", {}, d)));
  const byBox = el("div");
  const showBy = () => fill(byBox, table(["Grupo", "Ops.", "Neto", "Acierto %", "PF", "Expectancy", "R medio"], stats.by[dim.value].map((g) => [g.group, g.trades, g.net, g.win_rate_pct, g.profit_factor, g.expectancy, g.avg_r])));
  dim.addEventListener("change", showBy);
  showBy();
  const days = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
  const hours = [...new Set(rows.map((r) => new Date(r.ts).getUTCHours()))].sort((a, b) => a - b).map((h) => `${h}h`);
  const heat = (d, h) => { const v = rows.filter((r) => days[(new Date(r.ts).getUTCDay() + 6) % 7] === d && `${new Date(r.ts).getUTCHours()}h` === h && r.result !== null); return v.length ? v.reduce((a, r) => a + r.result, 0) : null; };
  const o = stats.overall;
  fill(box, form, metrics([["Operaciones", o.trades, 0], ["Neto", o.net], ["Acierto %", o.win_rate_pct], ["Profit factor", o.profit_factor], ["Expectancy", o.expectancy], ["R medio", o.avg_r]]),
    el("h3", {}, "Patrones detectados"), stats.patterns.length ? el("ul", { class: "cards" }, stats.patterns.map((p) => el("li", { class: "card" }, el("span", { class: "badge" }, `${p.occurrences}×`), el("div", {}, el("b", {}, p.type), p.detail ? ` · ${p.detail}` : "", p.net_result !== undefined ? el("p", { class: "muted" }, `Resultado neto asociado: ${fmt(p.net_result)}`) : null)))) : el("p", { class: "muted" }, "Sin patrones con la muestra actual."),
    el("h3", {}, "Estadísticas por ", dim), byBox,
    rows.length ? [el("h3", {}, "Resultado neto por día y hora (UTC)"), heatmap(days.slice(0, 5), hours, heat)] : null,
    el("h3", {}, "Operaciones"), table(["Fecha", "Instr.", "Dir.", "Entrada", "Stop", "Salida", "Resultado", "R", "Sesión", "Errores"], rows.map((r) => [date(r.ts), r.instrument, r.direction, r.entry, r.stop_loss, r.exit_price, r.result, r.r_multiple, r.session, r.mistakes.join(", ")])));
};

VIEWS.risk = async (box) => {
  const [limits, positions, orders, status] = await Promise.all([api("/quant/risk/limits"), api("/quant/positions"), api("/quant/orders"), api("/quant/status")]);
  const lim = el("form", { class: "form inline-grid" }, Object.entries(limits).map(([k, v]) => el("label", {}, k, typeof v === "boolean" ? el("select", { name: k }, el("option", { value: "true", selected: v }, "sí"), el("option", { value: "false", selected: !v }, "no")) : el("input", { name: k, type: "number", step: "any", value: v === null ? "" : v }))), el("button", { type: "submit" }, "Guardar límites (administración)"));
  lim.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(lim);
    const body = {};
    for (const [k, v] of Object.entries(limits)) body[k] = typeof v === "boolean" ? f.get(k) === "true" : f.get(k) === "" ? null : Number(f.get(k));
    if (await guarded(() => send("PUT", "/quant/risk/limits", body))) toast("Límites guardados");
  });
  const sizeOut = el("div");
  const size = el("form", { class: "form inline-grid" }, el("label", {}, "Símbolo", el("input", { name: "symbol", value: "ES" })), el("label", {}, "Entrada", el("input", { name: "entry", type: "number", step: "any", value: 5000 })), el("label", {}, "Stop", el("input", { name: "stop", type: "number", step: "any", value: 4990 })), el("label", {}, "% de riesgo", el("input", { name: "risk_pct", type: "number", step: "any", value: 1 })), el("button", { type: "submit" }, "Calcular tamaño"));
  size.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(size);
    const r = await guarded(() => send("POST", "/quant/risk/size", { symbol: f.get("symbol"), entry: Number(f.get("entry")), stop: Number(f.get("stop")), risk_pct: Number(f.get("risk_pct")) }));
    if (r) fill(sizeOut, metrics([["Cantidad", r.quantity, 4], ["Presupuesto de riesgo", r.risk_budget], ["Riesgo por unidad", r.risk_per_unit], ["Riesgo real", r.actual_risk], ["Stop (ticks)", r.stop_ticks]]), r.note ? el("p", { class: "no" }, r.note) : null);
  });
  const orderOut = el("div");
  const order = el("form", { class: "form inline-grid" }, el("label", {}, "Símbolo", el("input", { name: "instrument", value: "ES" })), el("label", {}, "Lado", el("select", { name: "side" }, el("option", { value: "buy" }, "compra"), el("option", { value: "sell" }, "venta"))), el("label", {}, "Cantidad", el("input", { name: "quantity", type: "number", step: "any", value: 1 })), el("label", {}, "Precio de referencia", el("input", { name: "reference_price", type: "number", step: "any", value: 5000 })), el("label", {}, "Stop", el("input", { name: "stop_loss", type: "number", step: "any", value: 4995 })), el("label", {}, "Objetivo", el("input", { name: "take_profit", type: "number", step: "any" })), el("button", { class: "primary", type: "submit" }, "Enviar orden SIMULADA"));
  order.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(order);
    const num = (k) => (f.get(k) === "" ? null : Number(f.get(k)));
    const r = await guarded(() => send("POST", "/quant/orders", { instrument: f.get("instrument"), side: f.get("side"), quantity: Number(f.get("quantity")), reference_price: num("reference_price"), stop_loss: num("stop_loss"), take_profit: num("take_profit") }));
    if (r) { fill(orderOut, el("p", { class: r.status === "filled" ? "yes" : "no" }, r.status === "filled" ? r.confirmation : `Rechazada: ${r.risk_check.violations.join("; ")}`)); setTimeout(refresh, 1200); }
  });
  fill(box, el("p", { class: "note" }, `Ejecución: simulación ${status.execution.simulation}. Real: ${status.execution.live}.`),
    el("h3", {}, "Límites de riesgo"), lim, el("h3", {}, "Tamaño de posición"), size, sizeOut,
    el("h3", {}, "Orden simulada (control de riesgo previo)"), order, orderOut,
    el("h3", {}, "Posiciones abiertas"), table(["Instrumento", "Cantidad", "Precio medio", "Stop", "Riesgo", "P&L realizado"], positions.map((p) => [p.instrument, p.quantity, p.avg_price, p.stop_loss, p.risk, p.realized_pnl])),
    el("h3", {}, "Órdenes"), table(["Fecha", "Instr.", "Lado", "Cant.", "Ref.", "Ejecución", "Estado", "Motivo"], orders.map((o) => [date(o.created_at), o.instrument, o.side, o.quantity, o.reference_price, o.fill_price, o.status, (o.risk_check.violations || []).join("; ") || o.risk_check.note || ""])));
};

VIEWS.alerts = async (box) => {
  const [rules, alerts] = await Promise.all([api("/quant/alerts/rules"), api("/quant/alerts")]);
  if (alerts.some((a) => !a.read)) await send("POST", "/quant/alerts/read").catch(() => null);
  const bars = byKind("bars");
  const form = el("form", { class: "form inline-grid" },
    el("label", {}, "Nombre", el("input", { name: "name", required: true, value: "Volumen fuerte" })),
    el("label", {}, "Tipo", el("select", { name: "kind" }, ["volume_spike", "expression", "structure_change", "level_proximity", "delta_extreme", "statistical", "macro_event"].map((k) => el("option", {}, k)))),
    el("label", {}, "Datos", el("select", { name: "ds" }, el("option", { value: "" }, "—"), options(bars, (d) => `${d.symbol} ${d.timeframe}`))),
    el("label", {}, "Parámetros (JSON)", el("input", { name: "params", value: '{"multiple": 2, "lookback": 20}' })),
    el("label", {}, "Canales (coma)", el("input", { name: "channels", value: "internal" })),
    el("button", { class: "primary", type: "submit" }, "Crear regla"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    let params;
    try { params = JSON.parse(f.get("params") || "{}"); } catch { toast("Los parámetros deben ser JSON"); return; }
    const body = { name: f.get("name"), kind: f.get("kind"), dataset_id: f.get("ds") || null, params, channels: String(f.get("channels")).split(",").map((x) => x.trim()).filter(Boolean) };
    if (await guarded(() => send("POST", "/quant/alerts/rules", body))) { toast("Regla creada"); refresh(); }
  });
  fill(box, el("p", { class: "note" }, "Las reglas se evalúan al importar datos o a petición; no hay datos en tiempo real conectados. Telegram, Discord y email están pendientes de configurar."),
    form, el("button", { onclick: async () => { const r = await guarded(() => send("POST", "/quant/alerts/evaluate")); if (r) { toast(`${r.length} alertas nuevas`); refresh(); } } }, "Evaluar ahora"),
    el("h3", {}, "Reglas"), table(["Nombre", "Tipo", "Parámetros", "Canales", "Última evaluación"], rules.map((r) => [r.name, r.kind, JSON.stringify(r.params), r.channels.join(", "), date(r.last_checked_at)])),
    el("h3", {}, "Alertas"), alerts.length ? el("ul", { class: "cards" }, alerts.map((a) => el("li", { class: "card" }, el("span", { class: "badge" }, a.rule), el("div", {}, el("b", {}, a.condition), el("p", { class: "muted" }, `Dato: ${date(a.data_ts)} · generada ${date(a.ts)}`), el("pre", { class: "logs" }, JSON.stringify(a.evidence, null, 1)), el("p", { class: "caption" }, Object.entries(a.deliveries).map(([k, v]) => `${k}: ${v}`).join(" · ")))))) : el("p", { class: "muted" }, "Sin alertas."));
};

// --- navegación -------------------------------------------------------------------------------------
async function refresh() {
  await loadDatasets();
  for (const b of $("tabs").querySelectorAll("button")) b.setAttribute("aria-selected", String(b.dataset.view === ui.view));
  const box = $("view");
  fill(box, el("p", { class: "muted" }, "Cargando…"));
  try { await VIEWS[ui.view](box); } catch (e) { fill(box, el("p", { class: "no" }, e.message)); }
  const alerts = await api("/quant/alerts").catch(() => []);
  $("alert-count").textContent = alerts.filter((a) => !a.read).length || "";
}

$("tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { ui.view = b.dataset.view; refresh(); } });
$("dataset").addEventListener("change", (e) => { ui.dataset = e.target.value; refresh(); });

(async () => {
  if (!(await window.StanleySession.mount())) return;
  const status = await guarded(() => api("/quant/status"));
  if (status) fill($("notice"), `Datos en tiempo real: no (${status.realtime_note}). Ejecución real: deshabilitada. Investigador IA: ${status.ai_researcher}. Versión del código: ${status.code_version}.`);
  await refresh();
})();
