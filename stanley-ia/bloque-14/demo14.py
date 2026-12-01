"""Demostración real del Bloque 14 (STANLEY QUANT): servidor real + navegador real.

Los datos de mercado de esta demostración son SINTÉTICOS (generados con semilla) porque
esta sesión no tiene ningún proveedor de datos conectado. Se marcan como tales en la interfaz.
"""
import json, os, signal, socket, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/home/user/mi-mente/stanley-ia")
OUT = ROOT / "bloque-14/capturas"; OUT.mkdir(parents=True, exist_ok=True)
TMP = Path("/tmp/claude-0/demo14"); subprocess.run(["rm", "-rf", str(TMP)]); TMP.mkdir(parents=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
BASE = f"http://127.0.0.1:{PORT}"
env = {**os.environ, "STANLEY_HOME": str(TMP / "home"), "STANLEY_DATABASE_URL": f"sqlite:///{TMP}/stanley.db",
       "STANLEY_API_PORT": str(PORT), "STANLEY_RATE_LIMIT_PER_MINUTE": "5000"}
LOG = []
def log(title, value):
    LOG.append({"paso": title, "resultado": value}); print("·", title, "→", json.dumps(value, ensure_ascii=False)[:500], flush=True)
def start_server():
    proc = subprocess.Popen([str(ROOT / ".venv/bin/stanley"), "backend", "serve"], env=env, cwd=TMP,
                            stdout=open(TMP / "server.log", "ab"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(150):
        try:
            if urllib.request.urlopen(BASE + "/api/v1/health", timeout=1).status == 200: return proc
        except Exception: time.sleep(0.2)
    raise RuntimeError("el servidor no arrancó")
def api(method, path, body=None, token=None, raw=None, ctype="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + "/api/v1" + path, data=data, method=method)
    req.add_header("Content-Type", ctype)
    if token: req.add_header("X-Stanley-Session", token)
    try:
        with urllib.request.urlopen(req, timeout=600) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")

server = start_server()
errors = []
OWNER_PW = "propietario-demo-2026"  # pragma: allowlist secret
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1400, "height": 950}, device_scale_factor=1)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"{page.url}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url}: {e}"))
        def tab(view, wait="#view h3, #view h2, #view p, #view form"):
            page.click(f"#tabs button[data-view={view}]"); page.wait_for_timeout(300)
            page.wait_for_function("!document.querySelector('#view').textContent.startsWith('Cargando')", timeout=120000)
            page.wait_for_timeout(500)
        def shot(name): page.screenshot(path=OUT / name, full_page=True)
        def toast_text(): return page.text_content("#toast")

        page.goto(BASE + "/quant"); page.wait_for_url("**/acceso**"); page.wait_for_selector("#setup-view:not([hidden])")
        page.fill("#s-user", "stanley"); page.fill("#s-name", "Propietario"); page.fill("#s-pass", OWNER_PW); page.fill("#s-pass2", OWNER_PW)
        page.click("#setup-form button[type=submit]"); page.wait_for_url("**/quant**"); page.wait_for_selector("#notice:not(:empty)")
        token = page.evaluate("sessionStorage.getItem('stanley.session')")
        page.wait_for_timeout(800)
        log("Estado inicial (sin datos)", {"aviso": page.text_content("#notice"), "vista": page.text_content("#view")})
        shot("01-sin-datos.png")

        # Datos sintéticos (formulario de la interfaz)
        tab("data")
        page.click("details.box summary")
        page.fill("form:has(input[name=seed]) input[name=symbol]", "ES")
        page.fill("input[name=seed]", "7"); page.fill("input[name=count]", "20000"); page.fill("input[name=price]", "5000")
        page.click("form:has(input[name=seed]) button[type=submit]")
        page.wait_for_function("document.querySelector('#dataset').textContent.includes('SINTÉTICO')", timeout=120000)
        page.wait_for_timeout(1500)
        ds = api("GET", "/quant/datasets", token=token)[1]["data"]
        bars_id = ds[0]["id"]
        log("Conjunto sintético de barras", {k: ds[0][k] for k in ("symbol", "kind", "timeframe", "rows", "start", "end", "synthetic", "freshness")} | {"sha256": ds[0]["sha256"][:16] + "…", "calidad": ds[0]["quality"].get("score")})
        # Ticks sintéticos (para order flow)
        st, r = api("POST", "/quant/data/synthetic", {"kind": "ticks", "symbol": "ES", "seed": 3, "count": 6000, "seconds": 1, "price": 5000}, token=token)
        log("Conjunto sintético de ticks", {"http": st, "filas": r["data"]["rows"], "sintetico": r["data"]["synthetic"]})

        # Importación de un CSV (formato NinjaTrader, marca de cierre) desde la interfaz
        csv_path = TMP / "prueba_nt.txt"
        lines = []
        price = 100.0
        for i in range(120):
            t = 1736951400 + 60 * i  # 2025-01-15 14:30 UTC = 09:30 Nueva York
            o = price; c = round(price + ((i * 7) % 5 - 2) * 0.25, 2); h = max(o, c) + 0.25; l = min(o, c) - 0.25
            lt = time.strftime("%Y%m%d %H%M%S", time.gmtime(t - 5 * 3600 + 60))
            lines.append(f"{lt};{o:.2f};{h:.2f};{l:.2f};{c:.2f};{100 + i}"); price = c
        lines.insert(40, lines[40])            # duplicado exacto
        lines.insert(60, lines[60].replace(";1", ";9", 1))  # mismo instante, datos distintos
        csv_path.write_text("\n".join(lines) + "\n")
        page.fill("form:has(input[type=file]) input[name=symbol]", "TEST")
        page.fill("input[name=source]", "Archivo de PRUEBA de la demostración (no es mercado real)")
        page.select_option("select[name=label]", "end")
        page.set_input_files("input[type=file]", str(csv_path))
        page.click("form:has(input[type=file]) button[type=submit]")
        page.wait_for_selector("#view pre.logs", timeout=60000); page.wait_for_timeout(800)
        imported = json.loads(page.text_content("#view pre.logs"))
        log("Importación CSV (formato NinjaTrader, 122 líneas con 1 duplicado y 1 conflicto)", imported)
        shot("02-market-data-importacion-y-calidad.png")
        test_id = next(d["id"] for d in api("GET", "/quant/datasets", token=token)[1]["data"] if d["symbol"] == "TEST")

        page.select_option("#dataset", bars_id); page.wait_for_timeout(1500)
        tab("overview"); page.wait_for_selector("#view svg.chart")
        log("Market Overview", page.text_content("#view .metrics"))
        shot("03-market-overview.png")

        tab("technical"); page.wait_for_selector("#view svg.chart")
        page.click("#view form button[type=submit]"); page.wait_for_timeout(2500)
        shot("04-technical-analysis.png")
        log("Technical Analysis (volume profile)", page.text_content("#view .metrics"))

        tab("orderflow"); page.wait_for_selector("#view svg.chart", timeout=60000)
        shot("05-order-flow.png")
        log("Order Flow", {"lado agresor": page.text_content("#view .tag")})

        tab("options"); shot("06-options-flow-sin-datos.png"); log("Options Flow", page.text_content("#view"))
        tab("macro"); shot("07-macro-sin-datos.png"); log("Macro", page.text_content("#view .note"))

        tab("strategy")
        page.fill("input[name=filter]", "rsi(close, 14) < 70")
        page.click("#view form button.primary"); page.wait_for_timeout(1500)
        tab("strategy"); shot("08-strategy-builder.png")
        log("Estrategias", [s["name"] for s in api("GET", "/quant/strategies", token=token)[1]["data"]])

        tab("backtest")
        page.select_option("#view form select[name=ds] >> nth=0", bars_id)
        page.click("#view form button.primary")
        page.wait_for_selector("#view .metrics", timeout=300000); page.wait_for_timeout(1500)
        shot("09-backtest.png")
        runs = api("GET", "/quant/runs", token=token)[1]["data"]
        run = api("GET", f"/quant/runs/{runs[0]['id']}", token=token)[1]["data"]
        m = run["result"]["metrics"]
        log("Backtest (todo el periodo)", {k: m[k] for k in ("trades", "net_profit", "win_rate_pct", "profit_factor", "expectancy", "max_drawdown", "sharpe", "commissions", "slippage_cost")} | {"look_ahead": run["result"]["lookahead_check"], "avisos": run["warnings"], "version": run["code_version"]})
        page.click("#view button:text-is('Interpretar (cifras verificadas)')"); page.wait_for_selector("#view p.note", timeout=60000)
        log("Interpretación", page.text_content("#view p.note")[:400] + " | " + page.text_content("#view p.note + p"))
        shot("10-backtest-interpretacion.png")
        # train/test
        page.select_option("#view form select[name=split]", "0.7"); page.click("#view form button.primary"); page.wait_for_timeout(4000)
        page.wait_for_selector("#view h3:has-text('VALIDACIÓN')", timeout=300000)
        shot("11-backtest-entrenamiento-validacion.png")
        # walk-forward
        page.select_option("#view form:has(input[name=is]) select[name=ds]", bars_id)
        page.click("#view form:has(input[name=is]) button[type=submit]")
        page.wait_for_selector("#view h3:has-text('Walk')", timeout=600000); page.wait_for_timeout(1500)
        shot("12-walk-forward.png")
        wf = api("GET", "/quant/runs?kind=walkforward", token=token)[1]["data"][0]
        wfr = api("GET", f"/quant/runs/{wf['id']}", token=token)[1]["data"]["result"]
        log("Walk-forward", {"periodo": [wfr["windows"][0]["in_sample"]["from"], wfr["windows"][-1]["out_of_sample"]["to"]], "ventanas": len(wfr["windows"]), "oos": wfr["oos_combined"]["net_profit"], "eficiencia": wfr["efficiency"], "flags": wfr["overfitting_flags"]})

        tab("research")
        page.select_option("#view form select[name=ds]", bars_id)
        page.click("#view form button.primary")
        page.wait_for_selector("#view ol.steps", timeout=300000); page.wait_for_timeout(1000)
        shot("13-research-lab.png")
        log("Estudio", page.text_content("#view ol.steps li:last-child"))

        tab("journal")
        # Operaciones de EJEMPLO introducidas a mano para mostrar el diario (no son operaciones reales)
        entries = [("2025-01-13T09:40", "long", 5000, 4995, 5010, 5010, "", "calma", 1), ("2025-01-13T10:10", "long", 5012, 5007, 5022, 5007, "entrada tardía", "miedo", 1),
                   ("2025-01-13T10:14", "short", 5006, 5011, 4996, 5011, "entrada tardía", "ira", 2), ("2025-01-14T09:45", "long", 5020, 5015, 5030, 5030, "", "calma", 1),
                   ("2025-01-14T11:30", "short", 5025, 5030, 5015, 5030, "entrada tardía", "impaciencia", 1), ("2025-01-15T09:50", "long", 5040, 5035, 5050, 5045, "", "calma", 1)]
        for ts, d, e, sl, tp, ex, mist, emo, qty in entries:
            page.fill("input[name=quantity]", str(qty))
            page.fill("input[name=ts]", ts); page.select_option("select[name=direction]", d)
            page.fill("input[name=entry]", str(e)); page.fill("input[name=stop_loss]", str(sl)); page.fill("input[name=take_profit]", str(tp))
            page.fill("input[name=exit_price]", str(ex)); page.fill("input[name=mistakes]", mist); page.fill("input[name=emotions]", emo)
            page.fill("input[name=strategy]", "apertura")
            page.click("#view form button.primary"); page.wait_for_timeout(1500)
        shot("14-trading-journal.png")
        js = api("GET", "/quant/journal/stats", token=token)[1]["data"]
        log("Diario (6 operaciones introducidas a mano, ejemplo)", {"global": js["overall"], "patrones": js["patterns"]})

        tab("risk")
        page.click("#view form:has(input[name=risk_pct]) button"); page.wait_for_timeout(1200)
        page.click("#view form:has(input[name=reference_price]) button.primary"); page.wait_for_timeout(800)
        log("Orden simulada 1", page.text_content("#view form:has(input[name=reference_price]) + div"))
        page.wait_for_timeout(1500)
        page.fill("#view form:has(input[name=reference_price]) input[name=quantity]", "50")
        page.click("#view form:has(input[name=reference_price]) button.primary"); page.wait_for_timeout(800)
        log("Orden simulada 2 (50 contratos)", page.text_content("#view form:has(input[name=reference_price]) + div"))
        shot("15-risk-management.png")
        page.wait_for_timeout(1500)
        st, live = api("POST", "/quant/orders", {"instrument": "ES", "side": "buy", "quantity": 1, "reference_price": 5000, "stop_loss": 4995, "mode": "live"}, token=token)
        log("Orden en modo real (API)", {"http": st, "error": live.get("error")})

        tab("alerts")
        page.select_option("#view form select[name=ds]", bars_id)
        page.click("#view form button.primary"); page.wait_for_timeout(1500)
        tab("alerts")
        page.fill("#view form input[name=name]", "Precio dentro de 3 ATR de su media (Telegram)")
        page.select_option("#view form select[name=kind]", "expression")
        page.fill("#view form input[name=params]", '{"condition": "abs(close - sma(close, 20)) < 3 * atr(14)", "show": {"sma20": "sma(close, 20)", "atr14": "atr(14)"}}')
        page.fill("#view form input[name=channels]", "internal,telegram")
        page.select_option("#view form select[name=ds]", bars_id); page.click("#view form button.primary"); page.wait_for_timeout(1500)
        tab("alerts"); page.click("#view button:text-is('Evaluar ahora')"); page.wait_for_timeout(3000)
        tab("alerts"); shot("16-alerts.png")
        al = api("GET", "/quant/alerts", token=token)[1]["data"]
        log("Alertas", {"n": len(al), "ejemplo": al[0] if al else None})

        # Seguridad: un rol de solo lectura no puede ejecutar backtests
        st, u = api("POST", "/users", {"username": "vera", "display_name": "Vera", "role": "viewer"}, token=token)
        api("POST", f"/security/users/{u['data']['id']}/password", {"password": "clave-de-vera-2026"}, token=token)  # pragma: allowlist secret
        st2, login = api("POST", "/auth/login", {"username": "vera", "password": "clave-de-vera-2026"})  # pragma: allowlist secret
        vt = login.get("data", {}).get("token")
        log("Rol lector", {"crear": st, "login": st2, "GET datasets": api("GET", "/quant/datasets", token=vt)[0],
                           "POST backtests": api("POST", "/quant/backtests", {"dataset_id": bars_id, "strategy_id": run["strategy_id"]}, token=vt)[0],
                           "PUT risk/limits": api("PUT", "/quant/risk/limits", {}, token=vt)[0]})
        st, core = api("POST", "/core/instructions", {"instruction": "Haz un backtest de trading"}, token=token)
        log("CORE", {"http": st, "respuesta": (core.get("data") or {}).get("response", "")[:300]})
        st, _ = api("DELETE", f"/quant/datasets/{test_id}", token=token)
        log("Borrado del conjunto de PRUEBA importado", st)
        browser.close()
finally:
    os.killpg(server.pid, signal.SIGINT); server.wait(timeout=90)
log("Errores de consola", errors)
(ROOT / "bloque-14/demo-resultados.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1, default=str))
