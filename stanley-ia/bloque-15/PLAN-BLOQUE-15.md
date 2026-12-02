# Plan técnico — Bloque 15: STANLEY MEDIA

STANLEY MEDIA es un estudio de producción multimedia **dentro del monolito**
(`stanley.media`). Implementa el contrato `MediaService`, previsto desde el Bloque 5.

Lo decisivo es separar con claridad tres tipos de capacidad:
- lo que se puede **producir de verdad en local**;
- lo que depende de **proveedores externos**, que hoy no están configurados;
- lo que es **estructura de trabajo**: planificación, organización y análisis de datos que aporta
  el usuario.

## 1. Inspección: lo que ya existe y se reutiliza

| Existe | Dónde | Uso en MEDIA |
|---|---|---|
| Contrato `MediaService.research(topic) -> Report` | `stanley.contracts` (B5) | Lo implementa `MediaEngine`; el módulo `media` pasa a `available` |
| Intención `media.request` (YouTube, TikTok, guion, miniatura…) | `core/intent.py` (B7) | Herramienta de CORE `media.request`: hoy responde «módulo no implementado» |
| MODEL ROUTER, solo **texto** (capacidades `writing`, `research`, `analysis`…) | `stanley.router` (B8) | Escritura, investigación, traducción y análisis cuando haya un modelo. **Hoy hay 0 proveedores conectados** |
| Credenciales solo desde variables `STANLEY_*` y `scrub` | `router/secrets.py` (B8) | Las claves de los proveedores multimedia siguen la misma regla |
| Memoria de proyectos | MEMORY (B9) | Media Memory: proyectos, estilos, guiones, decisiones y resultados |
| Tareas, archivos, terminal y procesos en el sandbox | COMPUTER ENGINE (B11) | Todo `ffmpeg`/`ffprobe` se ejecuta como tarea del ordenador: queda registrado, con límites y sin red |
| Política de comandos, sandbox, permisos, auditoría | SECURITY ENGINE (B12) | Nuevo validador para `ffmpeg`/`ffprobe` y módulo de permisos `media` |
| Espacio de proyectos bajo el workspace | STANLEY DEV (B13) | Biblioteca en `workspace/media/<proyecto>` (la misma idea que `workspace/dev`) |
| Patrón de interfaz, memoria e investigador con cifras verificadas | STANLEY QUANT (B14) | Misma estructura de página, de memoria y de verificación |

**Dependencias:** sin dependencias nuevas de Python.
- La parte multimedia usa **herramientas externas detectadas en el sistema**, no bibliotecas.
- Las capacidades que dependen de una herramienta se anuncian solo si está instalada **y su
  filtro o códec existe**. Ejemplo: `drawtext` requiere `libfreetype`, `subtitles` requiere
  `libass` y `flite` requiere `libflite`.

## 2. Lo que hay en este entorno (comprobado)

| Herramienta | Estado | Qué permite |
|---|---|---|
| `ffmpeg` / `ffprobe` 6.1 | Instalado | Corte, unión, recorte y formato, resolución, velocidad, transiciones (`xfade`), texto (`drawtext`), imágenes (`overlay`), audio (`loudnorm`, `afftdn`, `silencedetect`, `atempo`), subtítulos integrados (`subtitles`/libass), códecs H.264, AAC, MP3, Opus, VP9, PNG, JPEG y WebP |
| `flite` (dentro de ffmpeg) | Disponible | **Síntesis de voz local, solo voces en inglés** (kal, slt, awb, rms). En español suena mal: se indicará |
| ImageMagick 6 (`convert`/`identify`) | Instalado | Comprobación de imágenes. La composición de miniaturas se hará con ffmpeg, para depender de una sola herramienta |
| Fuentes (DejaVu, Inter, FreeSans) | Instaladas | Texto en miniaturas y vídeo |
| Transcripción (Whisper, Vosk…) | **No hay** | Transcripción automática **pendiente** de un proveedor |
| Pillow, numpy, moviepy… | **No hay** | No se añaden |

En el equipo del usuario (Windows) estas herramientas pueden no estar. Por eso:
- `/media/status` muestra lo que hay **en ese equipo**;
- la CI instalará ffmpeg para probar de verdad en Ubuntu y Windows.

## 3. Real frente a pendiente

| Capacidad | Hoy | Depende de |
|---|---|---|
| Proyectos, calendario, campañas, estados, objetivos, audiencias, categorías | **Real** | — |
| Biblioteca de recursos: subida validada, metadatos, etiquetas, versiones, relaciones, búsqueda, originales inmutables | **Real** | ffprobe para los metadatos de audio y vídeo |
| Investigación: fuentes registradas, afirmaciones con su tipo (hecho, opinión o hipótesis) y su fuente, informes | **Real** con fuentes que aporta el usuario | Búsqueda web, tendencias y competidores: **pendientes** (APIs y red) |
| Guiones: estructura completa por formato, duración, tono, hook, transiciones y CTA | **Real**, por plantillas a partir de los puntos del usuario | Redacción libre: modelo de texto (MODEL ROUTER, hoy 0) |
| Edición de vídeo: línea de tiempo no destructiva, versiones, render | **Real** con ffmpeg | — |
| Audio: normalización, limpieza, silencios, conversión, recorte, velocidad, mezcla | **Real** con ffmpeg | — |
| Narración: síntesis de voz | **Real solo en inglés** (flite) | Español y otras voces: proveedor TTS (**pendiente**) |
| Transcripción (voz → texto) | **Pendiente** | Proveedor STT o Whisper local |
| Subtítulos: SRT/VTT, edición, sincronización, integración en el vídeo | **Real** | Traducción automática: modelo de texto |
| Miniaturas: composición con fondo, imagen, texto y marca; variantes; contraste y legibilidad | **Real** (composición) | Generación por IA: proveedor de imagen (**pendiente**) |
| Imágenes generadas por IA | **Pendiente** | Proveedor (clave) |
| Vídeo generado por IA | **Pendiente** | Proveedor (clave) |
| Reutilización (YouTube → Shorts, Reels, TikTok…): recorte 9:16, mensaje y metadatos adaptados | **Real** (edición y adaptación por reglas) | Reescritura creativa: modelo de texto |
| Publicación y estadísticas en redes | **Pendiente**: OAuth de cada plataforma. Se preparan los paquetes de publicación | Credenciales y aprobación de cada API |
| SEO: análisis de título, descripción, etiquetas, palabras clave, estructura y legibilidad de la miniatura | **Real** (reglas medibles) | Volúmenes de búsqueda: API externa (**pendiente**) |
| Analítica: importación de exportaciones (YouTube Studio CSV…), métricas, mejores contenidos, patrones, cambios | **Real** con datos importados | Lectura automática: API de cada plataforma (**pendiente**) |
| Monetización: ingresos y gastos registrados, fuentes, rendimiento; requisitos con su fuente | **Real** con datos del usuario | — |
| Identidad de marca | **Real** | — |
| Multilingüe: versiones por idioma, glosario, subtítulos por idioma, traducción manual | **Real** | Traducción automática: modelo de texto |

## 4. Arquitectura

```text
/media (interfaz) · CORE (media.request) · API /api/v1/media
                          │
                    MediaEngine (engine.py)  ── contrato MediaService
   ┌───────────┬───────────┬──────────┬─────────┬───────────┬───────────┐
 planner    assets      research   scripts   tools.py   providers.py
 brand      (biblioteca) seo       multilang (detección  (adaptadores imagen/
 analytics  timeline    social     repurpose  ffmpeg)     TTS/STT/vídeo/redes)
 monetization subtitles  thumbnails audio/video (comandos ffmpeg construidos)
                          │                     │
                SQLite (migración 0008_media)   COMPUTER ENGINE: tareas terminal.run en el
                MEMORY (proyecto por proyecto)  sandbox (sin red, límites, registro)
```

- **ffmpeg:** los comandos **los construye el código** (listas de argumentos, nunca texto de
  shell) con rutas relativas a la carpeta del proyecto. Se ejecutan como tareas del COMPUTER
  ENGINE, que pasan por la política de comandos.
- **Nuevo validador de la política para `ffmpeg`/`ffprobe`** (vale también para el terminal del
  usuario). Rechaza:
  - URL y protocolos (`http:`, `rtmp:`, `tcp:`…);
  - rutas absolutas y `..`;
  - `-protocol_whitelist`, `-safe` y los filtros que leen archivos arbitrarios (`movie`,
    `amovie`, `sendcmd`…).
  - Con esas reglas, ffmpeg solo ve la carpeta del proyecto.
- **No destructivo:**
  - los originales se guardan una vez con su SHA-256 y **nunca se modifican ni se borran
    automáticamente**;
  - cada operación crea un recurso derivado que enlaza con su origen;
  - la línea de tiempo es JSON versionado: cada guardado crea una versión nueva y las
    anteriores se pueden recuperar.

## 5. Reglas de corrección

1. **Nada simulado como real:**
   - una imagen compuesta no se llama «generada por IA»;
   - un vídeo editado no se llama «generado»;
   - una publicación preparada no se llama «publicada».
   - Cada recurso guarda su **origen**: `upload`, `derived` (con la operación) o `provider`
     (con el proveedor y los parámetros).
2. **Investigación:**
   - toda afirmación lleva su tipo (`fact`, `opinion` o `hypothesis`);
   - un `fact` exige una fuente registrada;
   - sin fuentes, el informe lo dice;
   - no se generan cifras, noticias ni citas.
3. **Analítica y monetización:** solo con datos importados o introducidos. Las recomendaciones
   citan los datos en los que se basan. No se garantizan visualizaciones, posiciones ni
   ingresos.
4. **Derechos:**
   - cada recurso tiene licencia, titular y atribución;
   - la música necesita una licencia declarada para entrar en un render;
   - las voces de personas reales exigen un consentimiento registrado, y **no se ofrece
     clonación de voz**;
   - las imágenes de personas identificables llevan una marca de permiso de imagen.
5. **Seguridad de archivos:**
   - formato validado por la firma (magic bytes) **y** por ffprobe;
   - lista de formatos permitida y tamaño máximo;
   - nombres de archivo saneados;
   - límites de tiempo, memoria y tamaño en cada proceso ffmpeg;
   - sin red en el sandbox.

## 6. Base de datos (migración aditiva `0008_media`)

| Tabla | Contenido |
|---|---|
| `media_projects` | Proyecto: nombre, descripción, objetivos, audiencias, categorías, frecuencia, idioma principal, marca, carpeta |
| `media_campaigns` | Campañas: objetivo, fechas, plataformas |
| `media_contents` | Pieza de contenido con los campos pedidos (título, descripción, plataforma, formato, estado, fecha, objetivo, resultados, campaña e idioma) |
| `media_content_events` | Historial de estados (quién, cuándo, de dónde a dónde) |
| `media_assets` | Recursos: tipo, archivo relativo, SHA-256, tamaño, MIME, metadatos de ffprobe, origen, operación, padre, licencia, titular, atribución, consentimiento, etiquetas y versión |
| `media_asset_links` | Relaciones entre recursos y contenidos (usa, deriva, miniatura de…) |
| `media_sources` | Fuentes de investigación: título, URL u origen, autor, fecha, fiabilidad declarada |
| `media_claims` | Afirmaciones: texto, tipo, fuente, verificación |
| `media_scripts` | Guiones versionados: formato, duración, tono, secciones (JSON), idioma, origen (plantilla o modelo) |
| `media_timelines` | Líneas de tiempo versionadas (JSON de pistas y clips) |
| `media_subtitles` | Pistas de subtítulos por idioma y contenido (cues en JSON), con origen |
| `media_brands` | Identidad de marca: nombre, logotipo (recurso), paleta, tipografías, estilo, voz, referencias, plantillas |
| `media_posts` | Paquetes de publicación por plataforma: texto, hashtags, archivos, estado (`prepared`/`published`/`failed`) y respuesta real de la API |
| `media_metrics` | Métricas importadas por contenido, plataforma y fecha, con el archivo de origen |
| `media_ledger` | Ingresos y gastos: fecha, tipo, fuente, importe, divisa, contenido, nota |
| `media_jobs` | Trabajos de procesamiento: operación, entradas, salida, comando, tarea del COMPUTER ENGINE, estado, error y duración |

## 7. Seguridad

Módulo de permisos `media`:
- **READ:** consultar y analizar.
- **WRITE:** proyectos, contenidos, subir recursos, guiones, subtítulos, marca, métricas y
  libro de ingresos.
- **EXECUTE:** procesar con ffmpeg, renderizar, sintetizar voz y preparar publicaciones.
- **ADMIN:** borrar originales (con confirmación explícita) y configurar proveedores.

Además:
- **Acciones solo humanas:** borrar originales, declarar licencias o consentimientos y publicar.
  Las IA o los agentes no pueden hacerlo.
- **Auditoría:** subidas, borrados, renders, síntesis, publicaciones y cambios de derechos.

## 8. Orden de implementación (con checkpoints Git)

1. Plan, modelos, migración, herramientas (detección de ffmpeg), validador de la política y
   biblioteca de recursos.
2. Planificador (proyectos, contenidos, estados, calendario, campañas), marca y Media Memory.
3. Investigación, guiones, SEO y multilingüe.
4. Audio, narración, subtítulos, vídeo, línea de tiempo, miniaturas y reutilización (ffmpeg real).
5. Redes (paquetes y adaptadores pendientes), analítica y monetización.
6. Motor, API, permisos, CORE (`media.request` y `MediaService.research`) e interfaz `/media`
   con 12 secciones.
7. Pruebas (unitarias y de integración con ffmpeg real), demostración en el navegador,
   documentación, CI con ffmpeg e informe final.
