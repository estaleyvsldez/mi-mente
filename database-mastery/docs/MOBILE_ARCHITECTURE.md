# MOBILE_ARCHITECTURE — Arquitectura móvil para iPhone

## 1. Objetivos y restricciones

- iPhone primero (iPhone SE de 4,7" hasta Pro Max); iPad compatible en modo adaptativo después.
- iOS mínimo: las dos últimas versiones mayores en el momento del lanzamiento.
- Rendimiento: arranque en frío < 2 s en iPhone de 3 generaciones atrás; 60 fps (120 en ProMotion) en navegación y diagramas.
- Sin servidor de BD en el dispositivo; solo SQLite real (y DuckDB/PGlite si superan el spike, [D-07]).
- Publicable en App Store: cumplir directrices (Sign in with Apple, borrado de cuenta, IAP, privacidad, sin descarga de código ejecutable que cambie la funcionalidad).

## 2. Stack

| Necesidad | Elección | Justificación |
|---|---|---|
| Framework | React Native (Nueva Arquitectura: Fabric + TurboModules) + Expo SDK estable + Expo Router | Brief; rutas tipadas, deep links |
| Lenguaje | TypeScript `strict` | Brief |
| Estado de servidor | TanStack Query (persistido) | Caché, reintentos, offline |
| Estado local/UI | Zustand | Simple y rápido |
| Almacenamiento KV | react-native-mmkv | Preferencias, borradores del editor (autoguardado cada pocos segundos) |
| BD local | expo-sqlite + Drizzle ORM | Bundle offline, cola de eventos, **y** motor de ejercicios SQLite |
| Secretos | expo-secure-store (Keychain) | Refresh token, claves de dispositivo |
| Editor SQL | CodeMirror 6 en `react-native-webview` con puente tipado | Resaltado, autocompletado, multicursor; los editores nativos RN no ofrecen esto con rendimiento |
| Terminal | xterm.js en WebView + WebSocket | Emulación VT completa |
| Gráficas | Victory Native (Skia) / React Native Skia | Métricas en tiempo real fluidas |
| Diagramas ER/planes | React Native Skia + Gesture Handler + Reanimated + ELK.js | Lienzo con zoom/pan/arrastre a 60–120 fps |
| Tablas de resultados | Grid virtualizado propio sobre FlashList (2D) | Miles de filas, cabeceras y columnas fijas |
| Listas | FlashList | Rendimiento |
| Animación | Reanimated | Hilo UI |
| Háptica | expo-haptics | Feedback sutil, profesional |
| Notificaciones | expo-notifications (APNs) | Repasos, incidentes on-call simulados |
| Atestación | App Attest (módulo nativo) | Antiabuso de labs |
| Pagos | StoreKit 2 (vía RevenueCat o módulo propio) [D-09] | IAP |
| Observabilidad | Sentry RN + OpenTelemetry ligero | Errores y rendimiento |
| Tests | Jest + React Native Testing Library; Maestro E2E | |

## 3. Estructura del proyecto

```
apps/mobile/
  app/                         # Expo Router (rutas = ficheros)
    (auth)/sign-in.tsx
    (tabs)/_layout.tsx
    (tabs)/hq/index.tsx        # Dashboard "Centro de mando"
    (tabs)/missions/…          # Misiones e incidentes
    (tabs)/learn/…             # Mapa de carrera y módulos
    (tabs)/labs/…              # Labs activos y proyectos
    (tabs)/profile/…           # Perfil, competencias, ajustes
    lab/[sessionId]/           # Workspace de laboratorio (modal a pantalla completa)
      sql.tsx  terminal.tsx  explorer.tsx  diagram.tsx  metrics.tsx  logs.tsx
  src/
    features/<dominio>/        # componentes, hooks, lógica por dominio
    ui/                        # design system (tokens, primitivas)
    editor/                    # bridge CodeMirror (web bundle compilado + API RN)
    terminal/                  # bridge xterm.js
    data/                      # cliente API generado, Drizzle schema local, sync engine
    offline/                   # gestor de bundles y motor SQLite de ejercicios
```

Los bundles web de CodeMirror y xterm.js se compilan en build y se incluyen como assets locales (no se cargan desde Internet) — cumple la directriz de no descargar código ejecutable y funciona offline.

## 4. Editor SQL móvil

- **Barra de accesorios de teclado** (`InputAccessoryView`) con símbolos de programación: `( ) , ; ' " * = < > _ . :: %` y teclas de navegación (← → inicio/fin, tab, deshacer/rehacer).
- **Teclado de programación personalizado** (panel alternativo deslizable) con paletas: palabras clave contextuales (`SELECT`, `JOIN … ON`, `GROUP BY`…), tablas/columnas del esquema actual, funciones, snippets. Inserción con un toque; mantener pulsado = documentación rápida.
- Autocompletado por esquema real (introspección del lab), con fuzzy matching.
- Formateo automático (pg-formatter/sql-formatter en el WebView), ejecución de la sentencia bajo el cursor o selección.
- Gestos: deslizar con dos dedos para mover cursor; pellizco para tamaño de fuente.
- Errores reales del motor subrayados en la posición indicada (`position` del error PostgreSQL).
- Historial de ejecuciones por sesión y borradores autoguardados (MMKV + sync).

## 5. Resultados y planes
- Grid con columnas redimensionables, cabecera fija, primera columna fija opcional, celda → hoja inferior con valor completo (JSON formateado, texto largo).
- Vista "tarjeta" por fila en vertical para tablas anchas.
- Plan de ejecución: árbol interactivo (nodos coloreados por coste/tiempo real), con modo comparación antes/después.

## 6. Sincronización y offline

- **Fuente de verdad:** servidor. El cliente mantiene una **cola append-only de eventos** (`client_events`) en SQLite con UUIDv7 como clave de idempotencia.
- Eventos: borradores, intentos offline, uso de pistas, lecturas de lecciones, respuestas de repaso.
- Sin conflictos por diseño: los eventos se agregan, no se sobrescriben; el estado de dominio se recalcula en servidor y se descarga.
- Evidencias offline = **provisionales** hasta que el servidor reejecuta la solución (ver ARCHITECTURE §5.3).
- Bundles offline por módulo con manifiesto firmado y verificación de integridad; descarga en segundo plano (Background Fetch / BGTaskScheduler vía Expo).
- Labs remotos requieren conexión; si la conexión cae, el workspace muestra estado real ("desconectado") y reconecta conservando la sesión del lab (el sandbox sigue vivo hasta el TTL).

## 7. Seguridad en el cliente (OWASP MASVS)
- Tokens en Keychain (`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`), access token solo en memoria.
- ATS estricto (solo TLS 1.2+/1.3); pinning de clave pública opcional para la API [D-10].
- WebViews de editor/terminal: sin navegación, `originWhitelist` mínimo, sin JS remoto, puente con mensajes validados por esquema.
- Ningún secreto de backend embebido en la app. Nunca credenciales de BD de labs en el dispositivo (solo tokens de lab efímeros y acotados).
- Ofuscación no se considera control de seguridad; la seguridad está en servidor.

## 8. Accesibilidad e internacionalización
- Dynamic Type, VoiceOver (los diagramas tienen representación alternativa en lista/tabla), contraste AA, reducción de movimiento.
- i18n con ICU MessageFormat; español primero.

## 9. Publicación
- EAS Build → TestFlight (beta cerrada) → App Store. Privacy Manifest y etiquetas de privacidad completas; borrado de cuenta en la app; Sign in with Apple; IAP para contenido digital.
- Actualizaciones OTA (EAS Update) solo para correcciones y contenido compatible, nunca para cambiar la naturaleza de la app.
