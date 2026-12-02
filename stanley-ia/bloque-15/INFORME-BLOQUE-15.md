# Informe final — Bloque 15: STANLEY MEDIA

Fecha: 2026-12-02 · Versión: 0.14.0 · Rama: `claude/stanley-ia-diagnostico-arquitectura-hxb7ms`

> **Resumen honesto.**
> - **Lo que es real:** STANLEY MEDIA produce de verdad en este equipo con **ffmpeg**:
>   - edición de vídeo no destructiva con transiciones, textos, logotipos y música con licencia;
>   - audio, subtítulos sincronizados con la narración y miniaturas;
>   - reutilización en clips verticales y carruseles.
> - **Voz local:** flite, **solo voces en inglés**.
> - **No hay ningún proveedor externo conectado:**
>   - ni imágenes ni vídeo generados por IA;
>   - ni voz en español ni transcripción;
>   - ni publicación ni estadísticas por API en redes;
>   - ni modelo de texto para redactar o traducir.
>   Esas funciones existen como contratos y están declaradas **pendientes**: no se simulan.
>   **No se ha publicado nada.**

## 1. Arquitectura implementada

`stanley.media` (22 módulos, unas 6 800 líneas), orquestado por `MediaEngine`, con el
procesamiento en `Studio`.

**Integración con lo que ya existía (sin reconstruirlo):**
- **COMPUTER ENGINE:** cada orden de ffmpeg/ffprobe es una tarea `terminal.run`, con política,
  sandbox (sin red ni secretos, con límites) y registro. La carpeta de cada proyecto es
  `workspace/media/<proyecto>`.
- **SECURITY ENGINE:**
  - módulo de permisos `media`;
  - validador de ffmpeg en la política de comandos;
  - actores de `kernel.actors` (acciones solo humanas);
  - auditoría.
- **MEMORY:** un proyecto de memoria por proyecto multimedia; el contexto se recupera antes de
  producir.
- **MODEL ROUTER:** se consulta su estado real. Hoy hay 0 modelos, así que los guiones se hacen
  por plantilla y la traducción es manual.
- **CORE:** la herramienta `media.request` (contrato aditivo `MediaStudio`), que responde con el
  estado real del estudio. «Sube un vídeo a TikTok» sigue siendo una **acción sensible** que pide
  aclaración.

**Base de datos:** migración aditiva `0008_media` (16 tablas).

**Puntos de entrada:**
- API `/api/v1/media` (64 endpoints);
- interfaz `/media` (12 secciones), integrada en la interfaz existente.

Diagrama y detalle: [docs/media/MEDIA_ENGINE.md](../docs/media/MEDIA_ENGINE.md).

## 2. Componentes creados

| Área pedida | Componente |
| --- | --- |
| Content Planner | `planner.py`: proyectos, campañas, piezas con los 10 estados, historial y calendario según la frecuencia |
| Research Engine | `research.py`: fuentes, hechos, opiniones e hipótesis, verificación humana, informes, preguntas del público y competidores |
| Script Engine | `scripts.py`: 10 formatos y 7 tonos; hook, intro, desarrollo, transiciones, conclusión y CTA |
| Image Engine | Composición de miniaturas e imágenes (`ops.thumbnail`). La generación por IA es el contrato `ImageProvider` (pendiente) |
| Video Engine / Video Editor | `ops.py` y `timeline.py`: corte, unión, reencuadre, resolución, velocidad, transiciones, textos, imágenes, música autorizada, audio sincronizado, subtítulos y exportación. Línea de tiempo versionada con vista previa |
| Audio / Voice & Narration | `ops.py` y `studio.narrate`: TTS local, normalización EBU R128, limpieza, conversión, recorte, silencios, velocidad y tono, pausas y ritmo calibrado. STT pendiente |
| Subtitle Engine | `subtitles.py`: SRT y VTT, sincronización con la narración, corrección por versiones, legibilidad, subtítulos integrados y traducción manual |
| Thumbnail Engine | Variantes, texto, proporciones y comprobación de contraste y legibilidad |
| Repurposing | `repurpose.py`: Shorts, TikTok y Reels con hook, subtítulos y CTA; carruseles; textos por plataforma |
| Social Media | `social.py`: paquetes, comprobaciones y carpeta exportada. Publicación por API pendiente (contrato `SocialPublisher`) |
| SEO & Discovery | `seo.py` y `platforms.py`: comprobaciones medibles con su base |
| Content Analytics | `analytics.py`: exportaciones de YouTube Studio y análisis con evidencia |
| Monetization | `monetization.py`: ingresos y gastos por divisa, fuentes de ingresos y requisitos |
| Brand Identity | `brand.py`: paleta (contraste WCAG), tipografías (instaladas o no), estilo y voz |
| Multilingual | `multilang.py` y `language_version`: versiones por idioma, adaptación cultural, glosario y legibilidad |
| Asset Manager | `assets.py` y `formats.py`: búsqueda, etiquetas, metadatos, historial, versiones, relaciones y originales intactos |
| Media Memory | `memory.py` |
| Model Router / Computer | `providers.py` (estado real) y `runner.py` |

## 3. Archivos creados y modificados

**Nuevos:**
- **Paquete:** `src/stanley/media/` (22 módulos).
- **API e interfaz:** `backend/api/routers/media.py` y `backend/ui/media.{html,css,js}`.
- **Migración:** `migrations/versions/0008_media.py`.
- **Pruebas:**
  - `tests/media/test_rules.py` (27);
  - `tests/media/test_processing.py` (7, con ffmpeg real);
  - `tests/backend/test_media_api.py` (10).
- **Documentación y demostración:**
  - `docs/media/MEDIA_ENGINE.md`;
  - `bloque-15/` (`PLAN-BLOQUE-15.md`, `demo15.py`, `demo-resultados.json`, 15 capturas y este informe).

**Modificados (de forma aditiva):**
- **Modelos:** `backend/db/models.py` (16 modelos `Media*`).
- **Política de comandos:** `security/commands.py` (validador `ffmpeg_violation`).
- **Permisos:** `security/permissions.py` (módulo `media` y reglas).
- **COMPUTER ENGINE:** `computer/actions.py` (`terminal.run` con límites opcionales `cpu_s`,
  `memory_mb`, `file_mb` y máximos).
- **Aplicación:**
  - `backend/api/app.py` (registro);
  - `backend/api/ui.py` y `middleware.py` (página `/media`);
  - el enlace «Media» en las 6 páginas existentes.
- **Contratos y CORE:** `contracts/__init__.py` (`MediaStudio`) y `core/modules.py`,
  `builtin_tools.py`, `planner.py` e `intent.py` (`media.request`).
- **Pruebas existentes adaptadas:**
  - `test_core_api.py` y `test_tools_planner.py`: `media` disponible; el ejemplo de módulo sin
    implementar pasa a ser `brain_lab`;
  - `test_system.py` y `test_cli_backend.py`: cabeza `0008_media`.
- **CI:** `.github/workflows/stanley-ci.yml` instala ffmpeg en Ubuntu y Windows.
- **Documentación:** README, ARCHITECTURE, API_DOCUMENTATION (§16), DATABASE,
  SECURITY_ENGINE y CHANGELOG.
- **Versión:** 0.14.0.

## 4. Tecnologías utilizadas

- **Lenguaje:** Python 3.12/3.13 con la biblioteca estándar. **Sin dependencias nuevas.**
- **Backend:** FastAPI, SQLAlchemy 2, Alembic y SQLite.
- **Herramientas externas detectadas en tiempo de ejecución:**
  - **ffmpeg y ffprobe:** filtros `xfade`, `acrossfade`, `drawtext` (freetype), `subtitles`
    (libass), `loudnorm`, `afftdn`, `silencedetect`, `atempo`, `flite`, `overlay`,
    `boxblur`…;
  - **códecs:** H.264, AAC, MP3, Opus, VP9, PNG, JPEG y WebP;
  - **fontconfig:** para localizar fuentes.
- **Interfaz:** HTML, CSS y JavaScript sin librerías.

## 5. Proveedores integrados

| Proveedor | Estado |
| --- | --- |
| **ffmpeg (local)** | **Operativo**, comprobado en Linux (6.1) y en Windows (9.1, Chocolatey, en la CI) |
| **flite (local, dentro de ffmpeg)** | **Operativo en Linux:** 5 voces en inglés. La compilación de Windows de la CI no lo incluye, y `/media/status` lo indica |
| OpenAI Images, Stability (imagen) | Pendiente: sin adaptador ni clave |
| ElevenLabs, OpenAI TTS (voz) | Pendiente: sin adaptador ni clave. No se ofrece clonación de voz |
| Whisper local, OpenAI STT (transcripción) | Pendiente |
| Runway, Luma (vídeo por IA) | Pendiente |
| YouTube, TikTok, Instagram, Facebook, X | Pendiente: sin adaptador ni OAuth. Hay paquete exportado para publicar a mano |
| Modelo de texto (MODEL ROUTER) | 0 conectados |

## 6. Funcionalidades operativas

Todas están comprobadas en el **navegador real** (`demo15.py`: servidor y Chromium reales, 15
capturas) y con pruebas automáticas. El material de la demostración son patrones de prueba de
ffmpeg, y las métricas e ingresos son datos de PRUEBA etiquetados.

- **Dashboard:** capacidades reales (10 de 10 en este equipo) y proveedores pendientes. Se crean
  el proyecto y la marca (contraste 17,75:1, AAA).
- **Planner:** pieza programada con su paso de estado. `published` sin evidencia → 409.
- **Research:**
  - fuente oficial registrada, con un hecho que exige fuente y que se verifica;
  - informe con su hueco («una sola fuente»);
  - preguntas reales del público.
- **Asset Manager:**
  - 3 recursos subidos y validados con ffprobe;
  - importar `/etc/passwd` por ruta → **403**;
  - originales en solo lectura (`0444`).
- **Script Editor:** guion de 9 secciones con **hook de dato verificado citando su fuente**;
  estimado 39,3 s.
- **Audio Studio:** narración local de 46,2 s (estimado 39,3 s); ritmo calibrado a 127
  palabras/min.
- **Subtitle Editor:** 16 subtítulos sincronizados con 8 silencios reales; 4 avisos de lectura
  rápida.
- **Image Studio:** 3 variantes de miniatura con su contraste.
- **Video Studio:**
  - línea de tiempo con 2 clips, `fade`, imagen con `dissolve`, logotipo, título, narración,
    música con licencia y subtítulos integrados;
  - vista previa y render de **46,5 s** (1280×720, H.264 y AAC; los 3 fotogramas comprobados);
  - reutilización en un Short vertical.
- **Social Media:** paquete con comprobaciones y carpeta exportada. «Publicar por API» → 409
  con su motivo. **No se registró ninguna publicación.**
- **Analytics:** exportación CSV de PRUEBA importada (fila «Total» excluida). Recomendaciones
  con su evidencia (CTR 2,3 % frente a una mediana del 6,0 %).
- **Monetization:** ingresos y gastos de PRUEBA y progreso hacia los requisitos de YouTube
  (marcados «no verificado en línea»).
- **Seguridad y CORE:**
  - rol lector: consulta (200), pero no procesa (403) ni oculta (403);
  - CORE «Quiero crear un canal de YouTube…» → `media.request`, con el estado real;
  - 17 trabajos de ffmpeg, todos completados.

## 7. Pruebas ejecutadas

| Conjunto | Resultado |
| --- | --- |
| Pruebas de MEDIA | **44** (27 de reglas + 7 con ffmpeg real + 10 de integración por la API), todas superadas en local |
| Suite completa en local | **810 superadas** (ejecución final, con las correcciones de §9) |
| Cobertura total (local) | **88,09 %** (mínimo 85 %) |
| ruff, formato, mypy estricto (Linux y `--platform win32`), pre-commit en todos los archivos | Sin errores |
| Prueba de regresión del límite de memoria | Comprueba el tope de hilos de cada decodificador, del grafo y del codificador (**falla si se quita el tope**, comprobado) y renderiza 6 entradas dentro del límite real de los trabajos pesados (`HEAVY_LIMITS`, 4 GB) |
| Demostración en el navegador | 15 capturas. Única entrada en la consola: el 409 esperado de «Publicar por API» |
| CI (Ubuntu y Windows × Python 3.12/3.13) | Ver §12 |

## 8. Resultados

- **Duraciones exactas del render:**
  - 3 + 4 − 0,5 + 2 = 8,5 s (prueba);
  - 10 + 10 − 0,5 + 28 − 1 = 46,5 s (demostración);
  - 6 s en un clip vertical de 1080×1920.
- **Seguridad de ffmpeg:** 14 vectores de ataque bloqueados por la política: URL, `srt://`,
  rutas absolutas y de Windows, `..`, `subtitles=/etc/passwd`, `movie`, `lavfi movie`, demuxer
  `concat`, `pipe:`, `file:`, `-filter_complex_script`, `-/vf` y `asendcmd`. Los usos legítimos
  se permiten.
- **Calidad medida:**
  - el contraste WCAG coincide con la referencia (#777 sobre blanco = 4,48:1);
  - los silencios se detectan con ±0,1 s;
  - la voz ×2 dura la mitad (±10 %).

## 9. Errores encontrados y corregidos

Cada error se corrigió en su causa, y los de comportamiento tienen su prueba.

1. **Renders sin memoria (sandbox):**
   - **dónde:** primero en la demostración, luego en la CI de Ubuntu;
   - **causa:** con 6 entradas, ffmpeg reservaba más de 1 GB (`RLIMIT_DATA`) con solo 413 MB
     en uso, porque reserva búferes por hilo y por decodificador;
   - **corrección:** hilos limitados (2 por decodificador y en el grafo, 4 en el codificador) y
     4 GB de margen para los trabajos pesados;
   - **prueba:** de regresión, con el límite real.
   - **Segunda corrección (de la propia prueba):**
     - la primera versión de la prueba fijaba un presupuesto de 1 GB, elegido por mí;
     - en este equipo el render necesita unos 750 MB (medido: pasa con 800 MB y falla con 700);
     - en el ejecutor Ubuntu de la CI, con el mismo número de núcleos, libx264 superaba 1 GB y
       fallaba al reservar memoria. Los renders reales del estudio sí pasaban allí;
     - **corrección:** la prueba comprueba ahora el contrato real, que es el límite que el
       estudio da a los trabajos pesados (constante `HEAVY_LIMITS`, compartida con el código), y
       verifica de forma estructural el tope de hilos;
     - **conclusión:** la memoria que reserva ffmpeg depende de la máquina, y no fijo un umbral
       menor que no pueda garantizar.
2. **Política de ffmpeg:** «s.srt:force_style» se tomaba por el protocolo `srt:`. Ahora los
   protocolos de red se reconocen por `esquema://`.
3. **Política de ffmpeg:** una entrada llamada `movie.mp4` se rechazaba como el filtro `movie`.
4. **Formatos:** un SVG o un PDF con extensión de texto se aceptaba como texto.
5. **Biblioteca:** los nombres con espacios complicaban los filtros de ffmpeg.
6. **SEO:** un capítulo posterior al final del vídeo se informaba como «corto».
7. **Memoria:** el parámetro `content` del recuerdo chocaba con la referencia del mismo nombre.
8. **Interfaz:**
   - no se podía elegir el hecho verificado para el hook;
   - el título se pasaba a minúsculas en el hook;
   - el editor JSON salía estrecho;
   - la columna de texto de los subtítulos salía estrecha (corregida después de las capturas).
9. **Portabilidad:**
   - **problema:** el texto y los subtítulos dependían de fontconfig, que Windows no trae, y la
     política no admite rutas absolutas (con razón);
   - **corrección:** se copia una fuente real al proyecto y se usa con ruta relativa;
   - **resultado:** validado en la CI de Windows.

10. **Errores intermitentes de bloques anteriores, detectados por la CI de este bloque:**
    - **qué pasó:** en la ejecución `46814444879` fallaron dos pruebas que no tocan MEDIA, cada una en un solo ejecutor. No eran «inestabilidad» de las pruebas, sino errores reales con su causa;
    - **COMPUTER ENGINE (Bloque 11):**
      - **causa:** `get` leía el estado y después si la tarea seguía en ejecución. Si el hilo terminaba entre ambas lecturas, `wait` devolvía «running» sin ejecución en curso;
      - **corrección:** se lee primero «running»;
      - **prueba:** determinista; reproduce exactamente el síntoma de la CI sin la corrección;
    - **MEMORY (Bloque 6):**
      - **causa:** un hash de commit corto con una racha de cifras se tomaba por un teléfono, y la memoria «progreso» de DEV quedaba oculta como sensible. Medido: 1,6 % de hashes aleatorios;
      - **corrección:** las palabras hexadecimales con alguna letra son identificadores, y DEV guarda el hash completo;
      - **prueba:** falla sin la corrección; los teléfonos, DNI y correos se siguen detectando.

## 10. Errores pendientes

- **Sin errores conocidos sin resolver.**
- **Observación (Bloque 12):** sigue abierta la observación del informe del Bloque 14 sobre
  `missions:<x>` en `kernel.actors` (no explotable; solo atribución).

## 11. Limitaciones

- **Proveedores:** todo lo que depende de proveedores externos está pendiente (ver §5).
- **Voz:** flite solo habla inglés. Un guion en español se rechaza salvo una confirmación
  expresa de que es una prueba.
- **Subtítulos:** la sincronización es una **estimación** (texto repartido entre los silencios
  reales), no una alineación fonética. No hay transcripción.
- **Editor de vídeo:** una pista principal secuencial con superposiciones. No hay *chroma key*,
  fotogramas clave ni varias pistas de vídeo simultáneas.
- **Datos de las plataformas:** las especificaciones y los requisitos de monetización no se han
  verificado en línea en esta sesión.
- **Subida desde la interfaz:** limitada por `STANLEY_MAX_BODY_BYTES` (1 MB por defecto). Los
  archivos grandes se importan por ruta autorizada.
- **Proceso de render:** los renders son síncronos (la petición espera a que termine). Los
  límites del sandbox: 1 h y 4 GB.
- **CI de Windows:** el ffmpeg de Chocolatey no incluye flite, así que esas 2 pruebas se omiten
  allí con su motivo.

## 12. Estado del build

- **Local:** suite, lint, tipos (Linux y win32) y pre-commit en verde.
- **CI del commit `ca901a4`:**
  - Windows 3.12 y 3.13: correctos (792 superadas, 9 omitidas con su motivo);
  - security y setup: correctos;
  - **Ubuntu 3.12 y 3.13: fallaron** por el error 1 de §9 (sin memoria en el render del clip
    vertical);
  - el error se corrigió en `4ab5596`.
- **CI del commit `4ab5596`:**
  - los renders reales pasaron;
  - falló la prueba de regresión, que usaba un presupuesto de 1 GB elegido por mí (ver §9.1).
- **CI del commit `1603d22`:**
  - MEDIA en verde en los 4 ejecutores;
  - fallaron 2 pruebas de bloques anteriores, una en cada ejecutor. Son errores reales,
    corregidos en `78ac806` y `46065d9` (ver §9.10).
- **CI final, commit `fe398a6` (ejecución `46817943253`): 7/7 trabajos correctos.**

| Trabajo | Resultado |
| --- | --- |
| quality · ubuntu · 3.12 | 806 superadas, 4 omitidas · cobertura 88 % |
| quality · ubuntu · 3.13 | 806 superadas, 4 omitidas · cobertura 88 % |
| quality · windows · 3.12 | 800 superadas, 10 omitidas (con su motivo, p. ej. sin flite) · 88 % |
| quality · windows · 3.13 | 800 superadas, 10 omitidas · 88 % |
| security · setup (ubuntu y windows) | correctos |

## 13. Compatibilidad con los Bloques 1–14

- **Cambios aditivos:**
  - migración `0008_media` (upgrade → downgrade → upgrade, sin diferencias con los modelos);
  - contrato `MediaStudio`, módulo de permisos `media`, rutas y página nuevas.
- **Cambios fuera de MEDIA:**
  - **política de comandos:** reglas nuevas solo para `ffmpeg` y `ffprobe`, que antes no estaban
    permitidos;
  - **`terminal.run`:** campos opcionales; sin indicarlos, los límites de siempre;
  - **CORE:** `media.request` pasa de «no implementado» a responder con el estado real.
- **Suite anterior:** pasa completa. Solo se adaptaron las pruebas que reflejaban que `media`
  no existía.
- **Sin dependencias nuevas de Python.** ffmpeg es opcional: sin él, MEDIA funciona salvo el
  procesamiento, y lo indica.
