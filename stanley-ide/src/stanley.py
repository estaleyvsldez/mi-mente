"""Runtime de STANLEY PYTHON IDE (se ejecuta dentro de Pyodide)."""
import sys, os, io, json, builtins, traceback, types, reprlib, codeop, time, shutil, zipfile, ast, linecache

PROJ = "/proj"
_r = reprlib.Repr()
_r.maxstring = 200; _r.maxother = 200; _r.maxlist = 30; _r.maxdict = 30; _r.maxlevel = 3
_hooks = None
SYNC = True          # True: input() bloqueante real. False: modo repetición (último recurso).
MODE = "sab"         # "sab" (Atomics.wait) | "jspi" (pila suspendible) | "replay"
_ASYNC = (None, None)
_INPUTS = []


class NeedInput(BaseException):
    """Señal interna: el programa pide input() y no hay respuesta grabada (modo sin SAB)."""
REPL_NS = {"__name__": "__main__", "__builtins__": builtins}
LAST_ERROR = None


def _jspi_test(p):
    from pyodide.ffi import run_sync
    return run_sync(p)


def setup(read_line, pause, post, mode="sab", read_line_async=None, pause_async=None):
    global _hooks, SYNC, MODE, _ASYNC
    _hooks = (read_line, pause, post)
    MODE = str(mode)
    SYNC = MODE != "replay"
    _ASYNC = (read_line_async, pause_async)

    def _input(prompt=""):
        prompt = str(prompt)
        sys.stdout.write(prompt); sys.stdout.flush()
        if _INPUTS:
            return _INPUTS.pop(0)
        if not SYNC:
            raise NeedInput(prompt)
        if MODE == "jspi":
            from pyodide.ffi import run_sync
            s = run_sync(_ASYNC[0](prompt))   # stdin real: Python se suspende hasta pulsar Enter
        else:
            s = read_line(prompt)
        if s is None:
            raise KeyboardInterrupt("Entrada cancelada")
        return str(s)
    builtins.input = _input


def _post(obj):
    _hooks[2](json.dumps(obj))


def vrepr(v):
    try:
        return _r.repr(v)
    except Exception as e:
        return f"<repr falló: {e}>"


def describe(ns, skip_dunder=True):
    out = []
    for k, v in list(ns.items()):
        if skip_dunder and k.startswith("__"):
            continue
        t = type(v).__name__
        if isinstance(v, types.ModuleType):
            kind = "module"
        elif isinstance(v, type):
            kind = "class"
        elif callable(v):
            kind = "function"
        else:
            kind = "value"
        d = {"name": k, "type": t, "kind": kind, "repr": vrepr(v)}
        try:
            if hasattr(v, "__len__") and kind == "value":
                d["len"] = len(v)
        except Exception:
            pass
        out.append(d)
    return out


# ---------------- sistema de archivos del proyecto ----------------
def write_project(files_json):
    files = json.loads(files_json)
    os.chdir("/")
    if os.path.exists(PROJ):
        shutil.rmtree(PROJ)
    os.makedirs(PROJ)
    for path, content in files.items():
        full = os.path.join(PROJ, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        if path.endswith("/.keep"):
            continue
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
    os.chdir(PROJ)
    if PROJ not in sys.path:
        sys.path.insert(0, PROJ)
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None) or ""
        if f.startswith(PROJ):
            del sys.modules[name]
    linecache.clearcache()
    import importlib
    importlib.invalidate_caches()


def snapshot(max_size=512_000):
    res = {}
    for root, dirs, fnames in os.walk(PROJ):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in fnames:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, PROJ)
            try:
                if os.path.getsize(full) > max_size:
                    continue
                with open(full, encoding="utf-8") as f:
                    res[rel] = f.read()
            except (UnicodeDecodeError, OSError):
                pass
        if not fnames and not dirs and root != PROJ:
            res[os.path.relpath(root, PROJ) + "/.keep"] = ""
    return json.dumps(res)


# ---------------- tracebacks ----------------
def _user_frames(tb):
    frames = []
    for fs in traceback.extract_tb(tb):
        if fs.filename.endswith("stanley.py") or fs.filename == "<exec>":
            continue
        frames.append(fs)
    return frames


def format_error(e):
    tb = e.__traceback__
    frames = _user_frames(tb)
    te = traceback.TracebackException.from_exception(e)
    # quitar marcos internos del runtime
    lines = ["Traceback (most recent call last):\n"]
    for fs in frames:
        rel = fs.filename[len(PROJ) + 1:] if fs.filename.startswith(PROJ) else fs.filename
        lines.append(f'  File "{rel}", line {fs.lineno}, in {fs.name}\n')
        if fs.line:
            lines.append(f"    {fs.line.strip()}\n")
    exc_lines = list(te.format_exception_only())
    text = (("".join(lines) if frames else "") + "".join(exc_lines)).replace(PROJ + "/", "")
    err = {"type": type(e).__name__, "msg": str(e), "text": text, "frames": []}
    for fs in frames:
        if fs.filename.startswith(PROJ):
            err["frames"].append({"file": fs.filename[len(PROJ) + 1:], "line": fs.lineno, "name": fs.name})
    if isinstance(e, SyntaxError) and e.filename and str(e.filename).startswith(PROJ):
        err["frames"].append({"file": e.filename[len(PROJ) + 1:], "line": e.lineno or 1, "name": "<module>"})
    # post-mortem: variables locales del marco de usuario más profundo
    t, deep = tb, None
    while t:
        if t.tb_frame.f_code.co_filename.startswith(PROJ):
            deep = t.tb_frame
        t = t.tb_next
    if deep is not None:
        err["locals"] = describe(deep.f_locals)
        err["where"] = deep.f_code.co_name
    err["hint"] = hint(e)
    return err


HINTS = {
    "NameError": "Usas un nombre que no existe todavía. Revisa la ortografía o si la variable se definió antes.",
    "TypeError": "Operación con un tipo no válido. Revisa los tipos con type() (ej.: sumar str + int).",
    "IndexError": "El índice está fuera del rango. Recuerda: los índices van de 0 a len()-1.",
    "KeyError": "La clave no existe en el diccionario. Usa dict.get() o comprueba con 'in'.",
    "ValueError": "El tipo es correcto pero el valor no (ej.: int('abc')).",
    "ZeroDivisionError": "División entre cero. Comprueba el divisor antes de dividir.",
    "AttributeError": "Ese objeto no tiene ese atributo/método. Usa dir(obj) para ver los disponibles.",
    "IndentationError": "Sangría incorrecta. Usa 4 espacios por nivel de forma consistente.",
    "SyntaxError": "Error de sintaxis: revisa paréntesis, dos puntos ':' y comillas.",
    "ModuleNotFoundError": "Módulo no disponible. Revisa el gestor de paquetes (pestaña PKG).",
    "RecursionError": "Recursión demasiado profunda: ¿falta el caso base?",
    "KeyboardInterrupt": "Ejecución detenida por el usuario.",
    "FileNotFoundError": "El archivo no existe en el proyecto. Las rutas son relativas a la raíz del proyecto.",
    "UnboundLocalError": "Usas una variable local antes de asignarla (¿falta 'global' o 'nonlocal'?).",
}


def hint(e):
    if isinstance(e, SyntaxError) and any(q in str(e) for q in "\u201c\u201d\u2018\u2019"):
        return "Usaste comillas tipográficas (“ ” ‘ ’). En Python se usan comillas rectas: \" o '."
    return HINTS.get(type(e).__name__, "")


# ---------------- depurador ----------------
class Debugger:
    def __init__(self, bps):
        self.bps = {(b["file"], b["line"]) for b in bps}
        self.mode = "continue"
        self.base = 0

    def depth(self, frame):
        d = 0
        while frame:
            if frame.f_code.co_filename.startswith(PROJ):
                d += 1
            frame = frame.f_back
        return d

    def global_trace(self, frame, event, arg):
        if frame.f_code.co_filename.startswith(PROJ):
            return self.local_trace
        return None

    def local_trace(self, frame, event, arg):
        if event == "line":
            rel = frame.f_code.co_filename[len(PROJ) + 1:]
            d = self.depth(frame)
            m = self.mode
            if ((rel, frame.f_lineno) in self.bps or m == "step"
                    or (m == "over" and d <= self.base) or (m == "out" and d < self.base)):
                self.pause(frame, rel, d)
        return self.local_trace

    def state(self, frame, rel):
        stack, f = [], frame
        while f:
            fn = f.f_code.co_filename
            if fn.startswith(PROJ):
                stack.append({"name": f.f_code.co_name, "file": fn[len(PROJ) + 1:], "line": f.f_lineno,
                              "locals": describe(f.f_locals)})
            f = f.f_back
        return {"file": rel, "line": frame.f_lineno, "stack": stack}

    def pause(self, frame, rel, d):
        st = json.dumps(self.state(frame, rel))
        while True:
            if MODE == "jspi":
                from pyodide.ffi import run_sync
                cmd = str(run_sync(_ASYNC[1](st)))
            else:
                cmd = str(_hooks[1](st))
            if cmd.startswith("eval:"):
                expr = cmd[5:]
                try:
                    try:
                        val = eval(expr, frame.f_globals, frame.f_locals)
                        res = vrepr(val)
                    except SyntaxError:
                        exec(expr, frame.f_globals, frame.f_locals)
                        res = "ok"
                except Exception as e:
                    res = f"{type(e).__name__}: {e}"
                st = json.dumps({**json.loads(st), "eval": {"expr": expr, "result": res}})
                continue
            if cmd.startswith("bps:"):
                self.bps = {(b["file"], b["line"]) for b in json.loads(cmd[4:])}
                continue
            if cmd == "stop":
                raise KeyboardInterrupt("Depuración detenida")
            self.mode = cmd
            self.base = d
            return


class Recorder(Debugger):
    """Depurador por grabación (sin SharedArrayBuffer): guarda cada paso para recorrerlo después."""
    LIMIT = 4000

    def __init__(self):
        self.steps = []

    def local_trace(self, frame, event, arg):
        if event == "line":
            rel = frame.f_code.co_filename[len(PROJ) + 1:]
            st = self.state(frame, rel)
            st["depth"] = len(st["stack"])
            self.steps.append(st)
            if len(self.steps) >= self.LIMIT:
                sys.settrace(None)
                raise RuntimeError(f"Depuración detenida: se alcanzó el límite de {self.LIMIT} pasos (¿bucle infinito?)")
        return self.local_trace


# ---------------- ejecución ----------------
def run(files_json, entry, debug=False, bps_json="[]", inputs_json="[]", seed=None, record=False):
    global REPL_NS, LAST_ERROR
    write_project(files_json)
    _INPUTS[:] = json.loads(inputs_json)
    if seed is not None:
        import random
        random.seed(seed)
    path = os.path.join(PROJ, entry)
    d = os.path.dirname(path)
    sys.path[:] = [x for x in sys.path if not (x.startswith(PROJ + "/"))]
    if d != PROJ:
        sys.path.insert(0, d)
    ns = {"__name__": "__main__", "__file__": path, "__builtins__": builtins}
    REPL_NS = ns
    sys.argv = [entry]
    t0 = time.perf_counter()
    err = None
    dbg = None
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
        code = compile(src, path, "exec")
        if record:
            dbg = Recorder()
            sys.settrace(dbg.global_trace)
        elif debug:
            dbg = Debugger(json.loads(bps_json))
            dbg.mode = "continue" if dbg.bps else "step"
            sys.settrace(dbg.global_trace)
        try:
            exec(code, ns)
        finally:
            sys.settrace(None)
    except NeedInput as e:
        sys.stdout.flush()
        return json.dumps({"need_input": True, "prompt": str(e)})
    except SystemExit as e:
        if e.code not in (None, 0):
            sys.stderr.write(f"SystemExit: {e.code}\n")
    except BaseException as e:
        err = format_error(e)
    finally:
        try:
            sys.stdout.flush(); sys.stderr.flush()
        except Exception:
            pass
    LAST_ERROR = err
    res = {"ok": err is None, "error": err, "time": time.perf_counter() - t0, "vars": describe(ns)}
    if record and dbg is not None:
        res["trace"] = dbg.steps
    return json.dumps(res)


def repl(src):
    """Ejecuta una entrada de la consola interactiva. Devuelve 'more' si falta completar."""
    try:
        code = codeop.compile_command(src, "<consola>", "single")
    except (SyntaxError, OverflowError, ValueError) as e:
        return json.dumps({"more": False, "error": format_error(e)})
    if code is None:
        return json.dumps({"more": True})
    err = None
    try:
        exec(code, REPL_NS)
    except SystemExit:
        pass
    except NeedInput:
        sys.stdout.write("\n")
        err = {"type": "RuntimeError", "msg": "", "text": "input() en la consola interactiva no está disponible en este modo; úsalo dentro de un archivo .py\n", "frames": [], "hint": ""}
    except BaseException as e:
        err = format_error(e)
    sys.stdout.flush()
    return json.dumps({"more": False, "error": err, "vars": describe(REPL_NS)})


def check(src):
    try:
        ast.parse(src)
        return "[]"
    except SyntaxError as e:
        return json.dumps([{"line": e.lineno or 1, "col": e.offset or 0, "end": getattr(e, "end_offset", None),
                            "msg": f"{type(e).__name__}: {e.msg}"}])


def outline(src):
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return "[]"
    out = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.append({"name": n.name, "line": n.lineno, "kind": "class" if isinstance(n, ast.ClassDef) else "def"})
    out.sort(key=lambda d: d["line"])
    return json.dumps(out)


_jedi = None


def complete(files_json, path, src, line, col):
    global _jedi
    if _jedi is None:
        import jedi
        _jedi = jedi
    try:
        write_project(files_json)
    except Exception:
        pass
    try:
        sc = _jedi.Script(src, path=os.path.join(PROJ, path))
        comps = sc.complete(line, col)[:80]
        return json.dumps([{"label": c.name, "type": c.type, "complete": c.complete} for c in comps])
    except Exception:
        return "[]"


def signature(src, line, col):
    try:
        import jedi
        sigs = jedi.Script(src).get_signatures(line, col)
        if sigs:
            s = sigs[0]
            doc = (s.docstring(raw=True) or "").strip().split("\n\n")[0][:400]
            return json.dumps({"sig": s.to_string(), "doc": doc})
    except Exception:
        pass
    return "null"


# ---------------- ZIP ----------------
def export_zip(files_json, name):
    files = json.loads(files_json)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p, c in files.items():
            z.writestr(f"{name}/{p}", c)
    return buf.getvalue()


def import_zip(data):
    z = zipfile.ZipFile(io.BytesIO(bytes(data)))
    names = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n]
    prefix = ""
    tops = {n.split("/")[0] for n in names}
    if len(tops) == 1 and all("/" in n for n in names):
        prefix = tops.pop() + "/"
    out = {}
    for n in names:
        try:
            out[n[len(prefix):]] = z.read(n).decode("utf-8")
        except UnicodeDecodeError:
            pass
    return json.dumps({"name": prefix.rstrip("/") or "importado", "files": out})


# ---------------- paquetes ----------------
NOT_SUPPORTED = {
    "tkinter": "No hay ventanas de escritorio en iOS/WebAssembly.",
    "turtle": "Depende de tkinter (no disponible).",
    "subprocess": "iOS no permite crear procesos.",
    "multiprocessing": "No se pueden crear procesos en WebAssembly.",
    "threading": "Se puede importar pero no hay hilos reales (WebAssembly de un solo hilo).",
    "socket": "Sin sockets crudos. Usa pyodide.http.pyfetch para HTTP.",
    "requests": "Usa pyodide.http.open_url / pyfetch (requiere internet).",
    "ctypes": "Limitado: no se pueden cargar bibliotecas nativas arbitrarias.",
    "curses": "No hay terminal POSIX real.",
    "sqlite3": "Disponible como paquete opcional de Pyodide (instalar desde PKG).",
}


def stdlib_modules():
    return json.dumps(sorted(m for m in sys.stdlib_module_names if not m.startswith("_")))


def installed():
    try:
        from importlib.metadata import distributions
        return json.dumps(sorted({(d.metadata["Name"] or "", d.version) for d in distributions()}))
    except Exception:
        return "[]"
