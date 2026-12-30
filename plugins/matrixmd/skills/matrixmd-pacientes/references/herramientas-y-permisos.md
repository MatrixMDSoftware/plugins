# Herramientas MCP y matriz de permisos — `matrixmd-pacientes`

Todas las herramientas clínicas requieren `tenantslug` (obtenido de `tenant_list`) como primer argumento, excepto `whoami` y `tenant_list`. El rol `Administrador` (`RoleId = 1`) pasa automáticamente todas las verificaciones de pantalla/operación dentro de su clínica.

## Inventario exacto de herramientas

| Herramienta | Tipo | Modos / Parámetros clave | Permiso exacto (Pantalla : Operación / Marcador) | Fallback sin permiso |
| :--- | :--- | :--- | :--- | :--- |
| `whoami` | R | Sin argumentos. Devuelve `subject`, `clientId`, `tenant`, `tenants`, `scopes`, `surface`. | Solo OAuth (`mcp.tenant`) | N/A |
| `tenant_list` | R | Sin argumentos. Devuelve lista de `tenantslug` del token. | Solo OAuth (`mcp.tenant`) | N/A |
| `permissions_list` | R | `tenantslug`. Devuelve `resolved`, `role`, `tools[]`. | Membresía en `tenantslug` | Si `resolved: false`, el token no tiene usuario mapeado en la clínica |
| `patient_read` | R | `patientId` → get; `query` → search (`PatientId`, `Identification`, `Name`, `LastName`, `Name LastName`; **no teléfono/email**); sin ambos → list (`limit` 20/100, `offset`). | `list`/`get`: **S7 Pacientes : O1 Ver**<br>`search`: **S2 Buscar Paciente : O1 Ver** | Si falla `list`/`get`, usar `query` (`S2:O1`); si falla `search`, usar `patientId` o `list` (`S7:O1`) |
| `patient_write` | W | Sin `patientId` → create (13 campos obligatorios); con `patientId` → update parcial; con `status: "archived"\|"active"` + `confirm: true` → archivar/reactivar. | `create`/`update`: **S7 Pacientes : O2 Editar**<br>`archive`: **S7 Pacientes : `[mmd:patient.delete]`** | Si falla `create` sin `S7:O2`, usar `patient_create_basic` (acepta `S4:O2`). Si falla `archive`, escalar a Admin |
| `patient_create_basic` | W | `patientName` (o `firstName`), `lastName` (o `firstLastName`), `phone`; opcional `secondName`, `secondLastName`, `email`, `organizationTypeId`, `regimeTypeId`; `identificationTypeId` + `identification` juntos si `SystemParams ParamId=10` está activo. | **S7 Pacientes : O2 Editar** **O** **S4 Calendario de Citas : O2 Editar** | Si ambos faltan, preparar ficha con datos recopilados para recepción |
| `clinic_list_read` | R | `list` (o `query`) ∈ `identificationTypes`, `genders`, `maritalStatuses`, `bloodGroups`, `organizationTypes`, `regimeTypes`, `eps`, `affiliateTypes`, `patientTypes`, `residenceAreas`, `states`, `cities` (requiere `stateId`), `taxes` (requiere `taxGroupId` 1/2). Soporta `id`, `query` (búsqueda), `limit`, `offset`. | Base: **S7:O1**<br>`identificationTypes`, `organizationTypes`, `regimeTypes`: **S7:O1** \| **S7:O2** \| **S4:O2**<br>`taxes`: **S7:O1** \| `product_*` \| `treatment_*` | Si falla una lista extendida por falta de `S7:O1`, usar solo las 3 listas permitidas para `patient_create_basic` |
| `eps_read` | R | `epsId` → get; `query` (≥2 chars) → search; sin ambos → list activos. | **S49 EPS : O1 Ver** | Usar `clinic_list_read(list='eps')` (solo requiere `S7:O1`) |
| `eps_write` | W | Sin `epsId` → create (`epsName`); con `epsId` → update; con `status: "archived"` + `confirm: true` → archivar (sin reactivación). | `create`/`update`: **S49 EPS : O2 Editar**<br>`archive`: **S49 EPS : `[mmd:eps.delete]`** | Usar una EPS ya existente vía `clinic_list_read(list='eps')` y escalar la creación/archivo a Admin |
| `treatment_read` | R | `treatmentId` → get (encabezado + `medicines` + `products`); `query` (≥2 chars) → search; sin ambos → list activos. | **S20 Tratamientos : O1 Ver** | Pedir `treatmentId` conocido o revisar tratamientos previos en `patient_treatment_read` |
| `patient_treatment_read` | R | `patientsTreatmentsId` → get (encabezado + `medicines` + `sessions` solo lectura); `patientId` (+ opcional `query` ≥2 chars) → list/search. | **S7 Pacientes : O1 Ver** (oculta `Cost`/`BaseCost`/`IsManualCost` si falta **S7:O19 Tratamientos/Valor Ver**) | Degradación automática: continúa sin mostrar precios |
| `patient_treatment_write` | W | Sin `patientsTreatmentsId` → create (`patientId`, `treatmentId`, `startDate`, `scheduledAppointments`, `cost?`; sin `medicines`); con `patientsTreatmentsId` → update (`startDate`, `scheduledAppointments`, `cost?`, `medicines[]`, `removeMedicineIds[]`); con `status: "archived"` + `confirm: true` → archivar (sin reactivación). | `create`/`update`: **S7:O2**<br>enviar `cost`: requiere además **S7:O18 Tratamientos/Valor Editar**<br>`archive` o `removeMedicineIds`: **S7 `[mmd:patient.treatment.delete]`** | Omitir `cost` para usar el precio del catálogo cuando falte `S7:O18`; no intentar editar registros con `EndDate` |

## Perfiles semilla más frecuentes en clínicas

- **Rol 1 (`Administrador`):** acceso total a las 12 herramientas.
- **Rol 2 (`Solo Lectura`):** solo `patient_read`, `clinic_list_read`, `patient_treatment_read` (sin precios).
- **Rol 3 (`Médico`):** `patient_read`, `patient_write` (crear/editar, sin archivar), `patient_create_basic`, `clinic_list_read`, `patient_treatment_read` (con precios `S7:O19`), `patient_treatment_write` (sin `cost` manual porque no tiene `S7:O18`, sin archivar). No tiene `eps_read`/`eps_write` ni `treatment_read`.
- **Rol 4 (`Asistente`):** igual que Médico más `eps_read`/`eps_write` (crear/editar) y `treatment_read`. No tiene `S7:O18` ni marcadores `[mmd:*.delete]`.
- **Rol 5 (`Supervisor`):** `patient_read`, `patient_write` (crear/editar), `patient_create_basic`, `clinic_list_read`, `patient_treatment_read` (sin precios), `patient_treatment_write` (sin `cost` ni archivar).

## Plantilla de escalamiento cuando falta un permiso

Si una acción queda bloqueada por RBAC, entrega al usuario un bloque breve con:
1. Lo que **sí** se completó (ej. búsqueda, validación de catálogos, creación básica).
2. El permiso faltante exacto tomado de `required.screen` + `required.operation` (y `required.marker` si aplica).
3. Los datos exactos listos para que un `Administrador` o perfil autorizado complete el paso pendiente.
