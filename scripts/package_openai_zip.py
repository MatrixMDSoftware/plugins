#!/usr/bin/env python3
"""Build a deterministic, OpenAI-Directory-compliant ZIP archive for a portable plugin.

Excludes Claude/Codex dotfiles (`.claude-plugin/`, `.mcp.json`, `.codex-plugin/`,
`.app.json`, `hooks/`), OS/Python caches, and validates OpenAI archive limits.

Usage:
    python3 -B scripts/package_openai_zip.py
    python3 -B scripts/package_openai_zip.py --plugin-dir plugins/matrixmd --output dist/custom.zip
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLUGIN_DIR = REPO_ROOT / "plugins" / "matrixmd"

EXCLUDED_TOP_NAMES = frozenset(
    {
        ".claude-plugin",
        ".codex-plugin",
        ".mcp.json",
        ".app.json",
        "hooks",
        "__pycache__",
        "__MACOSX",
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
    }
)
EXCLUDED_ANY_NAMES = frozenset(
    {
        "__pycache__",
        "__MACOSX",
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
    }
)
SECRET_RE = re.compile(
    r"(?:sk_(?:live|test)_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{20,}|Authorization\s*:\s*Bearer\s+[A-Za-z0-9._-]{16,})",
    re.IGNORECASE,
)

MAX_COMPRESSED_BYTES = 100 * 1000 * 1000
MAX_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_SINGLE_FILE_BYTES = 100 * 1024 * 1024
MAX_ENTRIES = 5000
MAX_PATH_DEPTH = 20
FIXED_ZIP_TIME = (2026, 12, 30, 0, 0, 0)


def collect_package_files(plugin_dir: Path) -> list[Path]:
    plugin_dir = plugin_dir.resolve()
    if not (plugin_dir / "plugin.json").is_file():
        raise ValueError(f"Missing portable plugin.json in {plugin_dir}")

    files: list[Path] = []
    for path in sorted(plugin_dir.rglob("*")):
        rel = path.relative_to(plugin_dir)
        parts = rel.parts
        if not parts:
            continue
        if parts[0] in EXCLUDED_TOP_NAMES:
            continue
        if any(part in EXCLUDED_ANY_NAMES or part.startswith(".") or part.endswith(".pyc") for part in parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Symlink not permitted in OpenAI ZIP: {rel}")
        if not path.is_file():
            continue
        if len(parts) > MAX_PATH_DEPTH:
            raise ValueError(f"Archive path exceeds {MAX_PATH_DEPTH} segments: {rel}")
        files.append(path)

    rel_set = {f.relative_to(plugin_dir).as_posix() for f in files}
    for required in ("plugin.json", "mcp.json"):
        if required not in rel_set:
            raise ValueError(f"Required file {required!r} missing from packaged files")
    if not any(p.startswith("skills/") and p.endswith("/SKILL.md") for p in rel_set):
        raise ValueError("Package must include at least one skills/<name>/SKILL.md")
    return files


def build_openai_zip(plugin_dir: Path, output_path: Path | None = None) -> Path:
    plugin_dir = plugin_dir.resolve()
    manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    plugin_name = manifest["name"]
    version = manifest["version"]

    if output_path is None:
        output_path = REPO_ROOT / "dist" / f"{plugin_name}-openai-plugin-v{version}.zip"
    output_path = output_path.resolve()

    if plugin_dir in output_path.parents or output_path == plugin_dir:
        raise ValueError(f"Output ZIP must be written outside plugin_dir ({plugin_dir})")

    files = collect_package_files(plugin_dir)
    if len(files) > MAX_ENTRIES:
        raise ValueError(f"Too many archive entries ({len(files)} > {MAX_ENTRIES})")

    total_uncompressed = 0
    for path in files:
        raw = path.read_bytes()
        if len(raw) > MAX_SINGLE_FILE_BYTES:
            raise ValueError(f"File exceeds 100 MiB limit: {path}")
        total_uncompressed += len(raw)
        if path.suffix.lower() in {".json", ".md", ".yaml", ".yml", ".txt"}:
            text = raw.decode("utf-8")
            if SECRET_RE.search(text):
                raise ValueError(f"Potential secret detected in {path}")

    if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
        raise ValueError(f"Uncompressed size exceeds 512 MiB ({total_uncompressed} bytes)")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            arcname = path.relative_to(plugin_dir).as_posix()
            if "\\" in arcname or arcname.startswith("/") or ".." in arcname.split("/"):
                raise ValueError(f"Unsafe archive path: {arcname!r}")
            zi = zipfile.ZipInfo(arcname, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100644 << 16
            zf.writestr(zi, path.read_bytes())

    compressed_size = output_path.stat().st_size
    if compressed_size > MAX_COMPRESSED_BYTES:
        output_path.unlink(missing_ok=True)
        raise ValueError(f"Compressed ZIP exceeds 100 MB ({compressed_size} bytes)")

    return output_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package a MatrixMD portable plugin as an OpenAI Directory ZIP.")
    parser.add_argument(
        "--plugin-dir",
        type=Path,
        default=DEFAULT_PLUGIN_DIR,
        help="Path to the portable plugin root (default: plugins/matrixmd)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output ZIP path (default: dist/<name>-openai-plugin-v<version>.zip)",
    )
    args = parser.parse_args(argv)
    out = build_openai_zip(args.plugin_dir, args.output)
    with zipfile.ZipFile(out, "r") as zf:
        entries = zf.namelist()
    print(f"Packaged {out} ({len(entries)} files, {out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
