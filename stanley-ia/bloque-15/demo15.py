"""Demostración real del Bloque 15 (STANLEY MEDIA): servidor real + navegador real.

Material multimedia de PRUEBA generado con ffmpeg (patrones de prueba, tonos y ruido), marcado
como tal. Las métricas y los ingresos son datos de PRUEBA inventados para la demostración y van
etiquetados así. No se registra ninguna publicación: no se publicó nada.
"""
import json, os, signal, socket, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/home/user/mi-mente/stanley-ia")
OUT = ROOT / "bloque-15/capturas"; OUT.mkdir(parents=True, exist_ok=True)
TMP = Path("/tmp/claude-0/demo15"); subprocess.run(["rm", "-rf", str(TMP)]); TMP.mkdir(parents=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
BASE = f"http://127.0.0.1:{PORT}"
env = {**os.environ, "STANLEY_HOME": str(TMP / "home"), "STANLEY_DATABASE_URL": f"sqlite:///{TMP}/stanley.db",
       "STANLEY_API_PORT": str(PORT), "STANLEY_RATE_LIMIT_PER_MINUTE": "5000"}
LOG = []
def log(title, value):
    LOG.append({"paso": title, "resultado": value}); print("·", title, "→", json.dumps(value, ensure_ascii=False, default=str)[:500], flush=True)
def start_server():
    proc = subprocess.Popen([str(ROOT / ".venv/bin/stanley"), "backend", "serve"], env=env, cwd=TMP,
                            stdout=open(TMP / "server.log", "ab"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(150):
        try:
            if urllib.request.urlopen(BASE + "/api/v1/health", timeout=1).status == 200: return proc
        except Exception: time.sleep(0.2)
    raise RuntimeError("el servidor no arrancó")
def api(method, path, body=None, token=None):
    req = urllib.request.Request(BASE + "/api/v1" + path, data=json.dumps(body).encode() if body is not None else None, method=method)
    req.add_header("Content-Type", "application/json")
    if token: req.add_header("X-Stanley-Session", token)
    try:
        with urllib.request.urlopen(req, timeout=600) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
sh = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
# Material de PRUEBA (patrones de ffmpeg)
sh("-f", "lavfi", "-i", "testsrc2=d=10:s=640x360:r=25", "-f", "lavfi", "-i", "sine=f=220:d=10", "-shortest", "-pix_fmt", "yuv420p", "-crf", "30", str(TMP / "prueba-patron.mp4"))
sh("-f", "lavfi", "-i", "anoisesrc=d=40:c=pink:a=0.03", "-ar", "44100", "-q:a", "6", str(TMP / "prueba-musica-ruido.mp3"))
sh("-f", "lavfi", "-i", "color=c=0xFFD400:s=300x300,drawbox=x=60:y=60:w=180:h=180:color=0x101828:t=fill", "-frames:v", "1", str(TMP / "prueba-logo.png"))
(TMP / "PRUEBA-metricas-inventadas.csv").write_text(
    "Content,Video title,Video publish time,Views,Impressions,Impressions click-through rate (%),Average percentage viewed (%)\n"
    "Total,,,2900,31000,5.2,39\n"
    "v1,Install Ollama on Windows,\"Mar 4, 2025\",1500,12000,7.1,46\n"
    "v2,What is a local LLM,\"Mar 6, 2025\",400,9000,2.3,24\n"
    "v3,Ollama vs LM Studio,\"Mar 10, 2025\",1000,10000,6.0,41\n")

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
        def tab(view):
            page.click(f"#tabs button[data-view={view}]"); page.wait_for_timeout(300)
            page.wait_for_function("!document.querySelector('#view').textContent.startsWith('Cargando')", timeout=300000)
            page.wait_for_timeout(700)
        def shot(name): page.screenshot(path=OUT / name, full_page=True)
        def wait_toast(text, timeout=600000):
            page.wait_for_function(f"document.querySelector('#toast').textContent.includes({json.dumps(text)})", timeout=timeout)
            return page.text_content("#toast")
        def submit(form_sel): page.click(f"{form_sel} button[type=submit]")

        page.goto(BASE + "/media"); page.wait_for_url("**/acceso**"); page.wait_for_selector("#setup-view:not([hidden])")
        page.fill("#s-user", "stanley"); page.fill("#s-name", "Propietario"); page.fill("#s-pass", OWNER_PW); page.fill("#s-pass2", OWNER_PW)
        page.click("#setup-form button[type=submit]"); page.wait_for_url("**/media**"); page.wait_for_selector("#notice:not(:empty)")
        token = page.evaluate("sessionStorage.getItem('stanley.session')")
        page.wait_for_timeout(1500)
        log("Aviso inicial", page.text_content("#notice"))
        shot("01-dashboard-capacidades.png")

        # Proyecto y marca (formularios de la interfaz)
        f = "#view form:has(input[name=per_week])"
        page.fill(f"{f} input[name=name]", "Canal IA local"); page.fill(f"{f} input[name=description]", "Tutoriales de IA local en inglés")
        page.fill(f"{f} input[name=goals]", "3 vídeos por semana, monetizar"); page.fill(f"{f} input[name=language]", "en")
        submit(f); wait_toast("Proyecto creado"); page.wait_for_timeout(1500)
        f = "#view form:has(input[name=palette])"
        page.fill(f"{f} input[name=name]", "Canal IA local"); page.fill(f"{f} input[name=cta]", "Subscribe for more local AI")
        submit(f); wait_toast("Marca guardada"); page.wait_for_timeout(1500)
        shot("02-dashboard-proyecto-y-marca.png")
        pid = api("GET", "/media/projects", token=token)[1]["data"][0]["id"]

        tab("planner")
        f = "#view form:has(select[name=format])"
        page.fill(f"{f} input[name=title]", "Install Ollama on Windows"); page.select_option(f"{f} select[name=format]", "tutorial")
        page.fill(f"{f} input[name=keywords]", "ollama,windows"); page.fill(f"{f} input[name=language]", "en")
        page.fill(f"{f} input[name=scheduled_at]", "2026-12-10T18:00")
        submit(f); wait_toast("Pieza creada"); page.wait_for_timeout(1500)
        page.click("#view button:text-is('→ planning')"); page.wait_for_timeout(1500)
        shot("03-content-planner.png")
        cid = api("GET", f"/media/projects/{pid}/contents", token=token)[1]["data"][0]["id"]

        tab("research")
        f = "#view form:has(select[name=reliability])"
        page.fill(f"{f} input[name=title]", "Ollama — documentación oficial"); page.fill(f"{f} input[name=url]", "https://github.com/ollama/ollama")
        page.select_option(f"{f} select[name=kind]", "fuente_oficial"); page.select_option(f"{f} select[name=reliability]", "alta")
        submit(f); wait_toast("Fuente registrada"); page.wait_for_timeout(1200)
        f = "#view form:has(select[name=source_id])"
        page.fill(f"{f} input[name=topic]", "ollama"); page.fill(f"{f} input[name=text]", "Ollama runs language models locally on your own computer")
        page.select_option(f"{f} select[name=source_id]", index=1)
        submit(f); wait_toast("Afirmación registrada"); page.wait_for_timeout(1200)
        page.click("#view button:text-is('Verificar')"); page.wait_for_timeout(1500)
        page.fill("#view textarea[name=comments]", "¿Funciona Ollama sin GPU?\nGran vídeo\n¿Cómo instalo Ollama en Windows?\n¿funciona ollama sin gpu?\n¿Qué modelo uso para programar?")
        page.click("#view form:has(textarea[name=comments]) button[type=submit]"); page.wait_for_timeout(2000)
        shot("04-research.png")
        log("Investigación", api("GET", f"/media/projects/{pid}/research?topic=ollama", token=token)[1]["data"]["gaps"])

        # Biblioteca: material de PRUEBA subido desde la interfaz
        tab("assets")
        for name in ("prueba-patron.mp4", "prueba-musica-ruido.mp3", "prueba-logo.png"):
            page.set_input_files("#view form:has(input[name=path]) input[type=file]", str(TMP / name))
            page.fill("#view form:has(input[name=path]) input[name=tags]", "prueba")
            submit("#view form:has(input[name=path])"); wait_toast(f"Añadido"); page.wait_for_timeout(1500)
        assets = {a["name"]: a for a in api("GET", f"/media/projects/{pid}/assets", token=token)[1]["data"]}
        api("PUT", f"/media/assets/{assets['prueba-musica-ruido.mp3']['id']}", {"rights": {"license": "propia", "rights_holder": "STANLEY (ruido generado)", "attribution": ""}}, token=token)
        fake = api("POST", f"/media/projects/{pid}/assets/import-file", {"path": "/etc/passwd"}, token=token)
        log("Importar /etc/passwd por ruta", {"http": fake[0], "error": fake[1].get("error", {}).get("message")})
        tab("assets"); page.wait_for_timeout(2500)
        shot("05-asset-manager.png")
        log("Biblioteca", [(a["name"], a["kind"], (a["meta"] or {}).get("duration_s"), a["license"]) for a in assets.values()])

        tab("script")
        f = "#view form:has(textarea[name=points])"
        page.select_option(f"{f} select[name=format]", "tutorial"); page.select_option(f"{f} select[name=tone]", "didactico")
        page.select_option(f"{f} select[name=language]", "en"); page.fill(f"{f} input[name=target_seconds]", "45")
        page.select_option(f"{f} select[name=hook]", "fact"); page.select_option(f"{f} select[name=fact_id]", index=1)
        page.fill(f"{f} textarea[name=points]", "Download: Go to the official website and download the Windows installer. Run it and keep the default options.\nFirst model: Open a terminal and type ollama run followed by a model name. The first run downloads the model, so it takes a while.\nNext steps: Try a smaller model if your computer has little memory, and keep the app updated.")
        submit(f); wait_toast("Guion escrito"); page.wait_for_timeout(1500)
        shot("06-script-editor.png")
        script = api("GET", f"/media/contents/{cid}/scripts", token=token)[1]["data"][-1]
        log("Guion", {"secciones": [s["type"] for s in script["sections"]], "estimado_s": script["meta"]["estimated_seconds"], "avisos": script["meta"]["warnings"], "hook": script["sections"][0]["text"]})

        tab("audio")
        submit("#view form:has(select[name=voice])"); log("Narración", wait_toast("Narración:"))
        page.wait_for_timeout(1500); shot("07-audio-studio.png")

        tab("subtitles")
        submit("#view form:has(select[name=audio])"); log("Subtítulos", wait_toast("subtítulos"))
        page.wait_for_timeout(2000); shot("08-subtitle-editor.png")

        tab("image")
        page.fill("#view form input[name=text]", "OLLAMA on Windows")
        submit("#view form:has(input[name=text])"); log("Miniaturas", wait_toast("miniaturas"))
        page.wait_for_timeout(3000); shot("09-image-studio.png")

        tab("video")
        f = "#view form:has(select[name=v1])"
        page.select_option(f"{f} select[name=v1]", assets["prueba-patron.mp4"]["id"])
        page.select_option(f"{f} select[name=v2]", assets["prueba-patron.mp4"]["id"]); page.select_option(f"{f} select[name=tr]", "fade")
        narr = [a for a in api("GET", f"/media/projects/{pid}/assets?kind=audio", token=token)[1]["data"] if a["origin"] == "local_tts"][0]
        page.select_option(f"{f} select[name=a1]", narr["id"]); page.select_option(f"{f} select[name=logo]", assets["prueba-logo.png"]["id"])
        page.select_option(f"{f} select[name=sub]", index=1); page.select_option(f"{f} select[name=size]", "1280x720")
        submit(f); page.wait_for_timeout(500)
        tlj = json.loads(page.input_value("#view textarea.code"))
        tlj["video"].append({"asset_id": assets["prueba-logo.png"]["id"], "duration_s": 25, "fit": "contain", "transition": {"type": "dissolve", "duration": 1}})  # cubre toda la narración
        tlj["audio"].append({"asset_id": assets["prueba-musica-ruido.mp3"]["id"], "role": "music", "volume": 0.15, "fade_out": 2})
        page.fill("#view textarea.code", json.dumps(tlj))
        page.click("#view button:text-is('Guardar versión')"); log("Línea de tiempo", wait_toast("Versión 1")); page.wait_for_timeout(1500)
        page.click("#view button:text-is('Vista previa')"); log("Vista previa", wait_toast("Vista previa:")); page.wait_for_timeout(1500)
        page.click("#view button:text-is('Renderizar')"); log("Render", wait_toast("Render:")); page.wait_for_timeout(2500)
        shot("10-video-studio.png")
        render = [a for a in api("GET", f"/media/projects/{pid}/assets?kind=video", token=token)[1]["data"] if a["operation"].get("op") == "render"][0]
        f = "#view form:has(input[name=targets])"
        page.select_option(f"{f} select[name=video]", render["id"]); page.fill(f"{f} input[name=targets]", "youtube_shorts")
        page.fill(f"{f} input[name=end]", "8"); page.fill(f"{f} input[name=title]", "Install Ollama in 8 seconds"); page.fill(f"{f} input[name=cta]", "Follow for more")
        submit(f); log("Reutilización", wait_toast("piezas nuevas")); page.wait_for_timeout(1500)
        for s_ in (1.0, 5.0, 30.0):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(s_), "-i", str(Path(env["STANLEY_HOME"]) / "workspaces/ordenador/media/canal-ia-local" / render["path"]), "-frames:v", "1", "-vf", "scale=640:-1", str(TMP / f"render-{s_}.png")], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(TMP / "render-1.0.png"), "-i", str(TMP / "render-5.0.png"), "-i", str(TMP / "render-30.0.png"), "-filter_complex", "hstack=3", str(OUT / "11-fotogramas-del-render.png")], check=True)
        log("Render (metadatos)", {k: render["meta"].get(k) for k in ("duration_s", "width", "height", "vcodec", "acodec")} | {"origen": render["origin"], "versión": render["version"], "operación": render["operation"]["op"]})

        tab("social")
        f = "#view form:has(select[name=platform])"
        page.check(f"{f} input[type=checkbox] >> nth=0")
        thumbs = page.locator(f"{f} label:has-text('Miniatura') input"); thumbs.first.check()
        submit(f); log("Paquete", wait_toast("Preparada")); page.wait_for_timeout(1500)
        page.click("#view button:text-is('Publicar por API')"); log("Publicar por API", wait_toast("no disponible"))
        page.wait_for_timeout(800); shot("12-social-media.png")

        tab("analytics")
        page.set_input_files("#view input[type=file]", str(TMP / "PRUEBA-metricas-inventadas.csv"))
        submit("#view form:has(input[type=file])"); wait_toast("filas importadas"); page.wait_for_timeout(2000)
        shot("13-analytics.png")
        log("Recomendaciones (datos de PRUEBA)", api("GET", f"/media/projects/{pid}/analytics", token=token)[1]["data"]["recommendations"])

        tab("money")
        f = "#view form:has(input[name=amount])"
        for d, kind, cat, amount, src in (("2026-11-05", "income", "afiliados", "42.5", "PRUEBA (dato inventado)"), ("2026-11-09", "expense", "software", "12", "PRUEBA (dato inventado)")):
            page.fill(f"{f} input[name=date]", d); page.select_option(f"{f} select[name=kind]", kind); page.select_option(f"{f} select[name=category]", cat)
            page.fill(f"{f} input[name=amount]", amount); page.fill(f"{f} input[name=source]", src); submit(f); page.wait_for_timeout(1500)
        f = "#view form:has(input[name=subscribers])"
        page.fill(f"{f} input[name=subscribers]", "320"); submit(f); page.wait_for_timeout(2000)
        shot("14-monetization.png")

        tab("dashboard"); page.wait_for_timeout(1500); shot("15-dashboard-trabajos-y-memoria.png")
        jobs = api("GET", f"/media/projects/{pid}/jobs", token=token)[1]["data"]
        log("Trabajos ffmpeg", {"total": len(jobs), "estados": sorted({j["status"] for j in jobs}), "operaciones": sorted({j["operation"] for j in jobs})})
        st, u = api("POST", "/users", {"username": "vera", "display_name": "Vera", "role": "viewer"}, token=token)
        api("POST", f"/security/users/{u['data']['id']}/password", {"password": "clave-de-vera-2026"}, token=token)  # pragma: allowlist secret
        vt = api("POST", "/auth/login", {"username": "vera", "password": "clave-de-vera-2026"})[1]["data"]["token"]  # pragma: allowlist secret
        log("Rol lector", {"GET proyectos": api("GET", "/media/projects", token=vt)[0],
                           "POST procesar": api("POST", f"/media/assets/{assets['prueba-patron.mp4']['id']}/process", {"operation": "frame", "params": {}}, token=vt)[0],
                           "POST ocultar": api("POST", f"/media/assets/{assets['prueba-logo.png']['id']}/hide", {"confirm": "x"}, token=vt)[0]})
        core = api("POST", "/core/instructions", {"instruction": "Quiero crear un canal de YouTube sobre inteligencia artificial"}, token=token)[1]["data"]
        log("CORE", {"plan": [s["tool"] for s in core["plan"]], "respuesta": core["response"][:300]})
        browser.close()
finally:
    os.killpg(server.pid, signal.SIGINT); server.wait(timeout=90)
log("Errores de consola", errors)
(ROOT / "bloque-15/demo-resultados.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1, default=str))
