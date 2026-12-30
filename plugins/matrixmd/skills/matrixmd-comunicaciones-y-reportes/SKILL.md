---
name: matrixmd-comunicaciones-y-reportes
description: Gestiona campañas de marketing y comunicación clínica (biblioteca de imágenes IA, plantillas y envíos de correo electrónico, plantillas Meta de WhatsApp Business y lotes de envío), todos los reportes gerenciales/CRM/financieros/inventario (`report_read`) y la auditoría de actividad (`audit_log_read`) en MatrixMD. Úsalo para generar imágenes de campaña, crear o enviar correos/WhatsApp, segmentar cumpleaños o referidos, armar tableros ejecutivos y auditar quién modificó un registro. Use for campaign media/AI images, email templates, WhatsApp Meta templates and batch sends, executive/financial/CRM/inventory reports, and clinic audit logs. No lo uses para facturar órdenes (usa matrixmd-ventas-y-facturacion), enviar RIPS/cuentas EPS (usa matrixmd-rips-y-cobros-entidades) ni responder chats en vivo de Engage (interfaz web).
---

# Comunicaciones, Campañas, Reportes y Auditoría en MatrixMD

Guía operativa para campañas de correo electrónico y WhatsApp Business, generación de imágenes con IA, reportes gerenciales/CRM/financieros y trazabilidad en el log de auditoría de MatrixMD.

## Conexión MCP y arranque

- **Conector MCP incluido**: este plugin incluye el conector autenticado `matrixmd` preconfigurado para clínicas MatrixMD (sesión iniciada con la cuenta del usuario y alcance `mcp.tenant`).
- **Servidor sin estado**: toda herramienta de clínica exige `tenantslug` como primer argumento (obtenido de `tenant_list`). Cuota por tenant: 200 solicitudes/min y 2.000 solicitudes/día (`America/Bogota`).
- **Secuencia de arranque**:
  1. Llama `tenant_list` (y `whoami` si necesitas confirmar cuenta o alcances). Confirma la clínica si el usuario tiene más de una.
  2. Llama `permissions_list(tenantslug)` al iniciar un tablero de reportes o una campaña, o ante el primer `permission_denied`. Recuerda que tener `report_read` en `permissions_list` **no** garantiza acceso a los 11 reportes (cada reporte valida su propia pantalla).

## Flujo de negocio real

### 1. Biblioteca de imágenes de campaña (`campaign_media_read`, `campaign_media_write`)

1. Lista las imágenes existentes con `campaign_media_read` (paginado `limit` def 50/max 200, `offset`; o `mediaId` para una imagen) para reutilizar logos/piezas de marca antes de generar nuevas.
2. Genera imágenes con `campaign_media_write(action="generate", prompt, name?, aspectRatio?, quality?, format?, referenceMediaIds?)`:
   - `aspectRatio`: `landscape` (1536×1024, **recomendado** para banners de correo y encabezados de WhatsApp), `square` (1024×1024), `portrait` (1024×1536).
   - `referenceMediaIds`: hasta 4 UUIDs existentes para mantener identidad visual o logotipo.
   - **Presupuesto de IA**: la generación consume créditos de IA de la clínica. Si el saldo está agotado, devuelve un **error de límite de presupuesto de IA (402 `AiBudgetDenied`)** — indícale al administrador recargar o ajustar límites en la interfaz de Cuenta y Presupuesto IA de MatrixMD y reutiliza imágenes existentes de `campaign_media_read`.
3. Eliminar imágenes (`action="delete"`, `confirm: true`) exige permiso especial de eliminación en Eevee (`[mmd:eevee.delete]`).

### 2. Plantillas y campañas de correo electrónico (`email_template_read`, `email_template_write`)

1. Llama `email_template_read` sin `templateId` para listar plantillas y **verificar si el envío de correo está habilitado** en la clínica (o pasa `templateId` para leer el HTML completo).
2. Crea (`action="create"`) o actualiza (`action="update"`) con `name`, `category` (`marketing` para campañas/promos o `transactional` para avisos operativos/recordatorios), `subject`, `body` (HTML con variables `{{nombre}}` e `<img src="...">` usando la imagen pública devuelta por `campaign_media_read/write`) y `replyTo?`.
3. Envía con `email_template_write(action="send", templateId, recipients, bcc?, confirm: true)`:
   - Máximo **200 destinatarios** por llamada (`{ to, variables? }`) y hasta **20 `bcc`**. Se procesa concurrentemente (de a 6) vía correo saliente devolviendo resultado individual `{ to, ok, correlationId, error }`.

### 3. Plantillas Meta y envíos masivos de WhatsApp (`whatsapp_template_read`, `whatsapp_template_write`)

1. **Descubrir línea activa**: llama primero `whatsapp_template_read(action="lines")` para obtener `lineId` (y `accountId` si hay varias cuentas WABA). Sin una línea conectada y gestionable, el envío falla con `403`.
2. **Inspeccionar plantillas**: `whatsapp_template_read(action="list" | "get", lineId, name?, language?)` para revisar `status` en Meta (`APPROVED`, `PENDING`, `REJECTED`), componentes y la imagen de encabezado por defecto.
3. **Crear o editar plantilla (`action="create" | "edit"`)**:
   - `name`: solo minúsculas, dígitos y guion bajo (`^[a-z0-9_]+$`). `language`: por defecto `es_CO`. `category`: `MARKETING` | `UTILITY` | `AUTHENTICATION`.
   - `header`: `NONE`, `TEXT` (≤60 chars, máx. 1 variable `{{1}}` con `example` obligatorio) o `IMAGE` (**en `create` exige `headerMediaId`** obtenido de `campaign_media_read/write`; después puedes cambiar/asignar la imagen por defecto con `action="set_image"`, `templateId`, `mediaId`, `makeDefault`).
   - `body` (≤1024 chars): usa variables posicionales `{{1}}..{{n}}`. **Meta exige `bodyExamples` cubriendo hasta el índice más alto** — sin ejemplos válidos Meta rechaza la plantilla.
   - Opcional: `footer` (≤60 chars, sin variables) y hasta 10 `buttons` (`QUICK_REPLY`, `URL`, `PHONE_NUMBER`, `COPY_CODE`).
   - **Compuerta de aprobación Meta**: toda plantilla nueva queda en revisión (`PENDING`) y **no puede enviarse hasta estar `APPROVED`**.
4. **Enviar lote (`action="send"`, `confirm: true`) y monitorear**:
   - Hasta **500 destinatarios** por lote (`to` con indicativo de país, p. ej. `573001234567`; el servidor limpia `+\s()-`).
   - **Invariante de variables**: todos los destinatarios del lote deben aportar exactamente la misma cantidad de `parameters` no vacíos que exige la plantilla (de lo contrario devuelve `400`).
   - Usa `batchId` opcional para idempotencia y consulta el avance/entrega con `whatsapp_template_read(action="send_status", batchId)`.

### 4. Reportes gerenciales, financieros, inventario y CRM (`report_read`)

Todos los reportes son **paginados** (`limit` def 50/max 200; verifica siempre `hasMore`/`totalCount` y continúa con `offset=nextOffset` antes de calcular totales agregados!):
- **Financieros y ventas**: `sales`, `invoicing`, `treatments_payments`, `accounts_receivable`, `cost_effectiveness` (`startDate` + `endDate`), y `financial` (`date` de un día).
- **Inventario**: `stock` (sin fechas) y `stock_inout` (`startDate`, `endDate`, `orderItemTypeId` `3`+`productId` o `20`+`treatmentId`).
- **CRM y audiencias para campañas**:
  - `birthdays` (`birthDateStart`, `birthDateEnd` en `YYYY-MM-DD`; el servidor compara `MM-DD` — ideal para campañas de cumpleaños!).
  - `referrals` (opcional `contactWay`: `Flyer`, `Internet`, `Facebook`, `Instagram`, `Referido` — lista disponible en `catalog="contact_ways"` — y `searchValue`).
  - `coordinators` (`coordinatorUserId`: `-1` Todos por defecto, `0` Sin Asignar, o un `UserId` de `catalog="coordinator_users"`).

### 5. Auditoría forense y actividad (`audit_log_read`)

1. Llama `audit_log_read(meta=true)` primero para descubrir `types` (`LogTransactionTypeId`), `users` (`UserId`), política de retención y conteos `24h`/`7d`/`total`.
2. Consulta eventos con `source="legacy"` (por defecto — tabla `LogTransaction`: quién creó, editó, eliminó o cambió pacientes, citas, archivos, ventas, pagos, roles o parámetros) o `source="mcp"` (`DbMcpQueryHistory`, filtrable por `operation="read"|"write"`).
3. Filtra por `from`, `to`, `userId`, `typeId`, `primaryKey` (ej. `PatientId`, `AppointmentId`, `SaleOrderId`), `search`, `page` (base 1) y `pageSize` (1..100).

Para catálogos completos de parámetros, límites y permisos consulta:
- [Herramientas y permisos de comunicaciones y reportes](references/herramientas-y-permisos.md)
- [Reglas de campañas, 11 reportes, auditoría y límites UI](references/catalogo-plantillas-y-reportes.md)

## Manejo no bloqueante de permisos (RBAC en 2 capas)

El servidor MCP valida en Capa 1; **el servicio de campañas vuelve a validar en Capa 2** las eliminaciones con Screen 64 `[mmd:eevee.delete]`, y el backend clínico valida `audit_log_read` (`#!/ReportAudit` o `RoleId=1`). **Nunca reintentes una herramienta denegada.**

Rutas de degradación limpia:
- **Falta `[mmd:eevee.delete]` (`action="delete"` en media, correo o WhatsApp)**: muy común en `Médico`, `Asistente` y `Supervisor`, que sí tienen `Pacientes Ver/Editar` para crear y enviar. En lugar de borrar, **edita la plantilla en su lugar** (`update`/`edit`) o deja el borrador/imagen sin usar y entrega los IDs a un Administrador para limpieza.
- **Falta `Pacientes Editar` (S7 Op 2, p. ej. `Solo Lectura`)**: inspecciona plantillas/líneas/medios existentes con las herramientas `*_read` y redacta el HTML o el copy de WhatsApp (con `bodyExamples`) listo para que un editor lo guarde/envíe.
- **Falla uno o varios reportes de `report_read` en un tablero ejecutivo**: nunca abortes todo el tablero. Ejecuta los reportes sí permitidos, omite con transparencia las secciones denegadas indicando qué pantalla no está concedida, y aprovecha respaldos si el usuario los tiene (ej. `stock_read`/`product_read` en vez de `report="stock"`, `sale_order_read` en vez de `report="sales"`).
- **Falta `audit_log_read` (requiere Admin o `#!/ReportAudit / Ver`)**: explica la restricción y sugiere alternativas según el contexto (ej. `rips_correction_history` para cambios post-cierre RIPS, o revisar el estado actual del registro).

Al delegar pasos bloqueados, entrega siempre una **lista de delegación** con acción, IDs (`templateId`, `mediaId`, `batchId`, rango de fechas) y pantalla/operación requerida.

## Confirmación obligatoria

Antes de enviar mensajes a pacientes reales o eliminar recursos, muestra un resumen explícito (clínica, canal, plantilla/asunto, conteo real de destinatarios, muestra de variables e imagen) y exige confirmación del usuario:
- `email_template_write`: `action="send"` y `action="delete"` (`confirm: true`).
- `whatsapp_template_write`: `action="send"` y `action="delete"` (`confirm: true`).
- `campaign_media_write`: `action="delete"` (`confirm: true`).
- `campaign_media_write(action="generate")`: informa brevemente que consume presupuesto de IA de la clínica antes de generar varias variaciones.

## Límites de alcance (UI web — Engage, Integraciones, Presupuesto IA y Compliance)

Operaciones que **no** están en el conector MCP de clínica y se realizan en sus aplicaciones web:
- **Bandeja omnicanal y chats en vivo (MatrixMD Engage)**: responder hilos de WhatsApp/Instagram/Facebook/Livechat, consultar cuentas y carpetas de correo entrante, configurar respuestas automáticas del agente IA y rutinas programadas.
- **Conexiones de canales, redes sociales y WABA (Integraciones de MatrixMD)**: vincular nuevas líneas de WhatsApp Business, páginas de Facebook/Instagram, cuentas de X o llaves de proveedor IA (requiere permiso de integraciones de organización o administrador).
- **Presupuesto IA, límites por canal, recargas y autorecarga (Cuenta de MatrixMD)**: gestionar créditos de IA y topes mensuales cuando aparezca un error de límite de presupuesto de IA (`402 AiBudgetDenied`).
- **Certificados firmados de Cumplimiento (módulo web de Cumplimiento)**: emitir u obtener los 8 documentos legales/seguridad firmados con JWS/QR (vigencia 30 días, requieren sede principal con razón social y NIT) y sellos de exportación de datos.
