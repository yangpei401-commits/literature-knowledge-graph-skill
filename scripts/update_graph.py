#!/usr/bin/env python3
"""Incrementally add a new draft graph while preserving existing IDs.

The output is a draft; run finalize.py afterwards to execute queries and verify
all evidence. No automatic merge by label is performed.
"""

import argparse
import copy
import json
import re
import sys
from pathlib import Path


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def merge_evidence(old, new):
    seen = {(e.get("source_id"), e.get("paragraph_id"), e.get("quote"))
            for e in old.get("evidence") or []}
    for ev in new.get("evidence") or []:
        key = (ev.get("source_id"), ev.get("paragraph_id"), ev.get("quote"))
        if key not in seen:
            old.setdefault("evidence", []).append(ev)
            seen.add(key)


def next_id(items, prefix):
    numbers = [int(m.group(1)) for item in items
               if (m := re.fullmatch(rf"{re.escape(prefix)}(\d+)", str(item.get("id") or "")))]
    return max(numbers, default=0) + 1


def canonicalize(result):
    """Apply recorded merges: redirect edges and drop merged nodes."""
    by_id = {n["id"]: n for n in result.get("nodes") or []}
    removed = set()
    for merge in result.get("merges") or []:
        kept = merge.get("kept")
        if kept not in by_id:
            continue
        target = by_id[kept]
        for old_id in merge.get("merged") or []:
            if old_id == kept or old_id not in by_id:
                continue
            old = by_id[old_id]
            merge_evidence(target, old)
            target["aliases"] = sorted(set((target.get("aliases") or [])
                                           + (old.get("aliases") or []) + [old.get("label")]))
            removed.add(old_id)
    if not removed:
        return result
    result["nodes"] = [n for n in result["nodes"] if n["id"] not in removed]
    for edge in result.get("edges") or []:
        edge["source"] = next((m["kept"] for m in result.get("merges") or []
                               if edge.get("source") in (m.get("merged") or [])), edge["source"])
        edge["target"] = next((m["kept"] for m in result.get("merges") or []
                               if edge.get("target") in (m.get("merged") or [])), edge["target"])
    result["edges"] = [e for e in result.get("edges") or [] if e.get("source") != e.get("target")]
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--draft", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--canonicalize", action="store_true",
                    help="apply recorded merges and drop merged nodes")
    args = ap.parse_args()

    base = json.loads(Path(args.base).read_text(encoding="utf-8"))
    draft = json.loads(Path(args.draft).read_text(encoding="utf-8"))
    result = copy.deepcopy(base)
    changes = list(result.get("changes") or [])
    id_map = {}

    # Nodes: same id + same type/label => merge evidence; conflicting id => fresh id.
    nodes = result.get("nodes") or []
    by_id = {n["id"]: n for n in nodes}
    counter = next_id(nodes, "n")
    for incoming in draft.get("nodes") or []:
        node = copy.deepcopy(incoming)
        old_id = node.get("id")
        if old_id in by_id:
            old = by_id[old_id]
            if old.get("type") == node.get("type") and norm(old.get("label")) == norm(node.get("label")):
                merge_evidence(old, node)
                old["aliases"] = sorted(set((old.get("aliases") or []) + (node.get("aliases") or [])))
                changes.append(f"updated node {old_id} with additional evidence")
                id_map[old_id] = old_id
                continue
            node["id"] = f"n{counter}"
            counter += 1
            changes.append(f"reassigned conflicting node id {old_id} -> {node['id']}")
        else:
            changes.append(f"added node {node['id']}")
        id_map[old_id] = node["id"]
        nodes.append(node)
        by_id[node["id"]] = node
    result["nodes"] = nodes

    edges = result.get("edges") or []
    edge_by_id = {e["id"]: e for e in edges}
    edge_counter = next_id(edges, "e")
    for incoming in draft.get("edges") or []:
        edge = copy.deepcopy(incoming)
        edge["source"] = id_map.get(edge.get("source"), edge.get("source"))
        edge["target"] = id_map.get(edge.get("target"), edge.get("target"))
        old_id = edge.get("id")
        if old_id in edge_by_id:
            old = edge_by_id[old_id]
            if (old.get("type"), old.get("source"), old.get("target")) == \
               (edge.get("type"), edge.get("source"), edge.get("target")):
                merge_evidence(old, edge)
                changes.append(f"updated edge {old_id} with additional evidence")
                continue
            edge["id"] = f"e{edge_counter}"
            edge_counter += 1
            changes.append(f"reassigned conflicting edge id {old_id} -> {edge['id']}")
        else:
            changes.append(f"added edge {edge['id']}")
        edges.append(edge)
        edge_by_id[edge["id"]] = edge
    result["edges"] = edges

    for field in ("merges", "non_merges"):
        combined = list(result.get(field) or [])
        seen = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in combined}
        for item in draft.get(field) or []:
            item = copy.deepcopy(item)
            for key in ("kept", "a", "b"):
                if key in item:
                    item[key] = id_map.get(item[key], item[key])
            if "merged" in item:
                item["merged"] = [id_map.get(x, x) for x in item["merged"]]
            marker = json.dumps(item, sort_keys=True, ensure_ascii=False)
            if marker not in seen:
                combined.append(item)
                seen.add(marker)
        result[field] = combined

    queries = list(result.get("queries") or [])
    query_ids = {q.get("id") for q in queries}
    query_counter = next_id(queries, "q")
    for incoming in draft.get("queries") or []:
        query = copy.deepcopy(incoming)
        query["result_nodes"] = [id_map.get(x, x) for x in query.get("result_nodes") or []]
        if query.get("id") in query_ids:
            query["id"] = f"q{query_counter}"
            query_counter += 1
        queries.append(query)
        query_ids.add(query["id"])
        changes.append(f"added query {query['id']} (will be re-executed by finalize)")
    result["queries"] = queries

    for key, value in draft.items():
        if key not in result and key not in {"nodes", "edges", "queries", "merges", "non_merges"}:
            result[key] = value
    result["status"] = draft.get("status") or result.get("status") or "partial"
    result["uncertainty"] = list(result.get("uncertainty") or []) + list(draft.get("uncertainty") or [])
    result["changes"] = changes

    if args.canonicalize:
        before = len(result["nodes"])
        result = canonicalize(result)
        if len(result["nodes"]) < before:
            result["changes"].append("canonicalized recorded merges")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: nodes={len(result['nodes'])} edges={len(result['edges'])} "
          f"queries={len(result['queries'])} changes={len(changes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
