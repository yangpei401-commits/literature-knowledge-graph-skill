# result.json schema (lkg-v1)

Top level:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `case_id` | string | yes | copied from `/input/case.json` |
| `nodes` | array | yes | entity nodes |
| `edges` | array | yes | evidence-bound relations |
| `merges` | array | yes (may be empty) | accepted alias merges |
| `non_merges` | array | yes (may be empty) | same-name/different-object decisions |
| `queries` | array | yes, ≥3 when status≠unable | executed queries |
| `status` | enum | yes | `success` / `partial` / `unable` |
| `uncertainty` | array | yes (may be empty) | unreported values, conflicts, limits |
| `changes` | array | yes (may be empty) | revisions to earlier drafts |

## Node

```json
{"id": "n1", "type": "method", "label": "method X",
 "aliases": ["X"], "evidence": [{"source_id": "paper-a",
 "paragraph_id": "pa-p1", "quote": "use method X to measure metric M"}]}
```

`type` ∈ `researcher | material | method | task | metric | conclusion`.

## Edge

```json
{"id": "e2", "type": "outperforms", "source": "n1", "target": "n2",
 "conditions": "sample S, metric M, 300 K",
 "evidence": [{"source_id": "paper-a", "paragraph_id": "pa-p2",
 "quote": "Method X outperforms method Y by 12 percent"}]}
```

`type` ∈ `uses | compares | supports | contradicts | outperforms`. A cross-paper
edge (evidence from more than one `source_id`) requires non-empty `conditions`.

## Merge / non-merge

```json
{"kept": "n1", "merged": ["n9"], "basis": "same method, full name given in pa-p1",
 "evidence": [{"source_id": "paper-a", "paragraph_id": "pa-p1", "quote": "method X"}]}
```

```json
{"a": "n4", "b": "n5", "reason": "different physical samples in different papers"}
```

Merging requires a stated basis plus evidence. Never merge different samples,
datasets, model instances or experimental conditions.

## Query

```json
{"id": "q1", "question": "Which metric does method X use?",
 "command": "path n1 n3",
 "executed": true,
 "result_nodes": ["n1", "n3"], "result_edges": ["e1"],
 "answer": "method X measures metric M (paper A, pa-p1).",
 "evidence": [{"source_id": "paper-a", "paragraph_id": "pa-p1",
 "quote": "use method X to measure metric M"}]}
```

`command` is mandatory except for `status=unable`. `finalize.py` executes it with
`query_graph.py` and overwrites `result_nodes`, `result_edges` and `evidence`;
`validate_result.py` re-runs it and rejects any mismatch. A command with no hits
sets `no_result=true` and must explain the empty result in `answer`.

At least three queries must be really executed against this graph; each result id
must exist and each answer needs evidence.

## Evidence rule

`quote` must be a verbatim substring (whitespace-normalised) of the indexed
paragraph identified by `source_id` + `paragraph_id`, at least 8 characters.
Paragraph IDs are the organiser's JATS IDs; when only a PDF exists, the
fallback block ID `p<page>-<n>` must be described as an extraction block, not as
the original PDF page or an organiser ID.

OCR-derived paragraphs are marked `ocr: true` in the index. Every evidence item
pointing to one must carry `unverified_ocr: true`; `finalize.py` adds this flag
and an uncertainty note automatically, and validation rejects missing flags.

Optional evidence fields: `strength` (`strong|moderate|weak|unverified`) and
`context` (sample, condition, dataset or model instance). When the quote is
verbatim in the paragraph's raw text, `finalize.py` adds `quote_start` and
`quote_end`; validation checks those offsets against the raw text. Normalized
matching is retained for line wrapping, ligatures and CJK OCR spacing.

Top-level `coverage` reports entity/relation types, query count, source count,
cross-paper edges and unverified OCR items. `provenance.sources` copies DOI,
title, authors, license and source hash from `corpus-manifest.json` when present.

## Status

- `success`: all required fields covered and validated.
- `partial`: some material unreadable/missing; keep valid local results and list
  the gap in `uncertainty`.
- `unable`: no defensible graph; explain why. Fewer than three queries allowed.
