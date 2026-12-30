---
name: matrixmd-historia-clinica
description: "Atiende consultas y procedimientos clínicos (Historia Clínica / Atención de Cita) en MatrixMD vía MCP: evolución médica, registros médicos/medidas, antecedentes, diagnósticos CIE-10, procedimientos CUPS y campos RIPS, fórmulas médicas, laboratorios, órdenes médicas, notas aclaratorias y de enfermería, ejecución/reversión de sesiones de tratamiento, entrega de medicamentos, envío por correo y catálogos de medicamentos/laboratorios/fórmulas (clinical records, encounters, evolutions, ICD-10, CUPS, prescriptions, medical orders, nursing notes). Nunca cierra la atención (cierre exclusivo del especialista en Web UI). No sirve para agendar citas (usa matrixmd-agenda-y-citas), crear pacientes (usa matrixmd-pacientes), firmar consentimientos (usa matrixmd-consentimientos) ni emitir lotes RIPS/facturas (usa matrixmd-rips-y-cobros-entidades)."
---

# Historia Clínica y Atención de Cita en MatrixMD

Acompaña la documentación clínica completa de una cita (`#!/Appointment/:id`), el cumplimiento de inmutabilidad colombiana (Resolución 1995 de 1999 e IHCE/RDA), la codificación CIE-10/CUPS y la gestión de catálogos clínicos de soporte, dividiendo las escrituras por pestaña para nunca bloquear el flujo por un permiso parcial.

## 1. Conexión MCP y arranque

- **Servidor MCP incluido:** `matrixmd` (Streamable HTTP `https://mcp.matrixmdsoftware.com/mcp`, OAuth 2.0 PKCE + DCR, alcance `mcp.tenant`). En instalaciones independientes (`npx skills`), configura este servidor MCP antes de invocar herramientas.
- **Arranque estándar:**
  1. `whoami` para verificar usuario y alcances si hace falta.
  2. `tenant_list` para obtener el `tenantslug` autorizado (primer argumento en toda herramienta clínica).
  3. `permissions_list(tenantslug)` al iniciar atención o tras cualquier `permission_denied` para saber qué pestañas clínicas están habilitadas para el perfil.

## 2. Flujo de negocio real

### A. Cargar el expediente de la cita y verificar estado de bloqueo
1. Llama `visit_read(tenantslug, appointmentId=...)`. Devuelve el encabezado de la cita, el objeto **`lock`** (`{ isClosed, ihceLocked, isOlderThan24Hours, isLocked, message }`), `closeAppointment: { allowed: false }` y las **12 pestañas**: `medicalRecord` (antecedentes `Field{id}` del paciente), `rips`, `icd`, `measures`, `evolution` (`medicComments`), `treatments`, `documents`, `prescriptions`, `laboratories`, `medicalOrders`, `explanatoryNotes` y `nursingNotes`.
2. **Inspecciona `lock` antes de escribir:**
   - Si `lock.isLocked === true` (cita cerrada `IsClosed=1` **o** pasaron **> 24 horas** desde `EndDateTime`), **están bloqueados** evolución, medidas, antecedentes, fórmulas, laboratorios, órdenes médicas, documentos, sesiones y envíos por correo.
   - **Únicas acciones permitidas bajo bloqueo (`isLocked: true`):**
     1. `visit_write` con `noteText` (`noteType: "explanatory"` — **Nota Aclaratoria**, mecanismo legal obligatorio en Colombia para corregir o complementar una historia cerrada; o `noteType: "nursing"` con permiso op 25).
     2. `visit_write` con `action: "rips_only"` (corrección de campos administrativos RIPS).
     3. `visit_write` con `icd` (corrección de códigos CIE-10).
     4. `visit_write` con `action: "deliver_medicine"` (entrega de medicamentos del tratamiento).
   - **Regla IHCE (`NeedsClarificationNote: true`):** si corriges datos RIPS o diagnósticos CIE-10 en una atención bloqueada por IHCE (`ihceLocked: true`) y el servidor devuelve `NeedsClarificationNote: true`, **agrega de inmediato una Nota Aclaratoria** (`noteType: "explanatory"`) justificando el cambio.

### B. Buscar códigos CIE-10, CUPS y catálogos clínicos (sin volcar tablas)
- **CIE-10:** usa `icd_read(tenantslug, query=...)` o `visit_read(tenantslug, query=..., catalog='icd')` (mínimo 2 caracteres, tope 50 resultados; nunca existe modo `list` sobre la tabla de ~74k códigos). Usa `icd_read(tenantslug, icdId=...)` para leer un registro puntual.
- **CUPS:** usa `visit_read(tenantslug, query=..., catalog='cups')` (mínimo 2 caracteres).
- **Catálogos clínicos de apoyo:** `formula_read`/`formula_write` (plantillas de fórmulas, S47), `laboratory_read`/`laboratory_write` (laboratorios, S45) y `medicine_read`/`medicine_write` (medicamentos, S22). Nota: el catálogo de plantillas de Órdenes Médicas (S9011) no tiene herramienta MCP propia; redacta `medicalOrderText` directamente en `visit_write`.

### C. Registrar la atención con `visit_write` (¡divide por pestaña!)
- **REGLA CRÍTICA — Divide `visit_write` por pestaña clínica:** el servidor valida permisos de **todas** las pestañas incluidas en una misma llamada y rechaza la llamada completa si falta un solo permiso (por ejemplo, el perfil semilla `Médico` tiene S16 op 11–17, pero **no** tiene `Orden Médica` op 33 ni `Notas de Enfermería` op 25). Envía llamadas separadas por pestaña o agrupa solo pestañas confirmadas.
- **Efecto sobre `StatusId`:** cualquier guardado normal en `visit_write` sin `action` (p. ej. `medicComments` o campos RIPS) ejecuta `Appointments.Update` y **fuerza `StatusId = 4` (*Atendida*)** + estampa `OpenedAt`. En cambio, `action: "rips_only"` actualiza solo campos RIPS 2275 **sin** forzar `StatusId = 4`.
- **Campos principales por pestaña:**
  - **Evolución:** `medicComments` (etiqueta configurable en clínica vía `SystemParams ParamId=11`).
  - **RIPS / CUPS:** `cupsId` + campos de **Consulta (AC / Tipo 1)** (`purposeConsultationId`, `externalCauseId`, `diagnosisTypeId`, `ripsModalidadAtencionId`, `ripsGrupoServicioId`, `ripsServicioId`) o de **Procedimiento (AP / Tipo 2)** (`procedureScopeId`, `procedurePurposeId`, `surgicalActMethodId`, `ripsViaIngresoId`; `purposeConsultationId` está deshabilitado en procedimientos).
  - **Diagnósticos CIE-10 (`icd`):** insertar `{ icdCode, comments?, isMainIcd? }`; actualizar `{ icdId, ... }`; eliminar `{ icdId, status: "archived" }` + `confirm: true`. Marcar `isMainIcd: true` desmarca automáticamente los demás diagnósticos principales de la cita.
  - **Registros médicos (`measures`) y Antecedentes (`medicalRecord`):** mapas clave-valor (`{ [MeasureName]: valor }` y `{ ["Field"+id]: valor }`; los formularios y widgets como odontograma/escala de severidad se configuran en `clinic-history-web`).
  - **Fórmula, Laboratorios y Orden Médica:** `prescriptionText` (+ `prescriptionId?`), `laboratoryText` (+ `laboratoryId?`), `medicalOrderText` (+ `medicalOrderId?`). Texto vacío se omite. **La fórmula médica es texto clínico y NO descuenta inventario ni marca entrega.**
  - **Control de tratamiento y medicamentos:** `quantityAppointment` + `patientsTreatmentsMedicinesId` fija la cantidad planeada en consulta; `action: "session_execute"` / `"session_revert"` / `"treatment_finish"` actúan sobre `patientsTreatmentsId` (requieren `confirm: true`); `action: "deliver_medicine"` marca `delivered: true|false` en dispensación (permiso calendario op 5).
  - **Documentos adjuntos (`documentId`):** solo permite editar `documentComments` o archivar (`documentStatus: "archived"`, `confirm: true`). La carga de archivos binarios es exclusiva de Legacy Web.
  - **Envío por correo:** `action: "send_prescription"` (con `prescriptionId`), `"send_laboratory"` (con `laboratoryId`) o `"send_medical_order"` (con `medicalOrderId`). El documento **debe haberse guardado primero** en esa cita y la cita no debe estar bloqueada; devuelve `EmailStatus: "queued"` (encolado, no entrega garantizada).

### D. Cierre de atención y reportes clínicos
- **MCP NUNCA cierra la atención:** `action: "close"` e `IsClosed` están bloqueados por diseño. Tras completar y verificar las pestañas en `visit_read`, indica al especialista que pulse **«Cerrar Atención»** bajo su propia sesión en Legacy Web (donde corren las validaciones bloqueantes de IHCE/RIPS y se firma/sella el PDF RDA con su firma PNG) o recuerda que el cierre automático IHCE opera a las 24 horas en clínicas habilitadas.
- **Reportes clínicos (`visit_read(report=...)`):** `report: "appointments"` (S18) y `report: "nursing_notes"` (S53), ambos con `startDate` + `endDate` (`YYYY-MM-DD`) y paginación (`limit` 50/200, `offset`/`hasMore`/`nextOffset`).

Revisa el detalle técnico en [Herramientas y permisos](references/herramientas-y-permisos.md) y [Cierre, bloqueo y cumplimiento Colombia](references/cierre-bloqueo-y-cumplimiento-colombia.md).

## 3. Manejo no bloqueante de permisos (RBAC)

- **Nunca reintentes un tool o pestaña que devolvió `permission_denied`.** Usa `required`, `allowedOnThisScreen` y `permissions_list(tenantslug)`:
  1. **Perfil `Médico` (Rol 3) sin `Orden Médica` (`S16:O33`) o `Notas de Enfermería` (`S16:O25`):** guarda normalmente evolución, RIPS, CIE-10, medidas, fórmula y laboratorios en llamadas separadas; para la pestaña denegada, entrega el texto redactado listo para copiar o delegar, indicando el permiso exacto faltante (`Atención de Cita / Orden Médica` o `Notas de Enfermería`).
  2. **Perfil sin acceso a un tab puntual (p. ej. enfermería con solo `S16:O25` o farmacia con solo `S4:O5 Medicamentos`):** ejecuta únicamente la acción permitida (`noteType: "nursing"` o `action: "deliver_medicine"`), sin tocar evolución ni RIPS.
  3. **Sin permisos de catálogos (`medicine_read`, `laboratory_read`, `formula_read`):** omite la consulta al catálogo y redacta directamente el texto clínico en `prescriptionText` / `laboratoryText` / `medicalOrderText`.
  4. **Sin `Reporte de Citas` (`S18:O1`) en `visit_read(report='appointments')`:** sugiere consultar la lista básica de citas con `matrixmd-agenda-y-citas` (`appointment_read`, que solo requiere `S4:O1`).
  5. **Sin permisos destructivos (`[mmd:appointment.icd.delete]`, `[mmd:appointment.document.delete]`, `[mmd:appointment.session.revert]`, `[mmd:medicine.delete]`, etc.):** no reintentes eliminar ni reversar; documenta el ajuste mediante Nota Aclaratoria (`noteType: "explanatory"`) cuando corresponda y escala al administrador.

## 4. Confirmación obligatoria

Pide confirmación explícita al usuario **antes** de ejecutar:
- `visit_write` con `action: "session_execute"`, `"session_revert"` o `"treatment_finish"` (exigen `confirm: true`; afectan sesiones, stock o cierran el paquete).
- Eliminar un diagnóstico (`icd.status: "archived"`, `confirm: true`) o un documento adjunto (`documentStatus: "archived"`, `confirm: true`).
- Enviar documentos clínicos por correo al paciente (`action: "send_prescription"`, `"send_laboratory"`, `"send_medical_order"`): verifica antes que el documento esté guardado y muestra el destino/tipo de documento.
- Archivar un registro en `medicine_write`, `laboratory_write` o `formula_write` (`status: "archived"`, `confirm: true` — **irreversible**, sin reactivación).
