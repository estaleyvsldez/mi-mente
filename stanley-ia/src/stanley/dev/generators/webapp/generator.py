"""Generador «python-stdlib»: de :class:`ProductSpec` a un proyecto completo.

Archivos que produce:

* ``app/`` (runtime revisado, copiado tal cual) + ``app/modelos.py`` (dominio y migraciones);
* ``servidor.py``: punto de entrada (servidor, migraciones, primer administrador);
* ``web/``: interfaz (SPA sin dependencias);
* ``tests/``: pruebas **generadas a partir de los requisitos**:
  - BD (migraciones, integridad, copia de seguridad, rechazo de migraciones destructivas);
  - autenticación y usuarios;
  - una clase por entidad (obligatorios, tipos, permisos por rol, visibilidad, únicos, calculados,
    modificación, borrado y cada transición del flujo con sus actores);
  - extremo a extremo y rendimiento;
* ``README.md``, ``ARCHITECTURE.md``, ``API.md``, ``spec.json`` y ``.gitignore``.
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Callable, Iterable
from importlib import resources
from typing import Any

from stanley.dev.architect import ArchitectureDesign, to_markdown
from stanley.dev.database import initial_statements
from stanley.dev.formula import evaluate, to_python
from stanley.dev.spec import EntitySpec, FieldSpec, ProductSpec, Transition

GENERATOR_VERSION = "1.0"
RUNTIME = (
    "__init__.py",
    "esquema.py",
    "db.py",
    "seguridad.py",
    "servicios.py",
    "web.py",
    "tareas.py",
)
WEB = ("index.html", "app.js", "styles.css")
PASSWORD = "clave-de-prueba-123"  # noqa: S105  # pragma: allowlist secret - solo pruebas generadas


def _read(*parts: str) -> str:
    base = resources.files("stanley.dev.generators.webapp")
    return base.joinpath(*parts).read_text(encoding="utf-8")


def _py(value: Any) -> str:
    return repr(value)


# --- dominio ---------------------------------------------------------------------------------
def _field(f: FieldSpec) -> str:
    args = [f"{_py(f.name)}", f"{_py(f.label)}", f"{_py(f.type)}"]
    if f.required:
        args.append("required=True")
    if f.choices:
        args.append(f"choices={_py(tuple(f.choices))}")
    if f.reference:
        args.append(f"reference={_py(f.reference)}")
    if f.role:
        args.append(f"role={_py(f.role)}")
    if f.unique:
        args.append("unique=True")
    if f.auto:
        args.append(f"auto={_py(f.auto)}")
    return f"Campo({', '.join(args)})"


def _transition(t: Transition) -> str:
    args = [
        _py(t.name),
        _py(t.label),
        _py(tuple(t.from_states)),
        _py(t.to_state),
        _py(tuple(t.roles)),
    ]
    if t.assign_user:
        args.append(f"assign_user={_py(t.assign_user)}")
    if t.only_owner:
        args.append("only_owner=True")
    if t.require_user:
        args.append(f"require_user={_py(t.require_user)}")
    return f"Transicion({', '.join(args)})"


def _numeric(e: EntitySpec) -> set[str]:
    return {f.name for f in e.fields if f.type in {"integer", "decimal", "choice"}}


def modelos(spec: ProductSpec) -> str:
    lines = [
        f'"""Dominio de «{spec.name}» (generado por STANLEY DEV {GENERATOR_VERSION}).',
        "",
        "Rol, entidades, flujos, campos calculados y migraciones. Para cambiar el dominio, edita la",
        "especificación (spec.json) y regenera: las migraciones nuevas se añaden al final.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from .esquema import "
        + ", ".join(
            ["Campo", "Dominio", "Entidad", "Migracion"]
            + (["Record"] if any(e.computed for e in spec.entities) else [])
            + ["Rol"]
            + (["Transicion"] if any(e.transitions for e in spec.entities) else [])
            + ["signo"]
        ),
        "from .servicios import base_migration",
        "",
        "__all__ = ['DOMINIO', 'MIGRACIONES', 'signo']",
        "",
    ]
    for e in spec.entities:
        for c in e.computed:
            expr = to_python(c.expression, _numeric(e))
            lines += [
                "",
                f"def calc_{e.name}_{c.name}(r: Record) -> float:",
                f'    """{c.label}: {c.expression}"""',
                f"    return float({expr})",
                "",
            ]
    lines += ["", "ROLES = ("]
    for r in spec.roles:
        lines.append(
            f"    Rol({_py(r.name)}, {_py(r.label)}, admin={r.admin}, "
            f"self_register={r.self_register}),"
        )
    lines += [")", "", "ENTIDADES = ("]
    for e in spec.entities:
        lines += [
            "    Entidad(",
            f"        name={_py(e.name)}, plural={_py(e.plural)}, label={_py(e.label)},",
            f"        label_plural={_py(e.label_plural)},",
            "        fields=(",
            *[f"            {_field(f)}," for f in e.fields],
            "        ),",
            f"        create_roles={_py(tuple(e.create_roles))},",
            f"        edit_roles={_py(tuple(e.edit_roles))},",
            f"        delete_roles={_py(tuple(e.delete_roles))},",
            f"        visibility={_py(dict(e.visibility))},",
            f"        owner_field={_py(e.owner_field)},",
            f"        states={_py(tuple(e.states))},",
            f"        initial_state={_py(e.initial_state)},",
            "        transitions=(",
            *[f"            {_transition(t)}," for t in e.transitions],
            "        ),",
            "        computed={",
            *[
                f"            {_py(c.name)}: ({_py(c.label)}, calc_{e.name}_{c.name}),"
                for c in e.computed
            ],
            "        },",
            f"        stats={_py(tuple(e.stats))},",
            "    ),",
        ]
    lines += [
        ")",
        "",
        "MIGRACIONES = (",
        "    base_migration(),",
        "    Migracion(2, 'tablas del dominio', (",
    ]
    lines += [f"        {_py(s)}," for s in initial_statements(spec)]
    lines += [
        "    )),",
        ")",
        "",
        f"DOMINIO = Dominio({_py(spec.name)}, ROLES, ENTIDADES, MIGRACIONES)",
        "",
    ]
    return "\n".join(lines)


def servidor(spec: ProductSpec) -> str:
    return f'''"""Punto de entrada de «{spec.name}» (generado por STANLEY DEV).

Uso:
  python servidor.py --port 8080 [--db datos.db]
  python servidor.py --crear-admin correo@ejemplo.com   (contraseña en APP_ADMIN_PASSWORD o se pide)
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
from pathlib import Path

from app.db import Database
from app.modelos import DOMINIO, MIGRACIONES
from app.servicios import Servicios
from app.tareas import Limpieza
from app.web import create_server

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description={_py(spec.name)})
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", default=str(ROOT / "datos.db"))
    parser.add_argument("--crear-admin", metavar="CORREO")
    parser.add_argument("--permitir-destructivas", action="store_true",
                        help="Aplica migraciones destructivas (antes se copia la BD)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    db = Database(args.db)
    applied = db.migrate(MIGRACIONES, allow_destructive=args.permitir_destructivas)
    if applied:
        logging.info("Migraciones aplicadas: %s", applied)
    servicios = Servicios(db, DOMINIO)
    if args.crear_admin:
        password = os.environ.get("APP_ADMIN_PASSWORD") or getpass.getpass("Contraseña: ")
        user = servicios.register(args.crear_admin, "Administrador", password,
                                  DOMINIO.admin_role, by_admin=True)
        print(f"Administrador creado: {{user['email']}}")
        return
    server = create_server(servicios, ROOT / "web", args.host, args.port)
    limpieza = Limpieza(servicios)
    limpieza.start()
    print(f"{{DOMINIO.name}} en http://{{args.host}}:{{server.server_address[1]}}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        limpieza.stop()
        server.server_close()
        db.close()


if __name__ == "__main__":
    main()
'''


# --- datos de prueba -------------------------------------------------------------------------
def creator_role(e: EntitySpec) -> str:
    """Rol que crea los registros en las pruebas (el primero que puede, no el administrador si
    hay otro: así se prueban los permisos de un usuario normal)."""
    normal = [r for r in e.create_roles if r != "admin"]
    return (normal or e.create_roles)[0]


SAMPLE: dict[str, Callable[[FieldSpec, int], Any]] = {
    "text": lambda f, n: f"{f.label} {n}",
    "longtext": lambda f, n: f"Texto de prueba {n}",
    "integer": lambda f, n: 3,
    "decimal": lambda f, n: 12.5,
    "boolean": lambda f, n: True,
    "date": lambda f, n: "2026-01-15",
    "datetime": lambda f, n: "2026-01-15T10:30",
    "email": lambda f, n: f"prueba{n}@ejemplo.com",
    "choice": lambda f, n: f.choices[0],
}


def form_fields(e: EntitySpec) -> list[FieldSpec]:
    return [f for f in e.fields if not f.auto and f.type != "user"]


def _datos(spec: ProductSpec) -> str:
    by_name = {e.name: e for e in spec.entities}
    lines = [
        '"""Datos de prueba por entidad (generado por STANLEY DEV)."""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
    ]
    for e in spec.entities:
        role = creator_role(e)
        lines += [
            "",
            f"def datos_{e.name}(case: Any, token: str, n: int) -> dict[str, Any]:",
            f'    """Registro válido de {e.label} creado por «{role}»."""',
            "    datos: dict[str, Any] = {}",
        ]
        for f in form_fields(e):
            if f.type == "reference":
                ref = by_name[f.reference or ""]
                if role in ref.create_roles:
                    lines.append(
                        f"    datos[{_py(f.name)}] = case.crear({_py(ref.plural)}, "
                        f"token, datos_{ref.name}(case, token, n))['id']"
                    )
                else:
                    other = creator_role(ref)
                    lines += [
                        f"    otro = case.login_as({_py(other)})[0]",
                        f"    datos[{_py(f.name)}] = case.crear({_py(ref.plural)}, otro, "
                        f"datos_{ref.name}(case, otro, n))['id']",
                    ]
            elif f.unique and f.type in {"text", "email"}:
                value = "f'prueba{n}@ejemplo.com'" if f.type == "email" else f"f'{f.label} {{n}}'"
                lines.append(f"    datos[{_py(f.name)}] = {value}")
            else:
                lines.append(f"    datos[{_py(f.name)}] = {_py(SAMPLE[f.type](f, 0))}")
        lines.append("    return datos")
    return "\n".join(lines) + "\n"


def _sample_values(e: EntitySpec) -> dict[str, Any]:
    return {f.name: SAMPLE[f.type](f, 0) for f in form_fields(e) if f.type in SAMPLE}


# --- flujos ----------------------------------------------------------------------------------
def _visible(e: EntitySpec, role: str, state: str, own: bool) -> bool:
    rule = e.visibility.get(role)
    return (
        rule == "all"
        or (rule == "own" and own)
        or (rule == "own_or_open" and (own or state == e.initial_state))
    )


def _actor_for(
    e: EntitySpec, t: Transition, state: str, holders: dict[str, str], creator: str
) -> str | None:
    """Primer rol que puede aplicar ``t`` en ``state`` respetando todas las reglas."""
    for role in t.roles:
        if not _visible(e, role, state, role in holders.values()):
            continue
        if t.only_owner and role != creator:
            continue
        if t.require_user and holders.get(t.require_user) != role:
            continue
        return role
    return None


def plan_path(e: EntitySpec, target: str) -> list[tuple[Transition, str]] | None:
    """Camino desde el estado inicial hasta poder aplicar ``target``, con el rol de cada paso.

    Respeta las reglas: visibilidad, ``only_owner`` (quien creó), ``require_user`` (quien se
    asignó) y ``assign_user``. Devuelve ``None`` si no hay forma válida (no se genera la prueba).
    """
    creator = creator_role(e)
    start: tuple[str, frozenset[tuple[str, str]], tuple[tuple[Transition, str], ...]] = (
        e.initial_state or "",
        frozenset({(e.owner_field or "", creator)}),
        (),
    )
    queue = deque([start])
    seen = set()
    while queue:
        state, assigned, path = queue.popleft()
        holders = dict(assigned)
        for t in e.transitions:
            role = _actor_for(e, t, state, holders, creator) if state in t.from_states else None
            if role is not None:
                step = (*path, (t, role))
                if t.name == target:
                    return list(step)
                new = dict(holders)
                if t.assign_user:
                    new[t.assign_user] = role
                key = (t.to_state, frozenset(new.items()))
                if key not in seen and len(step) < 8:
                    seen.add(key)
                    queue.append((t.to_state, frozenset(new.items()), step))
    return None


def _flow_test(e: EntitySpec, t: Transition) -> list[str]:
    path = plan_path(e, t.name)
    name = f"test_flujo_{t.name}"
    if path is None:
        return [f"    # {name}: no generada (ningún camino válido de actores para «{t.label}»)"]
    creator = creator_role(e)
    lines = [
        f"    def {name}(self) -> None:",
        f'        """{t.label}: {" / ".join(t.from_states)} → {t.to_state}."""',
        f"        tokens = {{{_py(creator)}: self.token}}",
        f"        registro = self.crear({_py(e.plural)}, self.token, "
        f"datos.datos_{e.name}(self, self.token, self.n()))",
    ]
    for index, (step, role) in enumerate(path):
        if index == len(path) - 1 and (step.only_owner or step.require_user):
            rule = (
                "quien lo creó" if step.only_owner else f"la persona asignada ({step.require_user})"
            )
            lines += [
                f"        # Solo {rule}: otra persona con el mismo rol no puede",
                f"        otro = self.login_as({_py(role)})[0]",
                f"        status, data = self.call('POST', '/api/{e.plural}/' + "
                f"str(registro['id']) + '/{step.name}', token=otro)",
                "        self.assertIn(status, (403, 404), data)",
            ]
        lines += [
            f"        if {_py(role)} not in tokens:",
            f"            tokens[{_py(role)}] = self.login_as({_py(role)})[0]",
            f"        status, data = self.call('POST', '/api/{e.plural}/' + "
            f"str(registro['id']) + '/{step.name}', token=tokens[{_py(role)}])",
            "        self.assertEqual(status, 200, data)",
            f"        self.assertEqual(data['estado'], {_py(step.to_state)})",
        ]
    last_role = path[-1][1]
    if t.to_state not in t.from_states:
        lines += [
            f"        status, data = self.call('POST', '/api/{e.plural}/' + "
            f"str(registro['id']) + '/{t.name}', token=tokens[{_py(last_role)}])",
            "        self.assertEqual(status, 409, data)  # no se repite desde el nuevo estado",
        ]
    others = [r for r in e.visibility if r not in t.roles]
    if others:
        lines += [
            f"        intruso = self.login_as({_py(others[0])})[0]",
            "        registro2 = self.crear("
            f"{_py(e.plural)}, self.token, datos.datos_{e.name}(self, self.token, self.n()))",
            f"        status, data = self.call('POST', '/api/{e.plural}/' + "
            f"str(registro2['id']) + '/{t.name}', token=intruso)",
            "        self.assertIn(status, (403, 404, 409), data)",
        ]
    return lines


# --- pruebas por entidad ---------------------------------------------------------------------
def _field_tests(e: EntitySpec) -> list[str]:
    """Obligatorios, tipos y únicos de cada campo del formulario."""
    lines: list[str] = []
    for f in form_fields(e):
        if f.required:
            lines += [
                "",
                f"    def test_obligatorio_{f.name}(self) -> None:",
                "        datos = self.nuevo()",
                f"        datos.pop({_py(f.name)})",
                f"        status, data = self.call('POST', '/api/{e.plural}', datos, self.token)",
                "        self.assertEqual(status, 400, data)",
            ]
        bad = {
            "integer": "'tres'",
            "decimal": "'mucho'",
            "date": "'15/01/2026'",
            "choice": "'opcion-inexistente'",
            "email": "'no-es-correo'",
            "boolean": "'sí'",
        }
        if f.type in bad:
            lines += [
                "",
                f"    def test_tipo_{f.name}(self) -> None:",
                "        datos = self.nuevo()",
                f"        datos[{_py(f.name)}] = {bad[f.type]}",
                f"        status, data = self.call('POST', '/api/{e.plural}', datos, self.token)",
                "        self.assertEqual(status, 400, data)",
            ]
        if f.unique:
            lines += [
                "",
                f"    def test_unico_{f.name}(self) -> None:",
                "        datos = self.nuevo()",
                f"        self.crear({_py(e.plural)}, self.token, datos)",
                "        datos2 = self.nuevo()",
                f"        datos2[{_py(f.name)}] = datos[{_py(f.name)}]",
                f"        status, data = self.call('POST', '/api/{e.plural}', datos2, self.token)",
                "        self.assertEqual(status, 409, data)",
            ]
    return lines


def _entity_tests(spec: ProductSpec, e: EntitySpec) -> str:
    role = creator_role(e)
    cls = "".join(p.capitalize() for p in e.name.split("_")) + "Tests"
    lines = [
        f'"""Pruebas de {e.label_plural} (generadas por STANLEY DEV a partir de los requisitos)."""',
        "",
        "from __future__ import annotations",
        "",
        "from tests.base import AppTestCase",
        "from tests import datos",
        "",
        "",
        f"class {cls}(AppTestCase):",
        "    def setUp(self) -> None:",
        f"        self.token, self.user = self.login_as({_py(role)})",
        "",
        "    def nuevo(self) -> dict:",
        f"        return datos.datos_{e.name}(self, self.token, self.n())",
        "",
        "    def test_crear_listar_y_ver(self) -> None:",
        "        datos = self.nuevo()",
        f"        creado = self.crear({_py(e.plural)}, self.token, datos)",
        "        for campo, valor in datos.items():",
        "            self.assertEqual(creado[campo], valor, campo)",
        f"        status, lista = self.call('GET', '/api/{e.plural}', token=self.token)",
        "        self.assertEqual(status, 200)",
        "        self.assertIn(creado['id'], [r['id'] for r in lista])",
        f"        status, uno = self.call('GET', '/api/{e.plural}/' + str(creado['id']), "
        "token=self.token)",
        "        self.assertEqual((status, uno['id']), (200, creado['id']))",
        "",
        "    def test_sin_sesion_no_hay_acceso(self) -> None:",
        f"        self.assertEqual(self.call('GET', '/api/{e.plural}')[0], 401)",
        "",
        "    def test_campos_desconocidos(self) -> None:",
        "        datos = self.nuevo()",
        "        datos['campo_que_no_existe'] = 1",
        f"        self.assertEqual(self.call('POST', '/api/{e.plural}', datos, self.token)[0], 400)",
    ]
    lines += _field_tests(e)
    for other in [r.name for r in spec.roles if r.name not in e.create_roles][:2]:
        lines += [
            "",
            f"    def test_rol_{other}_no_puede_crear(self) -> None:",
            f"        token = self.login_as({_py(other)})[0]",
            f"        status, data = self.call('POST', '/api/{e.plural}', self.nuevo(), token)",
            "        self.assertEqual(status, 403, data)",
        ]
    if e.visibility.get(role) == "own":
        lines += [
            "",
            "    def test_otro_usuario_no_ve_lo_ajeno(self) -> None:",
            f"        creado = self.crear({_py(e.plural)}, self.token, self.nuevo())",
            f"        otro = self.login_as({_py(role)})[0]",
            f"        status, _ = self.call('GET', '/api/{e.plural}/' + str(creado['id']), "
            "token=otro)",
            "        self.assertEqual(status, 404)",
            f"        status, lista = self.call('GET', '/api/{e.plural}', token=otro)",
            "        self.assertNotIn(creado['id'], [r['id'] for r in lista])",
        ]
    values = _sample_values(e)
    for c in e.computed:
        try:
            expected = evaluate(c.expression, {**{k: None for k in _numeric(e)}, **values})
        except (ValueError, KeyError):
            expected = None
        lines += [
            "",
            f"    def test_calculado_{c.name}(self) -> None:",
            f'        """{c.label} = {c.expression} (valor de referencia calculado por '
            'STANLEY)."""',
            f"        creado = self.crear({_py(e.plural)}, self.token, self.nuevo())",
            f"        self.assertEqual(creado[{_py(c.name)}], {_py(expected)})",
        ]
    editable = [f for f in form_fields(e) if f.type in {"text", "longtext"} and not f.unique]
    if role in e.edit_roles and editable:
        field = editable[0]
        lines += [
            "",
            "    def test_modificar(self) -> None:",
            f"        creado = self.crear({_py(e.plural)}, self.token, self.nuevo())",
            f"        status, data = self.call('PATCH', '/api/{e.plural}/' + "
            f"str(creado['id']), {{{_py(field.name)}: 'Cambiado'}}, self.token)",
            "        self.assertEqual(status, 200, data)",
            f"        self.assertEqual(data[{_py(field.name)}], 'Cambiado')",
        ]
    if e.delete_roles:
        deleter = role if role in e.delete_roles else e.delete_roles[0]
        lines += [
            "",
            "    def test_eliminar(self) -> None:",
            f"        creado = self.crear({_py(e.plural)}, self.token, self.nuevo())",
            f"        token = self.token if {_py(deleter == role)} else "
            f"self.login_as({_py(deleter)})[0]",
            f"        status, data = self.call('DELETE', '/api/{e.plural}/' + "
            "str(creado['id']), token=token)",
            "        self.assertEqual(status, 204, data)",
            f"        self.assertEqual(self.call('GET', '/api/{e.plural}/' + "
            "str(creado['id']), token=token)[0], 404)",
        ]
    for t in e.transitions:
        lines += ["", *_flow_test(e, t)]
    return "\n".join(lines) + "\n"


def _base() -> str:
    return (
        '''"""Infraestructura de pruebas (generada por STANLEY DEV): servidor real en un puerto libre y
base de datos temporal."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

os.environ.setdefault("APP_PBKDF2_ITERATIONS", "20000")  # pruebas rápidas (producción: 600 000)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import Database  # noqa: E402
from app.modelos import DOMINIO, MIGRACIONES  # noqa: E402
from app.servicios import Servicios  # noqa: E402
from app.web import create_server  # noqa: E402

PASSWORD = '''
        + _py(PASSWORD)
        + "  # noqa: S105 - solo para pruebas"
        + """


class AppTestCase(unittest.TestCase):
    counter = 0

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="app-test-"))
        cls.db = Database(cls.tmp / "datos.db")
        cls.db.migrate(MIGRACIONES)
        cls.s = Servicios(cls.db, DOMINIO)
        cls.server = create_server(cls.s, ROOT / "web", port=0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.db.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def n(cls) -> int:
        AppTestCase.counter += 1
        return AppTestCase.counter

    def call(self, method: str, path: str, body: Any = None,
             token: str | None = None) -> tuple[int, Any]:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, json.loads(raw) if raw else None

    def login_as(self, rol: str) -> tuple[str, dict[str, Any]]:
        n = self.n()
        email = f"{rol}{n}@pruebas.local"
        self.s.register(email, f"{rol.capitalize()} {n}", PASSWORD, rol, by_admin=True)
        status, data = self.call("POST", "/api/auth/login",
                                 {"email": email, "password": PASSWORD})
        self.assertEqual(status, 200, data)
        return data["token"], data["user"]

    def crear(self, plural: str, token: str, datos: dict[str, Any]) -> dict[str, Any]:
        status, data = self.call("POST", f"/api/{plural}", datos, token)
        self.assertEqual(status, 201, data)
        return dict(data)
"""
    )


def _auth_tests(spec: ProductSpec) -> str:
    normal = next(r.name for r in spec.roles if not r.admin)
    admin = spec.admin_role
    return f'''"""Autenticación, sesiones y usuarios (generadas por STANLEY DEV)."""

from __future__ import annotations

from tests.base import PASSWORD, AppTestCase


class AuthTests(AppTestCase):
    def test_registro_inicio_y_cierre_de_sesion(self) -> None:
        datos = {{"email": "nueva@pruebas.local", "nombre": "Nueva", "password": PASSWORD,
                 "rol": {_py(normal)}}}
        status, user = self.call("POST", "/api/auth/register", datos)
        self.assertEqual(status, 201, user)
        self.assertNotIn("password", user)
        status, data = self.call("POST", "/api/auth/login", datos)
        self.assertEqual(status, 200, data)
        token = data["token"]
        self.assertEqual(self.call("GET", "/api/me", token=token)[1]["email"], datos["email"])
        self.assertEqual(self.call("POST", "/api/auth/logout", {{}}, token)[0], 200)
        self.assertEqual(self.call("GET", "/api/me", token=token)[0], 401)

    def test_credenciales_incorrectas(self) -> None:
        self.login_as({_py(normal)})
        status, _ = self.call("POST", "/api/auth/login",
                              {{"email": "nadie@pruebas.local", "password": "incorrecta-123"}})  # pragma: allowlist secret
        self.assertEqual(status, 401)

    def test_validaciones_del_registro(self) -> None:
        base = {{"email": "x@pruebas.local", "nombre": "X", "password": PASSWORD,
                "rol": {_py(normal)}}}
        for cambio, esperado in (({{"password": "corta"}}, 400), ({{"email": "no-es-correo"}}, 400),  # pragma: allowlist secret
                                 ({{"rol": {_py(admin)}}}, 403), ({{"rol": "inventado"}}, 400)):
            status, data = self.call("POST", "/api/auth/register", {{**base, **cambio}})
            self.assertEqual(status, esperado, (cambio, data))
        self.assertEqual(self.call("POST", "/api/auth/register", base)[0], 201)
        self.assertEqual(self.call("POST", "/api/auth/register", base)[0], 409)

    def test_contrasena_guardada_con_hash(self) -> None:
        self.login_as({_py(normal)})
        stored = self.db.query("SELECT password FROM users")
        self.assertTrue(all(r["password"].startswith("pbkdf2_sha256$") for r in stored))
        self.assertFalse(any(PASSWORD in r["password"] for r in stored))

    def test_gestion_de_usuarios_solo_administrador(self) -> None:
        token, user = self.login_as({_py(normal)})
        self.assertEqual(self.call("GET", "/api/users", token=token)[0], 403)
        admin, _ = self.login_as({_py(admin)})
        self.assertEqual(self.call("GET", "/api/users", token=admin)[0], 200)
        status, data = self.call("PATCH", f"/api/users/{{user['id']}}", {{"activo": False}}, admin)
        self.assertEqual(status, 200, data)
        self.assertEqual(self.call("GET", "/api/me", token=token)[0], 401)  # sesión anulada

    def test_limpieza_de_sesiones(self) -> None:
        token, _ = self.login_as({_py(normal)})
        with self.db.transaction() as conn:
            conn.execute("UPDATE sessions SET expira = '2000-01-01T00:00:00+00:00'")
        self.assertGreaterEqual(self.s.purge_sessions(), 1)
        self.assertEqual(self.call("GET", "/api/me", token=token)[0], 401)
'''


def _db_tests(spec: ProductSpec) -> str:
    has_ref = any(f.type == "reference" for e in spec.entities for f in e.fields)
    ref_entity = next(
        (e for e in spec.entities if any(f.type == "reference" and f.required for f in e.fields)),
        None,
    )
    fk_test = ""
    if has_ref and ref_entity is not None:
        field = next(f for f in ref_entity.fields if f.type == "reference" and f.required)
        fk_test = f"""
    def test_claves_foraneas(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError), self.db.transaction() as conn:
            conn.execute("INSERT INTO {ref_entity.plural} ({field.name}, creado, actualizado) "
                         "VALUES (999999, 'x', 'x')")
"""
    sqlite_import = "import sqlite3\n" if fk_test else ""
    return f'''"""Base de datos: migraciones, integridad y seguridad de los cambios (generadas por STANLEY DEV)."""

from __future__ import annotations

{sqlite_import}import tempfile
from pathlib import Path

from app.db import Database, MigrationError
from app.esquema import Migracion
from app.modelos import MIGRACIONES
from tests.base import AppTestCase


class MigrationTests(AppTestCase):
    def test_version_e_idempotencia(self) -> None:
        self.assertEqual(self.db.version(), max(m.version for m in MIGRACIONES))
        self.assertEqual(self.db.migrate(MIGRACIONES), [])  # nada pendiente

    def test_conexiones_liberadas_tras_cada_peticion(self) -> None:
        # Cada petición se atiende en un hilo nuevo: su conexión debe cerrarse al terminar
        # (si no, el servidor agota los descriptores de archivo con el tiempo).
        antes = len(self.db._connections)
        for _ in range(40):  # el inicio de sesión consulta la base de datos en cada petición
            datos = {{"email": "nadie@pruebas.local", "password": "incorrecta"}}  # pragma: allowlist secret
            self.assertEqual(self.call("POST", "/api/auth/login", datos)[0], 401)
        self.assertLessEqual(len(self.db._connections), antes + 1)
{fk_test}
    def test_copia_de_seguridad_y_destructivas_rechazadas(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        db = Database(tmp / "d.db")
        try:
            db.migrate(MIGRACIONES)
            nueva = Migracion(100, "columna", ("CREATE TABLE extra (x TEXT)",))
            peligrosa = Migracion(101, "borrar", ("DROP TABLE extra",), destructive=True)
            db.migrate([*MIGRACIONES, nueva])
            self.assertTrue(any(p.name.endswith(".bak") for p in tmp.iterdir()))
            with self.assertRaises(MigrationError):
                db.migrate([*MIGRACIONES, nueva, peligrosa])
            self.assertEqual(db.version(), 100)  # la destructiva no se aplicó
        finally:
            db.close()
'''


def _e2e(spec: ProductSpec) -> str:
    lines = [
        '"""Extremo a extremo por la API real (generadas por STANLEY DEV)."""',
        "",
        "from __future__ import annotations",
        "",
        "import urllib.request",
        "",
        "from tests.base import AppTestCase",
        "from tests import datos",
        "",
        "",
        "class EndToEndTests(AppTestCase):",
        "    def test_paginas_de_la_interfaz(self) -> None:",
        "        for ruta in ('/', '/app.js', '/styles.css'):",
        "            with urllib.request.urlopen(self.base + ruta, timeout=5) as r:  # noqa: S310",
        "                self.assertEqual(r.status, 200)",
        "                self.assertIn('Content-Security-Policy', r.headers)",
        "        status, meta = self.call('GET', '/api/meta')",
        f"        self.assertEqual((status, meta['name']), (200, {_py(spec.name)}))",
    ]
    for e in spec.entities:
        if not e.transitions:
            continue
        terminal = [
            t for t in e.transitions if not any(t.to_state in o.from_states for o in e.transitions)
        ]
        best = None
        for t in terminal or e.transitions:
            path = plan_path(e, t.name)
            if path and (best is None or len(path) > len(best)):
                best = path
        if not best:
            continue
        role = creator_role(e)
        steps = " → ".join(t.name for t, _ in best)
        lines += [
            "",
            f"    def test_flujo_completo_{e.name}(self) -> None:",
            f'        """{e.label}: {steps}; el panel lo refleja."""',
            f"        tokens = {{{_py(role)}: self.login_as({_py(role)})[0]}}",
            f"        registro = self.crear({_py(e.plural)}, tokens[{_py(role)}], "
            f"datos.datos_{e.name}(self, tokens[{_py(role)}], self.n()))",
        ]
        for t, r in best:
            lines += [
                f"        tokens.setdefault({_py(r)}, self.login_as({_py(r)})[0])",
                f"        status, data = self.call('POST', '/api/{e.plural}/' + "
                f"str(registro['id']) + '/{t.name}', token=tokens[{_py(r)}])",
                "        self.assertEqual(status, 200, data)",
            ]
        lines += [
            f"        self.assertEqual(data['estado'], {_py(best[-1][0].to_state)})",
            f"        admin = self.login_as({_py(spec.admin_role)})[0]",
            "        status, stats = self.call('GET', '/api/stats', token=admin)",
            "        self.assertEqual(status, 200)",
            f"        self.assertGreaterEqual(stats[{_py(e.plural)}]['por_estado']"
            f"[{_py(best[-1][0].to_state)}], 1)",
        ]
    if not any("datos." in line for line in lines):
        lines.remove("from tests import datos")
    return "\n".join(lines) + "\n"


def _perf(spec: ProductSpec) -> str:
    e = max(spec.entities, key=lambda x: len(x.transitions) + len(x.fields))
    role = creator_role(e)
    return f'''"""Rendimiento y uso de índices (generadas por STANLEY DEV)."""

from __future__ import annotations

import time

from tests import datos
from tests.base import AppTestCase


class PerformanceTests(AppTestCase):
    def test_listado_rapido_con_datos(self) -> None:
        token = self.login_as({_py(role)})[0]
        for _ in range(60):
            self.crear({_py(e.plural)}, token, datos.datos_{e.name}(self, token, self.n()))
        tiempos = []
        for _ in range(20):
            inicio = time.perf_counter()
            status, filas = self.call("GET", "/api/{e.plural}", token=token)
            tiempos.append(time.perf_counter() - inicio)
            self.assertEqual(status, 200)
        tiempos.sort()
        self.assertLess(tiempos[int(len(tiempos) * 0.95) - 1], 0.5)  # p95 < 500 ms

    def test_consultas_usan_indices(self) -> None:
        for indice in self.db.query("SELECT name, tbl_name FROM sqlite_master WHERE type='index' "
                                    "AND name LIKE 'ix_%'"):
            columna = self.db.query(f"PRAGMA index_info({{indice['name']}})")[0]["name"]
            plan = self.db.query(f"EXPLAIN QUERY PLAN SELECT * FROM {{indice['tbl_name']}} "
                                 f"WHERE {{columna}} = ?", (1,))
            self.assertIn("INDEX", " ".join(str(r["detail"]) for r in plan), indice["name"])
'''


# --- documentación ---------------------------------------------------------------------------
def readme(spec: ProductSpec) -> str:
    roles = "\n".join(
        f"- **{r.label}**{' (administrador)' if r.admin else ''}: {r.description}"
        for r in spec.roles
    )
    pending = "\n".join(f"- {p}" for p in spec.pending_features) or "- ninguna"
    assumptions = "\n".join(f"- {a}" for a in spec.assumptions) or "- ninguno"
    return f"""# {spec.name}

{spec.summary}

Generado por **STANLEY DEV** (generador python-stdlib {GENERATOR_VERSION}). Solo usa la biblioteca
estándar de Python: no hay que instalar nada.

## Arrancar

```
python servidor.py --crear-admin admin@ejemplo.com   # primera vez
python servidor.py --port 8080
```

Abre `http://127.0.0.1:8080`.

## Roles

{roles}

## Pruebas

```
python -m unittest discover -s tests -v
```

## Supuestos tomados

{assumptions}

## Funcionalidades pendientes (no implementadas)

{pending}

Más detalles: [ARCHITECTURE.md](ARCHITECTURE.md) y [API.md](API.md).
"""


def api_doc(design: ArchitectureDesign) -> str:
    lines = [
        "# API",
        "",
        "Autenticación: cabecera `Authorization: Bearer <token>` "
        '(`POST /api/auth/login`). Errores: `{"error": "mensaje"}`.',
        "",
        "| Método | Ruta | Roles | Para qué |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {r['method']} | `{r['path']}` | {r['roles']} | {r['purpose']} |" for r in design.api
    ]
    return "\n".join(lines) + "\n"


def generate(spec: ProductSpec, design: ArchitectureDesign) -> dict[str, str]:
    """Todos los archivos del proyecto: ruta relativa → contenido."""
    files: dict[str, str] = {f"app/{name}": _read("app", name) for name in RUNTIME}
    files["app/modelos.py"] = modelos(spec)
    files.update({f"web/{name}": _read("web", name) for name in WEB})
    files["servidor.py"] = servidor(spec)
    files["tests/__init__.py"] = ""
    files["tests/base.py"] = _base()
    files["tests/datos.py"] = _datos(spec)
    files["tests/test_db.py"] = _db_tests(spec)
    files["tests/test_auth.py"] = _auth_tests(spec)
    for e in spec.entities:
        files[f"tests/test_{e.plural}.py"] = _entity_tests(spec, e)
    files["tests/test_e2e.py"] = _e2e(spec)
    files["tests/test_rendimiento.py"] = _perf(spec)
    files["README.md"] = readme(spec)
    files["ARCHITECTURE.md"] = to_markdown(spec, design)
    files["API.md"] = api_doc(design)
    files["spec.json"] = json.dumps(spec.model_dump(), ensure_ascii=False, indent=2) + "\n"
    files[".gitignore"] = "__pycache__/\n*.db\n*.db-*\n*.bak\n"
    return files


def entity_files(spec: ProductSpec) -> Iterable[str]:
    yield "app/modelos.py"
    for e in spec.entities:
        yield f"tests/test_{e.plural}.py"
