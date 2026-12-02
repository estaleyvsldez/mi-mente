# STANLEY MEDIA (Bloque 15)

Estudio de producción multimedia integrado en STANLEY:
- planificación editorial, investigación con fuentes y guiones;
- narración, subtítulos, edición de vídeo no destructiva y miniaturas;
- reutilización en otros formatos, preparación de publicaciones, SEO, analítica y
  monetización.

Interfaz: `/media` (dentro de la interfaz existente). API: `/api/v1/media`. Paquete:
`stanley.media`.

> **Estado real (2026-12-02).**
> - **Procesamiento:** el audio, el vídeo, los subtítulos y las miniaturas se procesan **de
>   verdad en local con ffmpeg**, siempre a través del COMPUTER ENGINE.
> - **Voz:** la voz sintética local es **flite**, que solo tiene voces en inglés.
> - **No hay ningún proveedor externo conectado:**
>   - ni generación de imágenes ni de vídeo por IA;
>   - ni voz en español ni transcripción;
>   - ni publicación o estadísticas por API en redes sociales;
>   - ni modelo de texto en el MODEL ROUTER.
>   Esas funciones están **pendientes** y lo dicen; nada se simula.

## 1. Principios (aplicados en el código)

| Regla | Cómo se cumple |
| --- | --- |
| No presentar lo simulado como real | Cada recurso guarda su **origen**: `upload`, `derived` (con la operación y el comando), `local_tts` (voz flite) o `provider`. Las miniaturas declaran «composición (no generada por IA)». |
| No simular publicaciones | `publish` responde 409 con el motivo (sin adaptador, OAuth ni permisos). «Publicada» exige la respuesta real de la API o la URL https de una publicación hecha por la persona. |
| No inventar datos | Un *hecho* exige una fuente registrada. Analítica e ingresos, solo con datos importados o introducidos. Los guiones no se rellenan: avisan de lo que falta. El resumen automático pone «n/d», nunca 0. |
| Hechos, opiniones e hipótesis | Cada afirmación lleva su tipo. Solo una persona verifica, y el hook de dato usa solo hechos verificados, citando la fuente. |
| No garantizar resultados | El SEO declara si cada comprobación es *regla de la plataforma* o *heurística*. Las recomendaciones citan sus datos. Los requisitos de monetización se marcan «no verificado en línea». |
| Originales intactos | Los originales se guardan en solo lectura con su SHA-256. Cada operación crea un derivado enlazado. «Ocultar» exige confirmación escrita y no borra el archivo. |
| Derechos | Cada recurso tiene licencia, titular, atribución y consentimiento. La música sin licencia declarada no se renderiza. No hay clonación de voz, y la voz de una persona real exige su consentimiento. |
| Integraciones honestas | `/media/status` muestra lo que hay **en este equipo**: filtros y códecs detectados, voces, fuentes y el estado de cada proveedor. |

## 2. Arquitectura

```text
  /media (interfaz)     CORE («media.request», contrato MediaStudio)     /api/v1/media
                                   │
                         MediaEngine (engine.py) ── MediaService.research
   ┌──────────────┬───────────────┼────────────────┬──────────────────┐
 planner        assets          research/scripts  seo/multilang       social/analytics/
 brand          formats         platforms          repurpose           monetization/providers
 memory (MEMORY)                                    studio.py ── ops.py / timeline.py / subtitles.py
                                                       │
                                     MediaRunner ── COMPUTER ENGINE (terminal.run)
                                                       │  política de comandos (validador ffmpeg)
                                                       │  sandbox: límites, sin red, sin secretos
                                                       ▼
                                                   ffmpeg / ffprobe
```

- **Base de datos:** migración aditiva `0008_media` (16 tablas `media_*`).
- **Archivos:** `workspace/media/<proyecto>/`, con estas carpetas:
  - `originales/`: solo lectura;
  - `derivados/`: con `_textos` y `_fuentes`, internos;
  - `exportaciones/`.

## 3. Componentes

| Módulo | Qué hace |
| --- | --- |
| `tools.py` | Detecta ffmpeg y ffprobe, sus filtros y códecs, las voces flite y las fuentes (`fc-list`). Localiza un archivo de fuente real (`fc-match` o las carpetas del sistema en Windows y macOS). Cada capacidad se anuncia solo si su filtro existe. |
| `runner.py` | Ejecuta ffmpeg y ffprobe como **tareas del COMPUTER ENGINE** (política, sandbox, registro). Los límites de CPU, memoria y archivo son configurables con máximos. |
| `formats.py` | Identifica el formato por su **firma** (no por el nombre), con tamaño máximo por tipo y nombres seguros. Rechaza SVG, HTML, XML, PDF, RTF y ejecutables. |
| `assets.py` | La biblioteca: alta por subida o por ruta autorizada (copia por bloques); validación con ffprobe (si falla, el archivo se borra); derivados con versión y linaje; derechos, etiquetas, búsqueda y relación con las piezas. |
| `planner.py` | Proyectos (objetivos, audiencias, categorías, plataformas, frecuencia, idioma, glosario) y campañas. Piezas con los 10 estados y sus transiciones, historial, calendario con huecos según la frecuencia (con cambio de hora) y avisos. |
| `brand.py` | Identidad de marca: contraste WCAG 2.x de la paleta y tipografías comprobadas contra las instaladas. |
| `memory.py` | Media Memory: un proyecto de MEMORY por proyecto multimedia, creado con el primer recuerdo. `context()` para retomar la producción. |
| `research.py` | Fuentes y afirmaciones (un hecho exige fuente) e informes con sus huecos. Preguntas reales del público a partir de comentarios aportados, competidores con datos registrados y oportunidades con su evidencia. |
| `scripts.py` | 10 formatos y 7 tonos. Estructura: hook, intro, desarrollo, transiciones, conclusión y CTA. Presupuesto de palabras con aviso de lo que falta. Ritmo calibrable con la narración real. Markdown. |
| `platforms.py` / `seo.py` | Especificaciones de cada plataforma, con su base. Comprobaciones de título, descripción, capítulos, etiquetas, hashtags, miniatura (resolución, tamaño, contraste) y estructura del guion. |
| `multilang.py` | Puntos de adaptación cultural (monedas, unidades, fechas, expresiones), glosario y legibilidad de subtítulos traducidos. |
| `subtitles.py` | SRT y VTT (lectura, validación, exportación). Sincronización con una narración real: duración medida y silencios de `silencedetect`. |
| `ops.py` | Argumentos de ffmpeg construidos por el código: corte, reencuadre (cover, contain, blur), velocidad, subtítulos integrados, fotograma, audio (extraer, convertir, normalizar EBU R128, limpiar, recortar, voz, unir, forma de onda), voz flite y miniaturas. |
| `timeline.py` | Línea de tiempo no destructiva: vídeo, imágenes, transiciones `xfade`/`acrossfade`, superposiciones, textos, narración y música, y subtítulos. Se renderiza en **un** `filter_complex` y tiene vista previa a 360p. |
| `repurpose.py` | Fragmentos del guion, clips verticales (hook, subtítulos, CTA), carruseles y textos ajustados a cada plataforma. |
| `social.py` | Paquetes de publicación con comprobaciones y carpeta exportada (archivos, `texto.txt`, `metadata.json`). La publicación por API no está disponible y se dice. |
| `analytics.py` | Importa exportaciones (YouTube Studio, en inglés o español). Calcula los mejores contenidos (por visualizaciones y por CTR con un mínimo de impresiones), la retención frente a la mediana, los temas por cuartiles, el día de publicación, el cambio entre periodos de 28 días y recomendaciones con su evidencia. |
| `monetization.py` | Ingresos y gastos por divisa (sin convertir), mes, categoría y pieza. Fuentes de ingresos y requisitos de YouTube, con progreso calculado solo con datos conocidos. |
| `providers.py` | Contratos (`Protocol`) para imagen, voz, transcripción, vídeo por IA y redes, y el estado real de cada servicio. |
| `studio.py` | Orquesta el procesamiento. Cada trabajo (`media_jobs`) guarda el comando, la tarea del ordenador, la duración y el error. |
| `engine.py` | `MediaEngine`: todo lo anterior, la auditoría, las acciones solo humanas y los contratos para CORE. |

## 4. Seguridad

- **Permisos** (módulo `media`):

  | Acceso | Nivel |
  | --- | --- |
  | `GET /media/*` | READ |
  | `POST …/seo`, `…/audience`, `…/translation/check` | READ (no guardan nada) |
  | Procesar, narrar, renderizar, miniaturas, reutilizar, carrusel, sincronizar subtítulos, publicar | EXECUTE |
  | Ocultar un recurso | ADMIN, con confirmación escrita |
  | Resto | WRITE |

- **Acciones solo humanas:** declarar licencias o consentimientos, verificar hechos, registrar
  publicaciones y borrar ingresos. Los actores `core:`, `agent:`, `service:` o IA reciben 403.
- **Validador de ffmpeg y ffprobe** en la política de comandos (también para el terminal del
  usuario). Solo admite rutas **relativas** sin `..`. Rechaza:
  - URL y protocolos (`esquema://`, `pipe:`, `file:`, `data:`, `concat:`…);
  - el demuxer `concat`;
  - los filtros que leen archivos o cargan código (`movie`, `amovie`, `sendcmd`, `zmq`,
    `ladspa`, `lv2`, `frei0r`);
  - las opciones que leen o escriben fuera de control (`-filter_script`, `-/opción`, `-safe`,
    `-protocol_whitelist`, `-report`…).
  - Como consecuencia, ffmpeg solo ve la carpeta del proyecto, sin red.
- **Texto en pantalla:** siempre por `textfile=`. Ningún texto del usuario se interpreta como
  filtro.
- **Fuentes:** se copia un archivo de fuente a `derivados/_fuentes` y se usa con ruta
  relativa. Así el texto se dibuja igual en Linux, Windows y macOS.
- **Archivos:**
  - firma más ffprobe;
  - tamaño máximo por tipo;
  - nombres saneados;
  - originales en solo lectura;
  - se sirven con su tipo MIME y `nosniff`.
- **Límites:** cada proceso ffmpeg tiene tiempo, CPU, memoria y tamaño de archivo limitados. Un
  render admite hasta 2 h de CPU y 8 GB.
- **Auditoría:** subidas, importaciones, derivados, renders, narraciones, derechos, ocultaciones,
  publicaciones, rechazos, métricas e ingresos.

## 5. Real frente a pendiente

| Función | Hoy | Para activarla |
| --- | --- | --- |
| Edición y render de vídeo, audio, subtítulos y miniaturas | **Operativo** (ffmpeg) | ffmpeg en el equipo. Sin él, `/media/status` lo indica |
| Voz sintética en inglés | **Operativo** (flite) | ffmpeg con libflite |
| Voz en español y otras voces | Pendiente | Proveedor TTS (p. ej. ElevenLabs, OpenAI) con clave `STANLEY_*` y su adaptador |
| Transcripción automática | Pendiente | Whisper local o un proveedor STT |
| Imágenes y vídeo por IA | Pendiente | Proveedor, clave y adaptador |
| Publicación y estadísticas por API | Pendiente | OAuth y permisos de cada plataforma, y su adaptador |
| Redacción, traducción y búsqueda web con IA | Pendiente | Modelo de texto en el MODEL ROUTER |
| Tendencias y volúmenes de búsqueda | Pendiente | YouTube Data API o Google Trends |

## 6. Formatos admitidos

| Tipo | Formatos |
| --- | --- |
| Vídeo | MP4, MOV, WebM, MKV, AVI (hasta 2 GB) |
| Audio | WAV, MP3, M4A, OGG, FLAC |
| Imagen | PNG, JPEG, WebP, GIF (50 MB) |
| Subtítulos y texto | SRT, VTT, TXT, MD (5 MB) |
| Fuentes | TTF, OTF |

- **Subida por la interfaz:** limitada por `STANLEY_MAX_BODY_BYTES` (1 MB por defecto, 50 MB
  como máximo).
- **Archivos mayores:** se importan por **ruta** desde las carpetas autorizadas del ordenador.

## 7. Limitaciones conocidas

- La sincronización de subtítulos con la narración es una **estimación**: reparte el texto por
  su longitud entre los silencios reales. No es alineación fonética.
- El ritmo de locución de los guiones es una convención (palabras por minuto), corregida con la
  duración real tras narrar.
- En la línea de tiempo, el vídeo principal es secuencial (una pista), con superposiciones de
  imagen y texto encima. No hay *chroma key* ni animación por fotogramas clave.
- Las especificaciones de las plataformas y los requisitos de monetización **no se han
  verificado en línea en esta sesión**: las plataformas los cambian.
- En Windows, la CI instala el ffmpeg de Chocolatey. Si esa compilación no incluye libflite, la
  voz local no está disponible y su prueba se omite indicando el motivo.
