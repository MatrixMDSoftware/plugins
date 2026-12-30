# Herramientas y Permisos — RIPS y Cobros a Entidades

Todas las herramientas de clínica requieren `tenantslug` como primer argumento (desde `tenant_list`), salvo `whoami` y `tenant_list`. Todas las herramientas RIPS-Cloud/Cobros de escritura requieren `confirm: true`. Especificar un `officeId` distinto a la sede de sesión exige `S29 Op 20` (`Ver todas las oficinas`) o rol `1 Administrador`.

## Inventario exacto de herramientas MCP (34 herramientas)

### A. Identidad, sedes y RIPS legado (6 herramientas)

| Herramienta | R/W | Parámetros clave | Capa 1 (MCP) + Capa 2 (backend clínico) | Respaldo no bloqueante |
| :--- | :---: | :--- | :--- | :--- |
| `whoami` | R | Ninguno. | Sesión autenticada (`mcp.tenant`). | Siempre disponible. |
| `tenant_list` | R | Ninguno. | Sesión autenticada (`mcp.tenant`). | Siempre disponible. |
| `permissions_list` | R | `tenantslug`. | Membresía en `tenantslug`. | Consultar al inicio o tras `permission_denied`. |
| `office_read` | R | `tenantslug`. Lista sedes permitidas para RIPS. | `S29 Reportes RIPS : O1 Ver` (+ `S29 O20` para todas las sedes + `(Todas)`). | Si falta `O20`, trabaja con la sede de sesión devuelta. |
| `rips_read` | R | Exactamente uno de: `catalog="report_types"`, `submissions=true` (limit 20/100), `submissionId`, o `month` (`MM/yyyy`) + `reportCodes` (`AC`/`AP`) + `officeId?`. | `S29 O1 Ver` (+ `S29 O20` para otra sede). | Con RipsCloud activo, `submissions=true` delega a envíos de RipsCloud. |
| `rips_write` | W | `month` (`MM/yyyy`), `reportCodes` (`AC`/`AP`), `officeId?`, `confirm: true`. Genera `RIPS_YYYY-MM.json`. | `S29 O1 Ver` (+ `S29 O20` para otra sede). | Previsualiza primero con `rips_read(month, reportCodes)`. |

### B. Bandeja RipsCloud, validación, lotes, envíos, correcciones y catálogos SISPRO (18 herramientas)

| Herramienta | R/W | Parámetros clave y límites | Capa 1 (MCP) + Capa 2 (backend clínico) | Respaldo no bloqueante |
| :--- | :---: | :--- | :--- | :--- |
| `rips_pending_list` | R | `state?` (9 estados; por defecto los 5 accionables), `startDate?`, `endDate?`, `epsId?`, `medicId?`, `officeId?`, `limit` def 50/max 200, `offset`. | `S29 O1 Ver` (+ `S29 O20` para otra sede). | Omite `officeId` si falta `O20`. |
| `rips_service_get` | R | `appointmentId`. Estado RipsCloud (`cita:<id>:1`), CUV, envío, cuenta, problemas IHCE y RIPS, facturación. | `S29 O1 Ver`. | Base principal de diagnóstico sin escrituras. |
| `rips_validate` | R | `appointmentId`. Ejecuta validación pre-cierre (IHCE + RIPS) sin cerrar la cita. | `S29 O1 Ver`. | Úsalo siempre antes de instruir el cierre clínico o crear lotes. |
| `rips_lote_preview` | R | `route?` (`P` default \| `S`), `saleOrderId?`, `appointmentIds?` (≤500), `startDate?`, `endDate?`, `officeId?`. | `S29 O1 Ver`. | Úsalo para detectar exclusiones y errores incluso sin permiso `send`. |
| `rips_lote_create` | W | Mismos params de `rips_lote_preview` + `dispatch?`, `confirm: true`. | Capa 1: `S29 O1`. Capa 2: marcador **`send`** («Enviar RIPS» en S29, `#!/RipsTray` o `#!/RipsEnvios`). | Si falta `send`, entrega la salida de `rips_lote_preview` al responsable RIPS. |
| `rips_envio_send` | W | `envioId`, `officeId?`, `confirm: true`. Envía borrador o rechazado al Ministerio. | Capa 1: `S29 O1`. Capa 2: marcador **`send`**. | **Nunca** usar sobre intentos `Unknown`; delegar si falta `send`. |
| `rips_sin_factura_send` | W | `startDate`, `endDate`, `officeId?`, `confirm: true`. Solo profesional independiente (`PIN`/`PINx`/`PIE`). | Capa 1: `S29 O1`. Capa 2: marcador **`send`**. | Bloqueado en IPS (`RE`, error `TOT006`). |
| `rips_envio_list` | R | `startDate?`, `endDate?`, `status?`, `notAccepted?`, `officeId?`. Incluye lotes aún en cola. | `S29 O1 Ver`. | Disponible para monitoreo de estados y CUV. |
| `rips_envio_get` | R | `envioId`, `officeId?`. Detalle de intentos, respuestas del Ministerio, correcciones y servicios. | `S29 O1 Ver`. | Úsalo para extraer `attemptId` y códigos de rechazo exactos. |
| `rips_envio_replace` | W | `envioId`, `officeId?`, `confirm: true`. Reemplaza un RS (`rips_sin_factura`) ya aceptado. | Capa 1: `S29 O1`. Capa 2: marcador **`send`**. | Delegar si falta `send`. |
| `rips_no_reportable_mark` | W | `appointmentIds` (1..500), `motivo?` (def `ips_sin_factura`), `reason?`, `confirm: true`. | Capa 1 y 2: **`[mmd:rips.exclude]`** (`rips_exclude`, «Marcar No Reportable» en S29 o `#!/RipsTray`). | Sin permiso, entrega la lista de `appointmentIds` con `SinFacturaIps` al administrador. |
| `rips_envio_reconcile` | W | `envioId`, `attemptId`, `cuv`, `officeId?`, `confirm: true`. Resuelve intento incierto (`Unknown`). | Capa 1: `S29 O1`. Capa 2: marcador **`reconcile`** («Conciliar envíos RIPS» en S29 o `#!/RipsEnvios`). | Si falta `reconcile`, entrega `envioId`, `attemptId` y `cuv` verificados para conciliación. |
| `rips_correction_apply` | W | `appointmentId`, `field`, `entity?` (`appointment\|patient\|billing\|diagnosis\|recaudo`), `value`, `reason` (≥5 chars), `rejectionEnvioId?`, `rejectionAttemptId?`, `rejectionCode?`, `confirm: true`. | Capa 1: `S29 O1`. Capa 2: marcador **`correct`** («Corregir datos RIPS» en S29 o `#!/RipsTray`); fecha/hora exige además S16 `Corregir fecha y hora de la atención`. | Si falta `correct`, entrega la tabla de campos a corregir y en qué pantalla. |
| `rips_correction_history` | R | Al menos uno de `appointmentId`, `patientId`, `envioId`; `limit` def 50/max 200, `offset`. | `S29 O1 Ver`. | Audita quién y por qué modificó campos tras el cierre. |
| `rips_link_status` | R | `tenantslug`. Estado del vínculo RipsCloud por sede y cola outbox. | Capa 1: `S29 O1`. **Capa 2: solo Administrador (`RoleId=1`)**. | Omítelo para perfiles no admin sin fallar el flujo. |
| `rips_catalog_get` | R | `tabla?` (`CoberturaPlan\|ModalidadPago\|ConceptoRecaudo\|TipoUsuarioVersion2\|ALL`), `coberturaPlan?`, `operation?` (`recaudo_rips\|caja\|tarifario\|fev\|rips_consulta`), `asOf?`, `officeId?`, `forceSync?`. | `S29 O1 Ver`. | Usa sin `forceSync` si el usuario solo tiene lectura. |
| `rips_catalog_history` | R | `limit?` (1..100). Historial de versiones SISPRO. | `S29 O1 Ver`. | Solo lectura. |
| `rips_catalog_sync` | W | `officeId?`, `confirm: true`. Fuerza sincronización SISPRO desde RipsCloud. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`** («Operar cobros a entidades»). | Si falta `cobros`, consulta el catálogo vigente con `rips_catalog_get`. |

### C. Cobros a entidades (Cuentas de cobro Ruta E y Glosas — 10 herramientas)

| Herramienta | R/W | Parámetros clave y límites | Capa 1 (MCP) + Capa 2 (backend clínico) | Respaldo no bloqueante |
| :--- | :---: | :--- | :--- | :--- |
| `cobros_pending_list` | R | `officeId?`, `limit` def 50/max 200, `offset`. Grupos «Por cobrar» + `Blocking[]`. | `S29 O1 Ver`. | Audita bloqueos aunque el usuario no pueda crear ni facturar cuentas. |
| `cobros_cuenta_create` | W | `epsId`, `contratoRef?`, `coberturaPlan?`, `modalidadPago?`, `services?` (≤500), `startDate?`, `endDate?`, `officeId?`, `confirm: true`. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`** («Operar cobros a entidades» en S29 o `#!/CobrosEntidades`). | Sin `cobros`, prepara el resumen por grupo desde `cobros_pending_list`. |
| `cobros_cuenta_invoice` | W | `cuentaId`, `officeId?`, `confirm: true`. Emite FEV de la cuenta vía PahFacturar. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`**. | Delegar emisión al facturador de entidades. |
| `cobros_cuenta_cancel` | W | `cuentaId`, `motivo` (1..300 chars), `officeId?`, `confirm: true`. Solo borradores sin factura. | Capa 1 y 2: **`[mmd:cobros.void]`** (`cobros_void`, «Anular / Cancelar Cuentas y Recaudos»). | Si la cuenta ya tiene factura, dirigir a Nota Crédito en `#!/CobrosEntidades`. |
| `cobros_cuenta_send` | W | `cuentaId`, `officeId?`, `confirm: true`. Envía RIPS de la cuenta para obtener CUV. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`**. | Delegar envío al responsable de entidades. |
| `cobros_cuenta_file` | W | `cuentaId`, `numero`, `fecha` (`YYYY-MM-DD`), `canal?`, `officeId?`, `confirm: true`. Registra radicación. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`**. | Registrar datos listos para carga en `#!/CobrosEntidades`. |
| `cobros_cuenta_payment` | W | `cuentaId`, `valor` (int COP > 0), `referencia`, `fecha`, `officeId?`, `confirm: true`. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`**. | Delegar registro del abono/pago. |
| `cobros_glosa_list` | R | `cuentaId?`, `officeId?`, `limit` def 50/max 200, `offset`. | `S29 O1 Ver`. | Permite controlar vencimientos de glosas sin permisos de escritura. |
| `cobros_glosa_create` | W | `cuentaId`, `fechaRecepcion`, `items`: `[{ serviceExternalId, valor (int>0), codigoGlosa (≤10), motivo (≤500) }]`, `officeId?`, `confirm: true`. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`**. | Preparar tabla estructurada de glosas si falta `cobros`. |
| `cobros_glosa_decide` | W | `glosaId`, `respuesta` (5..300 chars), `items`: `[{ serviceExternalId, aceptado (0..glosado), justificacion? }]`, `creditNoteResolutionId?`, `officeId?`, `confirm: true`. | Capa 1: `S29 O1`. Capa 2: marcador **`cobros`**. | Preparar propuesta de aceptación/rechazo y justificación por servicio para aprobación. |
