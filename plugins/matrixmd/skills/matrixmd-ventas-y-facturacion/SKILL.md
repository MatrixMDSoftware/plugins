---
name: matrixmd-ventas-y-facturacion
description: Gestiona órdenes de venta, cotizaciones, pagos en caja, facturación electrónica DIAN (FEEL/PahFacturar), recaudos/copagos SISPRO (cuota moderadora, copago, pago compartido), convenios empresariales, tarifarios negociados y reportes financieros en MatrixMD. Úsalo para crear o facturar ventas a pacientes, anular con nota crédito, recuperar facturas rechazadas (FEEL 12/13), registrar recaudos o configurar tarifas de convenios/contratos. Use for patient sales orders, quotes, payments, Colombian DIAN electronic invoicing, copays/recaudos, corporate convenios, tariffs, and financial reports. No lo uses para envíos RIPS al Ministerio ni cuentas de cobro a EPS/glosas (usa matrixmd-rips-y-cobros-entidades) ni para órdenes de compra/stock (usa matrixmd-inventario-y-compras).
---

# Ventas, Facturación Electrónica, Recaudos y Convenios en MatrixMD

Guía operativa para caja, facturación a pacientes, facturación electrónica DIAN (FEEL / PahFacturar), recaudos SISPRO y convenios/tarifarios en clínicas MatrixMD.

## Conexión MCP y arranque

- **Conector MCP incluido**: este plugin incluye el conector autenticado `matrixmd` preconfigurado para clínicas MatrixMD (sesión iniciada con la cuenta del usuario y alcance `mcp.tenant`).
- **Servidor sin estado**: toda herramienta de clínica exige `tenantslug` como primer argumento (sin valor por defecto). Cuota por tenant: 200 solicitudes/min y 2.000 solicitudes/día (zona `America/Bogota`).
- **Secuencia de arranque obligatoria**:
  1. Llama `tenant_list` (y `whoami` si necesitas confirmar sujeto, alcances o superficie) para obtener los `tenantslug` autorizados. Si el usuario tiene más de una clínica, confirma cuál usar.
  2. Llama `permissions_list(tenantslug)` al iniciar flujos de escritura o ante el primer `permission_denied` para conocer el rol y las herramientas disponibles sin chocar con bloqueos innecesarios.

## Flujo de negocio real

### 1. Órdenes de venta, cotizaciones, pagos y facturación DIAN

1. **Precondiciones antes de crear (`sale_order_write`)**:
   - El paciente debe existir y tener tipo y número de identificación (`Identification`); de lo contrario el backend rechaza la creación.
   - Se requiere `officeId` activo (el SPA estampa la sede de sesión; en MCP obtén la sede vía `office_read`, o si no tienes permiso de RIPS, pídela al usuario o consulta un especialista).
   - Consulta catálogos activos con `sale_order_read(catalog=...)`: `negotiationTypes` (Contado `FEELValue=1` por defecto; Crédito `FEELValue=2` exige `dueTypeId` + `dueDate`), `dueTypes`, `itemTypes` (`1` Cita/`AppointmentTypes`, `2` Tratamiento, `3` Producto), `paymentMethods`, `rejectReasons`, `statuses`, `feelStatuses`. Para productos por código de barras usa `sale_order_read(barcode=...)`.
2. **Ciclo de estados de `SaleOrders` (`StatusGroup=1`)**:
   - `1 Activa` (borrador): crea el encabezado (`sale_order_write` sin `saleOrderId`) y luego agrega/edita/elimina líneas (`items`, `removeItemIds`) en una actualización. Solo en estado `1` se modifican líneas o se archiva (`status="archived"`, `confirm: true` → `3 Eliminada`, irreversible).
   - `4 Cotizada`: `action="quote"` desde `1` (exige ≥1 ítem). Desde `4` puedes rechazar (`action="reject"` + `quotationRejectionReasonId` → `5 Rechazada`), reabrir (`action="reopen"`, `confirm: true` → `1`) o facturar directo (`action="invoice"`, `confirm: true` → `6 Facturada`).
   - `2 Cerrada`: `action="close"` desde `1` (exige ≥1 ítem). **Descuenta inventario** de productos (`ManageStock=1`) y BOM de tratamientos (`Treatments_Products`); bloquea si algún stock quedaría negativo. **Los pagos (`payments` / `removePaymentIds`) solo se registran en estado `2 Cerrada`** (se admiten `0 COP` y ajustes negativos; genera recibo consecutivo). Para editar líneas o facturar vía MCP desde `2`, primero reabre (`action="reopen"` → `1`, reversando stock).
   - `6 Facturada`: `action="invoice"` (`confirm: true`) **solo desde `1 Activa` o `4 Cotizada`**. Valida resolución DIAN vigente en la sede (`InvoicingResolutions`: activa, fecha dentro de `[StartDate, EndDate]`, consecutivo disponible en `[StartNumber, EndNumber]`), descuenta stock y, si `SystemParams ParamId=15 = 1`, emite la FEV (PahFacturar o FEEL).
3. **Reglas fiscales colombianas (DIAN / PahFacturar / Sector Salud)**:
   - **Adquirente PahFacturar**: solo admite `FEELValue` en `{12 TI, 13 CC, 22 CE, 31 NIT, 41 Pasaporte, 48 PPT}`. Pacientes con RC, NUIP, MSI o ASI requieren **adquirente tercero** (`BillToThirdParty`) configurado en interfaz web (`#!/SaleOrder/:id`).
   - **Extensión XML Sector Salud**: se incluye automáticamente cuando está activa en parámetros o existen recaudos vinculados (se omite en convenios empresariales sin recaudo). Valida código REPS de 10 dígitos, modo `SS-Recaudo` (con recaudos) vs `SS-CUFE`, compatibilidad `CoberturaPlan × ModalidadPago` según matriz SISPRO vigente, contrato/póliza (o `SinContrato` con motivo `01`–`07`) y período de facturación.
4. **Anulación, nota crédito y recuperación FEEL (`StatusGroup=2`)**:
   - **Con CUFE / `FEELStatusId=11` aceptado en DIAN** (o sin FE activa): `action="void"` (`confirm: true`) pasa a `7 Anulada`, reversa stock y emite **Nota Crédito** (`FEELStatusId` `15`→`16`→`17` CUDE). No existen notas débito sobre órdenes de venta de paciente en MCP.
   - **Factura NO aceptada (`FEELStatusId` `12` error de validación o `13` error de transporte, sin CUFE)**: `action="void"` (`confirm: true` + `reason` obligatorio, **solo Administrador `RoleId=1`**) ejecuta recuperación reabriendo la venta a editable sin emitir nota crédito (auditado en `LogTransaction`). **`FEELStatusId=9` (pendiente) NO puede reabrirse**: usa `action="send_feel"` o espera.
   - **Reintento electrónico (`action="send_feel"`, `confirm: true`)**: permitido para `FEELStatusId` en `{9, 12, 13, 15, 18, 19}` (nunca en `10`/`11`/`16`/`17`). Si la fecha original superó la **ventana DIAN de 5 días** en estado `12`/`13`, reintentar sustituye la fecha por hoy (COT) y exige **Administrador `RoleId=1` + `reason` obligatorio**.

### 2. Recaudos en caja (copagos, cuotas moderadoras y pagos compartidos SISPRO)

1. **Siempre consulta primero `cobros_recaudo_defaults`** con `appointmentId` (o `saleOrderId`) y posibles overrides (`epsId`, `contratoRef`, `coberturaPlan`, `modalidadPago`, `asOf`).
   - Revisa `selectionRequired` y `selectionReason` (`ambiguous_contracts`, `uncontracted_payer`, `contract_expired`, `contract_incompatible`, `missing_contract`): nunca adivines el contrato si hay ambigüedad; presenta al usuario los contratos vigentes devueltos.
   - Usa exclusivamente los códigos activos de `ConceptoRecaudo` devueltos para esa cobertura/contrato (`01` Copago, `02` Cuota moderadora, `03` Pago compartido, `05` No aplica) y respeta sus reglas (`requiresZeroAmount`, `allowsPayment`, `allowsNotCollected`).
2. **Consulta recaudos existentes** con `cobros_recaudo_list` para evitar duplicados.
3. **Registra o actualiza** con `cobros_recaudo_create` (`confirm: true`): pasa `patientId`, `appointmentId`, `concepto`, `estado` (`recaudado` | `no_cobrado` + `motivoNoCobro` | `no_aplica`), `valor` entero en COP, `epsId`, `contratoRef`, `coberturaPlan`, `modalidadPago`, `numAutorizacion` (≤30 chars), `saleOrderId` o `idempotencyKey`. Si la cita ya estaba cerrada, esto dispara resincronización automática hacia RipsCloud; cuando la factura vinculada llega a `FEELStatusId=11`, su número se propaga como `numFEVPagoModerador`.

### 3. Convenios empresariales y tarifarios negociados

1. **Consulta y resolución de tarifas**: usa `convenios_list` / `convenios_get`, `tarifarios_list` (`ownerType="contrato"` o `"convenio"`) y `convenios_resolve_tariff` para obtener el valor efectivo, descuento y `valorCopagoDefault` (precedencia: tarifa negociada → precio de catálogo).
2. **Mantenimiento**: crea o actualiza convenios con `convenios_save` (`confirm: true`; `modoFacturacion`: `paciente` | `empresa_evento` | `empresa_mensual`; NIT, `tipoOrganizacion` `1`/`2`, `tipoRegimen` `48`/`49`, `plazoPagoDias` 0–365) y tarifas con `tarifarios_save` (`confirm: true`; valida `conceptoRecaudoDefault` contra la matriz SISPRO y el contrato). Desactiva tarifas con `tarifarios_delete` (`confirm: true`) o convenios con `convenios_save(active: false, confirm: true)`.
3. **Pendiente empresarial**: `convenios_pending_billing` agrupa citas sin facturar por empresa para consolidado mensual o por evento.

### 4. Seguimiento financiero y cartera

Usa `report_read` (siempre paginado: verifica `hasMore`/`totalCount` y continúa con `offset=nextOffset`): `sales`, `invoicing`, `treatments_payments`, `accounts_receivable` (`startDate` + `endDate`) y `financial` (`date` de cierre diario).

Para el catálogo completo de parámetros, estados FEEL/DIAN y matriz de permisos consulta:
- [Herramientas y permisos de ventas y facturación](references/herramientas-y-permisos.md)
- [Estados de ventas, FEEL/DIAN, recaudos y convenios](references/estados-feel-y-reglas-dian.md)

## Manejo no bloqueante de permisos (RBAC en 2 capas)

MatrixMD valida permisos en **dos capas**: Capa 1 en el servidor MCP (`permission_denied` con `{ required: { screenId, screen, operationId, operation, marker }, allowedOnThisScreen }`) y Capa 2 en el backend clínico (reglas de rol Administrador `RoleId=1`, sede asignada y permisos por operación). **Nunca reintentes una herramienta denegada.**

Adapta el flujo sin bloquear al usuario:
- **Sin `Nueva Venta / Valor Item (Editar)` (S31 Op 22)**: omite `unitaryCost` en `items` para que aplique la tarifa de catálogo o de tratamiento del paciente.
- **Sin `Modificar Fecha en Orden de Venta` (S31 Op 24)**: omite `saleOrderDate` para usar la fecha actual.
- **Sin `Pagos` (S31 Op 7)**: crea/cierra la venta o calcula los valores con `cobros_recaudo_defaults`, y entrega el detalle listo para que caja registre el pago o recaudo.
- **Sin `Facturar / Anular` (S31 Op 21)**: deja la orden preparada en `1 Activa` o `4 Cotizada` con ítems y totales verificados, y delega la emisión al facturador autorizado.
- **Sin `Reabrir Orden de Venta` (S31 Op 23)** o sin marcadores destructivos (`[mmd:saleorder.void]`, `[mmd:saleorder.delete]`, `[mmd:saleorder.item.delete]`, `[mmd:saleorder.payment.delete]`, `[mmd:saleorder.reject]`, `[mmd:tarifarios.delete]`): no reintentes; explica el bloqueo y genera una lista de delegación.
- **Recuperación FEEL 12/13 o reintento fuera de ventana DIAN de 5 días sin `RoleId=1`**: diagnostica `FEELStatusId`, `FEELMessage` y antigüedad con `sale_order_read`, prepara el borrador del `reason` y escala a un **Administrador** de la clínica.
- **Sin `office_read` (S29 Op 1)**: solicita el `officeId` al usuario o infiérelo desde una orden previa (`sale_order_read`).
- **Si falla algún `report` de `report_read`**: cada reporte exige su propia pantalla (`32`, `34`, `17`, `33`, `26`). Omite solo el reporte denegado y usa `sale_order_read` como respaldo para listar ventas/facturas del rango.

Al delegar un paso bloqueado, entrega siempre una **lista de delegación** con: acción pendiente, IDs exactos (`saleOrderId`, `appointmentId`, `convenioId`), pantalla y operación exacta requerida (`required.screen` / `required.operation`).

## Confirmación obligatoria

Antes de ejecutar **cualquier** acción fiscal, monetaria irreversible o con `confirm: true`, muestra un resumen claro (clínica, paciente/empresa, IDs, ítems/montos, resolución o motivo) y obtén confirmación explícita del usuario:
- `sale_order_write`: `action="invoice"` (emite FEV ante DIAN), `action="void"` (emite nota crédito o reapertura admin), `action="send_feel"` (reintento DIAN), `action="reopen"`, `status="archived"`.
- `cobros_recaudo_create`: registro/actualización de recaudo SISPRO.
- `convenios_save`, `tarifarios_save`, `tarifarios_delete`.

## Límites de alcance y rutas en interfaz web

Operaciones disponibles solo en la interfaz web de MatrixMD (informa la ruta exacta cuando se requieran):
- Configurar adquirente tercero (`BillToThirdParty`) para pacientes sin CC/TI/CE/NIT/PA/PPT: `#!/SaleOrder/:id`.
- Cobrar recaudo y emitir factura `SS-Recaudo` en un solo paso (`Recaudos.Collect`) o anular recaudos (`Recaudos.Annul`): `#!/ConsultasCobros`.
- Generar la orden de venta consolidada mensual/por evento de un convenio empresarial (`Convenios.CreateSaleOrder`): `#!/PagadoresContratos` / `#!/ConsultasCobros`.
- Configurar sedes, código REPS, resoluciones de facturación DIAN y proveedor electrónico (`PahFacturar` / `FEEL`): `Ajustes → Sedes`, `Resoluciones de Facturación` y `#!/SystemSettings`.
- Cuentas de cobro a EPS/aseguradoras y glosas: usa la skill `matrixmd-rips-y-cobros-entidades`.
