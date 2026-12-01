#!/usr/bin/env python3
"""Rule-based baseline: build a conservative graph draft from indexed paragraphs.

This is a fallback and a comparison baseline, not a substitute for agent reading.
Only patterns that literally occur in the text are used; every node and edge
quotes the sentence it came from.
"""

import argparse
import json
import re
import sys
from pathlib import Path

METHOD = re.compile(r"\b(?i:method|approach|algorithm|model|technique)\s+([A-Z][A-Za-z0-9_-]*)")
METRIC = re.compile(r"\b(?i:metric|score|accuracy|error|yield|rate)\s+([A-Z][A-Za-z0-9_-]*)")
SAMPLE = re.compile(r"\b(?i:sample|material|compound|system|dataset)\s+([A-Z][A-Za-z0-9_-]*)")
METHOD_CN = re.compile(r"(?:方法|算法|模型)\s*([A-Za-z][A-Za-z0-9_-]*|[一二三四五六七八九十]+)")
METRIC_CN = re.compile(r"(?:指标|误差|准确率|精度)\s*([A-Za-z][A-Za-z0-9_-]*|[一二三四五六七八九十]+)")
SAMPLE_CN = re.compile(r"(?:样品|样本|材料|体系)\s*([A-Za-z][A-Za-z0-9_-]*|[一二三四五六七八九十]+)")
OUTPERFORM = re.compile(r"\b(outperform|better than|higher than|exceed)\b|优于|超过|高于", re.I)
CONCLUSION = re.compile(r"\b(conclude|suggest|indicate|therefore|we find|limited|fails?)\b|结论|表明|显示|因此|受限|失败", re.I)
CONCLUSION_PREFIX = re.compile(
    r"^(?:we conclude that|we find that|we suggest that|结果表明|因此|综上|结论显示)[，,]?\s*", re.I)
SENTENCE = re.compile(r"(?<=[。！？])\s*|(?<=[.!?])\s+")
TOKEN_STOP = {"the", "a", "an", "this", "these", "for", "of", "and", "or"}
METRIC_NAME = re.compile(r"\b(BLEU|F1|accuracy|perplexity|precision|recall|AUC|loss)\b", re.I)
MODEL_PHRASE = re.compile(r"\b([A-Z][A-Za-z0-9-]{1,30})\s+(?:model|architecture|network)\b")
PROPOSE_NAME = re.compile(
    r"\b(?:propose|present|introduce|develop)\s+(?:a|an|the)?\s*(?:new\s+)?"
    r"(?:[A-Za-z-]+\s+){0,5}([A-Z][A-Za-z0-9-]{1,30})\b", re.I)
RESULT_VERB = re.compile(
    r"\b(?:report|achiev|measur|obtain|reach|improv|outperform|surpass|exceed)\w*\b", re.I)
TASK = re.compile(r"\b(?i:task|benchmark|dataset)\s+([A-Z][A-Za-z0-9_-]*)")
TASK_CN = re.compile(r"(?:任务|基准|数据集)\s*([A-Za-z][A-Za-z0-9_-]*|[一二三四五六七八九十]+)")
TASK_PHRASE = re.compile(r"\b(?:we|this paper|this study)\s+(?:study|investigate|examine|evaluate|assess|propose|present|develop)\s+([^.;]{3,80})", re.I)
TASK_PHRASE_CN = re.compile(r"(?:本文|本研究|我们)(?:研究|提出|评估|构建|分析)([^。；]{2,60})")
NEGATIVE = re.compile(r"fail|limited|contradict|however|in contrast|not suitable|不适用|失败|受限|相反", re.I)
COMPARE = re.compile(r"whereas|compared (?:with|to)|unlike|in contrast|相比|相比之下|与之相反", re.I)
DIRECT_OUT = re.compile(
    r"\b([A-Z][A-Za-z0-9_-]*)\s+(?:outperforms?|surpasses|exceeds)\s+(?:the\s+)?([A-Z][A-Za-z0-9_-]*)")
NAME_STOP = {"The", "This", "It", "We", "Our", "A", "An", "These", "Those"}
METHOD_STOP = {
    "architecture", "architectures", "model", "models", "method", "methods",
    "approach", "approaches", "system", "systems", "network", "networks",
    "table", "tables", "figure", "figures", "appendix", "section", "task",
    "tasks", "result", "results", "language", "reading", "neural", "our",
    "primarily", "using", "based", "this", "these", "the", "variations",
    "variation", "dev", "test", "train", "training", "base", "big", "small",
    "large", "settings", "hyperparameters", "experiments", "experiment",
}
DATASET_NAMES = {
    "glue", "squad", "squad2", "mnli", "sst-2", "cola", "rte", "wnli",
    "sts-b", "qqp", "mrpc", "imdb", "wikitext", "ptb", "conll",
}
TASK_STOP = {
    "these results", "this procedure", "the impact", "a new simple",
    "the transformer", "the model", "the task", "the benchmark",
}


def keep_method(label: str) -> bool:
    value = label.strip()
    low = value.lower()
    if len(value) < 1 or low in METHOD_STOP:
        return False
    if low in DATASET_NAMES or re.fullmatch(r"[A-Z]{2}-[A-Z]{2}", value):
        return False
    if any(word in low for word in ("table", "figure", "appendix", "architecture")):
        return False
    return keep_match(value)


def keep_task(label: str) -> bool:
    low = label.strip().lower()
    if not low or len(low) > 80 or low in TASK_STOP:
        return False
    if any(low.startswith(prefix) for prefix in TASK_STOP):
        return False
    if any(word in low for word in ("architecture", "model", "method", "table", "figure")):
        return False
    return True


def keep_match(label: str) -> bool:
    return label.split()[-1].strip().lower() not in TOKEN_STOP


def conclusion_label(sentence: str) -> str:
    label = CONCLUSION_PREFIX.sub("", sentence).strip().rstrip(".。")
    if len(label) > 60:
        label = label[:60].rstrip(" ,，") + "…"
    return label or sentence[:60]


def sentences(text):
    return [s.strip() for s in SENTENCE.split(text) if len(s.strip()) >= 8]


def strength_for(sentence: str) -> str:
    if RESULT_VERB.search(sentence) and re.search(r"\d", sentence):
        return "strong"
    if CONCLUSION.search(sentence):
        return "moderate"
    return "weak"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--case-id", default=None)
    args = ap.parse_args()

    index = json.loads(Path(args.index).read_text(encoding="utf-8"))
    nodes, edges, non_merges = {}, [], []
    by_label = {}

    def add_node(kind, label, source_id, paragraph_id, quote):
        key = (kind, label.lower(), source_id)
        if key in nodes:
            return nodes[key]["id"]
        nid = f"n{len(nodes) + 1}"
        nodes[key] = {"id": nid, "type": kind, "label": label, "aliases": [],
                      "evidence": [{"source_id": source_id,
                                    "paragraph_id": paragraph_id, "quote": quote,
                                    "strength": strength_for(quote),
                                    "context": f"same paper: {source_id}"}]}
        by_label.setdefault(label.lower(), []).append(nodes[key])
        return nid

    def add_edge(kind, src, dst, quote, source_id, paragraph_id, conditions=""):
        key = (kind, src, dst, source_id)
        if key in {(e["type"], e["source"], e["target"],
                    e["evidence"][0]["source_id"]) for e in edges}:
            return
        edges.append({"id": f"e{len(edges) + 1}", "type": kind, "source": src,
                      "target": dst, "conditions": conditions,
                      "context": {"source_ids": [source_id],
                                  "comparison": "same_paper",
                                  "conditions": conditions},
                      "evidence": [{"source_id": source_id,
                                    "paragraph_id": paragraph_id, "quote": quote,
                                    "strength": strength_for(quote),
                                    "context": f"same paper: {source_id}"}]})

    for para in index.get("paragraphs", []):
        sid, pid = str(para["source_id"]), str(para["paragraph_id"])
        if para.get("kind") == "author":
            add_node("researcher", str(para.get("raw") or para["text"]), sid, pid,
                     str(para.get("raw") or para["text"]))
            continue
        para_method_ids = []
        for sentence in sentences(para["text"]):
            methods = [m.group(1) for m in METHOD.finditer(sentence)]
            methods += [m.group(0) for m in METHOD_CN.finditer(sentence)]
            methods += [m.group(1) for m in MODEL_PHRASE.finditer(sentence)]
            methods += [m.group(1) for m in PROPOSE_NAME.finditer(sentence)]
            metrics = [m.group(1) for m in METRIC.finditer(sentence)]
            metrics += [m.group(0) for m in METRIC_CN.finditer(sentence)]
            samples = [m.group(1) for m in SAMPLE.finditer(sentence)]
            samples += [m.group(0) for m in SAMPLE_CN.finditer(sentence)]
            methods = list(dict.fromkeys(m.strip() for m in methods
                                         if keep_method(m)))
            metrics = list(dict.fromkeys(m.strip() for m in metrics if keep_match(m)))
            samples = list(dict.fromkeys(s.strip() for s in samples if keep_match(s)))
            tasks = [m.group(0) for m in TASK.finditer(sentence)]
            tasks += [m.group(0) for m in TASK_CN.finditer(sentence)]
            tasks += [m.group(1) for m in TASK_PHRASE.finditer(sentence)]
            tasks += [m.group(1) for m in TASK_PHRASE_CN.finditer(sentence)]
            tasks = list(dict.fromkeys(t.strip(" ,，") for t in tasks
                                       if t.strip() and keep_task(t)))
            metric_names = list(dict.fromkeys(m.group(0) for m in METRIC_NAME.finditer(sentence)))
            m_ids = [add_node("method", m, sid, pid, sentence) for m in methods]
            para_method_ids = list(dict.fromkeys(para_method_ids + m_ids))
            active_methods = m_ids or para_method_ids
            met_ids = [add_node("metric", m, sid, pid, sentence) for m in metrics]
            met_ids += [add_node("metric", m, sid, pid, sentence) for m in metric_names]
            sample_ids = [add_node("material", s, sid, pid, sentence) for s in samples]
            task_ids = [add_node("task", t, sid, pid, sentence) for t in tasks]

            for m_id in active_methods:
                for met_id in met_ids:
                    add_edge("uses", m_id, met_id, sentence, sid, pid)
                for sample_id in sample_ids:
                    add_edge("uses", m_id, sample_id, sentence, sid, pid,
                             conditions=f"same paper: {sid}")
                for task_id in task_ids:
                    add_edge("uses", m_id, task_id, sentence, sid, pid,
                             conditions=f"same paper: {sid}")
            compare_methods = list(dict.fromkeys(m_ids + para_method_ids))
            if COMPARE.search(sentence) and len(compare_methods) >= 2:
                add_edge("compares", compare_methods[0], compare_methods[1], sentence, sid, pid,
                         conditions=f"comparative wording; same paper: {sid}")
            for hit in DIRECT_OUT.finditer(sentence):
                left, right = hit.group(1), hit.group(2)
                if left in NAME_STOP or right in NAME_STOP or left == right:
                    continue
                if not (keep_method(left) and keep_method(right)):
                    continue
                left_id = add_node("method", left, sid, pid, sentence)
                right_id = add_node("method", right, sid, pid, sentence)
                add_edge("outperforms", left_id, right_id, sentence, sid, pid,
                         conditions=f"direct comparative wording; same paper: {sid}")
            if OUTPERFORM.search(sentence) and len(active_methods) >= 2:
                add_edge("outperforms", active_methods[0], active_methods[1], sentence, sid, pid,
                         conditions=f"same paper: {sid}; relative claim as stated")
            if CONCLUSION.search(sentence):
                label = conclusion_label(sentence)
                c_id = add_node("conclusion", label, sid, pid, sentence)
                relation = "contradicts" if NEGATIVE.search(sentence) else "supports"
                for m_id in list(dict.fromkeys(m_ids + para_method_ids)):
                    add_edge(relation, m_id, c_id, sentence, sid, pid,
                             conditions=f"rule-based link from wording; same paper: {sid}")

    for label, group in by_label.items():
        if len(group) < 2:
            continue
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if a["evidence"][0]["source_id"] != b["evidence"][0]["source_id"]:
                    non_merges.append({
                        "a": a["id"], "b": b["id"],
                        "reason": "same surface label in different papers; "
                                  "baseline keeps them separate (no merge evidence)"})

    node_list = list(nodes.values())
    queries = []

    def evidence_of(item):
        return item["evidence"][0]

    uses_metric = [e for e in edges if e["type"] == "uses"
                   and any(n["id"] == e["target"] and n["type"] == "metric" for n in node_list)]
    uses_sample = [e for e in edges if e["type"] == "uses"
                   and any(n["id"] == e["target"] and n["type"] == "material" for n in node_list)]
    supports = [e for e in edges if e["type"] == "supports"]
    labels = {n["id"]: n["label"] for n in node_list}

    shared = []
    for label, group in by_label.items():
        sources = {n["evidence"][0]["source_id"] for n in group}
        if len(group) >= 2 and len(sources) >= 2:
            shared.append((label, group))
    if shared:
        label, group = shared[0]
        evs = [n["evidence"][0] for n in group[:2]]
        queries.append({
            "id": "q-cross",
            "question": f"Which papers mention {label}, and are they the same object?",
            "command": f"search {label}",
            "result_nodes": [n["id"] for n in group[:2]],
            "result_edges": [],
            "answer": f"{label} appears in {evs[0]['source_id']} and {evs[1]['source_id']}; "
                      "the graph keeps the mentions separate unless a merge basis is recorded.",
            "evidence": evs,
        })

    if uses_metric:
        e = uses_metric[0]
        ev = evidence_of(e)
        queries.append({"id": "q1", "question": "Which metric does the method use?",
                        "command": f"path {e['source']} {e['target']}",
                        "result_nodes": [e["source"], e["target"]], "result_edges": [e["id"]],
                        "answer": f"{labels[e['source']]} measures {labels[e['target']]} "
                                  f"({ev['source_id']} {ev['paragraph_id']}).",
                        "evidence": [ev]})
    if uses_sample:
        e = uses_sample[0]
        ev = evidence_of(e)
        queries.append({"id": f"q{len(queries) + 1}",
                        "question": "Which material does the method use?",
                        "command": f"path {e['source']} {e['target']}",
                        "result_nodes": [e["source"], e["target"]], "result_edges": [e["id"]],
                        "answer": f"{labels[e['source']]} uses {labels[e['target']]} "
                                  f"({ev['source_id']} {ev['paragraph_id']}).",
                        "evidence": [ev]})
    if supports:
        e = supports[0]
        ev = evidence_of(e)
        queries.append({"id": f"q{len(queries) + 1}",
                        "question": "Which conclusion is linked to the method?",
                        "command": f"path {e['source']} {e['target']}",
                        "result_nodes": [e["source"], e["target"]], "result_edges": [e["id"]],
                        "answer": f"{labels[e['source']]} is linked to a conclusion "
                                  f"({ev['source_id']} {ev['paragraph_id']}).",
                        "evidence": [ev]})

    def fallback_query(question, answer, nodes, edges, evidence, command):
        queries.append({"id": f"q{len(queries) + 1}", "question": question,
                        "command": command,
                        "result_nodes": nodes, "result_edges": edges,
                        "answer": answer, "evidence": [evidence]})

    if len(queries) < 3 and node_list:
        first = node_list[0]
        ev = first["evidence"][0]
        names = ", ".join(n["label"] for n in node_list[:3])
        fallback_query("Which entities were extracted?",
                       f"Extracted entities include {names} ({ev['source_id']} {ev['paragraph_id']}).",
                       [n["id"] for n in node_list[:3]], [], ev,
                       f"search {first['label']}")
    if len(queries) < 3 and node_list:
        first = node_list[0]
        ev = first["evidence"][0]
        fallback_query("Which evidence supports the first entity?",
                       f"{first['label']} is quoted from {ev['source_id']} {ev['paragraph_id']}.",
                       [first["id"]], [], ev, f"evidence {first['id']}")
    if len(queries) < 3 and node_list:
        first = node_list[0]
        ev = first["evidence"][0]
        fallback_query("What type is the first entity?",
                       f"{first['label']} is typed as {first['type']} in this graph.",
                       [first["id"]], [], ev, f"evidence {first['id']}")
    if len(queries) < 3 and edges:
        first = edges[0]
        ev = first["evidence"][0]
        fallback_query("Which relations were extracted?",
                       f"A {first['type']} relation links two extracted nodes "
                       f"({ev['source_id']} {ev['paragraph_id']}).",
                       [first["source"], first["target"]], [first["id"]], ev,
                       f"evidence {first['id']}")

    if not node_list:
        status = "unable"
    elif len(queries) >= 3:
        status = "success" if edges else "partial"
    else:
        status = "partial"
    draft = {
        "case_id": args.case_id or "baseline-case",
        "schema_version": "2.0",
        "extraction_mode": "baseline",
        "nodes": node_list,
        "edges": edges,
        "merges": [],
        "non_merges": non_merges,
        "queries": queries,
        "status": status,
        "uncertainty": [
            "Rule-based baseline: method/metric/sample patterns, standalone "
            "metric names (BLEU/F1/accuracy/...), direct 'X outperforms Y' "
            "wording, and conclusion wording; relations outside these patterns "
            "are not extracted.",
            "Cross-paper nodes are kept separate; no automatic alias merge is attempted.",
        ],
        "changes": ["Generated by scripts/baseline_extract.py (rule-based)."],
    }
    if status == "partial":
        draft["uncertainty"].append(f"Only {len(queries)} query/queries and "
                                    f"{len(edges)} edge(s) could be derived.")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(draft, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print(f"OK: {args.out} nodes={len(node_list)} edges={len(edges)} "
          f"queries={len(queries)} status={status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
