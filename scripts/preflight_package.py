#!/usr/bin/env python3
"""Local preflight matching the evaluator's Skill-resource checks."""

import argparse
import sys
from pathlib import Path

ALLOWED = {".md", ".txt", ".json", ".py", ".csv"}
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args()
    root = Path(args.root)
    errors = []
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            errors.append(f"symlink: {path.relative_to(root)}")
            continue
        if not path.is_file():
            continue
        files.append(path)
        rel = path.relative_to(root).as_posix()
        if path.suffix.lower() not in ALLOWED:
            errors.append(f"unsupported Skill resource type: {rel}")
        if path.stat().st_size > MAX_FILE_BYTES:
            errors.append(f"file too large: {rel}")
        if "results" in path.parts and path.name == "result.json":
            errors.append(f"precomputed case result is not allowed in submission: {rel}")
        try:
            path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"not UTF-8 text: {rel}")
    if not (root / "SKILL.md").is_file():
        errors.append("missing top-level SKILL.md")
    if len(files) > MAX_FILES:
        errors.append(f"too many files: {len(files)} > {MAX_FILES}")
    total = sum(path.stat().st_size for path in files)
    if total > MAX_TOTAL_BYTES:
        errors.append(f"total size too large: {total} > {MAX_TOTAL_BYTES}")
    for error in errors:
        print(f"ERROR: {error}")
    print(f"{'FAIL' if errors else 'PASS'}: {len(files)} files, {total} bytes")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
