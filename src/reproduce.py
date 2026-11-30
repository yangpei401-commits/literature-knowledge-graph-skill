#!/usr/bin/env python3
"""Case runner: index -> agent draft (preferred) -> finalize -> export CSV.

The runner never uses the bundled example as a case answer. If no agent draft is
available, the rule-based baseline is an explicit fallback marked in changes.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--draft", default=None,
                    help="agent-written graph_draft.json; auto-detect /app/work/graph_draft.json")
    ap.add_argument("--require-agent", action="store_true",
                    help="fail instead of using the baseline fallback")
    args = ap.parse_args()

    input_dir = Path(args.input)
    out = Path(args.out)
    work = Path(args.work)
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    log = (work / "run.log").open("w", encoding="utf-8")

    def run(script, *script_args):
        command = [sys.executable, str(ROOT / "scripts" / script), *map(str, script_args)]
        log.write("$ " + " ".join(command) + "\n")
        proc = subprocess.run(command, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        log.write(proc.stdout)
        log.write(proc.stderr)
        log.flush()
        if proc.returncode != 0:
            raise SystemExit(f"{script} failed ({proc.returncode}); see {work / 'run.log'}")

    if not input_dir.exists():
        raise SystemExit(f"input directory does not exist: {input_dir}")
    index = work / "materials.index.json"
    run("index_materials.py", "--input", input_dir, "--out", index)

    draft = Path(args.draft) if args.draft else work / "graph_draft.json"
    if not draft.exists():
        if args.require_agent:
            raise SystemExit("no agent graph_draft.json; refusing to substitute the baseline")
        case_id = "fixed-case"
        case_path = input_dir / "case.json"
        if case_path.exists():
            case = json.loads(case_path.read_text(encoding="utf-8"))
            case_id = case.get("case_id") or case.get("input_id") or case_id
        draft = work / "graph_draft.baseline.json"
        run("baseline_extract.py", "--index", index, "--out", draft, "--case-id", case_id)
        log.write("WARNING: baseline fallback used; this is not a substitute for reading.\n")

    result = out / "result.json"
    run("finalize.py", "--input", input_dir, "--index", index,
        "--draft", draft, "--out", result)
    try:
        run("export_graph.py", "--result", result, "--out", out / "graph")
    except SystemExit as exc:
        log.write(f"WARNING: CSV export skipped: {exc}\n")
    log.write("DONE\n")
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
