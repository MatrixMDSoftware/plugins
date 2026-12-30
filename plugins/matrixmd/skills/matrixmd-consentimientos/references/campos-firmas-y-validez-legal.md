# Campos dinámicos, firmas, modalidades y validez legal

## 1. Tipos de campo (`DocumentsAssentFieldTypes`) en MCP

| Código | Comportamiento en `consent_write` | Formato / Reglas |
| :---: | :--- | :--- |
| `TXT` | Texto corto en `values[fieldName]` | Máx. 20.000 caracteres |
| `EDI` | Texto largo / riesgos / observaciones en `values[fieldName]` | Máx. 20.000 caracteres |
| `NUM` | Valor numérico en `values[fieldName]` | Debe ser número finito válido (`Number.isFinite`) |
| `DAT` | Fecha en `values[fieldName]` | **Estricto `YYYY-MM-DD`** (el motor lo renderiza como `dd/MM/yyyy`) |
| `YON` | Sí/No en `values[fieldName]` | **Estricto `"SI"` o `"NO"`** |
| `AUT` | Autocompletar en `selections: [{ fieldName, resourceId }]` | Controladores soportados: `Patients` (`PatientId`), `Medics` (`MedicId`), `Treatments` (`TreatmentId`) activos. Máx. 50 selecciones |
| `REL` | Propiedad derivada automáticamente de un `AUT` (ej. tipo/número de identificación del paciente o especialista) | **Solo lectura del servidor.** Nunca incluir en `values` (error: `Unknown or read-only consent field`) |
| `FIR` | Firma manuscrita capturada mediante `action: "sign"` | **`data:image/jpeg;base64,...`** máx. ~1 MiB decodificado (`MAX_SIGNATURE_DATA_URL_LENGTH = 1_500_000` chars). No es exigido durante `build` |
| `FPS` | Firma profesional guardada (PNG del especialista) | **No soportado por el servidor MCP actual** (devuelve `'The consent has invalid field metadata.'`). Usar Legacy Web para plantillas con `FPS` |

### Errores frecuentes en `consent_write` y solución
- `Unknown or read-only consent field: <campo>` → eliminarlo de `values` (suele ser un campo `REL` o un nombre inactivo).
- `Consent selection field is not an autocomplete` → mover el campo de `selections` a `values` (solo `AUT` va en `selections`).
- `Required consent field is missing: <campo>` → completar el campo faltante antes de reintentar `build`.
- `The consent has invalid field metadata.` → la plantilla contiene un tipo no habilitado en MCP (comúnmente `FPS`); continuar en Legacy Web.
- `The signature must be a JPEG data URL no larger than 1 MiB.` → convertir/capturar la firma como `data:image/jpeg;base64,...` dentro del límite (o usar firma remota en Legacy Web, que acepta PNG).
- `The active patient does not exist.` → verificar que el `patientId` esté activo (`Active = 1`).

## 2. Comparativa de las 3 modalidades de consentimiento en MatrixMD

| Modalidad | Dónde se ejecuta | Verificación / Firma | Evidencia y sellado legal |
| :--- | :--- | :--- | :--- |
| **Presencial digital** | **MCP (`consent_write`)** o Legacy Web (`#!/DocumentsAssent`) | Campos + `FIR` (JPEG en MCP) + `SavePdf` | PDF con **QR de verificación** (`/{tenant}/App/DocumentVerify/{documentId}`) + **sello criptográfico ES256 JWS** (`TenantSignedDocuments` con `pdfSha256`), archivo en `content/Assents/{fileKey}.pdf`, vínculo en `Patients_DocumentsAssent` y correo automático al paciente si está activo |
| **Remota / Multifirmante** | **Solo Legacy Web** (habilitada por parámetro de sistema) | Enlace opaco por correo → validación de número de identificación (máx. 10 intentos, HMAC) → OTP de 6 dígitos por WhatsApp (`+57...`, vigencia 5 min, máx. 5 intentos, máx. 12 envíos con 1 min de espera) → revisión del HTML congelado → firma **PNG** validada por tinta (≥ 8 píxeles oscuros, ≤ 500 KB, ≤ 2048×1024) | PDF final con `evidenceSha256` (`consent-signing/v1` sobre snapshot + firmas + fechas + verificación + IP/User-Agent), **QR de verificación** + **sello ES256 JWS**, archivado en `RemoteSigned/` y copia por correo |
| **Escaneo físico** | **Solo Legacy Web** | Carga de documento firmado en papel (PDF, PNG o JPEG ≤ 6 MiB; sanitiza anotaciones peligrosas) | `evidenceSha256` (`consent-scan/v1` + `originalSha256` + usuario/fecha de carga) + **QR de verificación** + **sello ES256 JWS** y vínculo en `Patients_DocumentsAssent` |

## 3. Verificación de autenticidad

Cualquier PDF sellado (presencial, remoto o escaneado) puede verificarse mediante su código QR o la ruta `/{tenant}/App/DocumentVerify/{documentId}`, que valida:
1. Integridad criptográfica de la firma JWS (`signatureValid`).
2. Coincidencia del hash SHA-256 del archivo PDF (`fileMatches` y `archiveStatus: "match"` contra almacenamiento).
3. Integridad del bloque de evidencia (`evidenceValid`) para firmas remotas y escaneos.
