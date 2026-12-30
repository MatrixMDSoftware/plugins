# Herramientas MCP y matriz de permisos — `matrixmd-consentimientos`

Todas las herramientas clínicas requieren `tenantslug` (de `tenant_list`) como primer argumento, excepto `whoami` y `tenant_list`. El rol `Administrador` (`RoleId = 1`) pasa automáticamente todas las verificaciones de pantalla/operación.

## Inventario exacto de las 5 herramientas

| Herramienta | Tipo | Modos / Parámetros clave | Permiso exacto (Pantalla : Operación) | Fallback sin permiso |
| :--- | :--- | :--- | :--- | :--- |
| `whoami` | R | Sin argumentos. Identidad y alcances del token. | Solo OAuth (`mcp.tenant`) | N/A |
| `tenant_list` | R | Sin argumentos. Lista de `tenantslug` autorizados. | Solo OAuth (`mcp.tenant`) | N/A |
| `permissions_list` | R | `tenantslug`. Rol y herramientas concedidas en la clínica. | Membresía en `tenantslug` | N/A |
| `consent_read` | R | Sin `documentAssentId` → listar o buscar (`query`) plantillas activas (paginación 20/100); con `documentAssentId` → obtener contrato de campos activos (`Fields[]`). **No devuelve documentos ya firmados de pacientes.** | `list`/`search`: **S41 Consentimientos Informados : O1 Ver**<br>`get`: **S42 Campos de Consentimiento Informado : O1 Ver** | Si tiene S41 sin S42: identificar plantilla y entregar ID para recepción. Sin S41: recopilar datos del caso y escalar a Asistente/Admin |
| `consent_write` | W | `action: "build"` (`documentAssentId`, `values?`, `selections?`) → valida campos, resuelve `AUT`/`REL` y devuelve `FileKey`;<br>`action: "sign"` (`documentAssentId`, `fileKey`, `fieldName`, `fileData` JPEG ≤1 MiB, `values?`, `selections?`) → guarda una firma `FIR` y reconstruye la vista previa;<br>`action: "save"` (`documentAssentId`, `fileKey`, `patientId`, `confirm: true`) → genera y sella el PDF final para un paciente activo. | `build`: **S42 Campos de Consentimiento Informado : O2 Editar**<br>`sign` / `save`: **S43 Vista de Consentimiento Informado : O2 Editar** | Si tiene S42 sin S43: completar `build` y entregar `FileKey` + `PatientId` a Asistente/Legacy Web para firma y guardado final |

## Distribución en roles semilla de MatrixMD

| Rol semilla | S41 (`list`/`search`) | S42 (`get` / `build`) | S43 (`sign` / `save`) | Estrategia recomendada |
| :--- | :---: | :---: | :---: | :--- |
| **Rol 1 (`Administrador`)** | Sí | Sí | Sí | Flujo completo en MCP o Legacy Web |
| **Rol 4 (`Asistente`)** | Sí | Sí | Sí | Flujo completo presencial en MCP (y remoto en Legacy Web) |
| **Rol 6 (`Custom` semilla)** | Sí | Sí | **No** | Ejecutar `consent_read` + `consent_write(action='build')` y entregar `FileKey` para cierre en S43 / Legacy Web |
| **Rol 3 (`Médico`)** | **No** | **No** | **No** | Preparar resumen clínico (paciente, procedimiento, riesgos), registrar nota en Historia Clínica y delegar emisión a Asistente |
| **Rol 2 (`Solo Lectura`) / Rol 5 (`Supervisor`)** | **No** | **No** | **No** | Explicar permiso faltante (S41/S42/S43) y derivar a Asistente o Administrador |

## Permisos fuera de MCP (solo Legacy Web / Creador)

- Eliminar consentimiento firmado de un paciente: `S41 [mmd:consent.patient.delete]`.
- Cancelar una solicitud de firma remota: `S41`/`S43 [mmd:consent.remote.cancel]`.
- Eliminar plantillas o campos de consentimientos: `S41`/`S42 [mmd:consent.template.delete]`.
