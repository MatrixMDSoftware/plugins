# Testing MatrixMD Plugins

Guía de verificación local, pruebas de contrato sin red y validación contra entornos de **sandbox** o **desarrollo local**.

## 1. Validación offline (sin credenciales)

Ejecuta la suite de contrato de manifiestos, catálogos, MCP y skills:

```bash
python3 -B -m unittest discover -s tests -v
```

Valida compatibilidad estricta con Claude Code (incluyendo el perfil de directorio de Anthropic) y descubrimiento con `npx skills`:

```bash
npm i -g @anthropic-ai/claude-code --allow-scripts=@anthropic-ai/claude-code
claude plugin validate . --strict
claude plugin validate ./plugins/matrixmd --strict
claude plugin validate ./plugins/matrixmd --profile directory --strict
npx -y skills add . --list
```

Para construir localmente el ZIP de **OpenAI Plugin Directory** o el conjunto completo de artefactos versionados (estampando la versión en memoria sin modificar los manifiestos `0.0.0` del repositorio):

```bash
python3 -B scripts/package_openai_zip.py --version 1.2.0
python3 -B scripts/package_release_artifacts.py --version 1.2.0 --stage-dir build/staged
```

Sin `--version`, los scripts resuelven automáticamente `GITVERSION_SEMVER` → `PLUGIN_VERSION` → `dotnet-gitversion`/`gitversion` → tags `v*` de Git → `next-version` en `GitVersion.yml`. Los artefactos (`matrixmd-openai-plugin-v<version>.zip`, `matrixmd-plugin-v<version>.zip`, `matrixmd-marketplace-v<version>.zip`, `SHA256SUMS.txt` y `release-manifest.json`) se escriben en `dist/` y el árbol estampado en `build/staged/` (ambos ignorados por Git). En CI (`.github/workflows/cicd.yml`), **GitVersion 6** (`GitHubFlow/v1`) calcula la versión automáticamente (usa `+semver: minor` o `+semver: major` en el mensaje del commit de merge cuando corresponda) y publica un GitHub Release en cada merge a `main`.

Recuerda que el esquema cerrado de OpenAI para `extensions["com.openai"].publication.translations.<locale>` admite exclusivamente `subtitle` (≤ 30 caracteres) y `description` (≤ 4000 caracteres); no permite `displayName` ni campos extra (verificado por `tests/test_plugins_contract.py`).

Si cuentas con las CLI de Antigravity, Codex o Grok instaladas localmente:

```bash
agy plugin validate ./plugins/matrixmd
codex plugin marketplace add .
grok plugin validate ./plugins/matrixmd
```

## 2. Entornos de prueba (Sandbox y Local)

Los manifiestos publicados en `plugins/matrixmd/mcp.json` y `.mcp.json` apuntan **únicamente a producción** para evitar doble solicitud de OAuth o escrituras en el entorno equivocado. Para pruebas manuales, configura un servidor MCP temporal en tu perfil local del cliente:

| Entorno | URL MCP (`/mcp`) | Emisor OAuth 2.0 | PRM Discovery |
| --- | --- | --- | --- |
| Producción | `https://mcp.matrixmdsoftware.com/mcp` | `https://auth.matrixmdsoftware.com/api/v1/auth/oauth2` | `https://mcp.matrixmdsoftware.com/.well-known/oauth-protected-resource/mcp` |
| Sandbox | `https://mcp-sandbox.matrixmdsoftware.com/mcp` | `https://auth-sandbox.matrixmdsoftware.com/api/v1/auth/oauth2` | `https://mcp-sandbox.matrixmdsoftware.com/.well-known/oauth-protected-resource/mcp` |
| Local (`umbrella`) | `http://localhost:8910/mcp` | `http://localhost:8700/api/v1/auth/oauth2` | `http://localhost:8910/.well-known/oauth-protected-resource/mcp` |

Ejemplo de conexión temporal contra sandbox en Claude Code:

```bash
claude mcp add --transport http matrixmd-sandbox https://mcp-sandbox.matrixmdsoftware.com/mcp
claude --plugin-dir ./plugins/matrixmd
```

## 3. Lista de verificación OAuth y MCP

1. Una petición `POST` sin token a `/mcp` devuelve HTTP `401` con encabezado `WWW-Authenticate` apuntando a `/.well-known/oauth-protected-resource/mcp` y `scope="mcp.tenant"`.
2. El cliente completa Registro Dinámico (DCR) + Authorization Code + PKCE `S256` sin secreto de cliente (`token_endpoint_auth_method: "none"`).
3. Llamar `whoami` devuelve `surface: "tenant"` y `scopes` con `mcp.tenant`.
4. Llamar `tenant_list` devuelve solo las clínicas autorizadas para la cuenta.
5. Un refresh token consumido no puede reutilizarse (`invalid_grant`).

## 4. Matriz mínima de pruebas por rol (RBAC)

Verifica en sandbox con datos sintéticos (nunca con pacientes reales de producción):

- **Administrador (`RoleId = 1`):** acceso completo a lectura, escritura y confirmaciones `confirm: true`.
- **Médico (`RoleId = 3`):** puede atender citas (`visit_write` separado por pestañas), pero recibe degradación limpia sin reintento cuando intenta cancelar citas (`S4:O4`), emitir órdenes médicas (`S16:O33`), gestionar consentimientos (`S41–S43`) o facturar ventas (`S31`).
- **Asistente (`RoleId = 4`):** puede agendar, usar `patient_create_basic`, registrar ventas/pagos y consultar RIPS pendientes, degradando limpiamente en acciones sin permiso (`no_show`, borrados `[mmd:*.delete]`, envíos RIPS).
- **Solo Lectura (`RoleId = 2`):** consultas permitidas y entrega de borradores/listas de delegación sin reintentar escrituras denegadas.
