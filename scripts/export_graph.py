#!/usr/bin/env python3
"""Export result.json to CSV tables; GraphML only when explicitly requested."""

import argparse
import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--graphml", action="store_true",
                    help="also write graph.graphml (not accepted by every evaluator)")
    args = ap.parse_args()

    result = json.loads(Path(args.result).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    nodes = result.get("nodes") or []
    edges = result.get("edges") or []

    write_csv(out / "nodes.csv", ["id", "type", "label", "aliases", "evidence_count"],
              [{"id": n["id"], "type": n.get("type"), "label": n.get("label"),
                "aliases": "|".join(n.get("aliases") or []),
                "evidence_count": len(n.get("evidence") or [])} for n in nodes])
    write_csv(out / "edges.csv", ["id", "type", "source", "target", "conditions", "evidence_count"],
              [{"id": e["id"], "type": e.get("type"), "source": e.get("source"),
                "target": e.get("target"), "conditions": e.get("conditions") or "",
                "evidence_count": len(e.get("evidence") or [])} for e in edges])

    evidence_rows = []
    for kind, items in (("node", nodes), ("edge", edges), ("query", result.get("queries") or [])):
        for item in items:
            for ev in item.get("evidence") or []:
                evidence_rows.append({"owner_kind": kind, "owner_id": item["id"],
                                      "source_id": ev.get("source_id"),
                                      "paragraph_id": ev.get("paragraph_id"),
                                      "quote": ev.get("quote")})
    write_csv(out / "evidence.csv",
              ["owner_kind", "owner_id", "source_id", "paragraph_id", "quote"], evidence_rows)
    write_csv(out / "queries.csv", ["id", "question", "command", "answer", "executed"],
              [{"id": q["id"], "question": q.get("question"), "command": q.get("command"),
                "answer": q.get("answer"), "executed": q.get("executed")}
               for q in result.get("queries") or []])

    if args.graphml:
        graphml = ['<?xml version="1.0" encoding="UTF-8"?>',
                   '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
                   '<key id="label" for="node" attr.name="label" attr.type="string"/>',
                   '<key id="kind" for="node" attr.name="type" attr.type="string"/>',
                   '<key id="relation" for="edge" attr.name="type" attr.type="string"/>',
                   '<key id="conditions" for="edge" attr.name="conditions" attr.type="string"/>',
                   '<graph edgedefault="directed">']
        for node in nodes:
            graphml.append(f'  <node id={quoteattr(str(node["id"]))}>'
                           f'<data key="label">{escape(str(node.get("label") or ""))}</data>'
                           f'<data key="kind">{escape(str(node.get("type") or ""))}</data></node>')
        for edge in edges:
            graphml.append(f'  <edge id={quoteattr(str(edge["id"]))} '
                           f'source={quoteattr(str(edge["source"]))} target={quoteattr(str(edge["target"]))}>'
                           f'<data key="relation">{escape(str(edge.get("type") or ""))}</data>'
                           f'<data key="conditions">{escape(str(edge.get("conditions") or ""))}</data></edge>')
        graphml.extend(['</graph>', '</graphml>'])
        (out / "graph.graphml").write_text("\n".join(graphml), encoding="utf-8")

    print(f"OK: {len(nodes)} nodes, {len(edges)} edges, {len(evidence_rows)} evidence rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
