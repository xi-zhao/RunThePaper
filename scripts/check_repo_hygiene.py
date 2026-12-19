#!/usr/bin/env python3
"""Validate repository collaboration files, schemas, links, and hygiene."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__:
    from .validate_public_cases import SECRET_PATTERNS, validate_markdown_links
else:
    from validate_public_cases import SECRET_PATTERNS, validate_markdown_links

ROOT = Path(__file__).resolve().parents[1]
OWNER_RE = re.compile(r"^@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:/[A-Za-z0-9_.-]+)?$")
FIELD_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
VALID_ISSUE_FORM_TYPES = {"markdown", "input", "textarea", "dropdown", "checkboxes"}
SCAN_TEXT_SUFFIXES = {".ini", ".json", ".md", ".py", ".sh", ".toml", ".txt", ".yaml", ".yml"}
IGNORED_DIR_NAMES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "env",
    "htmlcov",
    "node_modules",
    "venv",
}


def validate_codeowners(root: Path, errors: list[str]) -> None:
    path = root / ".github" / "CODEOWNERS"
    if not path.is_file():
        errors.append("missing .github/CODEOWNERS")
        return

    rules = 0
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            errors.append(f".github/CODEOWNERS:{lineno}: rule requires pattern and owner(s)")
            continue
        pattern, owners = parts[0], parts[1:]
        rules += 1
        for owner in owners:
            if not OWNER_RE.match(owner):
                errors.append(f".github/CODEOWNERS:{lineno}: invalid owner handle {owner!r}")
        if pattern == "*":
            continue
        rel = pattern.lstrip("/")
        if rel.endswith("/"):
            target = root / rel.rstrip("/")
            if not target.is_dir():
                errors.append(f".github/CODEOWNERS:{lineno}: directory pattern {pattern!r} does not exist")
        elif any(ch in rel for ch in "*?[]"):
            if not any(root.glob(rel)):
                errors.append(f".github/CODEOWNERS:{lineno}: glob pattern {pattern!r} matches nothing")
        else:
            if not (root / rel).exists():
                errors.append(f".github/CODEOWNERS:{lineno}: path {pattern!r} does not exist")

    if rules == 0:
        errors.append(".github/CODEOWNERS contains no ownership rules")


def validate_issue_form(path: Path, data: Any, errors: list[str]) -> None:
    rel = path.relative_to(ROOT)
    if not isinstance(data, dict):
        errors.append(f"{rel}: YAML root must be a mapping")
        return

    if path.name == "config.yml":
        if not isinstance(data.get("blank_issues_enabled"), bool):
            errors.append(f"{rel}: blank_issues_enabled must be a boolean")
        links = data.get("contact_links", [])
        if not isinstance(links, list):
            errors.append(f"{rel}: contact_links must be a list")
            return
        for idx, item in enumerate(links):
            if not isinstance(item, dict) or not all(
                isinstance(item.get(k), str) and item[k].strip()
                for k in ("name", "url", "about")
            ):
                errors.append(f"{rel}: contact_links[{idx}] requires non-empty name, url, about")
        return

    for key in ("name", "description"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"{rel}: missing non-empty {key!r}")

    body = data.get("body")
    if not isinstance(body, list) or not body:
        errors.append(f"{rel}: body must be a non-empty list")
        return

    seen_ids: set[str] = set()
    for idx, field in enumerate(body):
        if not isinstance(field, dict):
            errors.append(f"{rel}: body[{idx}] must be a mapping")
            continue
        field_type = field.get("type")
        if field_type not in VALID_ISSUE_FORM_TYPES:
            errors.append(f"{rel}: body[{idx}] has unsupported type {field_type!r}")
            continue
        attrs = field.get("attributes")
        if not isinstance(attrs, dict):
            errors.append(f"{rel}: body[{idx}] requires attributes mapping")
            continue
        if field_type == "markdown":
            if not isinstance(attrs.get("value"), str) or not attrs["value"].strip():
                errors.append(f"{rel}: body[{idx}] markdown field requires non-empty value")
            continue
        field_id = field.get("id")
        if not isinstance(field_id, str) or not FIELD_ID_RE.match(field_id):
            errors.append(f"{rel}: body[{idx}] requires valid id")
        elif field_id in seen_ids:
            errors.append(f"{rel}: duplicate field id {field_id!r}")
        else:
            seen_ids.add(field_id)
        if not isinstance(attrs.get("label"), str) or not attrs["label"].strip():
            errors.append(f"{rel}: body[{idx}] requires non-empty attributes.label")
        if field_type == "dropdown":
            options = attrs.get("options")
            if not isinstance(options, list) or not options or not all(
                isinstance(opt, str) and opt.strip() for opt in options
            ):
                errors.append(f"{rel}: body[{idx}] dropdown requires non-empty string options")
        elif field_type == "checkboxes":
            options = attrs.get("options")
            if not isinstance(options, list) or not options or not all(
                isinstance(opt, dict) and isinstance(opt.get("label"), str) and opt["label"].strip()
                for opt in options
            ):
                errors.append(f"{rel}: body[{idx}] checkboxes require option mappings with label")


def validate_github_yaml(root: Path, require_yaml: bool, errors: list[str]) -> None:
    yaml_files = sorted(
        p for p in (root / ".github").rglob("*") if p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
    )
    if not yaml_files:
        errors.append("no YAML files found under .github/")
        return

    try:
        import yaml  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        if require_yaml:
            errors.append("PyYAML is required for YAML validation (--require-yaml)")
        else:
            print("WARNING: PyYAML not installed; skipping YAML syntax/schema checks", file=sys.stderr)
        return

    for path in yaml_files:
        rel = path.relative_to(root)
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"invalid YAML {rel}: {exc}")
            continue
        if path.parent.name == "ISSUE_TEMPLATE":
            validate_issue_form(path, data, errors)
        elif path.parent.name == "workflows":
            if not isinstance(data, dict):
                errors.append(f"{rel}: workflow root must be a mapping")
                continue
            if not isinstance(data.get("name"), str) or not data["name"].strip():
                errors.append(f"{rel}: workflow missing non-empty name")
            # YAML 1.1 loads unquoted `on:` as boolean True.
            if "on" not in data and True not in data:
                errors.append(f"{rel}: workflow missing trigger 'on'")
            jobs = data.get("jobs")
            if not isinstance(jobs, dict) or not jobs:
                errors.append(f"{rel}: workflow requires non-empty jobs mapping")


def iter_hygiene_paths(root: Path) -> list[Path]:
    """Return tracked and non-ignored repository paths outside cases/."""
    if (root / ".git").exists():
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            check=False,
        )
        if result.returncode == 0:
            paths: list[Path] = []
            for raw in sorted(item for item in result.stdout.split(b"\0") if item):
                rel = Path(raw.decode("utf-8", errors="surrogateescape"))
                if ".git" in rel.parts or (rel.parts and rel.parts[0] == "cases"):
                    continue
                candidate = root / rel
                if candidate.is_symlink() or candidate.exists():
                    paths.append(candidate)
            return paths

    paths = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(dirpath)
        rel_dir = current.relative_to(root)
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            if dirname in IGNORED_DIR_NAMES or (rel_dir == Path(".") and dirname == "cases"):
                continue
            subpath = current / dirname
            if subpath.is_symlink():
                paths.append(subpath)
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs
        for filename in sorted(filenames):
            paths.append(current / filename)
    return paths


def validate_json_and_docs(root: Path, errors: list[str]) -> None:
    pr_template = root / ".github" / "PULL_REQUEST_TEMPLATE.md"
    if not pr_template.is_file() or not pr_template.read_text(encoding="utf-8").strip():
        errors.append("missing or empty .github/PULL_REQUEST_TEMPLATE.md")

    json_paths = [root / "cases" / "catalog.json", root / "cases" / "collections.json"]
    if (root / "evaluation").is_dir():
        json_paths.extend(sorted((root / "evaluation").rglob("*.json")))
    for path in json_paths:
        if not path.is_file():
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"invalid JSON {path.relative_to(root)}: {exc}")

    for folder in (".github", "docs", "communications", "evaluation"):
        target = root / folder
        if not target.is_dir():
            continue
        for md in sorted(target.rglob("*.md")):
            validate_markdown_links(md, errors)

    for path in iter_hygiene_paths(root):
        rel = path.relative_to(root)
        if path.is_symlink():
            errors.append(f"symlink is not allowed: {rel}")
            continue
        if not path.is_file() or path.suffix.lower() not in SCAN_TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"possible {label} in {rel}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-yaml",
        action="store_true",
        help="Fail if PyYAML is not installed instead of warning.",
    )
    args = parser.parse_args(argv)

    errors: list[str] = []
    validate_codeowners(ROOT, errors)
    validate_github_yaml(ROOT, args.require_yaml, errors)
    validate_json_and_docs(ROOT, errors)

    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        print(f"repository hygiene check failed with {len(errors)} error(s)")
        return 1

    print("repository hygiene checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
