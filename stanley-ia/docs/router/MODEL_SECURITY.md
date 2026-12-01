# Seguridad del Model Router

| Control | Implementación |
|---|---|
| **Almacenamiento de claves** | Solo en variables de entorno o en `.env` (fuera de Git; recomendado 0600). La configuración guarda el **nombre** de la variable, nunca la clave. Guardar una configuración que contenga algo con forma de clave se **rechaza** |
| **Variables autorizadas** | Solo `STANLEY_*`. Una `OPENAI_API_KEY` o `ANTHROPIC_API_KEY` de otro programa **no se usa** sin que el usuario la asigne expresamente a STANLEY |
| **Protección en memoria** | La clase `Secret` muestra `Secret(***)` al imprimirse. La clave solo se revela al construir la cabecera de la petición |
| **Registros sin secretos** | Auditoría, consumo, salud, errores y API **nunca** incluyen claves ni el contenido de los mensajes. Los mensajes de error del proveedor se limpian: se eliminan las claves cargadas y los formatos conocidos (`sk-`, `gsk_`, `AIza`, `Bearer`…). Probado con un proveedor que repite la clave en su error |
| **Proveedores autorizados** | Un proveedor solo se usa si está **habilitado** y tiene clave (o es local). Todos vienen deshabilitados. No se admiten dos cuentas del mismo servicio |
| **URL seguras** | `https` obligatorio salvo para `localhost`. Sin credenciales ni parámetros en la URL |
| **Datos sensibles** | Un contexto marcado `sensitive`, o que contiene algo con forma de secreto, solo va a proveedores con `allow_sensitive: true` o locales. Los secretos reconocibles se **eliminan siempre** antes de enviar nada |
| **Peticiones malformadas** | Pydantic con `extra="forbid"`, tamaños máximos (`max_input_chars`, `max_tokens` ≤ 32 000), lista cerrada de tareas y estrategias. Respuesta del proveedor limitada a 8 MB |
| **Separación de permisos** | Los modelos **no invocan herramientas**: devuelven texto y CORE lo valida con su lista cerrada de intenciones. Ampliar el presupuesto es solo humano (una IA recibe 403) |
| **Archivos** | `router.json` y `router.db` con permisos 0600 y directorio 0700 (POSIX) |

## Pendiente (honesto)

- La «persona» que aprueba se identifica por un campo de la API local. Ligarlo a un usuario autenticado llegará con la interfaz y la autenticación.
- Las claves en `.env` están en texto plano en el disco del usuario. El almacén de credenciales del sistema (Windows Credential Manager mediante `keyring`) no se ha añadido para no introducir dependencias sin evaluarlas.
- La detección de secretos se basa en formatos conocidos. Un secreto sin formato reconocible solo se protege marcando el contexto como `sensitive`.
