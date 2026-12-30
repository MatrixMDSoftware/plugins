---
name: matrixmd-pacientes
description: Gestiona pacientes, datos demográficos de Colombia, EPS, afiliaciones SGSSS y paquetes de tratamientos asignados en MatrixMD mediante el servidor MCP de clínica. Úsala para buscar, crear (completo o rápido), actualizar o archivar pacientes, consultar catálogos de identificación/geografía/EPS y administrar tratamientos de pacientes (patient registration, demographics, EPS, patient treatments, deduplication). No sirve para agendar citas (usa matrixmd-agenda-y-citas), registrar evolución o historia clínica (usa matrixmd-historia-clinica), firmar consentimientos (usa matrixmd-consentimientos) ni facturar ventas (usa matrixmd-ventas-y-facturacion).
---

# Pacientes, Demografía y Tratamientos de MatrixMD

Administra el registro maestro de pacientes, sus catálogos demográficos colombianos (identificación DIAN/SGSSS, geografía, EPS) y los paquetes de tratamientos asignados al paciente, adaptándose al perfil de permisos de cada usuario sin bloquear la operación.

## 1. Conexión MCP y arranque

- **Servidor MCP incluido:** `matrixmd` (Streamable HTTP `https://mcp.matrixmdsoftware.com/mcp`, OAuth 2.0 PKCE + DCR, alcance `mcp.tenant`). En instalaciones independientes (`npx skills`), configura este servidor MCP antes de ejecutar herramientas.
- **Secuencia de inicio obligatoria:**
  1. Llama `whoami` si necesitas confirmar identidad, alcances o superficie.
  2. Llama `tenant_list` para obtener los `tenantslug` autorizados; pasa `tenantslug` como primer argumento en cada herramienta clínica.
  3. Llama `permissions_list(tenantslug)` al inicio de flujos sensibles o inmediatamente después de recibir `permission_denied` para conocer el rol y las herramientas concedidas.

## 2. Flujo de negocio real

### A. Buscar y deduplicar antes de crear
1. Siempre busca primero con `patient_read(tenantslug, query=...)` por número de documento, nombre, apellido o `PatientId` para evitar duplicados.
2. **Limitación real de búsqueda en MCP:** `patient_read` en modo `search` filtra solo por `PatientId`, `Identification`, `Name`, `LastName` y `Name + ' ' + LastName` (pacientes `Active=1`); **no busca por teléfono ni por correo**. Si solo tienes teléfono o correo, pide documento o nombre completo, o pagina con `patient_read(tenantslug)` si el listado es pequeño.
3. Si el paciente existe, lee el detalle completo con `patient_read(tenantslug, patientId=...)`.

### B. Elegir creación rápida vs. creación completa
1. **Creación rápida (`patient_create_basic` — equivale a «Paciente Nuevo» del calendario):**
   - Úsala para recepción/agendamiento rápido o cuando el perfil tiene permiso de calendario (`Calendario de Citas / Editar`) pero no de edición completa de pacientes.
   - Campos mínimos: `patientName` (o `firstName`), `lastName` (o `firstLastName`) y `phone`. Acepta los **4 nombres IHCE** (`firstName`, `secondName`, `firstLastName`, `secondLastName`) y opcionalmente `email`.
   - `organizationTypeId` toma por defecto *Persona natural* y `regimeTypeId` toma *No responsable de IVA*.
   - **Regla colombiana / tenant (`SystemParams ParamId=10`):** si la clínica exige identificación en creación rápida (activo por defecto), **debes enviar `identificationTypeId` e `identification` juntos** (enviar solo uno siempre falla).
2. **Creación completa (`patient_write` sin `patientId`):**
   - Resuelve primero todos los IDs activos con `clinic_list_read` (nunca fijes IDs de memoria entre tenants). Para ciudades, consulta primero `states` y pasa `stateId` al listar `cities` (si la ciudad no pertenece al departamento falla con `city_not_in_state`).
   - Exige **13 campos obligatorios:** `identificationTypeId`, `identification`, `patientName`, `lastName`, `gender`, `birthDate` (`YYYY-MM-DD`), `organizationTypeId`, `regimeTypeId`, `residenceAreaId`, `stateId`, `cityId`, `phone`, `email`.
   - Opcionales recomendados para Colombia/RIPS/IHCE: `address`, `epsId`, `affiliateTypeId`, `patientTypeId`, `bloodGroupCode`, `maritalStatusCode`, `contactWay`.
   - Valida duplicado activo por `(IdentificationTypeId, Identification)` y sincroniza automáticamente las 4 partes del nombre IHCE.

### C. Actualizar, archivar y consultar antecedentes
1. **Actualizar (`patient_write` con `patientId`):** patch parcial sobre campos enviados. **Cuidado:** `patient_write` (modo actualización) no verifica duplicados de identificación al cambiar el documento; busca primero con `patient_read(query=nuevoDocumento)` antes de editar `identification`.
2. **Archivar / reactivar (`patient_write` con `patientId` + `status: "archived"|"active"` + `confirm: true`):** cambia `Active` tanto en `Patients` como en `PersonalData`.
3. **Catálogo de EPS (`eps_read`, `eps_write`):** usa `clinic_list_read(list='eps')` para obtener `epsId` al registrar pacientes; usa `eps_read`/`eps_write` solo para administrar el maestro de EPS (crear, renombrar o archivar con `confirm: true`, sin reactivación).
4. **Vínculos de historial y alcance UI:** la línea de tiempo consolidada/PDF (`#!/MedicalHistory/:patientId`), contactos de emergencia, foto del paciente y campos demográficos extendidos RDA (`BirthTime`, etnia, discapacidad) viven en Legacy Web. Desde MCP, reconstruye el historial combinando `patient_read`, `patient_treatment_read` y (en sus habilidades hermanas) `appointment_read` + `visit_read`.

### D. Asignar y administrar paquetes de tratamientos del paciente
1. Consulta el catálogo con `treatment_read` (si el usuario tiene acceso) para obtener `treatmentId` y sesiones sugeridas.
2. Revisa asignaciones actuales del paciente con `patient_treatment_read(tenantslug, patientId=...)` o detalle con `patient_treatment_read(tenantslug, patientsTreatmentsId=...)`.
3. **Regla de dos pasos en `patient_treatment_write`:**
   - **Crear** (sin `patientsTreatmentsId`): exige `patientId`, `treatmentId`, `startDate` (`YYYY-MM-DD`) y `scheduledAppointments` (`>= 0`). **No envíes `medicines` ni `removeMedicineIds` al crear** (el backend lo rechaza hasta que exista `PatientsTreatmentsId`). Omite `cost` para copiar automáticamente `Treatments.Cost`.
   - **Actualizar** (con `patientsTreatmentsId`): permite ajustar `startDate`, `scheduledAppointments`, `cost` y gestionar `medicines[]` / `removeMedicineIds[]`. `treatmentId` es de solo creación; las asignaciones ya finalizadas (`EndDate` lleno) no pueden editarse ni archivarse.
   - Ejecutar/reversar sesiones o finalizar el paquete se hace dentro de una cita en `matrixmd-historia-clinica` (`visit_write`), no aquí; generar órdenes de venta se hace en `matrixmd-ventas-y-facturacion`.

Consulta el detalle de herramientas, catálogos colombianos y códigos en [Herramientas y permisos](references/herramientas-y-permisos.md) y [Catálogos de Colombia y tratamientos](references/catalogos-colombia-y-tratamientos.md).

## 3. Manejo no bloqueante de permisos (RBAC)

- **Regla de oro:** ante `{ error: "permission_denied" }`, **nunca reintentes la misma herramienta**. Lee `required` y `allowedOnThisScreen`, o llama `permissions_list(tenantslug)` una vez, y toma una ruta alternativa:
  1. **Sin `Pacientes / Ver` (Pantalla 7 op 1) pero con `Buscar Paciente / Ver` (Pantalla 2 op 1):** `patient_read` en modo `list`/`get` falla, pero `patient_read(query=...)` **sí funciona** porque usa Pantalla 2 op 1.
  2. **Sin `Pacientes / Editar` (Pantalla 7 op 2) pero con `Calendario de Citas / Editar` (Pantalla 4 op 2):** cambia automáticamente de `patient_write` a **`patient_create_basic`**. `clinic_list_read` también concede `identificationTypes`, `organizationTypes` y `regimeTypes` con Pantalla 4 op 2. Indica al usuario que complete geografía/EPS luego en la pantalla `Pacientes`.
  3. **Sin `Tratamientos/Valor (Editar)` (Pantalla 7 op 18):** en `patient_treatment_write`, **omite el campo `cost`** para que el sistema tome el valor del catálogo sin error (si el usuario pidió un precio manual, crea la asignación sin `cost` o entrega el valor solicitado para que un administrador lo ajuste).
  4. **Sin `Tratamientos/Valor (Ver)` (Pantalla 7 op 19):** `patient_treatment_read` responde con éxito omitiendo `Cost`/`BaseCost`/`IsManualCost`. No reportes fallo; aclara que los precios están ocultos para su perfil.
  5. **Sin `EPS / Ver` (Pantalla 49 op 1):** usa `clinic_list_read(list='eps')` (solo exige Pantalla 7 op 1) para buscar EPS existentes; si falta crear una EPS nueva, solicita a un administrador con `EPS / Editar`.
  6. **Sin `Tratamientos / Ver` (Pantalla 20 op 1):** si necesitas asignar un tratamiento y el usuario conoce el `treatmentId` o ya existe en otro paciente, continúa; de lo contrario, pide el ID o solicita soporte de un perfil con `Tratamientos / Ver`.
  7. **Sin permisos destructivos (`[mmd:patient.delete]`, `[mmd:patient.treatment.delete]`, `[mmd:eps.delete]`):** nunca reintentes archivar/eliminar; explica exactamente qué pantalla y operación faltan y ofrece alternativas no destructivas (p. ej. actualizar datos o entregar un resumen listo para el administrador).

## 4. Confirmación obligatoria

Pide confirmación explícita al usuario **antes** de ejecutar cualquier acción con `confirm: true` o de alto impacto:
- Archivar o reactivar un paciente (`patient_write` con `status: "archived"|"active"` y `confirm: true`).
- Archivar una EPS (`eps_write` con `status: "archived"`, `confirm: true` — **irreversible**, sin reactivación).
- Archivar un paquete de tratamiento asignado (`patient_treatment_write` con `status: "archived"`, `confirm: true` — **irreversible**, sin reactivación) o quitar medicamentos (`removeMedicineIds`).
- Modificar `identificationTypeId` o `identification` en un paciente con historial activo (verifica duplicados antes).
