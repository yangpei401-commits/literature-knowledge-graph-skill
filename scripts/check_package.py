#!/usr/bin/env python3
"""Pre-submission checks: frontmatter, limits, portability, syntax."""

import argparse
import re
import sys
from pathlib import Path

MAX_FILES = 50
MAX_FILE = 500 * 1024
MAX_TOTAL = 2 * 1024 * 1024
TEXT_EXT = {".md", ".py", ".json", ".yaml", ".yml", ".txt", ".csv"}
ABS_PATTERNS = [re.compile(r"[A-Za-z]:\\"), re.compile(r"/Users/"), re.compile(r"/home/")]


def check_frontmatter(skill_md: Path, errors):
    if not skill_md.exists():
        errors.append("SKILL.md is missing")
        return
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        errors.append("SKILL.md must start with YAML frontmatter")
        return
    parts = text.split("---", 2)
    if len(parts) < 3:
        errors.append("SKILL.md frontmatter is not closed")
        return
    block = parts[1]
    name = re.search(r"^name:\s*([A-Za-z0-9_-]+)\s*$", block, re.M)
    if not name:
        errors.append("frontmatter: missing or invalid name")
    elif not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name.group(1)):
        errors.append(f"frontmatter: name {name.group(1)!r} is not kebab-case")
    if not re.search(r"^description:\s*\S", block, re.M):
        errors.append("frontmatter: missing description")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = Path(args.root)
    errors, warnings = [], []

    check_frontmatter(root / "SKILL.md", errors)
    if not (root / "references" / "output-schema.md").exists():
        warnings.append("references/output-schema.md is missing")

    files = [p for p in root.rglob("*") if p.is_file()]
    if len(files) > MAX_FILES:
        errors.append(f"{len(files)} files exceeds limit {MAX_FILES}")
    total = 0
    for path in files:
        total += path.stat().st_size
        if path.stat().st_size > MAX_FILE:
            errors.append(f"{path.name} exceeds 500KB")
        if path.is_symlink():
            errors.append(f"symlink not allowed: {path.name}")
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            errors.append(f"cache file in package: {path.name}")
        if path.suffix.lower() in TEXT_EXT:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                errors.append(f"{path.name} is not valid UTF-8")
                continue
            if path.name != "check_package.py":
                for pattern in ABS_PATTERNS:
                    if pattern.search(text):
                        errors.append(f"{path.name} contains an absolute local path")
                        break
        if path.suffix == ".py":
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except SyntaxError as exc:
                errors.append(f"{path.name}: syntax error {exc}")
    if total > MAX_TOTAL:
        errors.append(f"total size {total} exceeds 2MB")

    skill_text = (root / "SKILL.md").read_text(encoding="utf-8", errors="replace") \
        if (root / "SKILL.md").exists() else ""
    for rel in re.findall(r"scripts/([A-Za-z0-9_]+\.py)", skill_text):
        if not (root / "scripts" / rel).exists():
            errors.append(f"SKILL.md references missing scripts/{rel}")

    for warning in warnings:
        print(f"WARN: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    print(f"{'PASS' if not errors else 'FAIL'}: {len(files)} files, {total} bytes, "
          f"{len(errors)} error(s), {len(warnings)} warning(s)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
