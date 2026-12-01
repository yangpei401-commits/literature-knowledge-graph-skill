# Semantic extraction prompt

Use this after `index_materials.py` and before `finalize.py`. The draft must be
grounded only in the indexed paragraphs; scripts handle validation, not reading.

## 1. Read the task

Read `/input/task.md` and `case.json` first. List the required entity types,
relation types, query count, evidence scope and output contract. Do not infer a
domain from a label when the text says otherwise.

## 2. Build the entity set

For each paper, extract only entities that the text names or clearly describes:

| Type | Include | Exclude |
|---|---|---|
| `researcher` | authors, named teams, corresponding people | generic "we" without a name |
| `method` | models, algorithms, instruments, procedures | a task or a metric |
| `task` | research question, benchmark, dataset use | a metric name |
| `material` | samples, compounds, systems, datasets used as objects | a method name |
| `metric` | measured quantities and named scores | a result value alone |
| `conclusion` | author claims, limitations, interpretations | raw measurements |

Keep the author's label; put translations, abbreviations and variants in
`aliases`. Every node needs at least one evidence item.

## 3. Evidence and strength

Quote a contiguous span from the paragraph, preferably the sentence that states
the fact. Use `strength`:

- `strong`: direct measurement or explicit result in this paper.
- `moderate`: author's explicit interpretation supported by reported results.
- `weak`: indirect wording, single mention, or ambiguous scope.
- `unverified`: OCR-derived text; also set `unverified_ocr: true`.

Add `context` with sample, dataset, model instance, condition and unit when the
claim depends on them. Do not present a value measured under one condition as if
it held under another.

## 4. Relations

Extract directionally and only when the sentence supports it:

- `uses`: method → metric/material/task.
- `compares`: method/material A → B under a stated comparison.
- `outperforms`: A → B only for an explicit comparative claim; record metric,
  dataset and condition.
- `supports`: result/method → conclusion it supports.
- `contradicts`: result/claim → conclusion or claim it conflicts with.

For every cross-paper edge, `conditions` must state what is comparable and what
is not. If the papers use different samples, datasets, metrics or units, say so
and do not create an `outperforms` edge.

## 5. Cross-paper alignment

Generate candidates for labels that recur across papers. Decide each candidate:

- `merges`: same object, with `kept`, `merged`, `basis` and evidence from both.
- `non_merges`: same surface label but different object, sample, dataset, model
  instance or condition, with a reason and evidence.

Do not merge solely because strings match. Record unresolved candidates in
`uncertainty` rather than silently merging.

## 6. Queries

Write at least three executable queries and run them:

1. A single-paper fact: which metric/material/task a method uses.
2. A cross-paper comparison: shared metric or task, with conditions.
3. A contradiction or limitation: a claim that conflicts with another result.
4. An evidence lookup for a key edge.
5. A no-result or scope query that honestly returns nothing.

Use `command` syntax accepted by `query_graph.py` (`path`, `neighbors`,
`evidence`, `search`, `stats`). Do not hand-write `result_nodes`/`result_edges`;
`finalize.py` recomputes them and rejects mismatches.

## 7. Final checks

- All six entity types attempted where the text supports them.
- All five relation types considered; absent types explained in `uncertainty`.
- Every node and edge has evidence; cross-paper edges have structured conditions.
- At least three queries executed with evidence.
- `review_report.py` has no unresolved alignment candidates or explains them.
- Do not copy `assets/example` output into `/app/output`.
