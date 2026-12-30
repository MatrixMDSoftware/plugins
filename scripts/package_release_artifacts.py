#!/usr/bin/env python3
"""Build all deterministic, GitVersion-stamped release artifacts for MatrixMDSoftware/plugins.

Outputs into `--output-dir` (default: `dist/`):
  1. matrixmd-openai-plugin-v<version>.zip  (OpenAI ChatGPT & Codex Directory upload ZIP)
  2. matrixmd-plugin-v<version>.zip         (Full portable/Claude/Cursor/Grok plugin bundle)
  3. matrixmd-marketplace-v<version>.zip    (Full multi-runtime marketplace bundle)
  4. SHA256SUMS.txt                         (Standard sha256sum file for all 3 ZIPs)
  5. release-manifest.json                  (Structured GitVersion & artifact inventory)

Optional `--stage-dir` writes a clean, version-stamped copy of the marketplace + plugin
tree without mutating any tracked files in the repository so CI can validate stamped
manifests directly with Claude Code CLI (`--strict` and `--profile directory --strict`).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from package_openai_zip import (  # noqa: E402
    DEFAULT_PLUGIN_DIR,
    EXCLUDED_ANY_NAMES,
    FIXED_ZIP_TIME,
    REPO_ROOT,
    SECRET_RE,
    build_openai_zip,
    resolve_version,
    stamp_plugin_manifest,
    validate_semver,
)

MARKETPLACE_ROOT_FILES = (
    ".claude-plugin/marketplace.json",
    ".cursor-plugin/marketplace.json",
    ".grok-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
    "skills.sh.json",
    "LICENSE",
    "README.md",
)

VERSIONED_MARKETPLACE_FILES = frozenset(
    {
        ".cursor-plugin/marketplace.json",
        ".grok-plugin/marketplace.json",
    }
)


def _dump_json_bytes(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_head_sha(repo_root: Path) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def _stamp_claude_manifest(raw_bytes: bytes, version: str) -> bytes:
    data = json.loads(raw_bytes.decode("utf-8"))
    data["version"] = version
    return _dump_json_bytes(data)


def _stamp_marketplace_manifest(raw_bytes: bytes, version: str, plugin_name: str = "matrixmd") -> bytes:
    data = copy.deepcopy(json.loads(raw_bytes.decode("utf-8")))
    for entry in data.get("plugins", []):
        if entry.get("name") == plugin_name and "version" in entry:
            entry["version"] = version
    return _dump_json_bytes(data)


def _collect_full_plugin_payloads(plugin_dir: Path, version: str) -> list[tuple[str, bytes]]:
    plugin_dir = plugin_dir.resolve()
    payloads: list[tuple[str, bytes]] = []
    for path in sorted(plugin_dir.rglob("*")):
        rel = path.relative_to(plugin_dir)
        parts = rel.parts
        if not parts:
            continue
        if any(part in EXCLUDED_ANY_NAMES or part.endswith(".pyc") for part in parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Symlink not permitted in plugin bundle: {rel}")
        if not path.is_file():
            continue
        arcname = rel.as_posix()
        raw = path.read_bytes()
        if arcname == "plugin.json":
            raw = _dump_json_bytes(stamp_plugin_manifest(json.loads(raw.decode("utf-8")), version))
        elif arcname == ".claude-plugin/plugin.json":
            raw = _stamp_claude_manifest(raw, version)
        if path.suffix.lower() in {".json", ".md", ".yaml", ".yml", ".txt"}:
            if SECRET_RE.search(raw.decode("utf-8")):
                raise ValueError(f"Potential secret detected in {path}")
        payloads.append((arcname, raw))
    return payloads


def _collect_marketplace_payloads(repo_root: Path, plugin_dir: Path, version: str) -> list[tuple[str, bytes]]:
    repo_root = repo_root.resolve()
    plugin_rel_prefix = plugin_dir.resolve().relative_to(repo_root).as_posix()
    payloads: list[tuple[str, bytes]] = []

    for rel_str in sorted(MARKETPLACE_ROOT_FILES):
        src = repo_root / rel_str
        if not src.is_file():
            raise ValueError(f"Missing required marketplace file: {src}")
        raw = src.read_bytes()
        if rel_str in VERSIONED_MARKETPLACE_FILES:
            raw = _stamp_marketplace_manifest(raw, version)
        payloads.append((rel_str, raw))

    for arcname, raw in _collect_full_plugin_payloads(plugin_dir, version):
        payloads.append((f"{plugin_rel_prefix}/{arcname}", raw))

    payloads.sort(key=lambda item: item[0])
    return payloads


def _write_deterministic_zip(output_path: Path, payloads: list[tuple[str, bytes]]) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, raw in payloads:
            zi = zipfile.ZipInfo(arcname, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100644 << 16
            zf.writestr(zi, raw)
    return len(payloads)


def _write_stage_dir(stage_dir: Path, marketplace_payloads: list[tuple[str, bytes]]) -> None:
    stage_dir = stage_dir.resolve()
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)
    for rel_str, raw in marketplace_payloads:
        dest = stage_dir / rel_str
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)


def build_release_artifacts(
    *,
    repo_root: Path = REPO_ROOT,
    plugin_dir: Path = DEFAULT_PLUGIN_DIR,
    output_dir: Path | None = None,
    stage_dir: Path | None = None,
    version: str | None = None,
    release_tag: str | None = None,
    full_semver: str | None = None,
    major_minor_patch: str | None = None,
    informational_version: str | None = None,
    commit_sha: str | None = None,
    is_production: bool = False,
) -> dict:
    repo_root = repo_root.resolve()
    plugin_dir = plugin_dir.resolve()
    resolved_version = validate_semver(resolve_version(version, repo_root=repo_root, plugin_dir=plugin_dir))
    base_mmp = resolved_version.split("-", 1)[0]

    out_dir = (output_dir or (repo_root / "dist")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    openai_zip = out_dir / f"matrixmd-openai-plugin-v{resolved_version}.zip"
    plugin_zip = out_dir / f"matrixmd-plugin-v{resolved_version}.zip"
    marketplace_zip = out_dir / f"matrixmd-marketplace-v{resolved_version}.zip"

    build_openai_zip(plugin_dir, output_path=openai_zip, version=resolved_version)
    with zipfile.ZipFile(openai_zip, "r") as zf:
        openai_entries = len(zf.namelist())

    full_plugin_payloads = _collect_full_plugin_payloads(plugin_dir, resolved_version)
    plugin_entries = _write_deterministic_zip(plugin_zip, full_plugin_payloads)

    marketplace_payloads = _collect_marketplace_payloads(repo_root, plugin_dir, resolved_version)
    marketplace_entries = _write_deterministic_zip(marketplace_zip, marketplace_payloads)

    if stage_dir is not None:
        _write_stage_dir(stage_dir, marketplace_payloads)

    artifact_specs = [
        (openai_zip, "openai-directory", openai_entries),
        (plugin_zip, "portable-claude-cursor-grok-plugin", plugin_entries),
        (marketplace_zip, "multi-runtime-marketplace", marketplace_entries),
    ]

    artifacts_meta: list[dict] = []
    checksum_lines: list[str] = []
    for artifact_path, target, entry_count in sorted(artifact_specs, key=lambda item: item[0].name):
        digest = _sha256_file(artifact_path)
        checksum_lines.append(f"{digest}  {artifact_path.name}")
        artifacts_meta.append(
            {
                "name": artifact_path.name,
                "target": target,
                "sha256": digest,
                "bytes": artifact_path.stat().st_size,
                "entries": entry_count,
            }
        )

    checksums_path = out_dir / "SHA256SUMS.txt"
    checksums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    resolved_sha = (commit_sha or "").strip() or _git_head_sha(repo_root)
    resolved_tag = (release_tag or "").strip() or f"v{resolved_version}"
    resolved_full = (full_semver or "").strip() or resolved_version
    resolved_mmp = (major_minor_patch or "").strip() or base_mmp
    resolved_info = (informational_version or "").strip() or (
        f"{resolved_full}+{resolved_sha[:7]}" if resolved_sha else resolved_full
    )

    manifest = {
        "version": resolved_version,
        "release_tag": resolved_tag,
        "full_semver": resolved_full,
        "major_minor_patch": resolved_mmp,
        "informational_version": resolved_info,
        "commit_sha": resolved_sha,
        "is_production": bool(is_production),
        "artifacts": artifacts_meta,
    }
    manifest_path = out_dir / "release-manifest.json"
    manifest_path.write_bytes(_dump_json_bytes(manifest))
    return manifest


def _parse_bool(val: str) -> bool:
    norm = val.strip().lower()
    if norm in {"1", "true", "yes"}:
        return True
    if norm in {"0", "false", "no", ""}:
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {val!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package all GitVersion-stamped MatrixMD plugin release artifacts.")
    parser.add_argument("--version", type=str, default=None, help="SemVer version to stamp (default: auto-resolve)")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "dist", help="Output directory (default: dist)")
    parser.add_argument(
        "--stage-dir",
        type=Path,
        default=None,
        help="Optional directory to write version-stamped marketplace/plugin copy for CI validation",
    )
    parser.add_argument("--release-tag", type=str, default=None)
    parser.add_argument("--full-semver", type=str, default=None)
    parser.add_argument("--major-minor-patch", type=str, default=None)
    parser.add_argument("--informational-version", type=str, default=None)
    parser.add_argument("--commit-sha", type=str, default=None)
    parser.add_argument("--is-production", type=_parse_bool, default=False)
    args = parser.parse_args(argv)

    manifest = build_release_artifacts(
        output_dir=args.output_dir,
        stage_dir=args.stage_dir,
        version=args.version,
        release_tag=args.release_tag,
        full_semver=args.full_semver,
        major_minor_patch=args.major_minor_patch,
        informational_version=args.informational_version,
        commit_sha=args.commit_sha,
        is_production=args.is_production,
    )
    print(f"Built release {manifest['release_tag']} ({len(manifest['artifacts'])} ZIP artifacts) in {args.output_dir}")
    for art in manifest["artifacts"]:
        print(f"  - {art['name']}: {art['entries']} files, {art['bytes']} bytes, sha256={art['sha256'][:12]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
