# MatrixMD Plugins

Catálogo oficial multi-agente de **MatrixMD Software** (`MATRIXMD S.A.S.`). Empaqueta el servidor remoto **MatrixMD MCP** (`https://mcp.matrixmdsoftware.com/mcp`) junto con 8 skills operativos que cubren los 97 tools de clínica de MatrixMD para Colombia.

Compatible con **Claude Code / Claude Agent**, **OpenAI ChatGPT / Codex**, **Cursor**, **Grok Build / Grok CLI**, **Google Antigravity**, **VS Code / GitHub Copilot** y el estándar abierto **Agent Skills** (`npx skills`).

## Contenido del catálogo

- **[`matrixmd`](plugins/matrixmd/README.md)** (`plugins/matrixmd/`): Plugin unificado para clínicas autorizadas en MatrixMD con conector MCP remoto (`https://mcp.matrixmdsoftware.com/mcp`, OAuth 2.0 + PKCE `S256` + DCR, alcance `mcp.tenant`) y 8 skills modulares:
  - `matrixmd-pacientes`
  - `matrixmd-agenda-y-citas`
  - `matrixmd-historia-clinica`
  - `matrixmd-consentimientos`
  - `matrixmd-ventas-y-facturacion`
  - `matrixmd-rips-y-cobros-entidades`
  - `matrixmd-inventario-y-compras`
  - `matrixmd-comunicaciones-y-reportes`

## Instalación por agente

### Claude Code / Claude Agent

```bash
claude plugin marketplace add MatrixMDSoftware/plugins
claude plugin install matrixmd@matrixmd-plugins
```

En una sesión interactiva también puedes usar `/plugin marketplace add MatrixMDSoftware/plugins` y `/plugin install matrixmd@matrixmd-plugins`. Al usar la primera herramienta, Claude inicia el flujo OAuth 2.0 contra MatrixMD.

### OpenAI ChatGPT y Codex

- **Codex CLI:**
  ```bash
  codex plugin marketplace add MatrixMDSoftware/plugins --ref main
  ```
  Luego selecciona e instala **MatrixMD** desde la lista de plugins.
- **ChatGPT Workspace (Admin):** abre **Admin → Plugins → Add → Import marketplace**, ingresa `https://github.com/MatrixMDSoftware/plugins`, rama `main` y deja vacío **Path**.
  > **Nota sobre ChatGPT Web:** Los plugins importados desde GitHub que declaran `mcp.json` / `.mcp.json` aparecen como **Desktop only** en ChatGPT Web (funcionan con MCP incluido en ChatGPT Desktop y Codex). Para usar MatrixMD desde ChatGPT Web, conecta el endpoint `https://mcp.matrixmdsoftware.com/mcp` como conector/app personalizado del workspace.

### Cursor y Grok Build

- **Team Marketplace / Agents Window:** abre **Dashboard → Plugins & MCPs → Team marketplaces**, importa `https://github.com/MatrixMDSoftware/plugins` e instala **MatrixMD** desde **Customize**.
- **Grok Build CLI:**
  ```bash
  grok plugin marketplace add https://github.com/MatrixMDSoftware/plugins
  grok plugin install matrixmd --trust
  ```

### Google Antigravity

Antigravity carga directamente el paquete portátil **Agent Plugins 1.0.0** (`plugin.json` + `mcp.json` + `skills/`):

```bash
agy plugin install https://github.com/MatrixMDSoftware/plugins
```

O copia `plugins/matrixmd/` en `.agents/plugins/matrixmd/` (workspace) o `~/.gemini/config/plugins/matrixmd/` (global).

### VS Code / GitHub Copilot

Agrega el catálogo en `settings.json`:

```json
{
  "chat.plugins.marketplaces": ["MatrixMDSoftware/plugins"]
}
```

Luego instala `matrixmd@matrixmd-plugins` desde `/plugin` o el panel **Agent Customizations**.

### Instalación solo de skills (`npx skills`)

Para agentes compatibles con el estándar abierto Agent Skills:

```bash
npx skills add MatrixMDSoftware/plugins
```

## Configuración manual de MCP

Si instalas los skills de forma independiente o conectas el servidor MCP manualmente en cualquier cliente compatible con Streamable HTTP + OAuth 2.0 DCR:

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

*(En clientes que siguen el esquema portátil `agent-plugins.org`, usa `"type": "streamable-http"`.)*

## Seguridad, permisos y entornos

- **Autenticación:** OAuth 2.0 Authorization Code + PKCE `S256` + Registro Dinámico de Clientes (`https://auth.matrixmdsoftware.com/api/v1/auth/oauth2`). Nunca compartas contraseñas ni tokens en prompts o archivos del repositorio.
- **Permisos por clínica:** Cada operación respeta los permisos exactos de pantalla y acción del usuario en MatrixMD (`RoleId` y `SecurityRoles_ScreensOperations`).
- **Sandbox y pruebas locales:** Los manifiestos del plugin apuntan exclusivamente a producción (`https://mcp.matrixmdsoftware.com/mcp`). Para probar contra sandbox (`https://mcp-sandbox.matrixmdsoftware.com/mcp`) o desarrollo local (`http://localhost:8910/mcp`), consulta [`docs/TESTING.md`](docs/TESTING.md).

## Versionado automático (GitVersion) y artefactos de Release

Las versiones de los plugins y marketplaces se calculan automáticamente con **GitVersion 6** (`GitHubFlow/v1`, ver [`GitVersion.yml`](GitVersion.yml)). Los manifiestos versionados en Git mantienen `"version": "0.0.0"` y el CI estampa la versión SemVer en memoria al empaquetar, sin modificar el árbol de trabajo:

- **En PRs (mismo repositorio):** genera una pre-versión `X.Y.Z-pr<N>.<M>`, crea el tag temporal `vX.Y.Z-pr<N>.<M>`, valida el paquete estampado y sube el artefacto de CI `matrixmd-plugins-vX.Y.Z-pr<N>.<M>` (al cerrar el PR, el job `cleanup` elimina los tags temporales).
- **En `main`:** incrementa parche automáticamente (o menor/mayor incluyendo `+semver: minor` / `+semver: major` en el mensaje de merge), crea el tag inmutable `vX.Y.Z` y publica un **GitHub Release** con 5 archivos verificables:
  - `matrixmd-openai-plugin-v<version>.zip` (paquete listo para OpenAI ChatGPT & Codex Directory)
  - `matrixmd-plugin-v<version>.zip` (paquete portátil completo con `.claude-plugin/` y `.mcp.json`)
  - `matrixmd-marketplace-v<version>.zip` (marketplace multi-agente completo)
  - `SHA256SUMS.txt` y `release-manifest.json`

Descarga la última versión desde [GitHub Releases](https://github.com/MatrixMDSoftware/plugins/releases).

## Validación local y empaquetado

```bash
python3 -B -m unittest discover -s tests -v
npm i -g @anthropic-ai/claude-code --allow-scripts=@anthropic-ai/claude-code
claude plugin validate . --strict
claude plugin validate ./plugins/matrixmd --strict
claude plugin validate ./plugins/matrixmd --profile directory --strict
npx -y skills add . --list
python3 -B scripts/package_openai_zip.py --version 1.2.0
python3 -B scripts/package_release_artifacts.py --version 1.2.0
```

Ambos scripts aceptan `--version <semver>` (o resuelven automáticamente vía `GITVERSION_SEMVER`, `PLUGIN_VERSION`, `gitversion`, tags de Git o `GitVersion.yml`) y escriben en `dist/` (ignorado por Git). Nota de esquema OpenAI: `extensions["com.openai"].publication.translations.<locale>` acepta únicamente `subtitle` (≤ 30 caracteres) y `description` (≤ 4000 caracteres) — nunca incluyas `displayName` ni claves adicionales.

## Soporte y enlaces

- Sitio oficial: <https://matrixmdsoftware.com>
- Privacidad: <https://matrixmdsoftware.com/privacy/>
- Términos: <https://matrixmdsoftware.com/terms/>
- Soporte: <https://matrixmdsoftware.com/contact/>
