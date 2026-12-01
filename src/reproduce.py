#!/usr/bin/env python3
"""Case runner: index -> agent draft (preferred) -> finalize -> review -> CSV.

The runner never uses the bundled example as a case answer. If no agent draft is
available, the rule-based baseline is an explicit fallback. Any unrecoverable
error is written as a valid status=unable result instead of crashing the worker.
"""

import argparse
import json
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_case(input_dir: Path):
    case_path = input_dir / "case.json"
    if not case_path.exists():
        return {}
    try:
        data = json.loads(case_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_unable(out: Path, input_dir: Path, message: str) -> int:
    case = load_case(input_dir)
    case_id = case.get("case_id") or case.get("input_id") or "fixed-case"
    contract = case.get("output_contract") or case.get("outputContract") or {}
    if not isinstance(contract, dict):
        contract = {}
    if (input_dir / "output_contract.json").exists():
        try:
            external = json.loads((input_dir / "output_contract.json").read_text(encoding="utf-8"))
            contract = contract or (external if isinstance(external, dict) else {})
        except (OSError, json.JSONDecodeError):
            contract = contract or {}
    required = contract.get("required") if isinstance(contract, dict) else []
    if not isinstance(required, list):
        required = []
    result = {
        "case_id": case_id,
        "schema_version": "2.0",
        "extraction_mode": "none",
        "nodes": [],
        "edges": [],
        "merges": [],
        "non_merges": [],
        "queries": [],
        "status": "unable",
        "uncertainty": [message, "No evidence-bound graph could be produced; "
                                 "no entity or relation was invented."],
        "changes": ["runner wrote status=unable after an unrecoverable error"],
        "coverage": {"entity_types": [], "relation_types": [], "query_count": 0,
                     "source_count": 0, "cross_paper_edges": 0,
                     "evidence_items": 0, "unverified_ocr_items": 0},
        "provenance": {"sources": [], "index": None, "note": "no index produced"},
        "sources": [],
    }
    for field in required:
        if field in result:
            continue
        if "notes" in field:
            result[field] = ["Unable to build a graph; human review required."]
        elif field.endswith("s"):
            result[field] = []
        else:
            result[field] = "not available"
        result["changes"].append(f"filled missing contract field {field} explicitly")
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print(out / "result.json")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--draft", default=None,
                    help="agent-written graph_draft.json; auto-detect /app/work/graph_draft.json")
    ap.add_argument("--require-agent", action="store_true",
                    help="write unable instead of using the baseline fallback")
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
        log.write(f"ERROR: input directory does not exist: {input_dir}\n")
        log.flush()
        return write_unable(out, input_dir, f"input directory does not exist: {input_dir}")

    try:
        index = work / "materials.index.json"
        run("index_materials.py", "--input", input_dir, "--out", index)

        draft = Path(args.draft) if args.draft else work / "graph_draft.json"
        used_baseline = False
        if not draft.exists():
            if args.require_agent:
                raise SystemExit("no agent graph_draft.json; baseline fallback disabled")
            case_id = "fixed-case"
            case = load_case(input_dir)
            case_id = case.get("case_id") or case.get("input_id") or case_id
            draft = work / "graph_draft.baseline.json"
            run("baseline_extract.py", "--index", index, "--out", draft, "--case-id", case_id)
            used_baseline = True
            log.write("WARNING: baseline fallback used; this is not a substitute for reading.\n")

        if used_baseline:
            graph = json.loads(draft.read_text(encoding="utf-8"))
            case = load_case(input_dir)
            contract = case.get("output_contract") or case.get("outputContract") or {}
            if not isinstance(contract, dict):
                contract = {}
            if (input_dir / "output_contract.json").exists():
                external = json.loads((input_dir / "output_contract.json").read_text(encoding="utf-8"))
                contract = contract or (external if isinstance(external, dict) else {})
            required = contract.get("required") if isinstance(contract, dict) else []
            if not isinstance(required, list):
                required = []
            for field in required:
                if field in graph:
                    continue
                if "notes" in field:
                    graph[field] = ["Baseline fallback; human review required before claims."]
                elif field.endswith("s"):
                    graph[field] = []
                else:
                    graph[field] = "not provided by baseline fallback"
                graph.setdefault("changes", []).append(
                    f"filled missing contract field {field} explicitly")
            draft.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")

        result = out / "result.json"
        run("finalize.py", "--input", input_dir, "--index", index,
            "--draft", draft, "--out", result)
    except (SystemExit, Exception) as exc:
        log.write(f"ERROR: {exc}\n")
        log.write(traceback.format_exc())
        log.flush()
        return write_unable(out, input_dir, f"{type(exc).__name__}: {exc}")

    try:
        run("review_report.py", "--result", result, "--out", work / "review.json")
    except SystemExit as exc:
        log.write(f"WARNING: review report skipped: {exc}\n")
    try:
        run("export_graph.py", "--result", result, "--out", out / "graph")
    except SystemExit as exc:
        log.write(f"WARNING: CSV export skipped: {exc}\n")
    log.write("DONE\n")
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
