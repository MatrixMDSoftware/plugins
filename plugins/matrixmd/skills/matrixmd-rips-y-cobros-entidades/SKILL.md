---
name: matrixmd-rips-y-cobros-entidades
description: Opera la bandeja RIPS (Resolución 2275 / RipsCloud y RIPS legado AC/AP), validación pre-cierre RIPS e IHCE, lotes y envíos al Ministerio de Salud (CUV, rutas P/S/E, conciliación de envíos inciertos, correcciones post-cierre, no reportables), catálogos SISPRO y facturación a entidades pagadoras (cuentas de cobro a EPS/pólizas/prepagadas, radicación, pagos y glosas) en MatrixMD. Use for Colombian RIPS 2275 JSON FEV validation, RipsCloud envíos, CUV reconciliation, post-close RIPS corrections, SISPRO catalogs, entity cuentas de cobro, EPS filing/radicación, glosas, and IHCE pre-close checks. No lo uses para ventas directas a pacientes ni recaudos/convenios (usa matrixmd-ventas-y-facturacion) ni para editar historia clínica abierta (usa matrixmd-historia-clinica).
---

# RIPS (Resolución 2275 / RipsCloud) y Cobros a Entidades en MatrixMD

Guía operativa para validar atenciones (RIPS e IHCE), gestionar la bandeja RIPS, enviar lotes al Ministerio de Salud (CUV), aplicar correcciones post-cierre y tramitar cuentas de cobro y glosas con EPS, pólizas o prepagadas.

## Conexión MCP y arranque

- **Conector MCP incluido**: este plugin incluye el conector autenticado `matrixmd` preconfigurado para clínicas MatrixMD (sesión iniciada con la cuenta del usuario y alcance `mcp.tenant`).
- **Servidor sin estado**: toda herramienta de clínica exige `tenantslug` como primer argumento (obtenido de `tenant_list`). Cuota: 200 solicitudes/min y 2.000 solicitudes/día (`America/Bogota`).
- **Secuencia de arranque**:
  1. Llama `tenant_list` (y `whoami` si necesitas verificar identidad o alcances). Confirma la clínica si el usuario tiene varias.
  2. Llama `permissions_list(tenantslug)` para verificar acceso a herramientas RIPS/Cobros y saber si el usuario es `Administrador` (`isAdmin: true`) o perfil personalizado.
  3. Llama `office_read(tenantslug)` si la clínica tiene varias sedes. Si el perfil no tiene `S29 Op 20` (`Ver todas las oficinas`), omite `officeId` en las llamadas para usar automáticamente la sede de sesión.

## Flujo de negocio real

### 1. Validación clínica-administrativa y bandeja RIPS (`RipsCloud`)

1. **Vínculo sede ↔ RipsCloud (solo Administrador)**: si `isAdmin: true`, puedes revisar `rips_link_status` para verificar estado del vínculo por sede, `TipoUsuarioSispro` (`RE` IPS vs `PIN`/`PINx`/`PIE` profesional independiente), última sincronización y llamadas pendientes o muertas en el outbox. Para no administradores, omite `rips_link_status` y pasa directo a la bandeja.
2. **Pre-validación RIPS e IHCE sin cerrar la cita (`rips_validate`)**:
   - Evalúa la atención con los niveles configurados de la clínica (`desactivada`, `advertir`, `bloquear`) para **ambos dominios: RIPS e IHCE (Resolución 1888 RDA)** sin cerrar la cita.
   - Usa `rips_service_get(appointmentId)` para inspeccionar el servicio `cita:<id>:1`: estado en RipsCloud, CUV, envío, cuenta, problemas RIPS/IHCE y datos de facturación.
   - **Límite de cierre**: MCP nunca cierra atenciones; por defecto (`requiereCierre=true`) el profesional debe cerrar bajo su propia sesión en la web (o mediante cierre automático IHCE a las 24 h).
3. **Bandeja RIPS (`rips_pending_list`)**:
   - Sin parámetro `state`, devuelve los 5 estados accionables: `por_cerrar`, `validacion_pendiente`, `con_errores`, `por_enviar`, `rechazada` (también puedes filtrar `en_envio`, `aprobada`, `glosada_anulada`, `no_reportable`).
   - Prioriza por semáforo de vencimiento (`red` ≥ 20 días por defecto, `yellow` ≥ 15 días) y revisa el indicador **`SinFacturaIps`**: una IPS (`RE`) con citas cerradas sin factura no puede enviar RIPS sin factura (`TOT006`); debe facturarlas o marcarlas `no_reportable`.
4. **Catálogos SISPRO (`rips_catalog_get`, `rips_catalog_history`, `rips_catalog_sync`)**:
   - Consulta la matriz vigente (`CoberturaPlan`, `ModalidadPago`, `ConceptoRecaudo`, `TipoUsuarioVersion2` o `ALL`, filtrable por `coberturaPlan`, `operation` y `asOf`). Si hay desfase de versión, sincroniza con `rips_catalog_sync` (`confirm: true`).

### 2. Rutas de envío RIPS al Ministerio (Rutas P, S y E)

- **Ruta `P` (FEV de paciente — `fev_rips`)**: exige una factura de paciente **aceptada por la DIAN (`FEELStatusId = 11` con `FEELInvoiceNumber`)**. Todas las atenciones de un lote Ruta `P` deben pertenecer a la **misma** factura aceptada.
  - Secuencia: `rips_lote_preview(route="P", saleOrderId=...)` (revisa `excluded` y `issues`; máx. 500 servicios; prohibido mezclar distinto `tipoUsuario` para un mismo paciente en un lote) → `rips_lote_create(route="P", ..., dispatch=true|false, confirm: true)` → si no se despachó, `rips_envio_send(envioId, confirm: true)`.
- **Ruta `S` (RIPS sin factura por período — `rips_sin_factura`)**: **EXCLUSIVA para profesionales independientes (`PIN`, `PINx`, `PIE`)**. El Ministerio rechaza con **`TOT006`** cualquier intento de una IPS (`RE`).
  - Secuencia: `rips_lote_preview(route="S", startDate, endDate)` → `rips_lote_create(route="S", ..., confirm: true)` o envío directo de período con `rips_sin_factura_send(startDate, endDate, confirm: true)`.
  - **Reemplazo de RS aceptado**: un envío `rips_sin_factura` ya `Accepted` nunca se corrige ni reenvía; reemplázalo con `rips_envio_replace(envioId, confirm: true)`.
- **Ruta `E` (Cuenta de cobro a EPS/entidad)**: sigue el flujo de la sección 4 abajo.

### 3. Seguimiento de envíos, rechazos, correcciones y conciliación

1. **Consultar envíos**: `rips_envio_list` (filtra por fechas, `status`, `notAccepted`) y `rips_envio_get(envioId)` para inspeccionar intentos, códigos de rechazo del Ministerio, correcciones previas y CUV.
2. **Invariante crítico para estado `Unknown` (intento incierto)**: **NUNCA reenvíes un envío con intento incierto (`Unknown`)**. Verifica en el portal del Ministerio si generó CUV y concílialo con `rips_envio_reconcile(envioId, attemptId, cuv, confirm: true)`.
3. **Corregir rechazos post-cierre (`rips_correction_apply`, `confirm: true`)**:
   - Corrige un campo (nombre RIPS como `codDiagnosticoPrincipal` o campo MatrixMD en `entity`: `appointment`, `patient`, `billing`, `diagnosis`) indicando `reason` (≥5 caracteres) y referencias del rechazo (`rejectionEnvioId`, `rejectionAttemptId`, `rejectionCode`).
   - Registra historial inmutable (`Source="mcp"`, auditable con `rips_correction_history`), resincroniza RipsCloud y, si el envío estaba `Rejected`, encola automáticamente su revisión para volver a despachar con `rips_envio_send`.
   - Campos de `office`, `medic` o `recaudo` no se corrigen aquí: ajusta en Sedes, Especialistas o Recaudos. Cambiar fecha/hora exige además el permiso especial de Screen 16 `Corregir fecha y hora de la atención`.
4. **Excluir no reportables (`rips_no_reportable_mark`, `confirm: true`)**: marca de 1 a 500 `appointmentIds` como no reportables (motivo por defecto `ips_sin_factura`) dejando trazabilidad.

### 4. Cobros a entidades (Cuentas de cobro Ruta E y Glosas)

1. **Revisar «Por cobrar» (`cobros_pending_list`)**: lista servicios `valido` sin cuenta agrupados por `(sede, epsId, contratoRef, coberturaPlan, modalidadPago)` con `Valor`, `Recaudos`, `Neto` y **`Blocking[]`** (pagador/contrato sin enlazar en RipsCloud, falta cobertura/modalidad, o servicio con más de un impuesto: una cuenta admite máximo 1 impuesto por servicio y verifica su conservación en vista previa).
2. **Ciclo completo de la cuenta**:
   - Crear borrador: `cobros_cuenta_create(epsId, contratoRef?, coberturaPlan?, modalidadPago?, services?, startDate?, endDate?, confirm: true)` → `borrador` (máx. 500 servicios).
   - Cancelar borrador (solo antes de facturar): `cobros_cuenta_cancel(cuentaId, motivo, confirm: true)` devuelve los servicios a «por cobrar». **Bloqueado si la factura está en curso o ya se emitió** (una cuenta facturada exige Nota Crédito vía UI `#!/CobrosEntidades`).
   - Facturar entidad (DIAN vía PahFacturar): `cobros_cuenta_invoice(cuentaId, confirm: true)` → `facturada`.
   - Enviar RIPS de la cuenta (obtener CUV): `cobros_cuenta_send(cuentaId, confirm: true)` → `con_cuv`.
   - Registrar radicación ante el pagador: `cobros_cuenta_file(cuentaId, numero, fecha, canal?, confirm: true)` → `radicada`.
   - Registrar pagos del pagador: `cobros_cuenta_payment(cuentaId, valor, referencia, fecha, confirm: true)` → `pagada_parcial` → `pagada`.
3. **Glosas (solo sobre cuentas radicadas; nunca sobre envíos Ruta P/S)**:
   - Consultar: `cobros_glosa_list(cuentaId?, officeId?)`.
   - Registrar glosa recibida: `cobros_glosa_create(cuentaId, fechaRecepcion, items: [{ serviceExternalId, valor, codigoGlosa, motivo }], confirm: true)`.
   - Responder glosa: `cobros_glosa_decide(glosaId, respuesta, items: [{ serviceExternalId, aceptado, justificacion? }], creditNoteResolutionId?, confirm: true)`. Para cualquier monto `aceptado > 0`, RipsCloud emite automáticamente la **nota crédito parcial** en DIAN y su RIPS correspondiente. Una glosa ya respondida no puede re-responderse.

### 5. RIPS legado mensual AC/AP (Pantalla 29 sin RipsCloud)

- Usa `rips_read(catalog="report_types")` (`AC`, `AP`), `rips_read(month="MM/yyyy", reportCodes=...)` (vista previa desde citas cerradas `StatusId=4`; siempre agrega `CT`; el constructor legado ignora `officeId`), `rips_write(month, reportCodes, confirm: true)` para generar `RIPS_YYYY-MM.json`, y `rips_read(submissions=true)` / `rips_read(submissionId=...)` para consultar historial (en clínicas con RipsCloud activo, `submissions=true` consulta los envíos de RipsCloud).

Para matrices detalladas de herramientas, permisos y estados consulta:
- [Herramientas y permisos de RIPS y cobros](references/herramientas-y-permisos.md)
- [Estados RIPS, rutas P/S/E, cuentas, glosas e IHCE](references/estados-rips-cuentas-y-glosas.md)

## Manejo no bloqueante de permisos (RBAC en 2 capas)

**¡ATENCIÓN!** Muchas herramientas de RIPS y Cobros comparten en **Capa 1 (servidor MCP)** el permiso base `S29 Reportes RIPS / Ver`, pero **Capa 2 (backend clínico)** exige operaciones específicas por marcador (`send`, `correct`, `reconcile`, `cobros`, `cobros_void`, `rips_exclude`) o rol `Administrador (RoleId=1)`. **Nunca reintentes una herramienta denegada en ninguna de las dos capas.**

Rutas de degradación limpia:
- **Falla `rips_link_status` (solo `RoleId=1`)**: omítelo en perfiles no administradores y diagnostica usando `rips_pending_list` y `rips_envio_list`.
- **Faltan marcadores de envío (`send`: `Enviar RIPS`)**: ejecuta igual `rips_validate`, `rips_pending_list`, `rips_lote_preview` y `rips_envio_list`, y entrega el lote validado listo para que el responsable RIPS haga el despacho.
- **Falta `correct` (`Corregir datos RIPS`) o permiso de fecha/hora (S16)**: diagnostica el campo exacto con `rips_service_get` / `rips_validate` / `rips_envio_get` y entrega una tabla de correcciones (`appointmentId`, campo RIPS, valor actual vs sugerido) para el equipo autorizado.
- **Falta `cobros` (`Operar cobros a entidades`) o `cobros_void` (`[mmd:cobros.void]`)**: consulta `cobros_pending_list` y `cobros_glosa_list` para auditar bloqueos (`Blocking[]`), totales netos y vencimientos de glosas, y genera la lista de delegación para el facturador de entidades.
- **Falta `S29 Op 20` (`Ver todas las oficinas`)**: omite `officeId` para trabajar sobre la sede de sesión sin provocar rechazo de sede.
- **Falta `cobros` para `rips_catalog_sync`**: usa `rips_catalog_get` sin `forceSync: true` para consultar el catálogo SISPRO en caché.

Cuando una acción quede bloqueada, entrega una **lista de delegación** con IDs (`appointmentId`, `envioId`, `cuentaId`, `glosaId`), pantalla (`Reportes RIPS`, `Bandeja RIPS`, `Envíos RIPS`, `Cobros a entidades`) y operación exacta requerida.

## Confirmación obligatoria

Todas las escrituras hacia RipsCloud, DIAN o Ministerio requieren `confirm: true` y **confirmación explícita previa del usuario** mostrando el resumen (clínica, sede, ruta P/S/E, cantidad de servicios, montos o CUV/motivo):
- `rips_write`, `rips_lote_create`, `rips_envio_send`, `rips_sin_factura_send`, `rips_envio_replace`, `rips_envio_reconcile`, `rips_correction_apply`, `rips_no_reportable_mark`, `rips_catalog_sync`.
- `cobros_cuenta_create`, `cobros_cuenta_invoice`, `cobros_cuenta_cancel`, `cobros_cuenta_send`, `cobros_cuenta_file`, `cobros_cuenta_payment`, `cobros_glosa_create`, `cobros_glosa_decide`.

## Límites de alcance (UI web — IHCE, Compliance y administración)

Operaciones que **no** tienen herramienta en el conector MCP de clínica y requieren la interfaz web de MatrixMD:
- **Enlazar pagadores/contratos con RipsCloud** y ver/listar/anular con Nota Crédito cuentas ya facturadas (`ListCuentas`, `GetCuenta`, `VoidCuenta`, `AssignBilling`): `#!/PagadoresContratos` y `#!/CobrosEntidades`.
- **IHCE (Resolución 1888 / RDA)**: MCP valida pre-cierre vía `rips_validate` y muestra incidencias vía `rips_service_get`, pero configurar credenciales REPS, cambiar ambiente `sandbox`/`production`, habilitar IHCE, revisar la bandeja `#!/IhcePending`, reintentar RDA y usar el visor externo IHCE (exclusivo de profesionales de salud con documento registrado) se realizan en `Configuración → Interoperabilidad IHCE (RDA)` y `#!/IhcePending`.
- **Certificados firmados de Cumplimiento (módulo web de Cumplimiento)**: emitir u obtener los 8 certificados firmados con QR/JWS (Términos, Política de Datos, Privacidad, Seguridad, Garantía, Licencia, Capacitación, Gobierno de Datos IHCE; vigencia 30 días, requieren sede principal con razón social y NIT) se gestiona desde la sección de Cumplimiento en web.
- **Importar snapshots globales de catálogo SISPRO (`rips_catalog_import`)**: exclusivo de la administración interna de plataforma.
