"""SQL City, stage 2: lessons 2-5 and the territory exam.

Step types added in stage 2 (see docs/GAME_DESIGN_2.md, "Etapa 2"):
  experiment  the player runs several real queries on the lab and compares the results (nothing is graded)
  group       real rows fly into one bucket per group, then the real GROUP BY result appears
  link        the player connects a foreign key to the primary key it points to (graded)
  sql         as in lesson 1; with mode "state" the database's final state is graded instead of a result set
Answer keys live in CITY_KEYS and are never sent to clients.
"""

from __future__ import annotations

import random

# --------------------------------------------------------------- lesson 2 ---
_AO = "SELECT nombre, ciudad, gasto_total FROM clientes WHERE "
LESSON_2 = {
    "id": "sql-l2", "title": "Filtros profesionales: AND, OR y NULL", "dataset": "retail",
    "steps": [
        {"id": "intro", "type": "say", "expression": "explain", "visual": "filters",
         "text": "En el trabajo real casi nunca basta una sola condición. Hoy aprenderás a combinarlas, y a tratar los datos que faltan."},
        {"id": "andor", "type": "experiment", "expression": "thinking",
         "text": "Laura busca clientes de Madrid con gasto alto. Ejecuta las tres consultas y compara cuántas filas devuelve cada una.",
         "variants": [
             {"id": "one", "label": "Solo la ciudad", "sql": _AO + "ciudad = 'Madrid'",
              "explain": "Una condición: todos los clientes de Madrid, gasten lo que gasten."},
             {"id": "and", "label": "Ciudad AND gasto", "sql": _AO + "ciudad = 'Madrid' AND gasto_total > 500",
              "explain": "AND exige que se cumplan las dos a la vez: salen menos filas que con una sola condición."},
             {"id": "or", "label": "Ciudad OR gasto", "sql": _AO + "ciudad = 'Madrid' OR gasto_total > 500",
              "explain": "OR se conforma con que se cumpla una: salen los de Madrid y además todos los que gastan más de 500 €, vivan donde vivan."}]},
        {"id": "and_or", "type": "choice", "expression": "thinking",
         "text": "Laura quiere los clientes de Bilbao y también los de Málaga. ¿Qué condición escribes?",
         "options": [{"id": "and", "label": "ciudad = 'Bilbao' AND ciudad = 'Málaga'"},
                     {"id": "or", "label": "ciudad = 'Bilbao' OR ciudad = 'Málaga'"},
                     {"id": "comma", "label": "ciudad = 'Bilbao, Málaga'"}]},
        {"id": "in", "type": "say", "expression": "explain", "visual": "precedence",
         "text": "Cuidado: AND se evalúa antes que OR, igual que multiplicar va antes que sumar. Usa paréntesis para decir qué va junto. Y si hay muchas opciones, IN es más corto: ciudad IN ('Bilbao', 'Málaga')."},
        {"id": "write_or", "type": "sql", "expression": "thinking",
         "text": "Pide nombre y ciudad de los clientes de Bilbao o de Málaga que hayan gastado al menos 1000 €.",
         "starter": "SELECT nombre, ciudad\nFROM clientes\nWHERE "},
        {"id": "null", "type": "say", "expression": "explain", "visual": "null",
         "text": "Algunos clientes no nos dieron su teléfono. En SQL, un dato que falta es NULL. No es 0 ni un texto vacío: significa «no lo sé»."},
        {"id": "nulls", "type": "experiment", "expression": "thinking",
         "text": "¿Cuántos clientes no tienen teléfono? Prueba las dos formas de preguntarlo.",
         "variants": [
             {"id": "eq", "label": "telefono = NULL", "sql": "SELECT count(*) AS sin_telefono FROM clientes WHERE telefono = NULL",
              "explain": "Cero. Comparar algo con un valor desconocido da «desconocido», nunca «verdadero», así que ninguna fila pasa el filtro."},
             {"id": "is", "label": "telefono IS NULL", "sql": "SELECT count(*) AS sin_telefono FROM clientes WHERE telefono IS NULL",
              "explain": "Esta es la forma correcta: IS NULL pregunta precisamente si el dato falta."}]},
        {"id": "null_q", "type": "choice", "expression": "thinking",
         "text": "¿Qué devuelve WHERE telefono = NULL?",
         "options": [{"id": "rows", "label": "Los clientes sin teléfono"}, {"id": "none", "label": "Ninguna fila"},
                     {"id": "error", "label": "Un error"}]},
        {"id": "write_null", "type": "sql", "expression": "thinking",
         "text": "La tienda de Valencia quiere llamar a sus clientes. Pide nombre y teléfono, solo de los que sí tienen teléfono.",
         "starter": "SELECT nombre, telefono\nFROM clientes\nWHERE "},
        {"id": "done", "type": "summary", "expression": "celebrate",
         "text": "¡Ya filtras como un profesional!",
         "points": ["AND exige todas las condiciones; OR, al menos una.", "AND va antes que OR: usa paréntesis para agrupar.",
                    "IN ('a', 'b') abrevia varias opciones; BETWEEN incluye los dos extremos.",
                    "NULL es «desconocido»: se pregunta con IS NULL o IS NOT NULL, nunca con =."],
         "next": "Siguiente: dejar de listar filas y empezar a contar."},
    ],
}

# --------------------------------------------------------------- lesson 3 ---
LESSON_3 = {
    "id": "sql-l3", "title": "Contar y agrupar", "dataset": "retail",
    "steps": [
        {"id": "intro", "type": "say", "expression": "explain", "visual": "funnel",
         "text": "Laura ya no quiere listas: quiere números. ¿Cuántos clientes tenemos? ¿Cuánto gasta cada ciudad? Para eso se resumen muchas filas en pocas."},
        {"id": "aggs", "type": "experiment", "expression": "thinking",
         "text": "Las funciones de agregado convierten muchas filas en un solo valor. Pruébalas sobre la tabla clientes.",
         "variants": [
             {"id": "count", "label": "COUNT(*)", "sql": "SELECT count(*) AS clientes FROM clientes", "explain": "Cuenta las filas."},
             {"id": "sum", "label": "SUM", "sql": "SELECT sum(gasto_total) AS gasto FROM clientes", "explain": "Suma los valores de una columna."},
             {"id": "avg", "label": "AVG", "sql": "SELECT round(avg(gasto_total), 2) AS media FROM clientes",
              "explain": "Calcula la media. round(…, 2) la deja con dos decimales."},
             {"id": "minmax", "label": "MIN y MAX", "sql": "SELECT min(gasto_total) AS minimo, max(gasto_total) AS maximo FROM clientes",
              "explain": "El valor más pequeño y el más grande."}]},
        {"id": "write_count", "type": "sql", "expression": "thinking",
         "text": "¿Cuántos clientes hay en Sevilla? Devuelve un único número.", "starter": "SELECT "},
        {"id": "group", "type": "group", "expression": "explain",
         "text": "GROUP BY reparte las filas en grupos y resume cada grupo por separado. Mira cómo se agrupan los clientes por ciudad.",
         "sql": "SELECT ciudad, gasto_total FROM clientes ORDER BY id",
         "result_sql": "SELECT ciudad, count(*) AS clientes, sum(gasto_total) AS gasto FROM clientes GROUP BY ciudad ORDER BY ciudad"},
        {"id": "ungrouped", "type": "experiment", "expression": "thinking",
         "text": "¿Y si pides una columna que no está en GROUP BY? Ejecútalo y mira qué dice el motor.",
         "variants": [
             {"id": "bad", "label": "Con nombre sin agrupar", "sql": "SELECT ciudad, nombre, count(*) FROM clientes GROUP BY ciudad",
              "explain": "PostgreSQL lo rechaza: cada ciudad tiene muchos nombres y no sabe cuál poner. Toda columna del SELECT debe estar en GROUP BY o dentro de una función de agregado. (SQLite lo permite y elige un nombre cualquiera: así se esconden errores.)"},
             {"id": "good", "label": "Solo lo agrupado", "sql": "SELECT ciudad, count(*) AS clientes FROM clientes GROUP BY ciudad ORDER BY ciudad",
              "explain": "Correcto: la ciudad define el grupo y count(*) lo resume."}]},
        {"id": "write_group", "type": "sql", "expression": "thinking",
         "text": "¿Cuántos pedidos hay de cada producto? Devuelve producto_id y el número de pedidos.", "starter": "SELECT producto_id, "},
        {"id": "having", "type": "say", "expression": "explain", "visual": "having",
         "text": "WHERE filtra filas antes de agrupar. HAVING filtra grupos después de agrupar, por ejemplo HAVING count(*) > 8."},
        {"id": "write_having", "type": "sql", "expression": "thinking",
         "text": "¿Qué ciudades tienen más de 8 clientes? Devuelve la ciudad y cuántos clientes tiene.", "starter": "SELECT ciudad, count(*)\nFROM clientes\n"},
        {"id": "done", "type": "summary", "expression": "celebrate",
         "text": "¡Ya sabes resumir datos!",
         "points": ["count, sum, avg, min y max resumen muchas filas en un valor.",
                    "GROUP BY calcula esos resúmenes para cada grupo.",
                    "Toda columna del SELECT va en GROUP BY o dentro de una función de agregado.",
                    "WHERE filtra filas; HAVING filtra grupos."],
         "next": "Siguiente: unir la información de varias tablas."},
    ],
}

# --------------------------------------------------------------- lesson 4 ---
LESSON_4 = {
    "id": "sql-l4", "title": "Conectar tablas con JOIN", "dataset": "retail",
    "steps": [
        {"id": "intro", "type": "say", "expression": "explain", "visual": "tables",
         "text": "Global Retail guarda los pedidos en otra tabla. Repetir el nombre y el email del cliente en cada pedido sería un desastre al cambiarlos, así que cada pedido solo guarda un número."},
        {"id": "orders", "type": "table", "expression": "neutral",
         "sql": "SELECT id, cliente_id, producto_id, cantidad FROM pedidos ORDER BY id LIMIT 6",
         "text": "Esta es la tabla pedidos. Fíjate en cliente_id: es el id de un cliente de la tabla clientes."},
        {"id": "link", "type": "link", "expression": "thinking",
         "text": "Conecta las tablas: toca la columna de pedidos que apunta a un cliente y después la columna de clientes a la que apunta.",
         "left": {"table": "pedidos", "columns": ["id", "cliente_id", "producto_id", "fecha", "cantidad"]},
         "right": {"table": "clientes", "columns": ["id", "nombre", "ciudad", "email"]}},
        {"id": "fk", "type": "experiment", "expression": "thinking",
         "text": "Esa conexión es una clave foránea (FOREIGN KEY). La base de datos la vigila. Intenta crear dos pedidos: se deshacen al terminar, así que no rompes nada.",
         "variants": [
             {"id": "ok", "label": "Pedido del cliente 1",
              "sql": "BEGIN;\nINSERT INTO pedidos VALUES (9001, 1, 1, '2026-12-01', 1);\nSELECT id, cliente_id FROM pedidos WHERE id = 9001;\nROLLBACK;",
              "explain": "El cliente 1 existe, así que el pedido es válido."},
             {"id": "bad", "label": "Pedido del cliente 9999",
              "sql": "BEGIN;\nINSERT INTO pedidos VALUES (9002, 9999, 1, '2026-12-01', 1);\nROLLBACK;",
              "explain": "Rechazado: no existe ningún cliente 9999. La clave foránea impide pedidos huérfanos."}]},
        {"id": "join_try", "type": "experiment", "expression": "thinking",
         "text": "Para juntar las dos tablas se usa JOIN … ON. Compara cuántas filas salen con ON y sin ON.",
         "variants": [
             {"id": "cross", "label": "Sin ON", "sql": "SELECT count(*) AS filas FROM pedidos, clientes",
              "explain": "¡Cada pedido combinado con todos los clientes! Sin condición de unión, el motor junta todo con todo (producto cartesiano)."},
             {"id": "on", "label": "Con JOIN … ON", "sql": "SELECT count(*) AS filas FROM pedidos JOIN clientes ON pedidos.cliente_id = clientes.id",
              "explain": "Una fila por pedido, cada una con su cliente: ON dice qué filas van juntas."},
             {"id": "see", "label": "Ver el resultado",
              "sql": "SELECT pedidos.id, clientes.nombre, pedidos.cantidad FROM pedidos JOIN clientes ON pedidos.cliente_id = clientes.id ORDER BY pedidos.id LIMIT 8",
              "explain": "Ahora cada pedido muestra el nombre de su cliente."}]},
        {"id": "write_join", "type": "sql", "expression": "thinking",
         "text": "Para cada pedido, devuelve el id del pedido y el nombre del cliente.",
         "starter": "SELECT pedidos.id, clientes.nombre\nFROM pedidos\nJOIN "},
        {"id": "alias", "type": "say", "expression": "explain", "visual": "alias",
         "text": "Con alias escribes menos: FROM pedidos p JOIN productos pr ON p.producto_id = pr.id. Y puedes combinar JOIN con GROUP BY."},
        {"id": "write_join2", "type": "sql", "expression": "thinking",
         "text": "¿Cuántas unidades se han vendido de cada categoría de producto? Devuelve la categoría y la suma de cantidad.",
         "starter": "SELECT pr.categoria, sum(p.cantidad)\nFROM pedidos p\n"},
        {"id": "done", "type": "summary", "expression": "celebrate",
         "text": "¡Ya conectas tablas!",
         "points": ["Una clave foránea guarda la clave primaria de otra tabla y evita datos huérfanos.",
                    "JOIN … ON une filas de dos tablas que cumplen la condición.", "Sin ON, todo se combina con todo.",
                    "Los alias (p, pr) acortan las consultas."],
         "next": "Siguiente: cambiar datos sin romper nada."},
    ],
}

# --------------------------------------------------------------- lesson 5 ---
LESSON_5 = {
    "id": "sql-l5", "title": "Modificar datos sin romper nada", "dataset": "retail",
    "steps": [
        {"id": "intro", "type": "say", "expression": "concerned", "visual": "dml",
         "text": "Hasta ahora solo has leído. INSERT añade filas, UPDATE las cambia y DELETE las borra. Un error aquí afecta a clientes reales, así que los profesionales trabajan con red."},
        {"id": "write_insert", "type": "sql", "expression": "thinking",
         "text": "Nueva clienta: id 500, Ana Ruiz, de Madrid, email ana.ruiz@correo.test, gasto 0 y fecha de alta 2026-12-01. Añádela.",
         "starter": "INSERT INTO clientes (id, nombre, ciudad, email, gasto_total, fecha_alta)\nVALUES ("},
        {"id": "danger", "type": "experiment", "expression": "concerned",
         "text": "Mira qué pasa con un UPDATE sin WHERE. Se ejecuta dentro de una transacción que se deshace al final: no rompes nada.",
         "variants": [
             {"id": "where", "label": "Con WHERE",
              "sql": "BEGIN;\nUPDATE productos SET stock = 0 WHERE id = 3;\nSELECT count(*) AS productos_sin_stock FROM productos WHERE stock = 0;\nROLLBACK;",
              "explain": "Solo cambia el producto 3."},
             {"id": "nowhere", "label": "Sin WHERE",
              "sql": "BEGIN;\nUPDATE productos SET stock = 0;\nSELECT count(*) AS productos_sin_stock FROM productos WHERE stock = 0;\nROLLBACK;",
              "explain": "¡Todos los productos sin stock! Un UPDATE o un DELETE sin WHERE cambia la tabla entera."}]},
        {"id": "tx", "type": "say", "expression": "explain", "visual": "tx",
         "text": "Una transacción agrupa cambios. BEGIN la empieza, COMMIT guarda todos los cambios y ROLLBACK los deshace todos. O todo o nada: así un banco nunca resta dinero de una cuenta sin sumarlo en la otra."},
        {"id": "tx_q", "type": "choice", "expression": "thinking",
         "text": "Has escrito BEGIN; DELETE FROM pedidos; y te das cuenta de que olvidaste el WHERE. ¿Qué haces?",
         "options": [{"id": "commit", "label": "COMMIT"}, {"id": "rollback", "label": "ROLLBACK"}, {"id": "close", "label": "Cerrar la app"}]},
        {"id": "write_update", "type": "sql", "expression": "thinking",
         "text": "La Mochila Orbit (producto 4) sube a 49.90 €. Actualiza su precio sin tocar ningún otro producto.",
         "starter": "UPDATE productos\nSET "},
        {"id": "write_delete", "type": "sql", "expression": "thinking",
         "text": "Borra los pedidos de 1 unidad hechos antes del 1 de febrero de 2026. Hazlo dentro de una transacción: empieza con BEGIN y termina con COMMIT.",
         "starter": "BEGIN;\nDELETE FROM pedidos\nWHERE "},
        {"id": "done", "type": "summary", "expression": "celebrate",
         "text": "¡Ya cambias datos con red de seguridad!",
         "points": ["INSERT INTO tabla (columnas) VALUES (…) añade filas.",
                    "UPDATE … SET … WHERE y DELETE FROM … WHERE: sin WHERE afectan a toda la tabla.",
                    "BEGIN … COMMIT agrupa cambios; ROLLBACK los deshace todos."],
         "next": "Ya puedes presentarte al examen de SQL City."},
    ],
}

CITY_LESSONS = {l["id"]: l for l in (LESSON_2, LESSON_3, LESSON_4, LESSON_5)}

_NO_EQ_NULL = {"when": r"(=|<>|!=)\s*NULL\b",
               "text": "Comparar con NULL usando =, <> o != nunca es verdadero. ¿Cuál es la forma especial de preguntar si un dato falta, o si no falta?"}
_PARENS = {"when": r"\bOR\b", "unless": r"\(|\bIN\s*\(",
           "text": "AND se evalúa antes que OR, como la multiplicación antes que la suma. ¿Qué parte de tu condición debería ir entre paréntesis?"}
_AGG_IN_WHERE = {"when": r"\bWHERE\b[^;]*\b(count|sum|avg|min|max)\s*\(",
                 "text": "WHERE filtra filas antes de agrupar, así que no puede usar count(). ¿Qué cláusula filtra grupos?"}
_NO_WHERE = {"when": r"^\s*(UPDATE|DELETE)\b", "unless": r"\bWHERE\b",
             "text": "¡Cuidado! Sin WHERE has cambiado la tabla entera. ¿Qué te falta para tocar solo las filas del ticket?"}

CITY_KEYS = {
    ("sql-l2", "and_or"): {"answer": "or", "competencies": ["SQL.LOGIC"],
                           "feedback": {"and": "Un cliente no puede vivir en dos ciudades a la vez: con AND no saldría nadie.",
                                        "comma": "Eso busca una ciudad llamada literalmente «Bilbao, Málaga», que no existe."},
                           "right": "Exacto: OR deja pasar a los que cumplen cualquiera de las dos."},
    ("sql-l2", "write_or"): {"competencies": ["SQL.WHERE", "SQL.LOGIC"], "dataset": "retail", "order_col": None, "tips": [_PARENS],
                             "reference": "SELECT nombre, ciudad FROM clientes WHERE ciudad IN ('Bilbao', 'Málaga') AND gasto_total >= 1000"},
    ("sql-l2", "null_q"): {"answer": "none", "competencies": ["SQL.NULL"],
                           "feedback": {"rows": "Eso parece lógico, pero = NULL nunca es verdadero: recuerda el experimento, devolvió 0.",
                                        "error": "No da error: se ejecuta sin quejarse, y por eso es tan traicionero. Recuerda el experimento."},
                           "right": "Exacto: ninguna fila. Por eso existe IS NULL."},
    ("sql-l2", "write_null"): {"competencies": ["SQL.NULL", "SQL.WHERE"], "dataset": "retail", "order_col": None, "tips": [_NO_EQ_NULL],
                               "reference": "SELECT nombre, telefono FROM clientes WHERE ciudad = 'Valencia' AND telefono IS NOT NULL"},
    ("sql-l3", "write_count"): {"competencies": ["SQL.AGG"], "dataset": "retail", "order_col": None,
                                "reference": "SELECT count(*) FROM clientes WHERE ciudad = 'Sevilla'"},
    ("sql-l3", "write_group"): {"competencies": ["SQL.AGG", "SQL.GROUP"], "dataset": "retail", "order_col": None,
                                "reference": "SELECT producto_id, count(*) FROM pedidos GROUP BY producto_id"},
    ("sql-l3", "write_having"): {"competencies": ["SQL.GROUP", "SQL.AGG"], "dataset": "retail", "order_col": None, "tips": [_AGG_IN_WHERE],
                                 "reference": "SELECT ciudad, count(*) FROM clientes GROUP BY ciudad HAVING count(*) > 8"},
    ("sql-l4", "link"): {"answer": "cliente_id->id", "competencies": ["SQL.FK"],
                         "feedback": {"producto_id->id": "producto_id apunta a la tabla productos, no a clientes.",
                                      "id->id": "El id del pedido y el id del cliente son números distintos: el pedido 7 no tiene por qué ser del cliente 7."},
                         "wrong": "Busca en pedidos la columna cuyo nombre dice a quién pertenece el pedido.",
                         "right": "¡Conectado! pedidos.cliente_id apunta a clientes.id."},
    ("sql-l4", "write_join"): {"competencies": ["SQL.JOIN", "SQL.FK"], "dataset": "retail", "order_col": None,
                               "reference": "SELECT p.id, c.nombre FROM pedidos p JOIN clientes c ON p.cliente_id = c.id"},
    ("sql-l4", "write_join2"): {"competencies": ["SQL.JOIN", "SQL.GROUP"], "dataset": "retail", "order_col": None,
                                "reference": "SELECT pr.categoria, sum(p.cantidad) FROM pedidos p JOIN productos pr ON p.producto_id = pr.id GROUP BY pr.categoria"},
    ("sql-l5", "write_insert"): {"competencies": ["SQL.DML"], "dataset": "retail", "mode": "state",
                                 "check": "SELECT id, nombre, ciudad, email, gasto_total, fecha_alta, telefono FROM clientes ORDER BY id",
                                 "reference": "INSERT INTO clientes (id, nombre, ciudad, email, gasto_total, fecha_alta) VALUES (500, 'Ana Ruiz', 'Madrid', 'ana.ruiz@correo.test', 0, '2026-12-01')"},
    ("sql-l5", "tx_q"): {"answer": "rollback", "competencies": ["SQL.TX"],
                         "feedback": {"commit": "¡COMMIT guardaría el borrado de todos los pedidos para siempre!",
                                      "close": "Cerrar no es una estrategia: lo profesional es deshacer de forma explícita."},
                         "right": "Exacto: ROLLBACK deshace todo lo hecho desde BEGIN."},
    ("sql-l5", "write_update"): {"competencies": ["SQL.DML"], "dataset": "retail", "mode": "state", "tips": [_NO_WHERE],
                                 "check": "SELECT id, precio FROM productos ORDER BY id",
                                 "reference": "UPDATE productos SET precio = 49.90 WHERE id = 4"},
    ("sql-l5", "write_delete"): {"competencies": ["SQL.DML", "SQL.TX"], "dataset": "retail", "mode": "state", "tips": [_NO_WHERE],
                                 "check": "SELECT id FROM pedidos ORDER BY id",
                                 "require": {"regex": r"\bBEGIN\b[\s\S]*\bCOMMIT\b",
                                             "text": "El resultado es correcto, pero el ticket pide hacerlo dentro de una transacción. ¿Con qué palabra empieza y con cuál termina?"},
                                 "reference": "DELETE FROM pedidos WHERE cantidad = 1 AND fecha < '2026-02-01'"},
}

# ------------------------------------------------------------------- exam ---
# Each task is a template; every attempt draws new values, so memorising answers does not work.
EXAM = {
    "id": "sql-exam", "title": "Examen de SQL City", "dataset": "retail", "time_limit_s": 900, "pass_mark": 5,
    "tasks": [
        {"id": "t1", "title": "Rango y orden", "competencies": ["SQL.SELECT", "SQL.WHERE", "SQL.ORDER"], "order_col": 1,
         "text": "Nombre y gasto total de los clientes de {ciudad} cuyo gasto está entre {lo} y {hi} € (ambos incluidos), de menor a mayor gasto.",
         "reference": "SELECT nombre, gasto_total FROM clientes WHERE ciudad = '{ciudad}' AND gasto_total BETWEEN {lo} AND {hi} ORDER BY gasto_total",
         "variants": {"ciudad": ["Madrid", "Barcelona", "Valencia", "Sevilla"], "range": [[300, 800], [500, 1500], [100, 600]]}},
        {"id": "t2", "title": "Datos que faltan", "competencies": ["SQL.NULL", "SQL.LOGIC"],
         "text": "¿Cuántos clientes de {a} o de {b} no tienen teléfono? Devuelve un único número.",
         "reference": "SELECT count(*) FROM clientes WHERE (ciudad = '{a}' OR ciudad = '{b}') AND telefono IS NULL",
         "variants": {"pair": [["Madrid", "Bilbao"], ["Barcelona", "Málaga"], ["Valencia", "Sevilla"]]}},
        {"id": "t3", "title": "Resumen por ciudad", "competencies": ["SQL.AGG", "SQL.GROUP"],
         "text": "Para cada ciudad con al menos {n} clientes: la ciudad, su número de clientes y su gasto medio.",
         "reference": "SELECT ciudad, count(*), avg(gasto_total) FROM clientes GROUP BY ciudad HAVING count(*) >= {n}",
         "variants": {"n": [7, 8]}},
        {"id": "t4", "title": "Pedidos con cliente", "competencies": ["SQL.JOIN", "SQL.FK"], "order_col": 1,
         "text": "Para cada pedido del producto {pid}: el nombre del cliente, la fecha y la cantidad, del pedido más reciente al más antiguo.",
         "reference": "SELECT c.nombre, p.fecha, p.cantidad FROM pedidos p JOIN clientes c ON c.id = p.cliente_id WHERE p.producto_id = {pid} ORDER BY p.fecha DESC",
         "variants": {"pid": [2, 5, 7, 9]}},
        {"id": "t5", "title": "Producto agotado", "competencies": ["SQL.DML"], "mode": "state",
         "text": "El producto {pid} se ha agotado en el almacén: deja su stock a 0 sin tocar ningún otro producto.",
         "check": "SELECT id, stock FROM productos ORDER BY id",
         "reference": "UPDATE productos SET stock = 0 WHERE id = {pid}",
         "variants": {"pid": [1, 6, 8, 11]}},
        {"id": "t6", "title": "Cambio de precios atómico", "competencies": ["SQL.TX", "SQL.DML"], "mode": "state",
         "text": "Sube un 10 % el precio de los productos de {up} y baja un 5 % los de {down}, todo dentro de una única transacción.",
         "check": "SELECT id, round(precio, 2) FROM productos ORDER BY id",
         "require": {"regex": r"\bBEGIN\b[\s\S]*\bCOMMIT\b", "text": "Falta la transacción (BEGIN … COMMIT)."},
         "reference": "BEGIN; UPDATE productos SET precio = precio * 1.10 WHERE categoria = '{up}'; UPDATE productos SET precio = precio * 0.95 WHERE categoria = '{down}'; COMMIT;",
         "variants": {"pair": [["hogar", "deporte"], ["electrónica", "accesorios"], ["deporte", "hogar"]]}},
    ],
}


def exam_variant(rng: random.Random) -> dict:
    """One value per placeholder, drawn per attempt."""
    out = {}
    for t in EXAM["tasks"]:
        v = {k: rng.choice(vals) for k, vals in t["variants"].items()}
        if "range" in v:
            v["lo"], v["hi"] = v.pop("range")
        if "pair" in v:
            a, b = v.pop("pair")
            v.update({"a": a, "b": b} if t["id"] == "t2" else {"up": a, "down": b})
        out[t["id"]] = v
    return out


def exam_task(task: dict, v: dict) -> dict:
    """The task as the player sees it (no reference)."""
    return {"id": task["id"], "title": task["title"], "text": task["text"].format(**v), "competencies": task["competencies"]}


def exam_key(task: dict, v: dict) -> dict:
    return {"reference": task["reference"].format(**v), "order_col": task.get("order_col"), "mode": task.get("mode", "result"),
            "check": task.get("check"), "require": task.get("require")}
