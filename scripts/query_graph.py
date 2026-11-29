#!/usr/bin/env python3
"""Run real queries against result.json: neighbors, evidence, search, path."""

import argparse
import json
import sys
from collections import deque


def load(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return json.load(fh)


def node_map(result):
    return {n["id"]: n for n in result.get("nodes") or []}


def edge_map(result):
    return {e["id"]: e for e in result.get("edges") or []}


def incident(result, node_id):
    rows = []
    for edge in result.get("edges") or []:
        if edge.get("source") == node_id or edge.get("target") == node_id:
            other = edge["target"] if edge.get("source") == node_id else edge["source"]
            rows.append({"edge": edge, "other": other,
                         "direction": "out" if edge.get("source") == node_id else "in"})
    return rows


def cmd_neighbors(result, node_id):
    nodes = node_map(result)
    if node_id not in nodes:
        return {"error": f"unknown node {node_id}"}
    rows = incident(result, node_id)
    return {"node": nodes[node_id], "degree": len(rows),
            "neighbors": [{"node": nodes[r["other"]], "edge": r["edge"],
                           "direction": r["direction"]} for r in rows]}


def cmd_evidence(result, target_id):
    nodes, edges = node_map(result), edge_map(result)
    if target_id in nodes:
        return {"kind": "node", "id": target_id, "evidence": nodes[target_id].get("evidence") or []}
    if target_id in edges:
        return {"kind": "edge", "id": target_id, "evidence": edges[target_id].get("evidence") or []}
    return {"error": f"unknown id {target_id}"}


def _quotes(item):
    return " ".join(str(ev.get("quote") or "") for ev in item.get("evidence") or [])


def cmd_search(result, term):
    if not term.strip():
        return {"error": "empty search term"}
    needle = term.lower()
    nodes = [n for n in result.get("nodes") or []
             if needle in (str(n.get("label")) + " " + " ".join(n.get("aliases") or [])
                           + " " + _quotes(n)).lower()]
    edges = [e for e in result.get("edges") or []
             if needle in f"{e.get('type')} {e.get('conditions') or ''} {_quotes(e)}".lower()]
    queries = [q for q in result.get("queries") or []
               if needle in (str(q.get("answer") or "") + " " + _quotes(q)).lower()]
    return {"term": term, "nodes": nodes, "edges": edges, "matched_queries": queries}


def cmd_path(result, start, goal):
    nodes = node_map(result)
    if start not in nodes or goal not in nodes:
        return {"error": "unknown endpoint"}
    if start == goal:
        return {"from": start, "to": goal, "length": 0, "nodes": [start], "edges": []}
    adjacency = {}
    for edge in result.get("edges") or []:
        adjacency.setdefault(edge["source"], []).append((edge["target"], edge))
        adjacency.setdefault(edge["target"], []).append((edge["source"], edge))
    queue = deque([(start, [start], [])])
    seen = {start}
    while queue:
        current, node_trail, edge_trail = queue.popleft()
        for nxt, edge in adjacency.get(current, []):
            if nxt == goal:
                return {"from": start, "to": goal, "length": len(edge_trail) + 1,
                        "nodes": node_trail + [nxt], "edges": edge_trail + [edge]}
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, node_trail + [nxt], edge_trail + [edge]))
    return {"from": start, "to": goal, "length": None, "edges": [],
            "note": "no path in this graph"}


def cmd_stats(result):
    return {"case_id": result.get("case_id"), "status": result.get("status"),
            "nodes": len(result.get("nodes") or []),
            "edges": len(result.get("edges") or []),
            "queries": len(result.get("queries") or []),
            "merges": len(result.get("merges") or []),
            "non_merges": len(result.get("non_merges") or [])}


def run_command(result, command):
    """Execute a textual query command against a graph result."""
    parts = str(command).split()
    if not parts:
        return {"error": "empty command"}
    cmd, args = parts[0], parts[1:]
    if cmd in {"neighbors", "evidence"}:
        if not args:
            return {"error": f"{cmd} requires an id"}
        return cmd_neighbors(result, args[0]) if cmd == "neighbors" else cmd_evidence(result, args[0])
    if cmd == "path":
        if len(args) < 2:
            return {"error": "path requires two node ids"}
        return cmd_path(result, args[0], args[1])
    if cmd == "search":
        if not args:
            return {"error": "search requires a term"}
        return cmd_search(result, " ".join(args))
    if cmd == "stats":
        return cmd_stats(result)
    return {"error": f"unknown command {cmd}"}


def _add_unique(items, values):
    for value in values:
        if value not in items:
            items.append(value)


def _add_evidence(target, items):
    seen = {(e.get("source_id"), e.get("paragraph_id"), e.get("quote")) for e in target}
    for item in items:
        for ev in item.get("evidence") or []:
            key = (ev.get("source_id"), ev.get("paragraph_id"), ev.get("quote"))
            if key not in seen:
                target.append(ev)
                seen.add(key)


def query_execution(output):
    """Convert a real command output into result ids and evidence."""
    if "error" in output:
        raise ValueError(output["error"])
    nodes, edges, evidence = [], [], []
    no_result = False

    if "node" in output and "neighbors" in output:
        _add_unique(nodes, [output["node"]["id"]])
        _add_evidence(evidence, [output["node"]])
        for row in output["neighbors"]:
            _add_unique(nodes, [row["node"]["id"]])
            _add_unique(edges, [row["edge"]["id"]])
            _add_evidence(evidence, [row["node"], row["edge"]])
    elif output.get("kind") == "node":
        _add_unique(nodes, [output["id"]])
        evidence.extend(output.get("evidence") or [])
    elif output.get("kind") == "edge":
        _add_unique(edges, [output["id"]])
        evidence.extend(output.get("evidence") or [])
    elif "from" in output:
        _add_unique(nodes, output.get("nodes") or [])
        _add_unique(edges, [e["id"] for e in output.get("edges") or []])
        _add_evidence(evidence, output.get("edges") or [])
        no_result = output.get("length") is None
    elif "term" in output:
        _add_unique(nodes, [n["id"] for n in output.get("nodes") or []])
        _add_unique(edges, [e["id"] for e in output.get("edges") or []])
        _add_evidence(evidence, (output.get("nodes") or []) + (output.get("edges") or []))
        no_result = not nodes and not edges
    else:
        no_result = True

    return {"result_nodes": nodes, "result_edges": edges,
            "evidence": evidence, "no_result": no_result}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("command", nargs=argparse.REMAINDER)
    ns = ap.parse_args()

    result = load(ns.result)
    out = run_command(result, " ".join(ns.command))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if "error" not in out else 2


if __name__ == "__main__":
    sys.exit(main())
