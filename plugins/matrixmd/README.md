# MatrixMD Plugin

Plugin oficial de **MatrixMD Software** para asistentes de IA. Empaqueta el conector remoto **MatrixMD MCP** (`/mcp`, Streamable HTTP con OAuth 2.0 + PKCE `S256` + DCR) junto con 8 skills operativos especializados para clínicas, consultorios e IPS en Colombia.

Instalación rápida en Claude Code:

```text
/plugin install matrixmd --marketplace MatrixMDSoftware/plugins
```

## Conector MCP incluido

| Servidor | Transporte | Endpoint | Alcance OAuth |
| --- | --- | --- | --- |
| `matrixmd` | Streamable HTTP | `https://mcp.matrixmdsoftware.com/mcp` | `mcp.tenant` (`offline_access` opcional) |

- Descubrimiento OAuth (RFC 9728): `https://mcp.matrixmdsoftware.com/.well-known/oauth-protected-resource/mcp`
- Emisor OAuth 2.0: `https://auth.matrixmdsoftware.com/api/v1/auth/oauth2`
- Servidor **sin estado**: cada herramienta de clínica recibe `tenantslug` obtenido previamente con `tenant_list`.

## Skills incluidos

| Skill | Cobertura operativa |
| --- | --- |
| [`matrixmd-pacientes`](skills/matrixmd-pacientes/SKILL.md) | Búsqueda/deduplicación, alta básica y completa (4 nombres IHCE, catálogos colombianos), EPS y asignación de tratamientos |
| [`matrixmd-agenda-y-citas`](skills/matrixmd-agenda-y-citas/SKILL.md) | Calendario, disponibilidad de especialistas, reserva/confirmación/cancelación/no asistencia, tipos de cita, consultorios, equipos y alertas |
| [`matrixmd-historia-clinica`](skills/matrixmd-historia-clinica/SKILL.md) | Atención de cita por pestañas, evolución, CIE-10, CUPS, fórmulas, laboratorios, órdenes médicas, notas aclaratorias e inmutabilidad IHCE |
| [`matrixmd-consentimientos`](skills/matrixmd-consentimientos/SKILL.md) | Plantillas de consentimiento informado, diligenciamiento, firma presencial JPEG, PDF sellado con QR/JWS y límites del flujo remoto/UI |
| [`matrixmd-ventas-y-facturacion`](skills/matrixmd-ventas-y-facturacion/SKILL.md) | Órdenes de venta, pagos, facturación electrónica DIAN/PahFacturar (FEEL), recaudos/copagos SISPRO, convenios y tarifarios |
| [`matrixmd-rips-y-cobros-entidades`](skills/matrixmd-rips-y-cobros-entidades/SKILL.md) | Bandeja RIPS (Res. 2275 / RipsCloud), lotes ruta P/S/E, CUV, correcciones poscierre, cuentas a entidades, radicación, pagos y glosas |
| [`matrixmd-inventario-y-compras`](skills/matrixmd-inventario-y-compras/SKILL.md) | Catálogo de productos con IVA/INC, existencias, paquetes de tratamiento, proveedores (CC/NIT) y órdenes de compra |
| [`matrixmd-comunicaciones-y-reportes`](skills/matrixmd-comunicaciones-y-reportes/SKILL.md) | Medios de campaña con IA, plantillas de correo y WhatsApp Business, 11 reportes gerenciales/CRM y registro de auditoría |

## Permisos y roles (RBAC no bloqueante)

Todas las llamadas ejecutan bajo el usuario de MatrixMD autenticado y sus permisos de perfil en cada clínica (`Administrador`, `Médico`, `Asistente`, `Supervisor`, `Solo Lectura` o perfiles personalizados):

- Los skills consultan `tenant_list` y, cuando aplica, `permissions_list(tenantslug)` para adaptar el flujo al perfil real.
- Ante un `permission_denied`, el agente nunca reintenta la herramienta bloqueada: continúa con los pasos permitidos y entrega instrucciones claras de delegación indicando la pantalla y operación requerida.
- Las acciones destructivas, fiscales, de envío masivo o irreversibles exigen confirmación explícita del usuario (`confirm: true`).

## Configuración manual de MCP (si instalas solo los skills)

```json
{
  "mcpServers": {
    "matrixmd": {
      "type": "http",
      "url": "https://mcp.matrixmdsoftware.com/mcp"
    }
  }
}
```

Para pruebas en sandbox o entorno local, consulta [`docs/TESTING.md`](../../docs/TESTING.md).
