"""Offline contract tests for MatrixMDSoftware/plugins.

Run with: python3 -B -m unittest discover -s tests -v
"""

import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = ROOT / "plugins"

EXPECTED_PLUGINS = ["matrixmd"]
EXPECTED_SKILLS = {
    "matrixmd": [
        "matrixmd-agenda-y-citas",
        "matrixmd-comunicaciones-y-reportes",
        "matrixmd-consentimientos",
        "matrixmd-historia-clinica",
        "matrixmd-inventario-y-compras",
        "matrixmd-pacientes",
        "matrixmd-rips-y-cobros-entidades",
        "matrixmd-ventas-y-facturacion",
    ]
}

EXPECTED_MCP_URLS = {
    "matrixmd": {
        "matrixmd": "https://mcp.matrixmdsoftware.com/mcp",
    }
}

EXPECTED_TENANT_MCP_TOOLS = frozenset(
    {
        "alert_read",
        "alert_write",
        "appointment_read",
        "appointment_type_read",
        "appointment_type_write",
        "appointment_write",
        "audit_log_read",
        "availability_read",
        "campaign_media_read",
        "campaign_media_write",
        "clinic_list_read",
        "cobros_cuenta_cancel",
        "cobros_cuenta_create",
        "cobros_cuenta_file",
        "cobros_cuenta_invoice",
        "cobros_cuenta_payment",
        "cobros_cuenta_send",
        "cobros_glosa_create",
        "cobros_glosa_decide",
        "cobros_glosa_list",
        "cobros_pending_list",
        "cobros_recaudo_create",
        "cobros_recaudo_defaults",
        "cobros_recaudo_list",
        "consent_read",
        "consent_write",
        "consulting_room_read",
        "consulting_room_write",
        "convenios_get",
        "convenios_list",
        "convenios_pending_billing",
        "convenios_resolve_tariff",
        "convenios_save",
        "email_template_read",
        "email_template_write",
        "eps_read",
        "eps_write",
        "equipment_read",
        "equipment_write",
        "formula_read",
        "formula_write",
        "icd_read",
        "laboratory_read",
        "laboratory_write",
        "medic_read",
        "medic_write",
        "medicine_read",
        "medicine_write",
        "office_read",
        "patient_create_basic",
        "patient_read",
        "patient_treatment_read",
        "patient_treatment_write",
        "patient_write",
        "permissions_list",
        "product_read",
        "product_write",
        "provider_read",
        "provider_write",
        "purchase_order_read",
        "purchase_order_write",
        "report_read",
        "rips_catalog_get",
        "rips_catalog_history",
        "rips_catalog_sync",
        "rips_correction_apply",
        "rips_correction_history",
        "rips_envio_get",
        "rips_envio_list",
        "rips_envio_reconcile",
        "rips_envio_replace",
        "rips_envio_send",
        "rips_link_status",
        "rips_lote_create",
        "rips_lote_preview",
        "rips_no_reportable_mark",
        "rips_pending_list",
        "rips_read",
        "rips_service_get",
        "rips_sin_factura_send",
        "rips_validate",
        "rips_write",
        "sale_order_read",
        "sale_order_write",
        "stock_read",
        "stock_write",
        "tarifarios_delete",
        "tarifarios_list",
        "tarifarios_save",
        "tenant_list",
        "treatment_read",
        "treatment_write",
        "visit_read",
        "visit_write",
        "whatsapp_template_read",
        "whatsapp_template_write",
        "whoami",
    }
)

AGENT_PLUGINS_1_0_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AGENT_PLUGINS_1_0_MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
AGENT_PLUGINS_1_0_ALLOWED_KEYS = frozenset(
    {
        "$schema",
        "name",
        "version",
        "description",
        "author",
        "homepage",
        "repository",
        "license",
        "keywords",
        "extensions",
    }
)
AGENT_PLUGINS_1_0_AUTHOR_KEYS = frozenset({"name", "email", "url"})
CLAUDE_PLUGIN_ALLOWED_KEYS = frozenset(
    {
        "$schema",
        "name",
        "displayName",
        "version",
        "description",
        "author",
        "homepage",
        "repository",
        "license",
        "icon",
        "privacyPolicyUrl",
        "supportUrl",
        "termsOfServiceUrl",
        "keywords",
        "metadata",
        "defaultEnabled",
        "dependencies",
    }
)
CLAUDE_RESERVED_NAMES = frozenset(
    {
        "claude-code-marketplace",
        "claude-code-plugins",
        "claude-plugins-official",
        "anthropic-marketplace",
        "anthropic-plugins",
        "agent-skills",
        "anthropic-agent-skills",
        "life-sciences",
        "knowledge-work-plugins",
        "claude-for-legal",
        "claude-for-financial-services",
        "financial-services-plugins",
        "first-party-plugins",
        "claude-tag-plugins",
        "claude-community",
        "claude-plugins-community",
        "healthcare",
        "anthropic-plugin-directory",
        "claude-plugin-directory",
        "inline",
        "builtin",
        "skills-dir",
        "synced",
        "claude-plugin-test",
        "org",
        "org-provisioned",
        "unknown",
    }
)

KEBAB_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
AGENT_PLUGIN_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,62}[a-z0-9])?$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")
PINNED_ACTION_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
SECRET_RE = re.compile(
    r"(?:sk_(?:live|test)_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{20,}|Authorization\s*:\s*Bearer\s+[A-Za-z0-9._-]{16,})",
    re.IGNORECASE,
)
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

OPENAI_EXT_ALLOWED_KEYS = frozenset(
    {
        "id",
        "interface",
        "onboardingSkill",
        "review",
        "publication",
    }
)
OPENAI_INTERFACE_ALLOWED_KEYS = frozenset(
    {
        "displayName",
        "shortDescription",
        "longDescription",
        "developerName",
        "category",
        "capabilities",
        "websiteURL",
        "supportURL",
        "privacyPolicyURL",
        "termsOfServiceURL",
        "defaultPrompt",
        "brandColor",
        "brandColorDark",
        "composerIcon",
        "composerIconDark",
        "logo",
        "logoDark",
    }
)
OPENAI_CATEGORY_ENUM = frozenset(
    {
        "Productivity",
        "Creativity",
        "Developer Tools",
        "Business & Operations",
        "Data & Analytics",
        "Communication",
        "Education & Research",
        "Security",
        "Finance",
        "Healthcare",
        "Travel",
        "Entertainment",
        "Other",
    }
)
OPENAI_REVIEW_ALLOWED_KEYS = frozenset(
    {
        "test_cases",
        "demo_recording_url",
        "commerce",
        "commerce_description",
    }
)
OPENAI_TEST_CASES_ALLOWED_KEYS = frozenset({"positive", "negative"})
OPENAI_CASE_ALLOWED_KEYS = frozenset(
    {
        "description",
        "prompt",
        "tools_triggered",
        "expected_behavior",
        "file_attachment_urls",
        "expected_output_url",
    }
)
OPENAI_PUBLICATION_ALLOWED_KEYS = frozenset({"countries", "release_notes", "translations"})
OPENAI_TRANSLATION_ALLOWED_KEYS = frozenset({"subtitle", "description"})
OPENAI_MCP_AUTH_ALLOWED_KEYS = frozenset(
    {
        "type",
        "authorizationUrl",
        "tokenUrl",
        "registrationUrl",
        "client",
        "authorizationServerBase",
        "resource",
        "baseScopes",
        "defaultScopes",
        "oidcEnabled",
        "oidcConfigurationUrl",
        "oidcUserinfoEndpoint",
        "oidcScopesSupported",
    }
)
OPENAI_MCP_AUTH_DCR_CLIENT_KEYS = frozenset({"mode"})
OPENAI_SKILL_AGENT_TOP_KEYS = frozenset({"interface", "policy", "dependencies"})
OPENAI_SKILL_AGENT_INTERFACE_KEYS = frozenset(
    {
        "display_name",
        "short_description",
        "icon_small",
        "icon_large",
        "brand_color",
        "default_prompt",
    }
)

ANTHROPIC_SKILL_FORBIDDEN_PATTERNS = {
    "url": re.compile(r"https?://", re.IGNORECASE),
    "bare_domain": re.compile(
        r"\b(?:[a-z0-9-]+\.)*matrixmdsoftware\.com\b", re.IGNORECASE
    ),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "config_filename": re.compile(
        r"(?:\.mcp\.json|\bmcp\.json\b|\bplugin\.json\b|\bsettings\.json\b)",
        re.IGNORECASE,
    ),
    "env_var": re.compile(r"\$[A-Z_][A-Z0-9_]{2,}"),
    "policy_trigger": re.compile(
        r"\b(?:npx|npm|curl|shell|commands?|comandos?|https?|http\s+put|install|instalar|"
        r"download|descargar|environment\s+variables?|passwords?|private\s+keys?)\b|"
        r"Official\s+Claude\s+plugin",
        re.IGNORECASE,
    ),
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_png_dimensions(path: Path) -> tuple[int, int, int]:
    raw = path.read_bytes()
    if len(raw) < 24 or raw[:8] != PNG_SIGNATURE or raw[12:16] != b"IHDR":
        raise ValueError(f"{path} is not a valid PNG image")
    width, height = struct.unpack(">II", raw[16:24])
    return width, height, len(raw)


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    def lum(h: str) -> float:
        h = h.lstrip("#")
        channels = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    l1, l2 = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening YAML frontmatter delimiter '---'")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("Missing closing YAML frontmatter delimiter '---'")

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])
    data: dict[str, str] = {}
    idx = 0
    while idx < len(fm_lines):
        raw = fm_lines[idx]
        if not raw.strip() or raw.lstrip().startswith("#"):
            idx += 1
            continue
        if raw[0].isspace():
            idx += 1
            continue
        if ":" not in raw:
            raise ValueError(f"Invalid frontmatter line: {raw!r}")
        key, rest = raw.split(":", 1)
        key = key.strip()
        val = rest.strip()
        if val in (">", ">-", "|", "|-"):
            block_lines = []
            idx += 1
            while idx < len(fm_lines) and (
                fm_lines[idx].startswith((" ", "\t")) or not fm_lines[idx].strip()
            ):
                block_lines.append(fm_lines[idx].strip())
                idx += 1
            joiner = " " if val.startswith(">") else "\n"
            data[key] = joiner.join(line for line in block_lines if line).strip()
            continue
        if val == "":
            nested_lines = []
            idx += 1
            while idx < len(fm_lines) and (
                fm_lines[idx].startswith((" ", "\t")) or not fm_lines[idx].strip()
            ):
                nested_lines.append(fm_lines[idx])
                idx += 1
            data[key] = "\n".join(nested_lines).strip()
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        elif ": " in val or val.endswith(":"):
            raise ValueError(
                f"Unquoted YAML scalar for {key!r} contains ': ' or trailing ':' "
                "(wrap in double quotes or use a block scalar '>-')"
            )
        data[key] = val
        idx += 1
    return data, body


def assert_relative_contained(root: Path, rel: str, test_case: unittest.TestCase) -> Path:
    test_case.assertTrue(rel.startswith("./"), f"Path must start with './': {rel}")
    test_case.assertNotIn("\\", rel, f"Path must use forward slashes: {rel}")
    test_case.assertNotIn("..", Path(rel).parts, f"Path must not contain '..': {rel}")
    resolved = (root / rel).resolve()
    test_case.assertTrue(
        resolved == root.resolve() or root.resolve() in resolved.parents,
        f"Path escapes root: {rel}",
    )
    return resolved


class CustomerPluginsContractTests(unittest.TestCase):
    def test_expected_plugins_exist(self):
        actual = sorted(
            p.name for p in PLUGINS_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")
        )
        self.assertEqual(actual, sorted(EXPECTED_PLUGINS))

    def test_all_four_marketplaces_have_parity(self):
        claude = load_json(ROOT / ".claude-plugin/marketplace.json")
        agents = load_json(ROOT / ".agents/plugins/marketplace.json")
        cursor = load_json(ROOT / ".cursor-plugin/marketplace.json")
        grok = load_json(ROOT / ".grok-plugin/marketplace.json")

        for label, doc in (
            ("claude", claude),
            ("agents", agents),
            ("cursor", cursor),
            ("grok", grok),
        ):
            name = doc.get("name", "")
            self.assertEqual(name, "matrixmd-plugins", f"{label}: unexpected marketplace name")
            self.assertNotIn(name, CLAUDE_RESERVED_NAMES)
            self.assertFalse(name.startswith("claudeai-"))
            self.assertRegex(name, KEBAB_NAME_RE)
            self.assertIsInstance(doc.get("plugins"), list)

        self.assertTrue(claude.get("description", "").strip())
        self.assertTrue(claude.get("owner", {}).get("name", "").strip())
        self.assertTrue(agents.get("interface", {}).get("displayName", "").strip())
        self.assertTrue(cursor.get("owner", {}).get("name", "").strip())
        self.assertTrue(grok.get("owner", {}).get("name", "").strip())

        for label, doc in (
            ("claude", claude),
            ("agents", agents),
            ("cursor", cursor),
            ("grok", grok),
        ):
            names = [entry["name"] for entry in doc["plugins"]]
            self.assertEqual(sorted(names), sorted(EXPECTED_PLUGINS), f"{label} plugin roster mismatch")
            self.assertEqual(len(names), len(set(names)), f"{label} has duplicate plugin names")

            for entry in doc["plugins"]:
                plugin_name = entry["name"]
                plugin_dir = PLUGINS_DIR / plugin_name
                root_manifest = load_json(plugin_dir / "plugin.json")
                source = entry["source"]
                if label == "agents":
                    self.assertIsInstance(source, dict)
                    self.assertEqual(source.get("source"), "local")
                    rel = source["path"]
                    self.assertIn(
                        entry.get("policy", {}).get("installation"),
                        ("AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"),
                    )
                    self.assertIn(
                        entry.get("policy", {}).get("authentication"),
                        ("ON_INSTALL", "ON_USE"),
                    )
                    self.assertTrue(entry.get("category", "").strip())
                else:
                    self.assertIsInstance(source, str)
                    rel = source
                    if label in ("cursor", "grok"):
                        self.assertEqual(entry.get("version"), root_manifest["version"])
                    if label == "claude" and "version" in entry:
                        self.assertEqual(entry["version"], root_manifest["version"])
                resolved = assert_relative_contained(ROOT, rel, self)
                self.assertEqual(resolved, plugin_dir.resolve())

    def test_skills_sh_discovery_config(self):
        cfg = load_json(ROOT / "skills.sh.json")
        self.assertEqual(cfg.get("$schema"), "https://skills.sh/schemas/skills.sh.schema.json")
        paths = cfg.get("paths")
        self.assertIsInstance(paths, list)
        expected_paths = [f"./plugins/{name}/skills" for name in EXPECTED_PLUGINS]
        self.assertEqual(sorted(paths), sorted(expected_paths))
        for rel in paths:
            resolved = assert_relative_contained(ROOT, rel, self)
            self.assertTrue(resolved.is_dir(), f"Missing skills dir: {rel}")

    def test_plugin_manifests_closed_schema_and_parity(self):
        for plugin_name in EXPECTED_PLUGINS:
            plugin_dir = PLUGINS_DIR / plugin_name
            self.assertFalse(
                (plugin_dir / "CLAUDE.md").exists(),
                "Do not place CLAUDE.md at plugin root (triggers claude plugin validate warning)",
            )
            self.assertTrue((plugin_dir / "README.md").is_file())

            root_manifest = load_json(plugin_dir / "plugin.json")
            self.assertEqual(root_manifest.get("$schema"), AGENT_PLUGINS_1_0_PLUGIN_SCHEMA)
            self.assertEqual(root_manifest.get("name"), plugin_name)
            self.assertRegex(plugin_name, AGENT_PLUGIN_NAME_RE)
            self.assertNotIn("--", plugin_name)
            self.assertNotIn("..", plugin_name)
            unknown_root = set(root_manifest.keys()) - AGENT_PLUGINS_1_0_ALLOWED_KEYS
            self.assertFalse(unknown_root, f"Closed Agent Plugins 1.0.0 violation: {unknown_root}")

            author = root_manifest.get("author", {})
            self.assertIsInstance(author, dict)
            self.assertTrue(author.get("name", "").strip())
            self.assertFalse(set(author.keys()) - AGENT_PLUGINS_1_0_AUTHOR_KEYS)

            openai_iface = (
                root_manifest.get("extensions", {}).get("com.openai", {}).get("interface", {})
            )
            for field in (
                "displayName",
                "shortDescription",
                "longDescription",
                "developerName",
                "category",
            ):
                self.assertTrue(
                    isinstance(openai_iface.get(field), str) and openai_iface[field].strip(),
                    f"Missing extensions.com.openai.interface.{field} in {plugin_name}",
                )

            claude_manifest = load_json(plugin_dir / ".claude-plugin/plugin.json")
            unknown_claude = set(claude_manifest.keys()) - CLAUDE_PLUGIN_ALLOWED_KEYS
            self.assertFalse(
                unknown_claude,
                f"Unexpected keys in .claude-plugin/plugin.json (keep default skills/ and .mcp.json auto-discovered): {unknown_claude}",
            )
            self.assertEqual(claude_manifest["name"], root_manifest["name"])
            self.assertEqual(claude_manifest["version"], root_manifest["version"])
            self.assertEqual(claude_manifest["description"], root_manifest["description"])
            self.assertEqual(claude_manifest["author"]["name"], root_manifest["author"]["name"])

    def test_dual_mcp_configs_parity_and_prod_urls(self):
        for plugin_name, expected_servers in EXPECTED_MCP_URLS.items():
            plugin_dir = PLUGINS_DIR / plugin_name
            portable = load_json(plugin_dir / "mcp.json")
            dotted = load_json(plugin_dir / ".mcp.json")

            self.assertEqual(set(portable.keys()), {"$schema", "mcpServers"})
            self.assertEqual(portable["$schema"], AGENT_PLUGINS_1_0_MCP_SCHEMA)
            self.assertEqual(set(dotted.keys()), {"mcpServers"})

            self.assertEqual(
                set(portable["mcpServers"].keys()),
                set(expected_servers.keys()),
            )
            self.assertEqual(
                set(dotted["mcpServers"].keys()),
                set(expected_servers.keys()),
            )

            for server_name, expected_url in expected_servers.items():
                p_srv = portable["mcpServers"][server_name]
                d_srv = dotted["mcpServers"][server_name]

                self.assertEqual(p_srv.get("type"), "streamable-http")
                self.assertEqual(d_srv.get("type"), "http")
                self.assertEqual(p_srv.get("url"), expected_url)
                self.assertEqual(d_srv.get("url"), expected_url)
                self.assertNotIn("headers", p_srv)
                self.assertNotIn("headers", d_srv)

                parsed = urlparse(expected_url)
                self.assertEqual(parsed.scheme, "https")
                self.assertNotIn("sandbox", parsed.hostname or "")
                self.assertNotIn("localhost", parsed.hostname or "")
                self.assertIsNone(parsed.username)
                self.assertEqual(parsed.fragment, "")

                auth = p_srv.get("extensions", {}).get("com.openai", {}).get("auth", {})
                self.assertEqual(auth.get("type"), "oauth")
                self.assertEqual(auth.get("client"), {"mode": "dcr"})
                self.assertEqual(auth.get("resource"), expected_url)
                self.assertEqual(auth.get("baseScopes"), ["mcp.tenant"])
                for key in ("authorizationUrl", "tokenUrl", "registrationUrl"):
                    ep = urlparse(auth.get(key, ""))
                    self.assertEqual(ep.scheme, "https")
                    self.assertEqual(ep.hostname, "auth.matrixmdsoftware.com")

    def test_skills_frontmatter_limits_links_and_hygiene(self):
        for plugin_name, expected_skills in EXPECTED_SKILLS.items():
            plugin_dir = PLUGINS_DIR / plugin_name
            skills_root = plugin_dir / "skills"
            self.assertTrue(skills_root.is_dir(), f"Missing {skills_root}")
            actual_skills = sorted(
                p.name for p in skills_root.iterdir() if p.is_dir() and not p.name.startswith(".")
            )
            self.assertEqual(
                actual_skills,
                sorted(expected_skills),
                f"Skill directories mismatch in {plugin_name}",
            )

            for skill_name in actual_skills:
                skill_dir = skills_root / skill_name
                skill_md = skill_dir / "SKILL.md"
                self.assertTrue(skill_md.is_file(), f"Missing {skill_md}")
                raw_bytes = skill_md.read_bytes()
                self.assertLessEqual(
                    len(raw_bytes),
                    24_000,
                    f"{skill_md} exceeds Antigravity 24,000-byte limit ({len(raw_bytes)} bytes)",
                )
                text = raw_bytes.decode("utf-8")
                lines = text.splitlines()
                self.assertLessEqual(
                    len(lines),
                    500,
                    f"{skill_md} exceeds 500-line limit ({len(lines)} lines)",
                )
                fm, body = parse_frontmatter(text)
                self.assertEqual(fm.get("name"), skill_name)
                self.assertRegex(skill_name, KEBAB_NAME_RE)
                self.assertLessEqual(len(skill_name), 64)
                desc = fm.get("description", "")
                self.assertTrue(1 <= len(desc) <= 1024, f"{skill_md} description length invalid: {len(desc)}")
                self.assertNotIn("version", fm, f"{skill_md} must NOT declare 'version' in frontmatter")
                self.assertTrue(body.strip(), f"{skill_md} has empty body")

                for md_file in skill_dir.rglob("*.md"):
                    content = md_file.read_text(encoding="utf-8")
                    self.assertIsNone(SECRET_RE.search(content), f"Potential secret found in {md_file}")
                    scrubbed = INLINE_CODE_RE.sub("", FENCED_CODE_RE.sub("", content))
                    for match in MD_LINK_RE.finditer(scrubbed):
                        target = match.group(1)
                        if target.startswith(("http://", "https://", "mailto:", "#")):
                            continue
                        rel_target = target.split("#", 1)[0].split("?", 1)[0]
                        if not rel_target:
                            continue
                        resolved = (md_file.parent / rel_target).resolve()
                        self.assertTrue(
                            plugin_dir.resolve() in resolved.parents or resolved == plugin_dir.resolve(),
                            f"Link {target!r} in {md_file} escapes plugin root",
                        )
                        self.assertTrue(
                            resolved.exists(),
                            f"Broken relative link {target!r} in {md_file}",
                        )

    def test_all_97_tenant_mcp_tools_documented_in_matrixmd_skills(self):
        skills_root = PLUGINS_DIR / "matrixmd" / "skills"
        self.assertTrue(skills_root.is_dir(), "Missing plugins/matrixmd/skills")
        corpus = "\n".join(
            md.read_text(encoding="utf-8") for md in sorted(skills_root.rglob("*.md"))
        )
        missing = sorted(
            tool
            for tool in EXPECTED_TENANT_MCP_TOOLS
            if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(tool)}(?![A-Za-z0-9_])", corpus)
        )
        self.assertEqual(
            missing,
            [],
            f"Missing /mcp tenant tools in plugins/matrixmd/skills: {missing}",
        )

    def test_brand_png_assets_and_icons(self):
        plugin_dir = PLUGINS_DIR / "matrixmd"
        required_pngs = [
            ".claude-plugin/icon.png",
            "assets/icon.png",
            "assets/icon-dark.png",
            "assets/logo.png",
            "assets/logo-dark.png",
        ]
        for rel in required_pngs:
            path = plugin_dir / rel
            self.assertTrue(path.is_file(), f"Missing PNG asset {path}")
            width, height, size_bytes = read_png_dimensions(path)
            self.assertEqual((width, height), (512, 512), f"{path} must be 512x512, got {width}x{height}")
            self.assertLess(size_bytes, 2 * 1024 * 1024, f"{path} exceeds 2 MB ({size_bytes} bytes)")

    def test_openai_directory_store_gate_metadata(self):
        plugin_dir = PLUGINS_DIR / "matrixmd"
        root_manifest = load_json(plugin_dir / "plugin.json")
        self.assertLessEqual(len(root_manifest.get("description", "")), 1024)
        self.assertLessEqual(len(root_manifest.get("keywords", [])), 25)
        author = root_manifest.get("author", {})
        self.assertTrue(1 <= len(author.get("name", "")) <= 120)
        if "email" in author:
            self.assertTrue(1 <= len(author["email"]) <= 320)
        if "url" in author:
            self.assertTrue(1 <= len(author["url"]) <= 2048)

        openai_ext = root_manifest.get("extensions", {}).get("com.openai", {})
        extra_ext = set(openai_ext.keys()) - OPENAI_EXT_ALLOWED_KEYS
        self.assertFalse(extra_ext, f"Disallowed keys in extensions.com.openai: {extra_ext}")

        iface = openai_ext.get("interface", {})
        extra_iface = set(iface.keys()) - OPENAI_INTERFACE_ALLOWED_KEYS
        self.assertFalse(extra_iface, f"Disallowed keys in extensions.com.openai.interface: {extra_iface}")

        self.assertTrue(1 <= len(iface.get("displayName", "")) <= 30)
        self.assertNotIn("\n", iface["displayName"])
        self.assertTrue(
            1 <= len(iface.get("shortDescription", "")) <= 30,
            f"shortDescription exceeds 30 chars: {iface.get('shortDescription')!r}",
        )
        self.assertNotIn("\n", iface["shortDescription"])
        self.assertTrue(1 <= len(iface.get("longDescription", "")) <= 4000)
        self.assertTrue(1 <= len(iface.get("developerName", "")) <= 80)
        self.assertIn(iface.get("category"), OPENAI_CATEGORY_ENUM)

        caps = iface.get("capabilities", [])
        self.assertLessEqual(len(caps), 20)
        for cap in caps:
            self.assertTrue(isinstance(cap, str) and 1 <= len(cap.strip()) <= 120 and "\n" not in cap)

        brand_light = iface.get("brandColor", "")
        brand_dark = iface.get("brandColorDark", "")
        self.assertRegex(brand_light, HEX_COLOR_RE)
        self.assertRegex(brand_dark, HEX_COLOR_RE)
        self.assertGreaterEqual(contrast_ratio(brand_light, "#FFFFFF"), 2.0)
        self.assertGreaterEqual(contrast_ratio(brand_dark, "#212121"), 2.0)

        for url_key in ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL"):
            raw_url = iface.get(url_key, "")
            self.assertLessEqual(len(raw_url), 1024)
            parsed = urlparse(raw_url)
            self.assertEqual(parsed.scheme, "https", f"{url_key} must be https")
            self.assertEqual(parsed.hostname, "matrixmdsoftware.com", f"{url_key} host mismatch")

        for icon_key in ("composerIcon", "composerIconDark", "logo", "logoDark"):
            rel = iface.get(icon_key, "")
            self.assertTrue(rel.startswith("./assets/") and rel.endswith(".png"), f"Bad {icon_key}: {rel!r}")
            self.assertTrue((plugin_dir / rel.removeprefix("./")).is_file(), f"Missing {icon_key} file {rel}")

        prompts = iface.get("defaultPrompt", [])
        self.assertTrue(1 <= len(prompts) <= 3)
        normalized_prompts = set()
        for prompt in prompts:
            self.assertTrue(1 <= len(prompt) <= 128)
            self.assertNotIn("\n", prompt)
            self.assertNotIn("@", prompt)
            norm = " ".join(prompt.split()).casefold()
            self.assertNotIn(norm, normalized_prompts, f"Duplicate defaultPrompt: {prompt!r}")
            normalized_prompts.add(norm)

        review = openai_ext.get("review", {})
        extra_review = set(review.keys()) - OPENAI_REVIEW_ALLOWED_KEYS
        self.assertFalse(extra_review, f"Disallowed keys in extensions.com.openai.review: {extra_review}")
        self.assertNotIn("test_credentials", review)
        self.assertNotIn("reviewer_instructions", review)
        self.assertIs(review.get("commerce"), False)
        self.assertTrue(isinstance(review.get("commerce_description"), str) and review["commerce_description"].strip())

        cases = review.get("test_cases", {})
        extra_cases = set(cases.keys()) - OPENAI_TEST_CASES_ALLOWED_KEYS
        self.assertFalse(extra_cases, f"Disallowed keys in review.test_cases: {extra_cases}")
        pos = cases.get("positive", [])
        neg = cases.get("negative", [])
        self.assertEqual(len(pos), 5, f"Expected exactly 5 positive review cases, got {len(pos)}")
        self.assertEqual(len(neg), 3, f"Expected exactly 3 negative review cases, got {len(neg)}")
        for case in pos:
            extra_case_keys = set(case.keys()) - OPENAI_CASE_ALLOWED_KEYS
            self.assertFalse(extra_case_keys, f"Disallowed keys in positive case: {extra_case_keys}")
            for key in ("description", "prompt", "tools_triggered", "expected_behavior"):
                self.assertTrue(isinstance(case.get(key), str) and case[key].strip(), f"Missing {key} in positive case")
            self.assertLessEqual(len(case["description"]), 4000)
            tools = [t.strip() for t in case["tools_triggered"].split(",") if t.strip()]
            self.assertTrue(tools, "Positive review case must list tools_triggered")
            for tool in tools:
                self.assertIn(tool, EXPECTED_TENANT_MCP_TOOLS, f"Unknown /mcp tool in review case: {tool!r}")
        for case in neg:
            extra_case_keys = set(case.keys()) - OPENAI_CASE_ALLOWED_KEYS
            self.assertFalse(extra_case_keys, f"Disallowed keys in negative case: {extra_case_keys}")
            for key in ("description", "prompt"):
                self.assertTrue(isinstance(case.get(key), str) and case[key].strip(), f"Missing {key} in negative case")

        pub = openai_ext.get("publication", {})
        extra_pub = set(pub.keys()) - OPENAI_PUBLICATION_ALLOWED_KEYS
        self.assertFalse(extra_pub, f"Disallowed keys in extensions.com.openai.publication: {extra_pub}")
        self.assertEqual(pub.get("countries"), [])
        self.assertTrue(isinstance(pub.get("release_notes"), str) and pub["release_notes"].strip())
        translations = pub.get("translations", {})
        for locale, entry in translations.items():
            self.assertTrue(isinstance(locale, str) and locale.strip())
            extra_trans = set(entry.keys()) - OPENAI_TRANSLATION_ALLOWED_KEYS
            self.assertFalse(
                extra_trans,
                f"Disallowed keys in publication.translations.{locale} (OpenAI only permits subtitle & description): {extra_trans}",
            )
            self.assertTrue(
                isinstance(entry.get("subtitle"), str)
                and 1 <= len(entry["subtitle"]) <= 30
                and "\n" not in entry["subtitle"],
                f"Translation {locale} subtitle invalid: {entry.get('subtitle')!r}",
            )
            self.assertTrue(
                isinstance(entry.get("description"), str) and 1 <= len(entry["description"]) <= 4000,
                f"Translation {locale} description invalid",
            )
        for required_locale in ("es-ES", "es-419"):
            self.assertIn(required_locale, translations, f"Missing translation {required_locale}")

        portable_mcp = load_json(plugin_dir / "mcp.json")
        for srv_name, srv in portable_mcp["mcpServers"].items():
            auth = srv.get("extensions", {}).get("com.openai", {}).get("auth", {})
            extra_auth = set(auth.keys()) - OPENAI_MCP_AUTH_ALLOWED_KEYS
            self.assertFalse(extra_auth, f"Disallowed keys in mcp.json {srv_name} auth: {extra_auth}")
            self.assertEqual(set(auth.get("client", {}).keys()), OPENAI_MCP_AUTH_DCR_CLIENT_KEYS)

    def test_openai_skill_agent_yaml_and_identity_limits(self):
        plugin_dir = PLUGINS_DIR / "matrixmd"
        for skill_name in EXPECTED_SKILLS["matrixmd"]:
            self.assertLessEqual(
                len(f"matrixmd:{skill_name}"),
                64,
                f"Combined plugin:skill identity exceeds 64 chars: matrixmd:{skill_name}",
            )
            yaml_path = plugin_dir / "skills" / skill_name / "agents" / "openai.yaml"
            self.assertTrue(yaml_path.is_file(), f"Missing {yaml_path}")
            top_keys: set[str] = set()
            iface_keys: set[str] = set()
            in_interface = False
            for raw_line in yaml_path.read_text(encoding="utf-8").splitlines():
                if not raw_line.strip() or raw_line.lstrip().startswith("#"):
                    continue
                if not raw_line.startswith(" "):
                    key = raw_line.split(":", 1)[0].strip()
                    top_keys.add(key)
                    in_interface = key == "interface"
                elif in_interface and raw_line.startswith("  ") and not raw_line.startswith("   "):
                    key = raw_line.strip().split(":", 1)[0].strip()
                    iface_keys.add(key)
            self.assertFalse(top_keys - OPENAI_SKILL_AGENT_TOP_KEYS, f"Extra top keys in {yaml_path}")
            self.assertIn("interface", top_keys, f"Missing interface in {yaml_path}")
            self.assertFalse(iface_keys - OPENAI_SKILL_AGENT_INTERFACE_KEYS, f"Extra interface keys in {yaml_path}")
            self.assertIn("display_name", iface_keys, f"Missing display_name in {yaml_path}")
            self.assertIn("short_description", iface_keys, f"Missing short_description in {yaml_path}")

    def test_gitversion_config_and_source_placeholder_versions(self):
        gv_path = ROOT / "GitVersion.yml"
        self.assertTrue(gv_path.is_file(), "Missing GitVersion.yml at repo root")
        gv_text = gv_path.read_text(encoding="utf-8")
        self.assertRegex(gv_text, r"(?m)^workflow:\s*GitHubFlow/v1\s*$")
        next_match = re.search(r"(?m)^next-version:\s*['\"]?([^'\"\s#]+)['\"]?\s*$", gv_text)
        self.assertIsNotNone(next_match, "GitVersion.yml must declare next-version")
        next_ver = next_match.group(1)
        self.assertRegex(next_ver, SEMVER_RE)
        self.assertLessEqual(len(next_ver), 64)
        self.assertRegex(gv_text, r"(?m)^\s+main:\s*$")
        self.assertRegex(gv_text, r"(?m)^\s+mode:\s*ContinuousDeployment\s*$")
        self.assertRegex(gv_text, r"(?m)^\s+pull-request:\s*$")
        self.assertRegex(gv_text, r"(?m)^\s+label:\s*['\"]?pr\{Number\}['\"]?\s*$")

        for rel in (
            "plugins/matrixmd/plugin.json",
            "plugins/matrixmd/.claude-plugin/plugin.json",
        ):
            data = load_json(ROOT / rel)
            self.assertEqual(data["version"], "0.0.0", f"{rel} must use placeholder 0.0.0 for GitVersion")
        for rel in (
            ".cursor-plugin/marketplace.json",
            ".grok-plugin/marketplace.json",
        ):
            data = load_json(ROOT / rel)
            entries = {p["name"]: p for p in data["plugins"]}
            self.assertEqual(entries["matrixmd"]["version"], "0.0.0", f"{rel} must use placeholder 0.0.0")

        notes = load_json(PLUGINS_DIR / "matrixmd/plugin.json")["extensions"]["com.openai"]["publication"][
            "release_notes"
        ]
        self.assertFalse(
            notes.startswith(("Version ", "Release v")),
            f"Source release_notes must be version-neutral, got: {notes!r}",
        )

    def test_package_openai_zip_script(self):
        script = ROOT / "scripts" / "package_openai_zip.py"
        self.assertTrue(script.is_file(), f"Missing {script}")
        source_manifest_before = (PLUGINS_DIR / "matrixmd" / "plugin.json").read_bytes()

        for test_version in ("1.2.0", "1.2.0-pr4.1"):
            self.assertRegex(test_version, SEMVER_RE)
            self.assertLessEqual(len(test_version), 64)
            with tempfile.TemporaryDirectory() as tmpdir:
                out_zip_a = Path(tmpdir) / f"a-{test_version}.zip"
                out_zip_b = Path(tmpdir) / f"b-{test_version}.zip"
                for out_zip in (out_zip_a, out_zip_b):
                    res = subprocess.run(
                        [sys.executable, "-B", str(script), "--version", test_version, "--output", str(out_zip)],
                        cwd=str(ROOT),
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(res.returncode, 0, f"packager failed:\n{res.stdout}\n{res.stderr}")
                    self.assertTrue(out_zip.is_file(), "Expected output ZIP file")

                self.assertEqual(
                    out_zip_a.read_bytes(),
                    out_zip_b.read_bytes(),
                    f"OpenAI ZIP is not byte-for-byte deterministic for {test_version}",
                )
                self.assertLessEqual(out_zip_a.stat().st_size, 100 * 1000 * 1000)

                with zipfile.ZipFile(out_zip_a, "r") as zf:
                    names = zf.namelist()
                    self.assertEqual(len(names), len(set(names)), "Duplicate entries in OpenAI ZIP")
                    self.assertLessEqual(len(names), 5000)
                    total_uncompressed = sum(info.file_size for info in zf.infolist())
                    self.assertLessEqual(total_uncompressed, 512 * 1024 * 1024)

                    for name in names:
                        self.assertNotIn("\\", name)
                        self.assertFalse(name.startswith("/"))
                        parts = name.split("/")
                        self.assertLessEqual(len(parts), 20)
                        self.assertNotIn("..", parts)
                        self.assertFalse(
                            any(p.startswith(".") for p in parts),
                            f"Hidden/dot entry must be excluded from OpenAI ZIP: {name}",
                        )
                        for forbidden in (
                            ".claude-plugin",
                            ".mcp.json",
                            ".app.json",
                            "hooks",
                            "__pycache__",
                            "__MACOSX",
                        ):
                            self.assertNotIn(forbidden, parts, f"Forbidden entry in OpenAI ZIP: {name}")

                    for required in (
                        "plugin.json",
                        "mcp.json",
                        "README.md",
                        "assets/icon.png",
                        "assets/icon-dark.png",
                        "assets/logo.png",
                        "assets/logo-dark.png",
                    ):
                        self.assertIn(required, names, f"Missing {required} in OpenAI ZIP")
                    for skill_name in EXPECTED_SKILLS["matrixmd"]:
                        self.assertIn(f"skills/{skill_name}/SKILL.md", names)
                        self.assertIn(f"skills/{skill_name}/agents/openai.yaml", names)

                    stamped = json.loads(zf.read("plugin.json").decode("utf-8"))
                    self.assertEqual(stamped["version"], test_version)
                    pub = stamped["extensions"]["com.openai"]["publication"]
                    self.assertTrue(
                        pub["release_notes"].startswith(f"Release v{test_version}: "),
                        f"Expected dynamic release_notes prefix, got {pub['release_notes']!r}",
                    )
                    for loc, trans in pub["translations"].items():
                        self.assertEqual(
                            set(trans.keys()) - OPENAI_TRANSLATION_ALLOWED_KEYS,
                            set(),
                            f"Extra keys in stamped translation {loc}",
                        )

        self.assertEqual(
            (PLUGINS_DIR / "matrixmd" / "plugin.json").read_bytes(),
            source_manifest_before,
            "Packaging must not mutate source plugin.json",
        )

    def test_package_release_artifacts_script(self):
        script = ROOT / "scripts" / "package_release_artifacts.py"
        self.assertTrue(script.is_file(), f"Missing {script}")
        tracked_manifests = [
            PLUGINS_DIR / "matrixmd" / "plugin.json",
            PLUGINS_DIR / "matrixmd" / ".claude-plugin" / "plugin.json",
            ROOT / ".cursor-plugin" / "marketplace.json",
            ROOT / ".grok-plugin" / "marketplace.json",
        ]
        before_bytes = {p: p.read_bytes() for p in tracked_manifests}

        for test_version, is_prod in (("1.2.0", "true"), ("1.2.0-pr4.1", "false")):
            with tempfile.TemporaryDirectory() as tmpdir:
                out_a = Path(tmpdir) / "dist_a"
                out_b = Path(tmpdir) / "dist_b"
                stage = Path(tmpdir) / "staged"
                for idx, out_dir in enumerate((out_a, out_b)):
                    cmd = [
                        sys.executable,
                        "-B",
                        str(script),
                        "--version",
                        test_version,
                        "--output-dir",
                        str(out_dir),
                        "--release-tag",
                        f"v{test_version}",
                        "--full-semver",
                        test_version,
                        "--major-minor-patch",
                        "1.2.0",
                        "--informational-version",
                        f"{test_version}+abc1234",
                        "--commit-sha",
                        "0" * 40,
                        "--is-production",
                        is_prod,
                    ]
                    if idx == 0:
                        cmd.extend(["--stage-dir", str(stage)])
                    res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
                    self.assertEqual(res.returncode, 0, f"release packager failed:\n{res.stdout}\n{res.stderr}")

                expected_zips = [
                    f"matrixmd-marketplace-v{test_version}.zip",
                    f"matrixmd-openai-plugin-v{test_version}.zip",
                    f"matrixmd-plugin-v{test_version}.zip",
                ]
                for zip_name in expected_zips:
                    self.assertEqual(
                        (out_a / zip_name).read_bytes(),
                        (out_b / zip_name).read_bytes(),
                        f"{zip_name} is not deterministic",
                    )

                checksum_lines = [
                    line for line in (out_a / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines() if line.strip()
                ]
                self.assertEqual(len(checksum_lines), 3)
                for line in checksum_lines:
                    digest, fname = line.split("  ", 1)
                    self.assertIn(fname, expected_zips)
                    actual = hashlib.sha256((out_a / fname).read_bytes()).hexdigest()
                    self.assertEqual(digest, actual, f"SHA-256 mismatch for {fname}")

                manifest = load_json(out_a / "release-manifest.json")
                self.assertEqual(manifest["version"], test_version)
                self.assertEqual(manifest["release_tag"], f"v{test_version}")
                self.assertEqual(manifest["is_production"], is_prod == "true")
                self.assertEqual(sorted(a["name"] for a in manifest["artifacts"]), expected_zips)

                with zipfile.ZipFile(out_a / f"matrixmd-plugin-v{test_version}.zip", "r") as zf:
                    self.assertEqual(json.loads(zf.read("plugin.json"))["version"], test_version)
                    self.assertEqual(json.loads(zf.read(".claude-plugin/plugin.json"))["version"], test_version)
                    self.assertIn(".mcp.json", zf.namelist())
                    self.assertIn("mcp.json", zf.namelist())

                with zipfile.ZipFile(out_a / f"matrixmd-marketplace-v{test_version}.zip", "r") as zf:
                    self.assertEqual(json.loads(zf.read("plugins/matrixmd/plugin.json"))["version"], test_version)
                    self.assertEqual(
                        json.loads(zf.read("plugins/matrixmd/.claude-plugin/plugin.json"))["version"], test_version
                    )
                    for mp in (".cursor-plugin/marketplace.json", ".grok-plugin/marketplace.json"):
                        entries = {p["name"]: p for p in json.loads(zf.read(mp))["plugins"]}
                        self.assertEqual(entries["matrixmd"]["version"], test_version)

                self.assertEqual(load_json(stage / "plugins/matrixmd/plugin.json")["version"], test_version)
                self.assertEqual(
                    load_json(stage / "plugins/matrixmd/.claude-plugin/plugin.json")["version"], test_version
                )
                self.assertEqual(
                    load_json(stage / ".cursor-plugin/marketplace.json")["plugins"][0]["version"], test_version
                )
                self.assertEqual(
                    load_json(stage / ".grok-plugin/marketplace.json")["plugins"][0]["version"], test_version
                )

        for path, raw in before_bytes.items():
            self.assertEqual(path.read_bytes(), raw, f"Release packager mutated tracked file {path}")

    def test_cicd_workflow_contract(self):
        cicd_path = ROOT / ".github" / "workflows" / "cicd.yml"
        old_validate = ROOT / ".github" / "workflows" / "validate.yml"
        self.assertTrue(cicd_path.is_file(), "Missing .github/workflows/cicd.yml")
        self.assertFalse(old_validate.exists(), "Legacy .github/workflows/validate.yml must be removed")

        lines = cicd_path.read_text(encoding="utf-8").splitlines()

        uses_matches = [
            re.sub(r"\s+#.*$", "", m.group(1).strip().strip("'\""))
            for line in lines
            if (m := re.match(r"^\s*(?:-\s*)?uses:\s*(.+)$", line))
        ]
        self.assertTrue(uses_matches, "No GitHub Actions 'uses:' entries found in cicd.yml")
        for ref in uses_matches:
            self.assertRegex(ref, PINNED_ACTION_RE, f"Action must be pinned to a 40-char commit SHA: {ref!r}")

        jobs: dict[str, list[str]] = {}
        in_jobs = False
        current_job: str | None = None
        for line in lines:
            if re.match(r"^jobs:\s*$", line):
                in_jobs = True
                continue
            if in_jobs and re.match(r"^\S", line):
                in_jobs = False
                current_job = None
            if not in_jobs:
                continue
            jm = re.match(r"^  ([a-z0-9_-]+):\s*$", line)
            if jm:
                current_job = jm.group(1)
                jobs[current_job] = []
            elif current_job is not None:
                jobs[current_job].append(line)

        self.assertEqual(
            set(jobs.keys()),
            {"version", "contract-tests", "package-and-validate", "release", "cleanup"},
            f"Unexpected cicd.yml job set: {sorted(jobs.keys())}",
        )
        for job_name, job_lines in jobs.items():
            body = "\n".join(job_lines)
            self.assertRegex(body, r"(?m)^    runs-on:\s*ubuntu-24\.04\s*$", f"Job {job_name} must use ubuntu-24.04")
            self.assertRegex(
                body, r"(?m)^    timeout-minutes:\s*\d+\s*$", f"Job {job_name} must declare timeout-minutes"
            )

        in_run_block = False
        run_indent = 0
        for idx, line in enumerate(lines, start=1):
            rm = re.match(r"^(\s*)(?:-\s*)?run:\s*(.*)$", line)
            if rm:
                tail = rm.group(2).strip()
                if tail in {"|", "|-", "|+", ">", ">-", ">+"}:
                    in_run_block = True
                    run_indent = len(rm.group(1))
                else:
                    self.assertNotIn("${{", tail, f"Inline expression in run: at cicd.yml:{idx}")
                continue
            if in_run_block:
                if line.strip() == "":
                    continue
                curr_indent = len(line) - len(line.lstrip(" "))
                if curr_indent <= run_indent:
                    in_run_block = False
                else:
                    self.assertNotIn(
                        "${{",
                        line,
                        f"Unsafe GitHub Actions expression inside run block at cicd.yml:{idx}: {line!r}",
                    )

    def test_anthropic_directory_manifest_and_readme(self):
        plugin_dir = PLUGINS_DIR / "matrixmd"
        claude_manifest = load_json(plugin_dir / ".claude-plugin/plugin.json")
        self.assertEqual(claude_manifest.get("icon"), "./.claude-plugin/icon.png")
        self.assertEqual(claude_manifest.get("privacyPolicyUrl"), "https://matrixmdsoftware.com/privacy/")
        self.assertEqual(claude_manifest.get("supportUrl"), "https://matrixmdsoftware.com/contact/")

        readme_text = (plugin_dir / "README.md").read_text(encoding="utf-8")
        no_code = FENCED_CODE_RE.sub("", readme_text)
        self.assertGreaterEqual(len(no_code.split()), 40, "plugins/matrixmd/README.md must have >= 40 words")
        self.assertNotIn("```", readme_text, "plugins/matrixmd/README.md must not include raw code/JSON blocks")
        self.assertNotIn("/plugin install", readme_text)
        self.assertNotIn("mcp.matrixmdsoftware.com", readme_text)
        self.assertNotIn("auth.matrixmdsoftware.com", readme_text)
        for required_phrase in (
            "Read & search",
            "Create, update & archive/delete",
            "State changes",
            "Send / publish",
            "Permissions & audit",
            "https://matrixmdsoftware.com/asistentes/",
            "https://matrixmdsoftware.com/privacy/",
            "https://matrixmdsoftware.com/terms/",
        ):
            self.assertIn(required_phrase, readme_text, f"Missing directory disclosure {required_phrase!r} in README")

    def test_anthropic_directory_skills_text_policy(self):
        skills_root = PLUGINS_DIR / "matrixmd" / "skills"
        violations: list[str] = []
        for md_file in sorted(skills_root.rglob("*.md")):
            rel = md_file.relative_to(ROOT)
            text = md_file.read_text(encoding="utf-8")
            for label, rx in ANTHROPIC_SKILL_FORBIDDEN_PATTERNS.items():
                matches = sorted(set(m.group(0) for m in rx.finditer(text)))
                if matches:
                    violations.append(f"{rel} [{label}]: {matches}")
        self.assertEqual(
            violations,
            [],
            "Anthropic Directory policy violations in plugins/matrixmd/skills:\n" + "\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
