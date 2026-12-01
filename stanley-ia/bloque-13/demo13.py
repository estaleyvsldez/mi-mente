"""Demostración real del Bloque 13 (STANLEY DEV): servidor real + navegador real."""
import json, os, signal, socket, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/home/user/mi-mente/stanley-ia")
OUT = ROOT / "bloque-13/capturas"; OUT.mkdir(parents=True, exist_ok=True)
TMP = Path("/tmp/claude-0/demo13"); subprocess.run(["rm", "-rf", str(TMP)]); TMP.mkdir(parents=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
BASE = f"http://127.0.0.1:{PORT}"
env = {**os.environ, "STANLEY_HOME": str(TMP / "home"), "STANLEY_DATABASE_URL": f"sqlite:///{TMP}/stanley.db",
       "STANLEY_API_PORT": str(PORT), "STANLEY_RATE_LIMIT_PER_MINUTE": "5000"}
LOG = []
def log(title, value):
    LOG.append({"paso": title, "resultado": value}); print("·", title, "→", json.dumps(value, ensure_ascii=False)[:400], flush=True)
def start_server():
    proc = subprocess.Popen([str(ROOT / ".venv/bin/stanley"), "backend", "serve"], env=env, cwd=TMP,
                            stdout=open(TMP / "server.log", "ab"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(150):
        try:
            if urllib.request.urlopen(BASE + "/api/v1/health", timeout=1).status == 200: return proc
        except Exception: time.sleep(0.2)
    raise RuntimeError("el servidor no arrancó")
def stop_server(proc):
    os.killpg(proc.pid, signal.SIGINT); proc.wait(timeout=90)
def api(method, path, body=None, token=None):
    req = urllib.request.Request(BASE + "/api/v1" + path, data=json.dumps(body).encode() if body is not None else None, method=method)
    req.add_header("Content-Type", "application/json")
    if token: req.add_header("X-Stanley-Session", token)
    try:
        with urllib.request.urlopen(req, timeout=300) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
def wait_status(dev_id, token, done=("completed", "blocked", "failed"), timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        p = api("GET", f"/dev/projects/{dev_id}", token=token)[1]["data"]
        if p["status"] in done and not p["running"]: return p
        time.sleep(1)
    raise TimeoutError(p)

server = start_server()
errors = []
OWNER_PW = "propietario-demo-2026"  # pragma: allowlist secret
VIEWER_PW = "clave-de-vera-2026"  # pragma: allowlist secret
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium-1243/chrome-linux64/chrome")
        ctx = browser.new_context(viewport={"width": 1400, "height": 950}, device_scale_factor=1)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(f"{page.url}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url}: {e}"))
        page.goto(BASE + "/desarrollo"); page.wait_for_url("**/acceso**"); page.wait_for_selector("#setup-view:not([hidden])")
        page.fill("#s-user", "stanley"); page.fill("#s-name", "Propietario"); page.fill("#s-pass", OWNER_PW); page.fill("#s-pass2", OWNER_PW)
        page.click("#setup-form button[type=submit]"); page.wait_for_url("**/desarrollo"); page.wait_for_selector("#who .badge")
        token = page.evaluate("sessionStorage.getItem('stanley.session')")
        log("Sin sesión → /acceso → /desarrollo", {"url": page.url, "sesion": bool(token)})
        log("Módulo dev en el registro", [m for m in api("GET", "/modules", token=token)[1]["data"] if m["name"] == "dev"])

        # 1. Idea → análisis → diseño → se detiene a que una persona apruebe
        page.click("#new-box summary")
        page.fill("#n-idea", "Quiero una aplicación parecida a Uber para pedir viajes con conductores")
        page.click("#new-form button[type=submit]")
        page.wait_for_selector(".blocked"); time.sleep(1)
        projects = api("GET", "/dev/projects", token=token)[1]["data"]; dev_id = projects[0]["id"]
        p = wait_status(dev_id, token); page.reload(); page.wait_for_selector(".blocked")
        page.screenshot(path=OUT / "1-idea-analizada-espera-aprobacion.png", full_page=True)
        log("Idea «parecida a Uber» analizada", {"estado": p["status"], "motivo": p["blocked_reason"], "etapas": p["stages_done"], "preguntas": [q["id"] for q in p["questions"]], "notas": p["notes"]})
        page.click("nav.tabs button:text-is(\"Diseño\")"); page.wait_for_timeout(800)
        page.screenshot(path=OUT / "2-especificacion-y-arquitectura.png", full_page=True)

        # 2. Aprobación → código → pruebas → depuración → revisión → verificación → entrega
        t0 = time.time()
        page.click("nav.tabs button:text-is(\"Resumen\")"); page.wait_for_selector(".blocked button.primary"); page.click(".blocked button.primary")
        end = time.time() + 30
        while api("GET", f"/dev/projects/{dev_id}", token=token)[1]["data"]["blocked_reason"] == "design_review" and time.time() < end:
            time.sleep(0.3)
        p = wait_status(dev_id, token, timeout=600)
        page.reload(); page.wait_for_selector("#detail h2"); page.wait_for_timeout(800)
        page.screenshot(path=OUT / "3-proyecto-entregado.png", full_page=True)
        log("Pipeline tras aprobar el diseño", {"estado": p["status"], "etapas": p["stages_done"], "segundos": round(time.time() - t0, 1), "entrega": p["report"].get("delivery")})
        runs = api("GET", f"/dev/projects/{dev_id}/runs", token=token)[1]["data"]
        log("Ejecuciones registradas", [{"tipo": r["kind"], "estado": r["status"], "resumen": {k: r["summary"].get(k) for k in ("tests", "failing", "score", "http") if k in r["summary"]}} for r in runs])
        for tab, name in (("Tareas", "4-plan-de-tareas"), ("Pruebas", "5-pruebas"), ("Revisión", "6-revision-de-codigo"), ("Memoria", "7-memoria-del-proyecto")):
            page.click(f"nav.tabs button:text-is(\"{tab}\")"); page.wait_for_timeout(900)
            page.screenshot(path=OUT / f"{name}.png", full_page=True)

        # 3. Edición en el editor: se introduce un error real y se guarda (checkpoint Git)
        page.click("nav.tabs button:text-is(\"Archivos\")"); page.wait_for_selector(".tree li")
        page.click(".tree li >> text=app/servicios.py"); page.wait_for_function("document.querySelector('.editor').value.length > 100")
        content = page.input_value(".editor")
        page.fill(".editor", content.replace("import re\n", "", 1))
        page.click("text=Guardar (con checkpoint Git)"); page.wait_for_timeout(2500)
        page.screenshot(path=OUT / "8-editor-cambio-con-error.png", full_page=True)
        code, tests = api("POST", f"/dev/projects/{dev_id}/test", token=token)
        log("Pruebas tras el cambio con error", {"http": code, "resumen": tests["data"]["summary"]})
        # 4. Depuración: detectar → reproducir → causa → corregir → verificar → regresión
        page.click("nav.tabs button:text-is(\"Errores\")"); page.wait_for_selector("text=Detectar y corregir errores")
        page.click("text=Detectar y corregir errores")
        page.wait_for_selector(".cards .card", timeout=300_000); page.wait_for_timeout(800)
        page.screenshot(path=OUT / "9-error-detectado-y-corregido.png", full_page=True)
        log("Errores detectados", api("GET", f"/dev/projects/{dev_id}/issues", token=token)[1]["data"])
        page.click("nav.tabs button:text-is(\"Versiones\")"); page.wait_for_selector("text=Ver cambios")
        page.click("text=Ver cambios >> nth=0"); page.wait_for_selector(".diff:not([hidden])"); page.wait_for_timeout(500)
        page.screenshot(path=OUT / "10-historial-y-diff.png", full_page=True)
        log("Historial Git", [c["message"] for c in api("GET", f"/dev/projects/{dev_id}/git/log", token=token)[1]["data"]])

        # 5. Terminal bajo la política del COMPUTER ENGINE
        page.click("nav.tabs button:text-is(\"Terminal\")"); page.fill(".term input", "python -m unittest -q"); page.click(".term button")
        page.wait_for_function("document.querySelector('pre.logs').textContent.includes('código de salida')", timeout=180_000)
        page.screenshot(path=OUT / "11-terminal.png", full_page=True)
        code, body = api("POST", f"/dev/projects/{dev_id}/terminal", {"command": ["rm", "-rf", "/"]}, token)
        log("Terminal: «rm -rf /»", {"http": code, "respuesta": body.get("data", body.get("error"))})
        code, body = api("POST", f"/dev/projects/{dev_id}/terminal", {"command": ["git", "push", "origin", "main"]}, token)
        log("Terminal: «git push» (nivel 3)", {"http": code, "respuesta": (body.get("data") or {}).get("status") or body.get("error")})
        code, body = api("GET", f"/dev/projects/{dev_id}/file?path=../../../../stanley.db", token=token)
        log("Leer fuera del proyecto", {"http": code, "mensaje": body.get("error", {}).get("message")})

        # 6. La aplicación generada, en el navegador
        app_root = Path(p["path"])
        app_proc = subprocess.Popen(["python", "servidor.py", "--port", "0"], cwd=app_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        line = ""
        while "http://" not in line:
            line = app_proc.stdout.readline()
            if not line: raise RuntimeError("la app generada no arrancó")
        url = "http://" + line.strip().split("http://")[-1]
        ap = ctx.new_page(); ap.on("pageerror", lambda e: errors.append(f"app: {e}"))
        ap.goto(url); ap.wait_for_timeout(1200)
        ap.screenshot(path=OUT / "12-aplicacion-generada.png", full_page=True); ap.close()
        app_proc.terminate(); app_proc.wait(10)
        log("Aplicación generada arranca", {"url": url})

        # 7. CORE: «crea una aplicación…» → STANLEY DEV
        code, mission = api("POST", "/core/instructions", {"instruction": "Crea una aplicación para gestionar las reservas de clases de un gimnasio", "wait": True}, token)
        m = mission["data"]
        log("CORE → STANLEY DEV", {"http": code, "estado": m["status"], "plan": [s["tool"] for s in m["plan"]], "respuesta": m.get("response", {}).get("text", "")[:300] if isinstance(m.get("response"), dict) else str(m.get("response"))[:300]})

        # 8. Permisos: lectora y tipo de proyecto sin generador
        code, viewer = api("POST", "/users", {"username": "vera", "display_name": "Vera", "role": "viewer"}, token)
        api("POST", f"/security/users/{viewer['data']['id']}/password", {"password": VIEWER_PW}, token)
        vt = api("POST", "/auth/login", {"username": "vera", "password": VIEWER_PW})[1]["data"]["token"]
        log("Lectora: listar proyectos", api("GET", "/dev/projects", token=vt)[0])
        code, body = api("POST", "/dev/projects", {"idea": "Quiero otra aplicación de reservas de salas"}, vt)
        log("Lectora: crear proyecto", {"http": code, "mensaje": body["error"]["message"]})
        code, body = api("POST", f"/dev/projects/{dev_id}/terminal", {"command": ["python", "--version"]}, vt)
        log("Lectora: terminal", {"http": code})
        code, game = api("POST", "/dev/projects", {"idea": "Quiero un videojuego de plataformas en 2D con niveles"}, token)
        g = wait_status(game["data"]["id"], token)
        log("Tipo sin generador (videojuego)", {"estado": g["status"], "motivo": g["blocked_reason"], "mensaje": g["message"]})
        browser.close()

    # 9. Reinicio en mitad del pipeline → interrumpido → reanudable
    code, body = api("POST", "/dev/projects", {"idea": "Necesito una aplicación de reservas para un restaurante", "confirm_design": False}, token)
    rid = body["data"]["id"]; time.sleep(2.5)
    before = api("GET", f"/dev/projects/{rid}", token=token)[1]["data"]
    stop_server(server); server = start_server()
    token = api("POST", "/auth/login", {"username": "stanley", "password": OWNER_PW})[1]["data"]["token"]
    after = api("GET", f"/dev/projects/{rid}", token=token)[1]["data"]
    log("Reinicio del servidor a mitad del pipeline", {"antes": [before["status"], before["stage"]], "despues": [after["status"], after["blocked_reason"], after["stage"], after["stages_done"]], "mensaje": after["message"]})
    api("POST", f"/dev/projects/{rid}/run", token=token)
    done = wait_status(rid, token, timeout=600)
    log("Reanudado", {"estado": done["status"], "etapas": done["stages_done"]})
finally:
    stop_server(server)
log("Errores de consola del navegador", errors)
(ROOT / "bloque-13/demo-resultados.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=2) + "\n")
