# Estados RIPS, Rutas P/S/E, Cuentas de Cobro, Glosas e IHCE

## 1. Estados de la Bandeja RIPS (`rips_pending_list`)

| Estado (`state`) | Incluido por defecto | Significado y siguiente acción |
| :--- | :---: | :--- |
| `por_cerrar` | Sí | Cita atendida (`StatusId=4`) pero aún abierta (`IsClosed != 1`). Validar con `rips_validate` y pedir al profesional cerrarla en web. |
| `validacion_pendiente` | Sí | Cerrada, pendiente de sincronización/validación con RipsCloud. Revisar `rips_service_get` o `DeadOutbox`. |
| `con_errores` | Sí | Tiene rechazos de validación RIPS (`Rechazos > 0`). Inspeccionar `FirstIssue` / `rips_service_get` y corregir con `rips_correction_apply`. |
| `por_enviar` | Sí | Servicio `valido` listo para agrupar en lote Ruta `P`/`S` o en cuenta Ruta `E` (`cobros_pending_list`). |
| `rechazada` | Sí | Rechazada en un envío del Ministerio. Corregir campos con `rips_correction_apply` (encola revisión) y reenviar el mismo envío con `rips_envio_send`. |
| `en_envio` | No | En lote (`en_lote`) o enviando (`en_envio`). No incluir en otro lote. |
| `aprobada` | No | Validada por el Ministerio con **CUV**. |
| `glosada_anulada` | No | Servicio glosado o anulado en cuenta/nota. |
| `no_reportable` | No | Excluida explícitamente (`NoReportable = 1`, p. ej. `ips_sin_factura`). |

### Semáforo de oportunidad (Resolución 2275)
- `green`: `< alertDays - 5` días desde la atención.
- `yellow`: entre `alertDays - 5` y `alertDays - 1` días.
- `red`: `>= alertDays` días (valor por defecto: **20 días**).
- `ok`: estados finales (`aprobada`, `glosada_anulada`, `no_reportable`).

## 2. Tres Rutas RIPS y Reglas de Composición de Lotes

| Ruta | Tipo de envío | Quién puede usarla | Requisitos clave |
| :---: | :--- | :--- | :--- |
| **`P`** | `fev_rips` (Factura de paciente) | IPS (`RE`) y profesionales independientes | Factura aceptada DIAN (`FEELStatusId=11` + `FEELInvoiceNumber`). Todas las citas del lote deben pertenecer a la **misma** factura. |
| **`S`** | `rips_sin_factura` (Por período) | **Solo profesional independiente (`PIN`, `PINx`, `PIE`)** | Bloqueada en IPS (`RE`) por rechazo del Ministerio **`TOT006`**. Un RS `Accepted` nunca se edita ni reenvía: usa `rips_envio_replace`. |
| **`E`** | `fev_rips` de Cuenta de cobro | IPS y prestadores con contratos EPS/pólizas | Servicios `valido` agrupados por `(OfficeId, EpsId, ContratoRef, CoberturaPlan, ModalidadPago)` con pagador y contrato enlazados en RipsCloud. |

### Restricciones comunes de lotes (`rips_lote_preview` / `rips_lote_create`)
- Máximo **500 servicios** por lote (`LOTE_MAX_SERVICES`).
- Prohibido mezclar atenciones del **mismo paciente** que resuelvan distinto `tipoUsuario` RIPS según cobertura en un mismo lote: sepáralas en lotes distintos.
- Un servicio ya asignado a una `CuentaId` (o en cola `cuentas:create`) se excluye de lotes Ruta P/S hasta anular el borrador de la cuenta.
- En envíos (`Draft`, `Dispatching`, `Accepted`, `Rejected`, `Unknown`), un intento **`Unknown`** jamás se reenvía: debe resolverse vía `rips_envio_reconcile(envioId, attemptId, cuv, confirm: true)`.

## 3. Campos corregibles post-cierre (`rips_correction_apply`)

- **`appointment`**: `AppointmentDate`*, `StartTime`*, `EndTime`*, `CUPSId`, `DiagnosisTypeId`, `ExternalCauseId`, `ProcedurePurposeId`, `PurposeConsultationId`, `RipsGrupoServicioId`, `RipsModalidadAtencionId`, `RipsServicioId`, `RipsViaIngresoId`. (*Fecha/hora exigen permiso de pantalla 16 `Corregir fecha y hora de la atención`.)
- **`patient`**: `BirthDate`, `CityId`, `EpsId`, `Gender`, `Identification`, `IdentificationTypeId`, `PatientTypeId`, `ResidenceAreaId`.
- **`billing`**: `CoberturaPlan`, `ContratoRef`, `EpsId`, `ModalidadPago`, `MotivoNoReportable`, `NumAutorizacion`, `VrServicio`.
- **`diagnosis`**: `MainIcd`, `RelatedIcd1`, `RelatedIcd2`, `RelatedIcd3` (validados contra catálogo CIE-10).
- **También acepta nombres RIPS** (p. ej. `codDiagnosticoPrincipal`) y los traduce al campo MatrixMD.
- **No corregibles desde aquí**: campos de `office` (`Configuración → Sedes`), `medic` (ficha del especialista) y `recaudo` (`cobros_recaudo_create`).

## 4. Ciclo de Cuentas de Cobro (Ruta E) y Glosas

### Estados de `Cuenta` (`CuentaStatus`)
`borrador` → (`cobros_cuenta_cancel` si sin factura) **o** `cobros_cuenta_invoice` → `facturada` → `cobros_cuenta_send` → `con_cuv` → `cobros_cuenta_file` → `radicada` → `cobros_cuenta_payment` → `pagada_parcial` → `pagada`.
Otros estados posibles: `no_radicada_en_plazo`, `devuelta`, `glosada`, `en_controversia`, `anulada`.

### Reglas críticas de Cuentas y Glosas
- **Impuesto único por servicio**: si un tipo de cita tiene IVA e INC simultáneos (`taxes.length > 1`), `cobros_pending_list` lo marca como bloqueante y `cobros_cuenta_create` lo rechaza (`impuesto_multiple`). RipsCloud también bloquea si la vista previa no conserva el impuesto (`impuesto_no_conservado`).
- **Anulación de borrador vs cuenta facturada**: `cobros_cuenta_cancel` solo anula `borrador` sin factura en curso ni emitida. Una cuenta facturada requiere Nota Crédito desde `#!/CobrosEntidades` (`Cobros.VoidCuenta`).
- **Glosas**: solo existen sobre cuentas radicadas. Al responder con `cobros_glosa_decide`, por cada servicio se indica `aceptado` entre `0` y el valor glosado (`0` = rechazada, parcial o total). Cualquier `aceptado > 0` dispara la emisión automática de **Nota Crédito parcial (`nc_parcial`)** y su envío RIPS en RipsCloud.

## 5. Interoperabilidad IHCE / RDA (Resolución 1888) — Vínculo con MCP

- **Validación pre-cierre (`rips_validate`)**: evalúa en conjunto `ihce` (nivel por defecto `bloquear`) y `rips` (nivel por defecto `desactivada`).
  - Errores **clínicos y de PDF** (`diagnosis`, `encounter`, `history`, `incapacity`, `occupation`, `order`, `prescription`, `risk`, `pdf`) bloquean el cierre en modo `bloquear`.
  - Errores **administrativos** (`patient`, `payer`, `practitioner`, `prestador`, `sede`) no impiden el cierre clínico; la atención pasa a `needs_data` en IHCE hasta que administración los corrija.
- **Estados de envío IHCE (`IHCE_SUBMISSION_STATES`)**: `disabled`, `sin_llave`, `needs_data`, `ready`, `sending`, `accepted` (RDA Paciente + RDA Consulta), `rejected`, `pending_reconciliation`.
- **Cierre automático 24 h**: cuando IHCE está habilitado, las citas atendidas abiertas después de `enabledAt` pueden cerrarse automáticamente tras 24 h desde su fin.
- **Gestión UI-only**: credenciales REPS, activación/ambiente, bandeja `#!/IhcePending`, reintento IHCE y visor externo RDA (solo médicos con documento registrado).
