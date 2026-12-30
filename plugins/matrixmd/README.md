# MatrixMD

MatrixMD connects your AI assistant to the authorized clinics in your **MatrixMD Software** account using OAuth 2.0 authentication. Every action strictly respects your clinic memberships and role permissions, and includes 8 specialized workflows for Colombian clinics, medical practices, and IPS institutions.

## Included Workflows

| Skill | Operational Scope |
| --- | --- |
| [`matrixmd-pacientes`](skills/matrixmd-pacientes/SKILL.md) | Patient directory, Colombian demographic and EPS catalogs, and assigned treatment plans |
| [`matrixmd-agenda-y-citas`](skills/matrixmd-agenda-y-citas/SKILL.md) | Schedules, specialist availability, appointment booking and status updates, rooms, equipment, and alerts |
| [`matrixmd-historia-clinica`](skills/matrixmd-historia-clinica/SKILL.md) | Clinical encounters, structured progress notes, CIE-10 catalogs, medications, labs, and prescriptions |
| [`matrixmd-consentimientos`](skills/matrixmd-consentimientos/SKILL.md) | Informed consent templates, dynamic field validation, HTML preview, and sealed PDF saving |
| [`matrixmd-ventas-y-facturacion`](skills/matrixmd-ventas-y-facturacion/SKILL.md) | Sales orders, quotes, cash-register payments, DIAN electronic invoicing, copays, agreements, and tariffs |
| [`matrixmd-rips-y-cobros-entidades`](skills/matrixmd-rips-y-cobros-entidades/SKILL.md) | RIPS pre-close validation, lots, Ministry of Health submissions and CUV reconciliation, entity accounts, and glosas |
| [`matrixmd-inventario-y-compras`](skills/matrixmd-inventario-y-compras/SKILL.md) | Product catalog, taxes, stock control, treatment packages, suppliers, and purchase orders |
| [`matrixmd-comunicaciones-y-reportes`](skills/matrixmd-comunicaciones-y-reportes/SKILL.md) | Campaign media, email and WhatsApp templates and batch sends, management reports, and audit logs |

## What This Plugin Does and What Data It Sends

All tool calls communicate exclusively with MatrixMD's declared remote connector on behalf of the signed-in MatrixMD user. No external third-party hosts, local shell scripts, or static credentials are used.

- **Read & search:** Queries authorized clinics, role permissions, patients, schedules, open/closed clinical visits, informed consent templates, products, stock, tariffs, RIPS queues, management reports, and audit logs.
- **Create, update & archive/delete:** Creates, updates, or archives clinic records (patients, appointments, clinical drafts, consent PDFs, products, treatments, suppliers, purchase orders, sales orders, agreements, and campaign templates) only when permitted by the user's MatrixMD role.
- **State changes:** Confirms, reschedules, cancels, or records attendance on appointments; updates purchase orders, sales orders, RIPS statuses, entity filing accounts, and glosa decisions.
- **Send / publish:** Emits DIAN electronic invoices or credit notes, submits RIPS packages to the Colombian Ministry of Health validation flow, and dispatches email or WhatsApp campaigns — always requiring explicit user confirmation before execution.
- **Permissions & audit read:** Inspects the signed-in account's authorized clinics, role permissions, and clinic activity audit logs. When a user lacks a restricted permission, the assistant completes permitted steps and explains which MatrixMD screen permission is required without retrying denied calls.
- **Financial & clinical boundaries:** This plugin does **not** process card payments, charge subscriptions, or move bank funds directly — payment recording only reflects clinic accounting records inside MatrixMD. Closing clinical encounters, platform administration, and raw database queries are excluded from the clinic connector.

## Links

- [Documentation](https://matrixmdsoftware.com/asistentes/)
- [Privacy Policy](https://matrixmdsoftware.com/privacy/)
- [Terms of Service](https://matrixmdsoftware.com/terms/)
- [Support](https://matrixmdsoftware.com/contact/)
