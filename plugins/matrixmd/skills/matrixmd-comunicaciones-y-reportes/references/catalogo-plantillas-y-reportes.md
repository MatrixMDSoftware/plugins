# Catálogo de Campañas, 11 Reportes, Auditoría y Límites UI

## 1. Reglas de Campañas (`eevee-api` vía `/mcp`)

### Medios e Imágenes IA (`campaign_media_*`)
- Formatos soportados: `jpeg`, `png` (límite de subida 5 MB).
- Relaciones de aspecto en `action="generate"`:
  - `landscape` (1536×1024): recomendado para encabezados de correo y WhatsApp `IMAGE`.
  - `square` (1024×1024): publicaciones o piezas cuadradas.
  - `portrait` (1024×1536): piezas verticales.
- Hasta **4 `referenceMediaIds`** para consistencia visual/marca.
- Errores frecuentes: `402 AiBudgetDenied` (presupuesto de IA agotado), `422 unsupported_funding_route`, `502 ai_provider_unavailable`.

### Correo Electrónico (`email_template_*`)
- Categorías: `marketing` (por defecto — promociones, cumpleaños, campañas) y `transactional` (avisos operativos, recordatorios).
- Variables: sintaxis `{{variable}}` en `subject` y `body` (HTML hasta 50.000 caracteres).
- Envío (`action="send"`): 1 a **200 `recipients`** por llamada, hasta **20 `bcc`**, envío concurrente (6 a la vez) vía SMTP con resultado por destinatario (`ok`, `correlationId`, `from`, `error`).

### WhatsApp Business (`whatsapp_template_*`)
- Nombre: estrictamente `^[a-z0-9_]+$` (sin espacios, tildes ni mayúsculas). Idioma por defecto: `es_CO`.
- Categorías Meta: `MARKETING`, `UTILITY`, `AUTHENTICATION`.
- Encabezado (`header`):
  - `NONE`: sin encabezado.
  - `TEXT`: máx. 60 caracteres; si usa `{{1}}`, incluir `example` obligatorio.
  - `IMAGE`: en `action="create"` exige `headerMediaId` (de `campaign_media_read/write`); en plantillas existentes se asocia/cambia con `action="set_image"` (`templateId`, `mediaId`, `makeDefault`).
- Cuerpo (`body`): máx. 1.024 caracteres con placeholders `{{1}}..{{n}}`. **Siempre suministra `bodyExamples`** en cantidad igual al mayor índice `{{n}}`.
- Pie (`footer`): máx. 60 caracteres, sin variables. Botones (`buttons`): máx. 10 (`QUICK_REPLY`, `URL`, `PHONE_NUMBER`, `COPY_CODE`).
- Estado de aprobación Meta: solo las plantillas con `status = "APPROVED"` pueden despacharse en `action="send"`.
- Envío por lote (`action="send"`): 1 a **500 `recipients`** por lote (`to` con código de país, ej. `573001234567`). Todos los destinatarios deben enviar el mismo número de `parameters` no vacíos. Seguimiento con `whatsapp_template_read(action="send_status", batchId)`.

## 2. Matriz Completa de los 11 Reportes y 2 Catálogos (`report_read`)

Todos los reportes devuelven metadatos de paginación (`totalCount`, `hasMore`, `nextOffset`, `limit` def 50 / máx. 200). **Itera todas las páginas antes de sumar totales.**

| `report` / `catalog` | Pantalla y permiso exacto | Filtros requeridos / opcionales | Uso de negocio |
| :--- | :--- | :--- | :--- |
| `report="sales"` | `S32 Reporte de Ventas : O1 Ver` | `startDate`, `endDate` (`YYYY-MM-DD`) | Órdenes de venta y facturación comercial del período |
| `report="invoicing"` | `S34 Reporte de Facturación : O1 Ver` | `startDate`, `endDate` | Facturas emitidas y estado FEEL |
| `report="treatments_payments"` | `S17 Reporte de Pagos : O1 Ver` | `startDate`, `endDate` | Pagos recaudados y recibos de caja |
| `report="accounts_receivable"` | `S33 Reporte de Cartera : O1 Ver` | `startDate`, `endDate` | Saldos pendientes por cobrar (cartera) |
| `report="financial"` | `S26 Reporte Financiero : O1 Ver` | `date` (`YYYY-MM-DD`, un solo día) | Cierre financiero y flujo diario de caja |
| `report="cost_effectiveness"` | `S63 Informe de Rentabilidad : O1 Ver` | `startDate`, `endDate` | Rentabilidad y margen de servicios/tratamientos |
| `report="stock"` | `S62 Informe de Existencias : O1 Ver` | Ninguno | Inventario actual de productos |
| `report="stock_inout"` | `S61 Informe de Entradas y Salidas : O1 Ver` | `startDate`, `endDate`, `orderItemTypeId` (`3`+`productId` \| `20`+`treatmentId`) | Kardex de movimientos de inventario |
| `report="referrals"` | `S40 Reporte de Referidos : O1 Ver` | Opcional `contactWay` (`Flyer\|Internet\|Facebook\|Instagram\|Referido`), `searchValue` | Adquisición de pacientes por canal |
| `catalog="contact_ways"` | `S40 Reporte de Referidos : O1 Ver` | Ninguno | Los 5 valores admitidos en `referrals` |
| `report="birthdays"` | `S51 Cumpleaños : O1 Ver` | `birthDateStart`, `birthDateEnd` (`YYYY-MM-DD`; compara `MM-DD`) | Lista de cumpleañeros para campañas |
| `report="coordinators"` | `S52 Coordinadores : O1 Ver` | Opcional `coordinatorUserId` (`-1` Todos, `0` Sin Asignar, o `UserId`) | Seguimiento comercial por coordinador |
| `catalog="coordinator_users"` | `S52 Coordinadores : O1 Ver` | Ninguno | Usuarios activos con `Coordinator = 1` |

*(Nota: los reportes clínicos `appointments` [S18] y `nursing_notes` [S53] viven en `visit_read`, fuera del alcance de esta skill.)*

## 3. Auditoría de Actividad (`audit_log_read`)

- **`meta: true`**: devuelve `types` (`LogTransactionTypeId` + `TransactionName`), `users` (`UserId`, `UserCode`, `FullName`, `Active`), `retention` y `counts` (`legacyTotal`/`legacyLast24h`/`legacyLast7d`, `mcpTotal`/`mcpLast24h`/`mcpLast7d`).
- **`source: "legacy"` (por defecto)**: consulta `LogTransaction` — trazabilidad de creación, edición, borrado, recuperación FEEL (tipos `30`/`31`), cambios de validación al cerrar (tipo `40`), ventas, pagos, roles y parámetros.
- **`source: "mcp"`**: consulta `DbMcpQueryHistory` — historial de herramientas/consultas ejecutadas por MCP, filtrable por `operation: "read" | "write"`.
- **Paginación**: `page` (1-based) y `pageSize` (1..100, por defecto 25).

## 4. Capacidades exclusivas de Interfaz Web (sin herramienta en `/mcp`)

- **MatrixMD Engage (`engage-web` / `engage-api`)**: bandeja omnicanal (hilos en vivo de WhatsApp, Facebook, Instagram, Livechat), cuentas/carpetas de correo entrante, configuración del agente IA conversacional y rutinas automáticas.
- **Integraciones (`integrations-api`)**: conexión OAuth de WABA/Meta, Facebook, Instagram, X/Twitter y llaves OpenRouter.
- **Cuenta y Presupuesto IA (`account-api`)**: visualización de saldo de créditos IA, límites por clínica/canal, compras de créditos y recarga automática.
- **Cumplimiento (`compliance-api`)**: emisión y descarga de los 8 certificados firmados con JWS/QR (`TERMS_OF_USE`, `DATA_TREATMENT_POLICY`, `PRIVACY_NOTICE`, `INFORMATION_SECURITY_CERTIFICATE`, `INFORMATION_GUARANTEE_CERTIFICATE`, `SOFTWARE_LICENSE_CERTIFICATE`, `TRAINING_CERTIFICATE`, `IHCE_DATA_GOVERNANCE_POLICY`; vigencia 30 días, requieren sede principal con NIT) y verificación de sellos de exportación (`/v/:code`, `/exports/:code`).
