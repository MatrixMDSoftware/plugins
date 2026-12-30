# Estados de Órdenes de Venta, FEEL/DIAN, Recaudos y Convenios

## 1. Estados de `SaleOrders` (`StatusGroup = 1`)

| `StatusId` | Nombre | Qué se puede hacer vía MCP | Efecto en inventario |
| :---: | :--- | :--- | :--- |
| `1` | **Activa** | Editar encabezado, agregar/editar/eliminar `items`, `quote`, `close`, `invoice`, `archive`. | Sin movimiento aún. |
| `2` | **Cerrada** | **Único estado donde se registran/editan/eliminan `payments`**. No se editan líneas ni se factura directo; requiere `reopen` (`1`) primero. | `close` descuenta stock (`ManageStock=1` + BOM de tratamientos; bloquea si quedaría `< 0`). `reopen` reversa stock. |
| `3` | **Eliminada** | Estado terminal (`Active = 0`, solo desde `1 Activa`, irreversible). | Ninguno. |
| `4` | **Cotizada** | `reject` (exige `quotationRejectionReasonId`), `reopen` (`1`), o `invoice` (`6`). | Sin movimiento hasta facturar. |
| `5` | **Rechazada** | Terminal (cotización rechazada). | Ninguno. |
| `6` | **Facturada** | `void` (emite nota crédito si tiene CUFE/FEEL 11; o reapertura admin si FEEL 12/13 sin CUFE) y `send_feel` (reintentos en estados permitidos). | `invoice` descuenta stock si venía de `1`/`4`. |
| `7` | **Anulada** | Terminal (nota crédito emitida o anulación interna). `send_feel` permitido solo para reintentar NC en FEEL `15`/`18`/`19`. | `void` reversa stock. |

## 2. Estados de Facturación Electrónica (`FEELStatusId`, `StatusGroup = 2`)

| `FEELStatusId` | Significado | Acción recomendada |
| :---: | :--- | :--- |
| `8` | Sin integración electrónica | No aplica envío DIAN (`ParamId=15 = 0`). |
| `9` | Factura electrónica pendiente | Reintentar con `action="send_feel"` (`confirm: true`). **Nunca** usar recuperación/reapertura en estado `9`. |
| `10` | Factura electrónica enviada (en proceso) | Esperar respuesta del proveedor; bloqueado para re-facturar o reintentar. |
| `11` | **Factura electrónica exitosa (CUFE DIAN)** | Aceptada. Cualquier reversión requiere `action="void"` (**Nota Crédito**). Habilita lotes RIPS Ruta P. |
| `12` | Factura electrónica con error (validación/negocio) | Revisar `FEELMessage`. Opciones: corregir causa y `send_feel`, o **Administrador + `reason`** → `void` (reabre sin NC). |
| `13` | Factura electrónica error de envío (transporte) | Reintentar con `send_feel`, o **Administrador + `reason`** → `void` (reabre sin NC si no hay CUFE). |
| `14` | Orden abierta | Aún no facturada. |
| `15` | Nota electrónica pendiente | Reintentar con `send_feel`. |
| `16` | Nota electrónica enviada (en proceso) | Esperar respuesta. |
| `17` | **Nota electrónica exitosa (CUDE DIAN)** | Nota crédito aceptada. |
| `18` / `19` | Nota electrónica con error / error de envío | Revisar `FEELMessage` y reintentar con `send_feel`. |
| `20` | Error de envío genérico | Revisar proveedor / `FEELMessage` en UI. |

### Reglas críticas de recuperación DIAN
- **Ventana DIAN de 5 días (`DIAN_ISSUE_DATE_WINDOW_DAYS = 5`)**: si la fecha original de emisión es anterior a `hoy - 4 días` (COT), reintentar `send_feel` sobre FEEL `12`/`13` sustituye la fecha por la fecha actual y exige **Administrador (`RoleId = 1`) + `reason`**, quedando auditado en `LogTransaction` (tipo `30`).
- **Reapertura sin Nota Crédito**: solo procede si `StatusId = 6`, `FEELStatusId` en `{12, 13}` y **no existe CUFE** en `InvoiceProviderMetadata`; exige **Administrador (`RoleId = 1`) + `reason`**, auditado en `LogTransaction` (tipo `31`).
- **Resolución de facturación**: `sale_order_write(action="invoice")` valida que la sede tenga `InvoicingResolutionId` activa, `SaleOrderDate` dentro de `[StartDate, EndDate]` y `CurrentSequentialNumber` dentro de `[StartNumber, EndNumber]`.

## 3. Reglas DIAN Sector Salud y PahFacturar

- **Tipos de identificación admitidos como adquirente en PahFacturar (`FEELValue`)**: `12` (TI), `13` (CC), `22` (CE), `31` (NIT), `41` (Pasaporte), `48` (PPT). Para menores con RC o pacientes con otros documentos, la factura debe emitirse a un **adquirente tercero** desde `#!/SaleOrder/:id`.
- **Extensión Sector Salud**:
  - `operationMode`: `SS-Recaudo` cuando existen recaudos vinculados; `SS-CUFE` en los demás casos habilitados.
  - `providerCode`: código REPS de 10 dígitos del prestador (o 6–12 si el parámetro de 10 dígitos está desactivado).
  - `coveragePlanBenefits × paymentModality`: validado contra la matriz SISPRO vigente (`operation='fev'`).
  - Contrato / póliza: exige número de contrato o póliza, o marca `SinContrato` con motivo `01`–`07` (por defecto `07` para cobertura `15` Particular, `05` en otros casos).
  - Período de facturación: `[min(AppointmentDate), max(AppointmentDate)]` de citas vinculadas; si no hay citas vinculadas, usa `SaleOrderDate`.

## 4. Recaudos SISPRO (`cobros_recaudo_*`)

- **Códigos típicos de `ConceptoRecaudo`** (siempre valídalos dinámicamente con `cobros_recaudo_defaults`):
  - `01` — Copago
  - `02` — Cuota moderadora
  - `03` — Pago compartido en planes voluntarios de salud
  - `05` — No aplica (monto `0 COP`, `estado="no_aplica"`)
- **Estados admitidos en `cobros_recaudo_create`**:
  - `recaudado`: cobrado al paciente (`valor` entero COP).
  - `no_cobrado`: no se recaudó (exige `motivoNoCobro`).
  - `no_aplica`: exento / no aplica recaudo (`valor = 0`).
- **Motivos de bloqueo/selección en `cobros_recaudo_defaults`**: `ambiguous_contracts`, `uncontracted_payer`, `contract_mismatch`, `contract_expired`, `contract_incompatible`, `missing_contract`.

## 5. Convenios Empresariales y Tarifarios

- **Modos de facturación (`modoFacturacion`)**:
  - `paciente`: factura directamente al paciente con tarifa preferencial (si `mostrarDescuento=true`, refleja el descuento frente al precio de lista).
  - `empresa_evento`: factura a la empresa por evento/paquete.
  - `empresa_mensual`: consolidado mensual a la empresa (estos servicios sin EPS quedan excluidos de `cobros_pending_list` de RIPS y sus facturas omiten XML sector salud salvo recaudos).
- **Precedencia de tarifa (`convenios_resolve_tariff`)**: tarifa negociada vigente en `contrato` o `convenio` (por `itemTypeId` `1=Cita, 2=Tratamiento, 3=Producto`, `referenceId` y `variante`) → respaldo a `Cost` del catálogo.
