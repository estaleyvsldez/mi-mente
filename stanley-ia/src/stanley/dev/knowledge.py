"""Base de conocimiento de dominios (arquetipos) del análisis de requisitos por reglas.

Cada arquetipo es lo que un ingeniero deduciría de una idea típica: roles, entidades, campos,
flujos de estado, funcionalidades que **no** se pueden construir con responsabilidad sin más
información (pagos reales, mapas, brókers…) y las preguntas que hay que hacer. Es conocimiento
explícito y revisable, no una comprensión general del lenguaje: lo que no encaja en un arquetipo
se trata como dominio genérico y se pregunta.

Para ampliar: :func:`register_archetype`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stanley.dev.spec import (
    ComputedField,
    EntitySpec,
    FieldSpec,
    Question,
    RoleSpec,
    Transition,
)


def F(name: str, label: str, type_: str = "text", **kw: Any) -> FieldSpec:  # noqa: N802
    return FieldSpec(name=name, label=label, type=type_, **kw)  # type: ignore[arg-type]


def T(  # noqa: N802
    name: str, label: str, from_: list[str], to: str, roles: list[str], **kw: Any
) -> Transition:
    return Transition(name=name, label=label, from_states=from_, to_state=to, roles=roles, **kw)


@dataclass
class Archetype:
    id: str
    title: str
    keywords: tuple[str, ...]
    roles: Callable[[], list[RoleSpec]]
    entities: Callable[[], list[EntitySpec]]
    features: tuple[str, ...] = ()
    pending: tuple[str, ...] = ()
    questions: tuple[Question, ...] = ()
    assumptions: tuple[str, ...] = ()
    # palabra del texto → (rol, etiqueta): «usuarios» en una idea tipo Uber son los pasajeros
    synonyms: dict[str, tuple[str, str]] = field(default_factory=dict)


def _ride() -> list[EntitySpec]:
    return [
        EntitySpec(
            name="vehiculo",
            plural="vehiculos",
            label="Vehículo",
            label_plural="Vehículos",
            fields=[
                F("marca", "Marca", required=True),
                F("modelo", "Modelo", required=True),
                F("placa", "Placa", required=True, unique=True),
                F("plazas", "Plazas", "integer", required=True),
                F("conductor", "Conductor", "user", role="conductor", auto="current_user"),
            ],
            owner_field="conductor",
            create_roles=["conductor"],
            edit_roles=["conductor", "admin"],
            delete_roles=["admin"],
            visibility={"conductor": "own", "admin": "all"},
        ),
        EntitySpec(
            name="viaje",
            plural="viajes",
            label="Viaje",
            label_plural="Viajes",
            fields=[
                F("origen", "Origen", required=True),
                F("destino", "Destino", required=True),
                F("pasajero", "Pasajero", "user", role="pasajero", auto="current_user"),
                F("conductor", "Conductor", "user", role="conductor"),
                F("precio", "Precio estimado", "decimal"),
                F("notas", "Notas", "longtext"),
            ],
            owner_field="pasajero",
            states=["solicitado", "aceptado", "en_curso", "completado", "cancelado"],
            initial_state="solicitado",
            transitions=[
                T(
                    "aceptar",
                    "Aceptar",
                    ["solicitado"],
                    "aceptado",
                    ["conductor"],
                    assign_user="conductor",
                ),
                T(
                    "iniciar",
                    "Iniciar viaje",
                    ["aceptado"],
                    "en_curso",
                    ["conductor"],
                    require_user="conductor",
                ),
                T(
                    "completar",
                    "Completar",
                    ["en_curso"],
                    "completado",
                    ["conductor"],
                    require_user="conductor",
                ),
                T(
                    "cancelar",
                    "Cancelar",
                    ["solicitado", "aceptado"],
                    "cancelado",
                    ["pasajero"],
                    only_owner=True,
                ),
                T(
                    "anular",
                    "Anular (admin)",
                    ["solicitado", "aceptado", "en_curso"],
                    "cancelado",
                    ["admin"],
                ),
            ],
            create_roles=["pasajero"],
            edit_roles=["admin"],
            delete_roles=["admin"],
            visibility={"pasajero": "own", "conductor": "own_or_open", "admin": "all"},
            stats=["precio"],
        ),
    ]


def _trading() -> list[EntitySpec]:
    return [
        EntitySpec(
            name="estrategia",
            plural="estrategias",
            label="Estrategia",
            label_plural="Estrategias",
            fields=[
                F("nombre", "Nombre", required=True, unique=True),
                F("descripcion", "Descripción", "longtext"),
                F("trader", "Trader", "user", role="trader", auto="current_user"),
            ],
            owner_field="trader",
            create_roles=["trader"],
            edit_roles=["trader"],
            delete_roles=["trader", "admin"],
            visibility={"trader": "own", "admin": "all"},
        ),
        EntitySpec(
            name="operacion",
            plural="operaciones",
            label="Operación",
            label_plural="Operaciones",
            fields=[
                F("simbolo", "Símbolo", required=True),
                F("tipo", "Tipo", "choice", required=True, choices=["compra", "venta"]),
                F("cantidad", "Cantidad", "decimal", required=True),
                F("precio_entrada", "Precio de entrada", "decimal", required=True),
                F("precio_salida", "Precio de salida", "decimal"),
                F("comision", "Comisión", "decimal"),
                F("fecha", "Fecha", "date", required=True),
                F("estrategia", "Estrategia", "reference", reference="estrategia"),
                F("notas", "Notas", "longtext"),
                F("trader", "Trader", "user", role="trader", auto="current_user"),
            ],
            owner_field="trader",
            states=["abierta", "cerrada"],
            initial_state="abierta",
            transitions=[
                T(
                    "cerrar",
                    "Cerrar operación",
                    ["abierta"],
                    "cerrada",
                    ["trader"],
                    only_owner=True,
                ),
                T("reabrir", "Reabrir", ["cerrada"], "abierta", ["trader"], only_owner=True),
            ],
            computed=[
                ComputedField(
                    name="resultado",
                    label="Resultado",
                    expression="(precio_salida - precio_entrada) * cantidad"
                    " * signo(tipo, 'compra') - comision",
                ),
            ],
            create_roles=["trader"],
            edit_roles=["trader"],
            delete_roles=["trader", "admin"],
            visibility={"trader": "own", "admin": "all"},
            stats=["cantidad", "comision", "resultado"],
        ),
    ]


def _inventory() -> list[EntitySpec]:
    return [
        EntitySpec(
            name="producto",
            plural="productos",
            label="Producto",
            label_plural="Productos",
            fields=[
                F("nombre", "Nombre", required=True, unique=True),
                F("sku", "Código (SKU)"),
                F("categoria", "Categoría"),
                F("cantidad", "Cantidad", "integer", required=True),
                F("minimo", "Stock mínimo", "integer"),
                F("precio", "Precio", "decimal", required=True),
            ],
            create_roles=["empleado", "admin"],
            edit_roles=["empleado", "admin"],
            delete_roles=["admin"],
            visibility={"empleado": "all", "admin": "all"},
            computed=[ComputedField(name="valor", label="Valor", expression="cantidad * precio")],
            stats=["cantidad", "valor"],
        ),
        EntitySpec(
            name="movimiento",
            plural="movimientos",
            label="Movimiento",
            label_plural="Movimientos",
            fields=[
                F("producto", "Producto", "reference", required=True, reference="producto"),
                F("tipo", "Tipo", "choice", required=True, choices=["entrada", "salida"]),
                F("cantidad", "Cantidad", "integer", required=True),
                F("nota", "Nota"),
                F("responsable", "Responsable", "user", auto="current_user"),
            ],
            owner_field="responsable",
            create_roles=["empleado", "admin"],
            delete_roles=["admin"],
            visibility={"empleado": "all", "admin": "all"},
        ),
    ]


def _bookings() -> list[EntitySpec]:
    return [
        EntitySpec(
            name="servicio",
            plural="servicios",
            label="Servicio",
            label_plural="Servicios",
            fields=[
                F("nombre", "Nombre", required=True, unique=True),
                F("duracion", "Duración (min)", "integer", required=True),
                F("precio", "Precio", "decimal"),
            ],
            create_roles=["admin"],
            edit_roles=["admin"],
            delete_roles=["admin"],
            visibility={"cliente": "all", "admin": "all"},
        ),
        EntitySpec(
            name="reserva",
            plural="reservas",
            label="Reserva",
            label_plural="Reservas",
            fields=[
                F("servicio", "Servicio", "reference", required=True, reference="servicio"),
                F("fecha", "Fecha y hora", "datetime", required=True),
                F("notas", "Notas"),
                F("cliente", "Cliente", "user", role="cliente", auto="current_user"),
            ],
            owner_field="cliente",
            states=["pendiente", "confirmada", "cancelada"],
            initial_state="pendiente",
            transitions=[
                T("confirmar", "Confirmar", ["pendiente"], "confirmada", ["admin"]),
                T(
                    "cancelar",
                    "Cancelar",
                    ["pendiente", "confirmada"],
                    "cancelada",
                    ["cliente"],
                    only_owner=True,
                ),
            ],
            create_roles=["cliente"],
            delete_roles=["admin"],
            visibility={"cliente": "own", "admin": "all"},
        ),
    ]


def _orders() -> list[EntitySpec]:
    return [
        EntitySpec(
            name="producto",
            plural="productos",
            label="Producto",
            label_plural="Productos",
            fields=[
                F("nombre", "Nombre", required=True, unique=True),
                F("precio", "Precio", "decimal", required=True),
                F("existencias", "Existencias", "integer"),
                F("descripcion", "Descripción", "longtext"),
            ],
            create_roles=["admin"],
            edit_roles=["admin"],
            delete_roles=["admin"],
            visibility={"cliente": "all", "admin": "all"},
        ),
        EntitySpec(
            name="pedido",
            plural="pedidos",
            label="Pedido",
            label_plural="Pedidos",
            fields=[
                F("producto", "Producto", "reference", required=True, reference="producto"),
                F("cantidad", "Cantidad", "integer", required=True),
                F("direccion", "Dirección de entrega", required=True),
                F("cliente", "Cliente", "user", role="cliente", auto="current_user"),
            ],
            owner_field="cliente",
            states=["nuevo", "preparando", "enviado", "entregado", "cancelado"],
            initial_state="nuevo",
            transitions=[
                T("preparar", "Preparar", ["nuevo"], "preparando", ["admin"]),
                T("enviar", "Enviar", ["preparando"], "enviado", ["admin"]),
                T("entregar", "Marcar entregado", ["enviado"], "entregado", ["admin"]),
                T("cancelar", "Cancelar", ["nuevo"], "cancelado", ["cliente"], only_owner=True),
            ],
            create_roles=["cliente"],
            delete_roles=["admin"],
            visibility={"cliente": "own", "admin": "all"},
            stats=["cantidad"],
        ),
    ]


def _tasks() -> list[EntitySpec]:
    return [
        EntitySpec(
            name="proyecto",
            plural="proyectos",
            label="Proyecto",
            label_plural="Proyectos",
            fields=[
                F("nombre", "Nombre", required=True, unique=True),
                F("descripcion", "Descripción", "longtext"),
            ],
            create_roles=["miembro", "admin"],
            edit_roles=["miembro", "admin"],
            delete_roles=["admin"],
            visibility={"miembro": "all", "admin": "all"},
        ),
        EntitySpec(
            name="tarea",
            plural="tareas",
            label="Tarea",
            label_plural="Tareas",
            fields=[
                F("titulo", "Título", required=True),
                F("proyecto", "Proyecto", "reference", reference="proyecto"),
                F("prioridad", "Prioridad", "choice", choices=["baja", "media", "alta"]),
                F("limite", "Fecha límite", "date"),
                F("responsable", "Responsable", "user", auto="current_user"),
            ],
            owner_field="responsable",
            states=["pendiente", "en_progreso", "hecha"],
            initial_state="pendiente",
            transitions=[
                T("empezar", "Empezar", ["pendiente"], "en_progreso", ["miembro", "admin"]),
                T("terminar", "Terminar", ["en_progreso"], "hecha", ["miembro", "admin"]),
            ],
            create_roles=["miembro", "admin"],
            edit_roles=["miembro", "admin"],
            delete_roles=["admin"],
            visibility={"miembro": "all", "admin": "all"},
        ),
    ]


def _role(name: str, label: str, description: str = "", admin: bool = False) -> RoleSpec:
    return RoleSpec(
        name=name, label=label, description=description, admin=admin, self_register=not admin
    )


ADMIN = ("admin", "Administrador", "Gestiona todo desde el panel administrativo")
ARCHETYPES: dict[str, Archetype] = {}


def register_archetype(archetype: Archetype) -> None:
    ARCHETYPES[archetype.id] = archetype


for _a in (
    Archetype(
        "ride_hailing",
        "Plataforma de viajes (tipo Uber)",
        ("uber", "viaje", "viajes", "conductor", "conductores", "taxi", "pasajero", "transporte"),
        lambda: [
            _role("pasajero", "Pasajero", "Solicita viajes"),
            _role("conductor", "Conductor", "Acepta y realiza viajes"),
            _role(*ADMIN, admin=True),
        ],
        _ride,
        features=(
            "autenticación",
            "roles y permisos",
            "flujo de estados",
            "panel administrativo",
            "estadísticas",
            "actualización periódica (sondeo)",
        ),
        pending=(
            "cobro real con una pasarela de pagos",
            "mapas y ubicación GPS en tiempo real",
            "notificaciones push",
        ),
        questions=(
            Question(
                id="tarifa",
                text="¿Cómo se calcula el precio del viaje?",
                default="El pasajero indica un precio estimado; no se calcula por distancia",
            ),
            Question(
                id="pagos",
                text="¿Debe cobrar dinero real dentro de la aplicación?",
                default="No: se registra el precio, sin cobro (una pasarela de pago real "
                "requiere contrato, claves y cumplimiento legal)",
            ),
            Question(
                id="mapas",
                text="¿Necesitas mapas y seguimiento GPS?",
                default="No: origen y destino como texto (los mapas requieren un servicio "
                "externo con clave)",
            ),
        ),
        synonyms={
            "usuarios": ("pasajero", "Usuario (pasajero)"),
            "clientes": ("pasajero", "Cliente (pasajero)"),
        },
    ),
    Archetype(
        "trading_journal",
        "Registro de operaciones de trading",
        (
            "trading",
            "operaciones",
            "operacion",
            "broker",
            "acciones",
            "cripto",
            "forex",
            "inversiones",
            "inversion",
        ),
        lambda: [
            _role("trader", "Trader", "Registra y analiza sus operaciones"),
            _role(*ADMIN, admin=True),
        ],
        _trading,
        features=(
            "autenticación",
            "registro de operaciones",
            "resultado calculado",
            "estadísticas",
            "estrategias",
        ),
        pending=(
            "conexión con un bróker o exchange para importar operaciones",
            "precios de mercado en tiempo real",
            "ejecución de órdenes reales",
        ),
        questions=(
            Question(
                id="broker",
                text="¿Debe conectarse con tu bróker para importar operaciones?",
                default="No: las operaciones se registran a mano (conectar un bróker requiere "
                "su API y tus claves)",
            ),
            Question(
                id="moneda",
                text="¿En qué moneda se expresan los resultados?",
                default="Una sola moneda, sin conversión",
            ),
        ),
        assumptions=("La aplicación registra y analiza; nunca envía órdenes al mercado",),
        synonyms={},
    ),
    Archetype(
        "inventory",
        "Gestión de inventario",
        ("inventario", "stock", "almacen", "existencias", "productos"),
        lambda: [_role("empleado", "Empleado"), _role(*ADMIN, admin=True)],
        _inventory,
        features=("autenticación", "productos", "movimientos", "valor calculado", "estadísticas"),
        questions=(
            Question(
                id="movimientos_stock",
                text="¿Los movimientos deben actualizar el stock automáticamente?",
                default="No: se registran aparte y el stock se ajusta a mano",
            ),
        ),
    ),
    Archetype(
        "bookings",
        "Reservas y citas",
        ("reserva", "reservas", "citas", "cita", "turnos", "agenda"),
        lambda: [_role("cliente", "Cliente"), _role(*ADMIN, admin=True)],
        _bookings,
        features=(
            "autenticación",
            "servicios",
            "reservas con confirmación",
            "panel administrativo",
        ),
        pending=("recordatorios por correo o SMS",),
        questions=(
            Question(
                id="solapes",
                text="¿Se deben impedir reservas solapadas?",
                default="No se comprueban solapes",
            ),
        ),
    ),
    Archetype(
        "orders",
        "Tienda y pedidos",
        ("tienda", "pedidos", "pedido", "carrito", "ventas", "ecommerce"),
        lambda: [_role("cliente", "Cliente"), _role(*ADMIN, admin=True)],
        _orders,
        features=("autenticación", "catálogo", "pedidos con estados", "panel administrativo"),
        pending=("cobro real con una pasarela de pagos", "envío de correos"),
        questions=(
            Question(
                id="pagos",
                text="¿Debe cobrar dinero real?",
                default="No: el pedido se registra sin cobro",
            ),
        ),
    ),
    Archetype(
        "tasks",
        "Proyectos y tareas",
        ("tareas", "tarea", "proyectos", "kanban", "pendientes"),
        lambda: [_role("miembro", "Miembro"), _role(*ADMIN, admin=True)],
        _tasks,
        features=("autenticación", "proyectos", "tareas con estados", "responsables"),
    ),
):
    register_archetype(_a)
