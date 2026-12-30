---
name: matrixmd-consentimientos
description: Consulta plantillas activas de consentimientos informados, valida sus campos dinámicos, genera la vista previa HTML, incorpora firmas JPEG capturadas presencialmente y guarda el PDF sellado en la ficha del paciente en MatrixMD vía MCP (informed consents, consent templates, signing flow, PDF generation, patient linking). No sirve para crear o editar plantillas HTML (se hace en el Creador de Consentimientos / Web UI), ni para listar PDFs históricos ya firmados, ni para emitir firma remota por WhatsApp OTP ni subir escaneos físicos (exclusivos de Legacy Web). Nunca firmes ni consientas en nombre de otra persona.
---

# Consentimientos Informados en MatrixMD

Ejecuta el flujo presencial de diligenciamiento, vista previa, firma y guardado final de consentimientos informados (`DocumentsAssent`), garantizando validez legal (sello criptográfico ES256 JWS + QR de verificación), manejo seguro de campos y degradación ordenada cuando el usuario carece de permisos de firma o la clínica usa flujos remotos/escaneados.

## 1. Conexión MCP y arranque

- **Servidor MCP incluido:** `matrixmd` (Streamable HTTP `https://mcp.matrixmdsoftware.com/mcp`, OAuth 2.0 PKCE + DCR, alcance `mcp.tenant`). En instalaciones independientes (`npx skills`), configura este servidor MCP antes de invocar herramientas.
- **Arranque estándar:**
  1. `whoami` para confirmar identidad y alcances cuando haga falta.
  2. `tenant_list` para obtener el `tenantslug` autorizado (primer argumento en toda herramienta clínica).
  3. `permissions_list(tenantslug)` al iniciar o tras cualquier `permission_denied` para verificar qué pantallas de consentimientos tiene activas el perfil (41, 42 y/o 43).

## 2. Flujo de negocio real (4 pasos en MCP)

### Paso 1 — Descubrir la plantilla activa (`consent_read`)
- Lista o busca plantillas activas (Pantalla 41) con `consent_read(tenantslug, query=...)`.
- **Alcance real:** `consent_read` devuelve **únicamente metadatos de plantillas y campos**; **NO** consulta ni descarga consentimientos ya firmados de un paciente (`Patients_DocumentsAssent`).

### Paso 2 — Leer el contrato exacto de campos (`consent_read`)
- Llama `consent_read(tenantslug, documentAssentId=...)` (Pantalla 42) para obtener todos los campos activos: `DocumentsAssentFieldName`, `DocumentsAssentFieldType`, `Required`, `DocumentsAssentFieldController` y relaciones `REL`.
- **Reglas estrictas de tipos de campo en MCP:**
  - `TXT` / `EDI`: texto libre.
  - `NUM`: valor numérico válido.
  - `DAT`: fecha en **`YYYY-MM-DD`** (el motor la formatea `dd/MM/yyyy` en el HTML).
  - `YON`: estrictamente **`"SI"`** o **`"NO"`** (rechaza booleanos o variantes).
  - `AUT`: entidad vinculada en `selections: [{ fieldName, resourceId }]` para controladores `Patients`, `Medics` o `Treatments`. La selección `Patients` determina el `PatientId` del documento.
  - `REL`: campos derivados de un `AUT` (p. ej. tipo y número de identificación del paciente o especialista). **El servidor los resuelve automáticamente — NUNCA los incluyas en `values`** o fallará con `Unknown or read-only consent field`.
  - `FIR`: campo de firma manuscrita capturada (`action: "sign"`).
- **Gotcha crítico (`FPS` — Firma Profesional Guardada):** si la plantilla contiene un campo tipo `FPS`, el flujo MCP `consent_read(documentAssentId)` / `consent_write` falla actualmente con `'The consent has invalid field metadata.'` (porque `FPS` solo está habilitado en el renderizador de Legacy Web). En ese caso, detén el intento en MCP y guía al personal a diligenciar ese consentimiento desde Legacy Web (`#!/DocumentsAssent`).

### Paso 3 — Construir la vista previa HTML (`consent_write(action='build')`)
- Envía `documentAssentId`, `values` (todos los campos `Required` que no sean `REL` ni `FIR`) y `selections` (para todos los `AUT`, resolviendo IDs previamente en `matrixmd-pacientes` o `matrixmd-agenda-y-citas` si el usuario no los dio).
- El servidor valida que paciente/especialista/tratamiento estén activos, resuelve los campos `REL`, genera `content/Assents/Temp/{FileKey}.html` y devuelve **`FileKey`** (sin extensión `.html`), `FileName`, `PatientId` y `Values`.

### Paso 4 — Incorporar firma(s) JPEG y guardar PDF definitivo (`consent_write`)
1. **Firmar (`action: "sign"`, opcional por cada campo `FIR`):**
   - **Nunca fabriques, simules ni dibujes una firma por el paciente ni por el especialista.** Solo llama `action: "sign"` cuando el usuario proporcione una imagen real capturada por el firmante.
   - Exige `documentAssentId`, `fileKey` (exacto del `build`, sin `.html`), `fieldName` (campo `FIR` válido de la plantilla), `fileData` (**estrictamente `data:image/jpeg;base64,...`, máximo ~1 MiB decodificado — PNG es rechazado**) **y** vuelve a enviar `values` + `selections` (porque `sign` reconstruye la misma vista previa HTML con la firma incrustada).
   - Repite `action: "sign"` para cada campo `FIR` de la plantilla (p. ej. paciente y especialista).
2. **Guardar y sellar PDF (`action: "save"`, `confirm: true`):**
   - Exige `documentAssentId`, `fileKey`, `patientId` (paciente activo) y `confirm: true`.
   - Convierte el HTML a PDF, estampa el **código QR de verificación (`/{tenant}/App/DocumentVerify/{documentId}`)** y el **sello criptográfico ES256 JWS** (`TenantSignedDocuments` con SHA-256 del PDF), archiva el PDF en `content/Assents/{fileKey}.pdf`, crea el vínculo en `Patients_DocumentsAssent` y encola copia por correo al paciente si la clínica tiene correo habilitado.
3. **Flujos fuera de MCP (guía clara a Legacy Web / Creador):**
   - **Firma remota (paciente no presencial / multifirmante):** desde Legacy Web (`#!/DocumentsAssent`) la clínica emite un enlace temporal con validación de cédula + código OTP de 6 dígitos por WhatsApp + firma PNG + `evidenceSha256` + sello ES256 JWS y QR.
   - **Consentimiento físico escaneado:** desde Legacy Web se carga PDF/PNG/JPEG (≤ 6 MiB), se sanitizan anotaciones y se sella con QR + ES256 JWS.
   - **Crear o editar plantillas HTML:** se realiza en el Creador de Consentimientos (`informed-consent-creator-web`), nunca con `consent_write`.

Revisa la matriz completa en [Herramientas y permisos](references/herramientas-y-permisos.md) y [Campos, firmas y validez legal](references/campos-firmas-y-validez-legal.md).

## 3. Manejo no bloqueante de permisos (RBAC)

Los permisos de consentimientos están divididos en **3 pantallas independientes** (41, 42 y 43). Ante `permission_denied`, **nunca reintentes**; inspecciona `required` / `permissions_list(tenantslug)` y adapta el flujo:
1. **Tiene S41 (`consent_read` list) + S42 (`consent_read` get + `consent_write(action='build')`), pero NO tiene S43 (`Vista de Consentimiento / Editar`):**
   - **Caso común en perfiles `Custom` (Rol 6).** Completa `consent_read` + `consent_write(action='build')` para dejar la vista previa validada y lista, y entrega el `FileKey`, `DocumentAssentId` y `PatientId` a recepción (`Asistente`) o Legacy Web para capturar firmas y ejecutar `save`.
2. **Médico (`Rol 3`) o Supervisor (`Rol 5`) sin pantallas 41–43:**
   - No falla el acompañamiento clínico: recopila los datos clínicos necesarios (paciente, procedimiento/tratamiento, riesgos explicados), sugiere documentar la conversación en Historia Clínica (`matrixmd-historia-clinica`) y entrega un resumen estructurado para que recepción (`Asistente`, que sí trae S41–S43 por defecto) emita el consentimiento presencial o remoto en Legacy Web.
3. **Solo tiene S41:O1 sin S42:O1/O2:**
   - Identifica la plantilla correcta por nombre (`consent_read(query=...)`) y entrega su `DocumentAssentId` junto con los datos del paciente para que un perfil con S42/S43 la diligencie.
4. **Plantilla con campo `FPS` o paciente remoto sin firma presencial JPEG:**
   - Nunca bloquees al usuario ni improvises una firma; redirige de inmediato a Legacy Web (`#!/DocumentsAssent`) indicando exactamente el nombre de plantilla, `PatientId` y campos listos para firma remota (WhatsApp OTP) o escaneo.

## 4. Confirmación obligatoria

Solicita confirmación explícita al usuario **antes** de ejecutar:
- `consent_write(action='save', confirm=true)`: genera y archiva el PDF legalmente sellado en el expediente del paciente y puede encolar un correo automático al paciente. Confirma nombre de la plantilla, nombre e ID del paciente, `fileKey` y que todas las firmas requeridas ya estén incorporadas (o que el usuario desea guardar sin firma `FIR` de forma deliberada).
- Nunca ejecutes `action: "sign"` sin una captura JPEG genuina provista por el firmante.
