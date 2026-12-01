#!/usr/bin/env python3
"""Report coverage gaps and cross-paper alignment candidates after finalize."""

import argparse
import json
import sys
from pathlib import Path

ENTITY_TYPES = {"researcher", "method", "task", "material", "metric", "conclusion"}
RELATION_TYPES = {"uses", "compares", "outperforms", "supports", "contradicts"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    result = json.loads(Path(args.result).read_text(encoding="utf-8"))
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    labels = {}
    for node in nodes:
        labels.setdefault(str(node.get("label", "")).strip().lower(), []).append(node)

    decided = set()
    for merge in result.get("merges") or []:
        kept = merge.get("kept")
        for merged in merge.get("merged") or []:
            decided.add((kept, merged))
            decided.add((merged, kept))
    for pair in result.get("non_merges") or []:
        decided.add((pair.get("a"), pair.get("b")))
        decided.add((pair.get("b"), pair.get("a")))

    candidates = []
    for label, group in labels.items():
        sources = {node["evidence"][0]["source_id"] for node in group
                   if node.get("evidence")}
        if len(group) < 2 or len(sources) < 2:
            continue
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if (a.get("id"), b.get("id")) in decided or \
                        (b.get("id"), a.get("id")) in decided:
                    continue
                candidates.append({
                    "label": label, "a": a.get("id"), "b": b.get("id"),
                    "types": [a.get("type"), b.get("type")],
                    "sources": [a["evidence"][0]["source_id"],
                                b["evidence"][0]["source_id"]],
                    "reason": "same normalized label across sources; verify identity, "
                              "sample/condition and units before merging or declaring non-merge",
                })

    evidence_items = sum(len(x.get("evidence") or []) for x in nodes + edges)
    covered_nodes = sum(1 for x in nodes if x.get("evidence"))
    covered_edges = sum(1 for x in edges if x.get("evidence"))
    weak = sum(1 for x in nodes + edges for ev in x.get("evidence") or []
               if ev.get("strength") == "weak")
    report = {
        "case_id": result.get("case_id"),
        "status": result.get("status"),
        "extraction_mode": result.get("extraction_mode"),
        "entity_types": sorted({n.get("type") for n in nodes}),
        "missing_entity_types": sorted(ENTITY_TYPES - {n.get("type") for n in nodes}),
        "relation_types": sorted({e.get("type") for e in edges}),
        "missing_relation_types": sorted(RELATION_TYPES - {e.get("type") for e in edges}),
        "query_count": len(result.get("queries") or []),
        "queries_below_minimum": len(result.get("queries") or []) < 3,
        "cross_paper_edges": sum(1 for e in edges
                                 if len({ev.get("source_id") for ev in e.get("evidence") or []}) > 1),
        "evidence_items": evidence_items,
        "nodes_without_evidence": len(nodes) - covered_nodes,
        "edges_without_evidence": len(edges) - covered_edges,
        "weak_evidence": weak,
        "unverified_ocr": sum(1 for x in nodes + edges for ev in x.get("evidence") or []
                              if ev.get("unverified_ocr")),
        "alignment_candidates": candidates[:20],
    }
    recommendations = []
    if report["missing_entity_types"]:
        recommendations.append("Return to the papers for entity types: "
                               + ", ".join(report["missing_entity_types"]))
    if report["missing_relation_types"]:
        recommendations.append("Look for relation types not yet extracted: "
                               + ", ".join(report["missing_relation_types"]))
    if report["queries_below_minimum"]:
        recommendations.append("Add at least three executed queries with evidence.")
    if report["alignment_candidates"]:
        recommendations.append("Resolve each cross-paper candidate with merges/non_merges "
                               "and an explicit basis.")
    if report["weak_evidence"]:
        recommendations.append("Re-check weak evidence; distinguish direct results from "
                               "author interpretation.")
    report["recommendations"] = recommendations

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
