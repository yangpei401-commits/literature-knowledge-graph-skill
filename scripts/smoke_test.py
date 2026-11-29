#!/usr/bin/env python3
"""Run the example with absolute script paths from any working directory."""

import json
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    skill_dir = Path(__file__).resolve().parent.parent
    example = skill_dir / "assets" / "example"
    out = Path.cwd() / "smoke-out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)

    def run(script, *args):
        return subprocess.run([sys.executable, str(skill_dir / "scripts" / script), *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    try:
        proc = run("index_materials.py", "--input", str(example),
                   "--out", str(out / "materials.index.json"))
        print(proc.stdout.strip())
        if proc.returncode != 0:
            print(proc.stderr)
            return proc.returncode
        proc = run("finalize.py", "--input", str(example),
                   "--index", str(out / "materials.index.json"),
                   "--draft", str(example / "graph_draft.json"),
                   "--out", str(out / "result.json"))
        print(proc.stdout.strip())
        if proc.returncode != 0:
            print(proc.stderr)
            return proc.returncode
        proc = run("validate_result.py", "--result", str(out / "result.json"),
                   "--index", str(out / "materials.index.json"))
        print(proc.stdout.strip())
        if proc.returncode != 0:
            print(proc.stderr)
            return proc.returncode

        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert len(result["queries"]) >= 3
        assert all(q.get("executed") for q in result["queries"])
        print(f"SMOKE_OK cwd={Path.cwd()} skill_dir={skill_dir}")
        return 0
    finally:
        shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
