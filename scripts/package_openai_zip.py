#!/usr/bin/env python3
"""Build a deterministic, OpenAI-Directory-compliant ZIP archive for a portable plugin.

Resolves the version from CLI flags, GitVersion env/CLI, Git tags, GitVersion.yml, or
manifest fallback, and stamps `plugin.json` in memory without mutating the repository.

Usage:
    python3 -B scripts/package_openai_zip.py
    python3 -B scripts/package_openai_zip.py --version 1.2.0 --output dist/matrixmd-openai-plugin-v1.2.0.zip
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLUGIN_DIR = REPO_ROOT / "plugins" / "matrixmd"

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")
NEXT_VERSION_RE = re.compile(r"^\s*next-version\s*:\s*['\"]?([^'\"\s#]+)['\"]?\s*(?:#.*)?$", re.MULTILINE)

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


def validate_semver(version: str) -> str:
    candidate = version.strip()
    if not candidate or len(candidate) > 64 or not SEMVER_RE.fullmatch(candidate):
        raise ValueError(f"Invalid SemVer version (max 64 chars): {version!r}")
    return candidate


def _run_capture(cmd: list[str], cwd: Path) -> str | None:
    try:
        res = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    out = res.stdout.strip()
    return out or None


def _read_gitversion_next_version(repo_root: Path) -> str | None:
    gv_path = repo_root / "GitVersion.yml"
    if not gv_path.is_file():
        return None
    match = NEXT_VERSION_RE.search(gv_path.read_text(encoding="utf-8"))
    if not match:
        return None
    return validate_semver(match.group(1))


def resolve_version(
    explicit_version: str | None = None,
    repo_root: Path = REPO_ROOT,
    plugin_dir: Path = DEFAULT_PLUGIN_DIR,
) -> str:
    if explicit_version is not None and explicit_version.strip():
        return validate_semver(explicit_version)

    for env_key in ("GITVERSION_SEMVER", "PLUGIN_VERSION"):
        env_val = os.environ.get(env_key, "").strip()
        if env_val:
            return validate_semver(env_val)

    for binary in ("dotnet-gitversion", "gitversion"):
        if shutil.which(binary):
            gv_out = _run_capture([binary, "/showvariable", "SemVer"], repo_root)
            if gv_out and SEMVER_RE.fullmatch(gv_out) and len(gv_out) <= 64:
                return gv_out

    exact_tag = _run_capture(["git", "describe", "--tags", "--exact-match"], repo_root)
    if exact_tag:
        stripped = exact_tag.lstrip("vV")
        if SEMVER_RE.fullmatch(stripped) and len(stripped) <= 64:
            return stripped

    tag_list = _run_capture(["git", "tag", "--list", "v[0-9]*", "--sort=-v:refname"], repo_root)
    if tag_list:
        for line in tag_list.splitlines():
            stripped = line.strip().lstrip("vV")
            if SEMVER_RE.fullmatch(stripped) and len(stripped) <= 64:
                return stripped

    manifest_version = ""
    manifest_path = plugin_dir / "plugin.json"
    if manifest_path.is_file():
        manifest_version = str(json.loads(manifest_path.read_text(encoding="utf-8")).get("version", "")).strip()

    if manifest_version == "0.0.0":
        next_ver = _read_gitversion_next_version(repo_root)
        if next_ver:
            return next_ver

    if manifest_version:
        return validate_semver(manifest_version)

    raise ValueError("Unable to resolve plugin SemVer version")


def stamp_plugin_manifest(manifest: dict, version: str) -> dict:
    stamped_version = validate_semver(version)
    stamped = copy.deepcopy(manifest)
    stamped["version"] = stamped_version
    pub = stamped.get("extensions", {}).get("com.openai", {}).get("publication")
    if isinstance(pub, dict):
        notes = pub.get("release_notes")
        if isinstance(notes, str) and notes.strip():
            trimmed = notes.strip()
            if not trimmed.startswith(("Release v", "Version ")):
                pub["release_notes"] = f"Release v{stamped_version}: {trimmed}"
    return stamped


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


def build_openai_zip(
    plugin_dir: Path,
    output_path: Path | None = None,
    version: str | None = None,
) -> Path:
    plugin_dir = plugin_dir.resolve()
    raw_manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    plugin_name = raw_manifest["name"]
    resolved_version = resolve_version(version, repo_root=REPO_ROOT, plugin_dir=plugin_dir)
    stamped_manifest_bytes = (
        json.dumps(stamp_plugin_manifest(raw_manifest, resolved_version), indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")

    if output_path is None:
        output_path = REPO_ROOT / "dist" / f"{plugin_name}-openai-plugin-v{resolved_version}.zip"
    output_path = output_path.resolve()

    if plugin_dir in output_path.parents or output_path == plugin_dir:
        raise ValueError(f"Output ZIP must be written outside plugin_dir ({plugin_dir})")

    files = collect_package_files(plugin_dir)
    if len(files) > MAX_ENTRIES:
        raise ValueError(f"Too many archive entries ({len(files)} > {MAX_ENTRIES})")

    payloads: list[tuple[str, bytes]] = []
    total_uncompressed = 0
    for path in files:
        arcname = path.relative_to(plugin_dir).as_posix()
        if "\\" in arcname or arcname.startswith("/") or ".." in arcname.split("/"):
            raise ValueError(f"Unsafe archive path: {arcname!r}")
        raw = stamped_manifest_bytes if arcname == "plugin.json" else path.read_bytes()
        if len(raw) > MAX_SINGLE_FILE_BYTES:
            raise ValueError(f"File exceeds 100 MiB limit: {path}")
        total_uncompressed += len(raw)
        if path.suffix.lower() in {".json", ".md", ".yaml", ".yml", ".txt"}:
            text = raw.decode("utf-8")
            if SECRET_RE.search(text):
                raise ValueError(f"Potential secret detected in {path}")
        payloads.append((arcname, raw))

    if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
        raise ValueError(f"Uncompressed size exceeds 512 MiB ({total_uncompressed} bytes)")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, raw in payloads:
            zi = zipfile.ZipInfo(arcname, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100644 << 16
            zf.writestr(zi, raw)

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
    parser.add_argument(
        "--version",
        type=str,
        default=None,
        help="Explicit SemVer version to stamp in memory (default: resolve via GitVersion/env/tags/GitVersion.yml)",
    )
    args = parser.parse_args(argv)
    out = build_openai_zip(args.plugin_dir, args.output, version=args.version)
    with zipfile.ZipFile(out, "r") as zf:
        entries = zf.namelist()
    print(f"Packaged {out} ({len(entries)} files, {out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
