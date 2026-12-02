"""Demostración real: STANLEY QUANT con datos de mercado REALES (Yahoo Finance y Dukascopy).

Servidor real + Chromium real + descargas reales por red desde el formulario de la interfaz.
Complementa la demostración del Bloque 14, que usaba datos sintéticos porque entonces no había
acceso autorizado a ningún proveedor.
"""
import json, os, socket, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/home/user/mi-mente/stanley-ia")
OUT = ROOT / "bloque-14/capturas-datos-reales"; OUT.mkdir(parents=True, exist_ok=True)
TMP = Path("/tmp/claude-0/demo14r"); subprocess.run(["rm", "-rf", str(TMP)]); TMP.mkdir(parents=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
BASE = f"http://127.0.0.1:{PORT}"
env = {**os.environ, "STANLEY_HOME": str(TMP / "home"), "STANLEY_DATABASE_URL": f"sqlite:///{TMP}/stanley.db",
       "STANLEY_API_PORT": str(PORT), "STANLEY_RATE_LIMIT_PER_MINUTE": "5000"}
LOG = []
def log(title, value):
    LOG.append({"paso": title, "resultado": value}); print("·", title, "→", json.dumps(value, ensure_ascii=False)[:600], flush=True)
def start_server():
    proc = subprocess.Popen([str(ROOT / ".venv/bin/stanley"), "backend", "serve"], env=env, cwd=TMP,
                            stdout=open(TMP / "server.log", "ab"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(150):
        try:
            if urllib.request.urlopen(BASE + "/api/v1/health", timeout=1).status == 200: return proc
        except Exception: time.sleep(0.2)
    raise RuntimeError("el servidor no arrancó")
def api(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + "/api/v1" + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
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
        page = browser.new_context(viewport={"width": 1400, "height": 950}).new_page()
        page.on("console", lambda m: errors.append(f"{page.url}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url}: {e}"))
        def tab(view):
            page.click(f"#tabs button[data-view={view}]"); page.wait_for_timeout(300)
            page.wait_for_function("!document.querySelector('#view').textContent.startsWith('Cargando')", timeout=120000)
            page.wait_for_timeout(600)
        def shot(name): page.screenshot(path=OUT / name, full_page=True)
        def fetch_form(provider, symbol, start, end, remote="", timeframe="1d"):
            tab("data")
            form = "form:has(select[name=provider])"
            page.select_option(f"{form} select[name=provider]", provider)
            page.fill(f"{form} input[name=symbol]", symbol); page.fill(f"{form} input[name=remote_symbol]", remote)
            page.fill(f"{form} input[name=start]", start); page.fill(f"{form} input[name=end]", end)
            page.select_option(f"{form} select[name=timeframe]", timeframe)
            page.click(f"{form} button[type=submit]")
            page.wait_for_function("document.querySelector('#toast') && !document.querySelector('#toast').textContent.includes('Descargando') || document.querySelector('#view h3') && document.querySelector('#view').textContent.includes('Descargado:')", timeout=180000)
            page.wait_for_timeout(1200)
            return page.text_content("#view"), page.text_content("#toast")

        page.goto(BASE + "/quant"); page.wait_for_url("**/acceso**"); page.wait_for_selector("#setup-view:not([hidden])")
        page.fill("#s-user", "stanley"); page.fill("#s-name", "Propietario"); page.fill("#s-pass", OWNER_PW); page.fill("#s-pass2", OWNER_PW)
        page.click("#setup-form button[type=submit]"); page.wait_for_url("**/quant**"); page.wait_for_selector("#notice:not(:empty)")
        token = page.evaluate("sessionStorage.getItem('stanley.session')")
        tab("data")
        providers = {p["id"]: p["status"] for p in api("GET", "/quant/providers", token=token)[1]["data"]}
        log("Catálogo de proveedores", providers)
        shot("01-proveedores.png")

        # 1) Yahoo Finance: SPY diario, 6 meses reales
        view, _ = fetch_form("yahoo", "SPY", "2026-06-01T00:00", "2026-12-01T00:00")
        shot("02-yahoo-spy-diario.png")
        ds = api("GET", "/quant/datasets", token=token)[1]["data"]
        spy = next(d for d in ds if d["symbol"] == "SPY")
        log("Yahoo SPY 1d (descarga real)", {k: spy[k] for k in ("rows", "timeframe", "start", "end", "source", "origin", "freshness", "synthetic", "file_name")} | {"calidad": spy["quality"]["score"], "rechazadas": spy["quality"]["rejected"], "notas": spy["quality"]["notes"]})

        # 2) Yahoo Finance: EURUSD=X horario, últimos días (con barra en formación si el mercado está abierto)
        view, _ = fetch_form("yahoo", "EURUSD", "2026-11-25T00:00", "2026-12-02T06:00", remote="EURUSD=X", timeframe="1h")
        ds = api("GET", "/quant/datasets", token=token)[1]["data"]
        fx = next(d for d in ds if d["symbol"] == "EURUSD" and d["kind"] == "bars")
        log("Yahoo EURUSD=X 1h (descarga real)", {k: fx[k] for k in ("rows", "start", "end", "freshness")} | {"calidad": fx["quality"]["score"], "rechazadas": fx["quality"]["rejected"], "volumen_cero": fx["quality"]["zero_volume"]})

        # 3) Dukascopy: ticks EURUSD de 3 horas reales de 2024 (el servidor a veces corta conexiones)
        duka = None
        for attempt in range(3):
            view, toast = fetch_form("dukascopy", "EURUSD", "2024-06-03T12:00", "2024-06-03T15:00")
            if "Descargado:" in view:
                duka = next(d for d in api("GET", "/quant/datasets", token=token)[1]["data"] if d["kind"] == "ticks")
                break
            log(f"Dukascopy intento {attempt + 1}", {"aviso": toast})
            time.sleep(30)
        shot("03-dukascopy-ticks.png")
        if duka:
            log("Dukascopy EURUSD ticks (descarga real)", {k: duka[k] for k in ("rows", "start", "end", "source", "freshness")} | {"calidad": duka["quality"]["score"], "notas": duka["quality"]["notes"]})

        # 4) Análisis técnico sobre los datos reales de SPY
        page.select_option("#dataset", spy["id"]); page.wait_for_timeout(500)
        tab("technical"); shot("04-spy-analisis-tecnico.png")
        st, analysis = api("GET", f"/quant/datasets/{spy['id']}/overview", token=token)
        log("Análisis de mercado de SPY (datos reales)", {"http": st, "resumen": json.dumps(analysis.get("data", analysis), ensure_ascii=False)[:400]})

        # 5) Repetir la misma descarga: no se duplica
        st, r = api("POST", "/quant/data/fetch", {"provider": "yahoo", "symbol": "SPY", "start": "2026-06-01T00:00:00Z", "end": "2026-12-01T00:00:00Z", "timeframe": "1d"}, token=token)
        log("Misma descarga otra vez", {"http": st, "mensaje": r.get("error", {}).get("message")})

        # 6) Símbolo inexistente: el mensaje de Yahoo tal cual
        st, r = api("POST", "/quant/data/fetch", {"provider": "yahoo", "symbol": "NOEXISTE", "remote_symbol": "NOEXISTE123XYZ", "start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"}, token=token)
        log("Símbolo inexistente", {"http": st, "mensaje": r.get("error", {}).get("message")})

        # 7) Rol lector: puede consultar, no descargar
        st, user = api("POST", "/users", {"username": "vera", "display_name": "Vera", "role": "viewer"}, token=token)
        api("POST", f"/security/users/{user['data']['id']}/password", {"password": "clave-de-vera-2026"}, token=token)  # pragma: allowlist secret
        vt = api("POST", "/auth/login", {"username": "vera", "password": "clave-de-vera-2026"})[1]["data"]["token"]  # pragma: allowlist secret
        st, _ = api("POST", "/quant/data/fetch", {"provider": "yahoo", "symbol": "QQQ", "start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"}, token=vt)
        log("Rol lector descarga", {"http": st})
        tab("data"); shot("05-conjuntos-reales.png")
        browser.close()
finally:
    os.killpg(server.pid, 15)
log("Errores de consola", errors)
(ROOT / "bloque-14/demo-datos-reales.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=2, default=str))
