#!/usr/bin/env python3
"""Normalize a graph draft, validate every evidence quote, and write result.json."""

import argparse
import json
import sys
from pathlib import Path

import lkg_validate as lkg
import query_graph as qg


def execute_queries(result):
    """Run every query command and replace any hand-written result ids."""
    for query in result.get("queries") or []:
        command = query.get("command")
        if not command:
            continue
        try:
            execution = qg.query_execution(qg.run_command(result, command))
        except ValueError as exc:
            query["executed"] = False
            query["execution_error"] = str(exc)
            continue
        query.update(execution)
        query["executed"] = True


def as_id(value):
    return str(value) if value is not None else value


def normalize_ids(draft):
    for node in draft.get("nodes") or []:
        node["id"] = as_id(node.get("id"))
    for edge in draft.get("edges") or []:
        edge["id"] = as_id(edge.get("id"))
        edge["source"] = as_id(edge.get("source"))
        edge["target"] = as_id(edge.get("target"))
    for merge in draft.get("merges") or []:
        merge["kept"] = as_id(merge.get("kept"))
        merge["merged"] = [as_id(x) for x in merge.get("merged") or []]
    for item in draft.get("non_merges") or []:
        item["a"] = as_id(item.get("a"))
        item["b"] = as_id(item.get("b"))
    for query in draft.get("queries") or []:
        query["result_nodes"] = [as_id(x) for x in query.get("result_nodes") or []]
        query["result_edges"] = [as_id(x) for x in query.get("result_edges") or []]
    return draft


def mark_ocr_evidence(result, index):
    keys = lkg.ocr_keys(index)
    used = False
    for field in ("nodes", "edges", "merges", "queries"):
        for item in result.get(field) or []:
            for ev in item.get("evidence") or []:
                if (str(ev.get("source_id")), str(ev.get("paragraph_id"))) in keys:
                    ev["unverified_ocr"] = True
                    used = True
    note = "OCR-derived quotes are unverified against the source images."
    if used and note not in result["uncertainty"]:
        result["uncertainty"].append(note)


def add_raw_offsets(result, index):
    """Add character offsets when the evidence quote is verbatim in raw text."""
    raw_map = {(str(p["source_id"]), str(p["paragraph_id"])): p.get("raw")
               for p in index.get("paragraphs", [])}
    for field in ("nodes", "edges", "merges", "queries"):
        for item in result.get(field) or []:
            for ev in item.get("evidence") or []:
                raw = raw_map.get((str(ev.get("source_id")), str(ev.get("paragraph_id"))))
                quote = ev.get("quote")
                if not isinstance(raw, str) or not isinstance(quote, str):
                    continue
                start = raw.find(quote)
                if start >= 0:
                    ev["quote_start"] = start
                    ev["quote_end"] = start + len(quote)


def add_coverage(result, index):
    """Machine-readable coverage and provenance for reviewers."""
    sources = sorted({p["source_id"] for p in index.get("paragraphs", [])})
    cross = 0
    for edge in result["edges"]:
        evs = edge.get("evidence") or []
        if len({ev.get("source_id") for ev in evs}) > 1:
            cross += 1
    ocr_count = 0
    for field in ("nodes", "edges", "merges", "queries"):
        for item in result.get(field) or []:
            ocr_count += sum(1 for ev in item.get("evidence") or []
                             if ev.get("unverified_ocr"))
    result["sources"] = result.get("sources") or sources
    result["coverage"] = {
        "entity_types": sorted({n.get("type") for n in result["nodes"]}),
        "relation_types": sorted({e.get("type") for e in result["edges"]}),
        "query_count": len(result["queries"]),
        "source_count": len(sources),
        "cross_paper_edges": cross,
        "evidence_items": sum(len(x.get("evidence") or [])
                              for x in result["nodes"] + result["edges"]),
        "unverified_ocr_items": ocr_count,
    }
    result["provenance"] = {
        "sources": index.get("sources", []),
        "index": "materials.index.json",
        "note": "source hashes/licenses are copied from corpus-manifest.json when supplied",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="case input directory")
    ap.add_argument("--index", required=True, help="materials.index.json")
    ap.add_argument("--draft", required=True, help="agent graph draft")
    ap.add_argument("--out", required=True, help="result.json destination")
    args = ap.parse_args()

    draft = lkg.load_json(args.draft)
    index = lkg.load_json(args.index)
    case_path = Path(args.input) / "case.json"
    case = lkg.load_json(case_path) if case_path.exists() else {}
    if not draft.get("case_id"):
        draft["case_id"] = case.get("case_id") or case.get("input_id") or case.get("id")

    required = lkg.required_fields(case.get("output_contract") or case.get("outputContract"))
    contract_path = Path(args.input) / "output_contract.json"
    if contract_path.exists():
        required += lkg.required_fields(lkg.load_json(contract_path))
    required = list(dict.fromkeys(required))

    draft = normalize_ids(draft)
    result = {
        "case_id": draft.get("case_id"),
        "schema_version": draft.get("schema_version") or "2.0",
        "extraction_mode": draft.get("extraction_mode") or "agent_draft",
        "nodes": draft.get("nodes") or [],
        "edges": draft.get("edges") or [],
        "merges": draft.get("merges") or [],
        "non_merges": draft.get("non_merges") or [],
        "queries": draft.get("queries") or [],
        "status": draft.get("status") or "partial",
        "uncertainty": draft.get("uncertainty") or [],
        "changes": draft.get("changes") or [],
    }
    for key, value in draft.items():
        if key not in result:
            result[key] = value
    execute_queries(result)
    mark_ocr_evidence(result, index)
    add_raw_offsets(result, index)
    add_coverage(result, index)

    if not result["nodes"]:
        result["status"] = "unable"
    else:
        coverage = result["coverage"]
        reasons = []
        if len(result["edges"]) < max(1, len(result["nodes"]) // 4):
            reasons.append("edge count is low relative to node count")
        if len(coverage["entity_types"]) < 4:
            reasons.append("fewer than four entity types are covered")
        if len(coverage["relation_types"]) < 3:
            reasons.append("fewer than three relation types are covered")
        if coverage["source_count"] >= 2 and coverage["cross_paper_edges"] == 0:
            reasons.append("no cross-paper edge is supported by evidence")
        if reasons:
            if result["status"] == "success":
                result["status"] = "partial"
            result["uncertainty"].append("Coverage limits: " + "; ".join(reasons))
            coverage["status_reasons"] = reasons
        elif result["status"] == "success":
            coverage["status_reasons"] = []

    errors, warnings = lkg.validate_document(result, index, required)
    for warning in warnings:
        print(f"WARN: {warning}", file=sys.stderr)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"FAILED: {len(errors)} error(s); result.json not written", file=sys.stderr)
        return 1

    result["stats"] = {
        "nodes": len(result["nodes"]),
        "edges": len(result["edges"]),
        "queries": len(result["queries"]),
        "sources": sorted({p["source_id"] for p in index.get("paragraphs", [])}),
        "evidence_items": sum(len(x.get("evidence") or [])
                              for x in result["nodes"] + result["edges"]),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: {out} nodes={result['stats']['nodes']} edges={result['stats']['edges']} "
          f"queries={result['stats']['queries']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
