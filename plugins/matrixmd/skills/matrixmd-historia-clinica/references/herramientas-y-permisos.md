# Herramientas MCP y matriz de permisos — `matrixmd-historia-clinica`

Todas las herramientas requieren `tenantslug` (de `tenant_list`) como primer argumento, excepto `whoami` y `tenant_list`. El rol `Administrador` (`RoleId = 1`) supera todas las validaciones de pantalla/operación de la clínica.

## Inventario exacto de las 12 herramientas

| Herramienta | Tipo | Modos / Parámetros clave | Permiso exacto (Pantalla : Operación / Marcador) | Fallback sin permiso |
| :--- | :--- | :--- | :--- | :--- |
| `whoami` | R | Sin argumentos. Identidad y alcances del token. | Solo OAuth (`mcp.tenant`) | N/A |
| `tenant_list` | R | Sin argumentos. Lista de `tenantslug` autorizados. | Solo OAuth (`mcp.tenant`) | N/A |
| `permissions_list` | R | `tenantslug`. Rol y herramientas concedidas en la clínica. | Membresía en `tenantslug` | N/A |
| `visit_read` | R | `appointmentId` → expediente completo + `lock` + 12 `tabs`; `query` (≥2 chars) + `catalog: "icd"\|"cups"` → búsqueda (tope 50); `report: "appointments"\|"nursing_notes"` + `startDate` + `endDate` → reporte paginado (50/200). No existe lista general de atenciones. | `get`: **S4:O3 Atender** \| **S16:O1 Ver**<br>`search`: **S16:O11** \| **S4:O3** \| **S16:O1**<br>`report=appointments`: **S18 Reporte de Citas : O1**<br>`report=nursing_notes`: **S53 Reporte Enfermería : O1** | Si falla `report=appointments`, usar `appointment_read` (`matrixmd-agenda-y-citas`, solo `S4:O1`). Si falla `get`, el perfil no tiene acceso clínico |
| `visit_write` | W | Ver tabla de pestañas y acciones abajo. **Nunca cierra la cita** (`action="close"` rechazado). Divide llamadas por pestaña para evitar bloqueos cruzados. | Ver tabla de permisos por pestaña y acción abajo | Guardar las pestañas autorizadas y entregar borrador textual de las pestañas denegadas |
| `icd_read` | R | `icdId` → get un código CIE-10; `query` (≥2 chars) → buscar código o descripción (tope 50). **Sin modo list** (~74k filas). | **S16:O11 RIPS/Obs** \| **S4:O3 Atender** \| **S16:O1 Ver** | Sin acceso a CIE-10, documentar impresión diagnóstica en texto y pedir codificación al profesional autorizado |
| `medicine_read` | R | `medicineId` → get; `query` (≥2 chars, tope 50) → search; sin ambos → list activos. | **S22 Medicamentos : O1 Ver** | Redactar `prescriptionText` directamente en texto libre |
| `medicine_write` | W | Crear (`medicineDescription`, `comments?`), actualizar (`medicineId`), archivar (`status: "archived"`, `confirm: true`, sin reactivación). | `create`/`update`: **S22:O2**<br>`archive`: **S22 `[mmd:medicine.delete]`** | Escalar mantenimiento del catálogo a Admin |
| `laboratory_read` | R | `laboratoryId` → get; `query` (≥2 chars, tope 50) → search; sin ambos → list activos. | **S45 Laboratorios : O1 Ver** | Redactar `laboratoryText` directamente en texto libre |
| `laboratory_write` | W | Crear (`laboratoryDescription`, `comments?`), actualizar (`laboratoryId`), archivar (`status: "archived"`, `confirm: true`, sin reactivación). | `create`/`update`: **S45:O2**<br>`archive`: **S45 `[mmd:laboratory.delete]`** | Escalar mantenimiento del catálogo a Admin |
| `formula_read` | R | `formulaId` → get; `query` (≥2 chars) → search; sin ambos → list activos. | **S47 Formulas : O1 Ver** | Redactar `prescriptionText` directamente en texto libre |
| `formula_write` | W | Crear (`prescriptionDescription`, `comments?`), actualizar (`formulaId`), archivar (`status: "archived"`, `confirm: true`, sin reactivación). | `create`/`update`: **S47:O2**<br>`archive`: **S47 `[mmd:prescription.delete]`** | Escalar mantenimiento del catálogo a Admin |

## Permisos granulares de `visit_write` (por pestaña y acción)

`visit_write` valida **tanto** la puerta del modo/acción **como** cada pestaña tocada en el payload:

| Campos / `action` en `visit_write` | Permiso requerido | ¿Permitido si `lock.isLocked`? | ¿Requiere `confirm: true`? |
| :--- | :--- | :---: | :---: |
| Guardado general sin `action` (evolución/RIPS/encabezado) | **S4:O3 Atender** \| **S16:O1 Ver** (+ permiso de cada pestaña) | No (salvo excepciones abajo) | No |
| `medicComments` (Evolución) | **S16:O13** (`ATENCION_EVOLUCION`) | **No** (usar Nota Aclaratoria) | No |
| `cupsId`, `purposeConsultationId`, `externalCauseId`, `diagnosisTypeId`, `procedureScopeId`, `procedurePurposeId`, `surgicalActMethodId`, `rips*`, `icd` | **S16:O11 RIPS / Observaciones** | Solo `action="rips_only"` y `icd` | No (salvo borrar `icd`) |
| `action: "rips_only"` (solo `ripsModalidadAtencionId`, `ripsGrupoServicioId`, `ripsServicioId`, `ripsViaIngresoId`) | **S16:O11 RIPS / Observaciones** | **Sí** (no fuerza `StatusId=4`) | No |
| `icd: { icdId, status: "archived" }` | **S16:O11** + **S16 `[mmd:appointment.icd.delete]`** | **Sí** (puede activar `NeedsClarificationNote`) | **Sí** |
| `measures` (`{ [MeasureName]: value }`) | **S16:O12 Registros Médicos** | **No** | No |
| `medicalRecord` (`{ Field<id>: value }`) | Puerta `visit_write` (`S4:O3` \| `S16:*`) | **No** | No |
| `quantityAppointment` (+ `patientsTreatmentsMedicinesId`) | **S16:O14 Control de Tratamiento** | **No** | No |
| `action: "session_execute"` / `"treatment_finish"` (+ `patientsTreatmentsId`) | **S16:O14 Control de Tratamiento** | **No** | **Sí** |
| `action: "session_revert"` (+ `patientsTreatmentsId`) | **S16** \| **S4 `[mmd:appointment.session.revert]`** | **No** | **Sí** |
| `action: "deliver_medicine"` (+ `patientsTreatmentsMedicinesId`, `delivered?`) | **S4:O5 Medicamentos** | **Sí** | No |
| `documentId` + `documentComments` | **S16:O15 Documentos** | **No** | No |
| `documentId` + `documentStatus: "archived"` | **S16:O15** + **`[mmd:appointment.document.delete]`** (o **`[mmd:patient.document.delete]`** si está ligado a orden de venta/pago) | **No** | **Sí** |
| `prescriptionText` / `action: "send_prescription"` (+ `prescriptionId`) | **S16:O16 Fórmula Médica** | **No** | No (confirmar con usuario antes de enviar correo) |
| `laboratoryText` / `action: "send_laboratory"` (+ `laboratoryId`) | **S16:O17 Laboratorios** | **No** | No (confirmar con usuario antes de enviar correo) |
| `medicalOrderText` / `action: "send_medical_order"` (+ `medicalOrderId`) | **S16:O33 Orden Médica** | **No** | No (confirmar con usuario antes de enviar correo) |
| `noteText` + `noteType: "explanatory"` (predeterminado) | Puerta `visit_write` (sin op extra de pestaña) | **Sí** (insert-only) | No |
| `noteText` + `noteType: "nursing"` | **S16:O25 Notas de Enfermería** | **Sí** | No |

## Brechas típicas de roles semilla en Historia Clínica

- **Rol 3 (`Médico`):** tiene `S4:O3`, `S4:O5` y `S16:O11–O17`, pero **NO tiene `S16:O25` (Notas de Enfermería), `S16:O33` (Orden Médica), `S18`/`S53` (reportes), catálogos `S22`/`S45`/`S47` ni marcadores `[mmd:*.delete]` / `session.revert`**.
- **Rol 4 (`Asistente`):** tiene `S4:O3`, `S4:O5`, `S16:O11–O17` + `O33` y `S18`, pero **NO tiene `S16:O25`, `S53`, catálogos `S22`/`S45`/`S47` ni eliminaciones**.
- **Rol 2 (`Solo Lectura`) y Rol 5 (`Supervisor`):** solo tienen `S16:O33` en pantalla 16 y **NO** tienen `S4:O3` ni `S16:O1` (no pueden abrir `visit_read`).
