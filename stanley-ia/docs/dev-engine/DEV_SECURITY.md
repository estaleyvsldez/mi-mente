# STANLEY DEV — seguridad

STANLEY DEV no tiene un camino propio al sistema. **Todo** pasa por `ComputerRunner` → COMPUTER ENGINE → SECURITY ENGINE: escribir un archivo, ejecutar pruebas, `git`, compilar o arrancar la aplicación para verificarla. Por eso hereda, sin duplicarlos, los controles de esos motores.

## Quién puede hacer qué

| Regla | Dónde se aplica |
|---|---|
| Solo una **persona** dirige un proyecto; una IA, un agente o una cuenta de servicio reciben 403 | `DevEngine._human`, API, COMPUTER ENGINE |
| Solo **la persona dueña** del proyecto lo ejecuta, edita o aprueba; las demás pueden consultarlo | `DevEngine._owner` |
| Permisos del módulo `dev` | Ver la tabla siguiente |
| CORE puede **crear** un proyecto en nombre de la persona, pero **nunca aprueba** su diseño | Herramienta `dev.request` |

Permisos del módulo `dev`:

| Nivel | Qué permite |
|---|---|
| READ | Consultar |
| WRITE | Importar, editar archivos y responder preguntas |
| EXECUTE | Crear (lo pone en marcha), aprobar, pipeline, pruebas, depuración, revisión, renombrado, terminal y recuperar |

Por defecto: el lector (`viewer`) solo consulta, el miembro ejecuta, el propietario administra y las cuentas de servicio nunca ejecutan.

## Ejecución

- **Sin shell y sin privilegios administrativos.** Las órdenes pasan por la política de comandos del Bloque 12:
  - **nivel 1 (sin preguntar):** `git status/log/diff/add/commit`, compiladores y comprobadores (`tsc`, `javac`, `g++`, `node --check/--test`) y `npm test/run`;
  - **nivel 2 (con autorización):** `npm install` y las órdenes de `git` que descartan trabajo (`restore`, `reset`, `checkout -- archivo`, `stash drop`, `rebase`, `merge`…);
  - **nivel 3:** `git push` y `git clean`.
- **Rechazadas:** `node -e`, `npx` y las órdenes peligrosas (`rm -rf /`, `sudo`…).
- `git -c` solo admite claves inocuas (`user.name`, `user.email`, `core.hooksPath`, `commit.gpgsign`…). Se rechazan las que ejecutan órdenes (`core.sshCommand`, `core.pager`, `alias.*`).
- STANLEY usa su propia identidad para los commits, sin ganchos del repositorio y sin firma.
- **Sandbox:** límites de tiempo, memoria, CPU, procesos y archivos abiertos; entorno sin secretos; red aislada cuando el sistema lo permite.
  - Esos límites destaparon una fuga de conexiones en la aplicación generada. Se corrigió, y una prueba generada la vigila.
- Cuando una acción necesita autorización, el pipeline queda en `blocked/approval` y el terminal devuelve `waiting_approval`. Solo una persona decide, en `/ordenador`.

## Archivos y trabajo del usuario

- **Solo dentro del proyecto:** se rechazan las rutas con `..`, las absolutas fuera de él y `.git/`. La importación solo acepta carpetas dentro de las raíces autorizadas (`STANLEY_COMPUTER_ROOTS`).
- **Nunca se sobrescribe trabajo del usuario sin autorización.**
  - Se guarda la huella de cada archivo generado. Si al regenerar alguno no coincide (lo cambió una persona), el pipeline se detiene en `conflict`.
  - Con autorización, antes se guarda un checkpoint (`respaldo antes de generar`).
  - El editor envía la huella del archivo que abrió; si el archivo cambió entretanto, devuelve 409.
  - Recuperar una versión guarda antes el estado actual.
- **Las salidas del Test Engine** (`.stanley-build/`, con las cachés de mypy y las clases de javac) no entran en el historial.

## Secretos

- Las respuestas de la API **nunca** llevan secretos: lo que parece una credencial se sustituye por `***`.
- Para que el editor no destruya código, la lectura indica `redacted: true`. Al guardar:
  - las líneas que no tocaste se reconstruyen desde el original;
  - si modificas una línea con un valor oculto, el guardado se rechaza (no se puede escribir un secreto «a ciegas»);
  - borrarla sí se permite.
- Este comportamiento se añadió tras detectar en la demostración real que leer y guardar un archivo convertía `password: str` en `password: ***`.
- La memoria del proyecto se guarda sin datos de contacto ni órdenes con credenciales, porque MEMORY clasificaría ese contenido como sensible y CORE no lo vería.

## Migraciones de las aplicaciones generadas

Las migraciones destructivas (`DROP`, eliminar columnas…) **se rechazan** (`MigrationError`). Solo se aplican con `--permitir-destructivas`, y siempre después de una copia `.bak` de la base de datos. Las pruebas generadas comprueban ambas cosas.

## Modelos

- Nada generado por un modelo se acepta sin validación:
  - las especificaciones se validan contra su esquema;
  - las correcciones de código deben ser Python válido, resolver la causa y no causar regresiones; si no, se revierten.
- Sin modelos conectados, cada rol se declara «no disponible»: no se inventan disponibilidad ni respuestas.
