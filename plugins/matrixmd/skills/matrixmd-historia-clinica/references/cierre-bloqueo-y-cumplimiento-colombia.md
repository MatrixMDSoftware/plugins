# Cierre clínico, bloqueo de 24 horas y cumplimiento en Colombia

## 1. Regla de cierre e inmutabilidad (Resolución 1995/1999 e IHCE RDA)

- **Por qué MCP no cierra citas:** `visit_write` rechaza explícitamente `action: "close"` y `IsClosed`. En MatrixMD, el cierre es un acto clínico bajo la cuenta personal del profesional («Cerrar Atención» en Legacy Web) o mediante el cierre automático IHCE de 24 horas.
- **Qué ocurre al cerrar en Legacy Web:**
  1. No se puede cerrar con RDA una cita en estado `3` (*Cancelada*) ni `5` (*No Asistida*) — primero debe guardarse la atención (`StatusId = 4`).
  2. Se ejecutan los validadores configurados (`ihce` y `rips`) según el nivel de la clínica (`desactivada` / `advertir` / `bloquear`).
  3. En IHCE, solo bloquean el cierre los errores clínicos o de PDF (`diagnosis`, `encounter`, `history`, `incapacity`, `occupation`, `order`, `prescription`, `risk`, `pdf`); las novedades administrativas (`patient`, `payer`, `practitioner`, `prestador`, `sede`) advierten sin frenar el cierre clínico.
  4. Si IHCE está habilitado (y la atención es posterior a `enabledAt` y menor a 1 año), el sistema genera el PDF de soporte (estampando la firma PNG del especialista almacenada en `Images/{id}.png`), calcula el snapshot canónico `RdaSnapshotV1` + SHA-256, lo guarda en almacenamiento inmutable, fija `IsClosed = 1`, `ClosedAt`, `ClosedBy`, `SnapshotKey` y encola `clinical.encounter.closed.v1`.
  5. **No existe reapertura:** intentar `IsClosed = 0` está prohibido.

## 2. Capas de bloqueo que reporta `visit_read.lock`

| Campo en `lock` | Significado | Comportamiento en `visit_write` |
| :--- | :--- | :--- |
| `isClosed: true` | Atención cerrada por el profesional o por cierre automático IHCE. | `isLocked = true`. |
| `isOlderThan24Hours: true` | Han pasado más de 24 horas desde `EndDateTime` de la cita. | `isLocked = true` (aunque `IsClosed` siga en 0). |
| `ihceLocked: true` | Atención cerrada **y** con `SnapshotKey` RDA generado. | Además de `isLocked = true`, corregir campos RIPS/CIE-10 incluidos en el RDA devuelve `NeedsClarificationNote: true`. |

### Protocolo ante atención bloqueada (`isLocked: true`)
1. **Para corregir o adicionar hallazgos clínicos, evolución, fórmulas o conducta:**
   - Inserta una **Nota Aclaratoria** con `visit_write(tenantslug, appointmentId, noteText="...", noteType="explanatory")`. Es de solo inserción y preserva la trazabilidad médico-legal.
2. **Para subsanar glosas o rechazos RIPS/CIE-10:**
   - Usa `visit_write(tenantslug, appointmentId, action="rips_only", ...)` para `ripsModalidadAtencionId`, `ripsGrupoServicioId`, `ripsServicioId`, `ripsViaIngresoId`.
   - Usa `visit_write(tenantslug, appointmentId, icd={ ... })` para insertar, corregir o archivar (`confirm: true`) diagnósticos CIE-10.
   - Si la respuesta trae `NeedsClarificationNote: true`, agrega de inmediato una Nota Aclaratoria explicando el motivo de la corrección.
   - Para correcciones auditadas de otros campos RIPS post-cierre con motivo obligatorio (`cambios_atencion`), coordina con `matrixmd-rips-y-cobros-entidades` (`rips_correction_apply`).
3. **Para notas de enfermería o dispensación:**
   - `noteType: "nursing"` (`S16:O25`) y `action: "deliver_medicine"` (`S4:O5`) siguen habilitadas incluso después del cierre.

## 3. Reglas RIPS Consulta (AC) vs. Procedimiento (AP) en la atención

- **Consulta (`AC` / Tipo 1):**
  - Completa `cupsId` (código CUPS de consulta), `purposeConsultationId` (Finalidad), `externalCauseId` (Causa externa), `diagnosisTypeId` (Tipo de diagnóstico principal: impresión diagnóstica, confirmado nuevo, confirmado repetido), al menos un diagnóstico CIE-10 principal (`icd.isMainIcd = true`) y los campos RIPS 2275 (`ripsModalidadAtencionId`, `ripsGrupoServicioId`, `ripsServicioId`).
- **Procedimiento (`AP` / Tipo 2):**
  - Completa `cupsId` (código CUPS de procedimiento), `procedureScopeId` (Ámbito), `procedurePurposeId` (Finalidad del procedimiento), `surgicalActMethodId` (Forma del acto quirúrgico, si aplica), `ripsViaIngresoId` (Vía de ingreso) y los campos RIPS 2275. **No envíes `purposeConsultationId` en procedimientos.**

## 4. Envío por correo de documentos clínicos

- Flujo exacto para `send_prescription`, `send_laboratory` y `send_medical_order`:
  1. Primero guarda el texto con `visit_write` (`prescriptionText`, `laboratoryText` o `medicalOrderText`).
  2. Lee el ID generado (`PrescriptionId`, `LaboratoryId` o `MedicalOrderId`) desde la respuesta de `visit_write` o `visit_read(appointmentId).tabs`.
  3. Confirma con el usuario el envío al correo registrado del paciente.
  4. Llama `visit_write` con `action: "send_prescription" | "send_laboratory" | "send_medical_order"` y el ID correspondiente (`prescriptionId` / `laboratoryId` / `medicalOrderId`).
  5. Si el documento no pertenece a esa cita o no se ha guardado, devuelve `'Guarde el documento en esta cita antes de enviar'`. Al éxito devuelve `EmailStatus: "queued"` (reporta al usuario que el correo fue **encolado**, no entregado).
