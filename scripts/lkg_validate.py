#!/usr/bin/env python3
"""Shared validation for the literature knowledge-graph result format."""

import json
import re
from pathlib import Path

import query_graph as qg

NODE_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion"}
EDGE_TYPES = {"uses", "compares", "supports", "contradicts", "outperforms"}
STATUSES = {"success", "partial", "unable"}
MIN_QUOTE = 8
NUM_RE = re.compile(r"(?<![\w-])\d+(?:[.,]\d+)?%?")
DOI_RE = re.compile(r"10\.\d{4,9}/\S+")
ARXIV_RE = re.compile(r"\b\d{4}\.\d{4,5}(?:v\d+)?\b")


def numbers(text):
    cleaned = ARXIV_RE.sub(" ", DOI_RE.sub(" ", text or ""))
    return {m.group(0).replace(",", "") for m in NUM_RE.finditer(cleaned)}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def load_json(path):
    with Path(path).open(encoding="utf-8", errors="replace") as fh:
        return json.load(fh)


def index_map(index):
    table = {}
    for rec in index.get("paragraphs", []):
        table[(str(rec["source_id"]), str(rec["paragraph_id"]))] = norm(rec["text"])
    return table


def ocr_keys(index):
    return {(str(rec["source_id"]), str(rec["paragraph_id"]))
            for rec in index.get("paragraphs", []) if rec.get("ocr")}


def raw_map(index):
    return {(str(rec["source_id"]), str(rec["paragraph_id"])): rec.get("raw")
            for rec in index.get("paragraphs", [])}


def required_fields(contract):
    """Accept a list of field names or an output_contract object."""
    if isinstance(contract, list):
        return [str(x) for x in contract]
    if isinstance(contract, dict):
        required = contract.get("required") or contract.get("required_fields") \
            or contract.get("required_outputs") or []
        return [str(x) for x in required]
    return []


def check_contract(result, required, errors):
    for field in required:
        if field not in result or result[field] is None:
            errors.append(f"output_contract: required field {field!r} is missing")


def check_evidence(evidence, table, where, errors, ocr=(), raw=None):
    if not isinstance(evidence, list) or not evidence:
        errors.append(f"{where}: evidence must be a non-empty list")
        return
    for i, ev in enumerate(evidence):
        tag = f"{where}.evidence[{i}]"
        if not isinstance(ev, dict):
            errors.append(f"{tag}: not an object")
            continue
        sid, pid, quote = ev.get("source_id"), ev.get("paragraph_id"), ev.get("quote")
        if not sid or not pid or not quote:
            errors.append(f"{tag}: needs source_id, paragraph_id, quote")
            continue
        key = (str(sid), str(pid))
        if key not in table:
            errors.append(f"{tag}: unknown paragraph {sid}/{pid}")
            continue
        if key in ocr and ev.get("unverified_ocr") is not True:
            errors.append(f"{tag}: OCR-derived quote requires unverified_ocr=true")
        strength = ev.get("strength")
        if strength is not None and strength not in {"strong", "moderate", "weak", "unverified"}:
            errors.append(f"{tag}: invalid evidence strength {strength!r}")
        if raw is not None and ev.get("quote_start") is not None:
            source = raw.get(key)
            start, end = ev.get("quote_start"), ev.get("quote_end")
            if not isinstance(source, str) or not isinstance(start, int) or not isinstance(end, int) \
                    or source[start:end] != quote:
                errors.append(f"{tag}: quote_start/quote_end do not match raw text")
        q = norm(str(quote))
        if len(q) < MIN_QUOTE:
            errors.append(f"{tag}: quote shorter than {MIN_QUOTE} chars")
        elif q not in table[key]:
            errors.append(f"{tag}: quote not found in {sid}/{pid}")


def validate_document(result, index, required=()):
    errors, warnings = [], []
    check_contract(result, required, errors)
    table = index_map(index)
    ocr = ocr_keys(index)
    raw = raw_map(index)
    known_paragraphs = set(table)

    case_id = str(result.get("case_id") or "").strip()
    if not case_id:
        errors.append("case_id is missing")

    status = result.get("status")
    if status not in STATUSES:
        errors.append(f"status must be one of {sorted(STATUSES)}")

    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    if not isinstance(nodes, list) or not isinstance(edges, list):
        errors.append("nodes/edges must be lists")
        nodes, edges = [], []

    node_ids = {}
    for i, node in enumerate(nodes):
        where = f"nodes[{i}]"
        if not isinstance(node, dict):
            errors.append(f"{where}: not an object")
            continue
        nid = str(node.get("id") or "")
        if not nid:
            errors.append(f"{where}: id is missing")
            continue
        if nid in node_ids:
            errors.append(f"{where}: duplicate id {nid}")
        node_ids[nid] = node
        if node.get("type") not in NODE_TYPES:
            errors.append(f"{where} {nid}: bad type {node.get('type')!r}")
        if not str(node.get("label") or "").strip():
            errors.append(f"{where} {nid}: empty label")
        check_evidence(node.get("evidence"), table, f"{where} {nid}", errors, ocr, raw)

    edge_ids = {}
    for i, edge in enumerate(edges):
        where = f"edges[{i}]"
        if not isinstance(edge, dict):
            errors.append(f"{where}: not an object")
            continue
        eid = str(edge.get("id") or "")
        if not eid:
            errors.append(f"{where}: id is missing")
            continue
        if eid in edge_ids:
            errors.append(f"{where}: duplicate id {eid}")
        edge_ids[eid] = edge
        if edge.get("type") not in EDGE_TYPES:
            errors.append(f"{where} {eid}: bad type {edge.get('type')!r}")
        src, dst = edge.get("source"), edge.get("target")
        for end in (src, dst):
            if end not in node_ids:
                errors.append(f"{where} {eid}: unknown endpoint {end!r}")
        if src == dst:
            errors.append(f"{where} {eid}: self-loop")
        check_evidence(edge.get("evidence"), table, f"{where} {eid}", errors, ocr, raw)

        srcs = {str(ev.get("source_id")) for ev in edge.get("evidence") or []
                if isinstance(ev, dict) and ev.get("source_id")}
        if len(srcs) > 1 and not str(edge.get("conditions") or "").strip():
            errors.append(f"{where} {eid}: cross-paper edge needs conditions")

    for i, merge in enumerate(result.get("merges") or []):
        where = f"merges[{i}]"
        kept = merge.get("kept") if isinstance(merge, dict) else None
        if kept not in node_ids:
            errors.append(f"{where}: unknown kept node {kept!r}")
        for merged in (merge.get("merged") or []) if isinstance(merge, dict) else []:
            if merged not in node_ids:
                errors.append(f"{where}: unknown merged node {merged!r}")
        if not str((merge or {}).get("basis") or "").strip():
            errors.append(f"{where}: basis is required")
        check_evidence((merge or {}).get("evidence"), table, where, errors, ocr, raw)

    for i, item in enumerate(result.get("non_merges") or []):
        where = f"non_merges[{i}]"
        for key in ("a", "b"):
            if (item or {}).get(key) not in node_ids:
                errors.append(f"{where}: unknown node {item.get(key)!r}")
        if not str((item or {}).get("reason") or "").strip():
            errors.append(f"{where}: reason is required")

    queries = result.get("queries") or []
    if len(queries) < 3 and status != "unable":
        errors.append(f"queries: need at least 3 executed queries, got {len(queries)}")
    query_ids = set()
    for i, query in enumerate(queries):
        where = f"queries[{i}]"
        qid = str((query or {}).get("id") or "")
        if not qid or qid in query_ids:
            errors.append(f"{where}: missing or duplicate id")
        query_ids.add(qid)
        if not str((query or {}).get("question") or "").strip():
            errors.append(f"{where}: question is required")
        for nid in (query or {}).get("result_nodes") or []:
            if nid not in node_ids:
                errors.append(f"{where}: unknown result node {nid!r}")
        for eid in (query or {}).get("result_edges") or []:
            if eid not in edge_ids:
                errors.append(f"{where}: unknown result edge {eid!r}")
        if not str((query or {}).get("answer") or "").strip():
            errors.append(f"{where}: answer is required")

        command = (query or {}).get("command")
        execution = None
        if not command:
            if status != "unable":
                errors.append(f"{where}: executable command is required")
        else:
            try:
                execution = qg.query_execution(qg.run_command(result, command))
            except ValueError as exc:
                errors.append(f"{where}: command failed: {exc}")
            if execution is not None:
                if not (query or {}).get("executed") and status != "unable":
                    errors.append(f"{where}: command was not executed")
                for field in ("result_nodes", "result_edges", "evidence"):
                    if (query or {}).get(field) != execution[field]:
                        errors.append(f"{where}: {field} does not match executed command")

        needs_evidence = execution is None or not execution["no_result"]
        if needs_evidence:
            check_evidence((query or {}).get("evidence"), table, where, errors, ocr, raw)
        answer_numbers = numbers(str((query or {}).get("answer") or ""))
        evidence_text = " ".join(str(ev.get("quote") or "")
                                 for ev in (query or {}).get("evidence") or []
                                 if isinstance(ev, dict))
        unsupported = answer_numbers - numbers(evidence_text)
        if unsupported:
            errors.append(f"{where}: numbers not present in evidence quotes: {sorted(unsupported)}")

    if status == "unable" and not (result.get("uncertainty") or []):
        errors.append("status=unable requires uncertainty notes")
    if status == "partial" and not (result.get("uncertainty") or []):
        errors.append("status=partial requires uncertainty notes")

    labels = {}
    for node in nodes:
        if isinstance(node, dict):
            label = norm(str(node.get("label") or "")).lower()
            labels.setdefault(label, []).append(node)
    for label, group in labels.items():
        if len(group) < 2:
            continue
        decided = set()
        for merge in result.get("merges") or []:
            decided.add((merge.get("kept"), tuple(sorted(merge.get("merged") or []))))
        for pair in (result.get("non_merges") or []):
            decided.add((pair.get("a"), pair.get("b")))
        resolved = any((a.get("id"), b.get("id")) in decided
                       or (b.get("id"), a.get("id")) in decided
                       for i, a in enumerate(group) for b in group[i + 1:])
        if not resolved:
            warnings.append(f"same label {label!r} on {len(group)} nodes without merge/non_merge decision")

    for node in nodes:
        if not isinstance(node, dict):
            continue
        aliases = node.get("aliases") or []
        if not isinstance(aliases, list):
            errors.append(f"node {node.get('id')}: aliases must be a list")
            continue
        for alias in aliases:
            if not isinstance(alias, str) or not alias.strip():
                errors.append(f"node {node.get('id')}: alias must be a non-empty string")
            elif alias.strip().lower() != norm(str(node.get("label") or "")).lower() \
                    and alias.strip().lower() in labels:
                warnings.append(f"node {node.get('id')}: alias {alias!r} collides with another node label")

    missing_sources = {k[0] for k in known_paragraphs} - {
        str(s.get("source_id")) for s in index.get("sources", [])}
    if missing_sources:
        warnings.append(f"paragraph sources not listed in sources: {sorted(missing_sources)}")

    missing_types = sorted(NODE_TYPES - {n.get("type") for n in nodes if isinstance(n, dict)})
    if missing_types:
        warnings.append(f"entity types not covered by this graph: {missing_types}")

    return errors, warnings
