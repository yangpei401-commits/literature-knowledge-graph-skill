---
name: literature-knowledge-graph
description: "Build an evidence-bound literature knowledge graph from a fixed case. Use when a case supplies papers/paragraphs and asks for entities, relations, alias handling, cross-paper evidence binding, and runnable queries. Produces /app/output/result.json with case_id, nodes, edges, merges, non-merges, at least three executed queries, honest status and uncertainty. Do not use for tasks that only need a summary or translation without graph evidence."
---

# Literature Knowledge Graph (evidence-bound)

Author a runnable workflow, not a prepared answer. The evaluator installs this
Skill and runs it on fixed cases; every node and edge must trace back to the
supplied material.

## Inputs (read, do not assume)

- `/input/case.json` — case metadata and materials.
- `/input/task.md` — the task and output contract for this case.
- Material files: `corpus-manifest.json`, `material.json`,
  `primary-material.json`, `secondary-material.json`, JATS XML
  (`secondary-publisher.xml`), PDFs, DOCX, plain text.
- `corpus-manifest.json` lists each paper's DOI, authors, source hash and
  license. `material.json` is the aggregate paragraph index;
  `primary-material.json` preserves the original paper and
  `secondary-material.json` is the added paper. The same paragraph can appear
  in the aggregate and in the per-paper files; `index_materials.py` deduplicates
  on `(source_id, paragraph_id)` and keeps one copy.
- Root-level `doi`/`title`/`authors` belong to the first paper only. Never
  propagate them to the second paper: use that record's own `doi`, `paper_id`
  or `source_id`. The second paper's conditions, samples and numbers must not
  be reported as the first paper's.
- `secondary-publisher.xml` is the reference copy for inline math and
  subscripts that were linearised in the paragraph index; consult it when a
  quote or value looks ambiguous, and do not invent values it does not state.
- PDFs are extracted with `pdftotext -layout`; a block ID `p<page>-<n>` is an
  extraction block, **not** the organiser's paragraph ID and not a citable
  original page. Prefer JATS `paragraph_id` when both exist.
- Scanned PDFs: `index_materials.py` OCRs automatically when the text layer is
  empty (`--ocr auto`, default; `--ocr off` to disable). `--ocr-lang auto`
  selects `eng+chi_sim` when `chi_sim` is installed, otherwise `eng`; pass
  `--tessdata DIR` to point at a local language pack. The `.traineddata` files
  are not bundled (package limit), so use the runtime image's OCR data.
  OCR-derived evidence is marked `unverified_ocr=true`; never present it as
  checked against the original text.
  DOCX is read from `word/document.xml`; IDs are `p1..pn`.
- Tables, figures and equations may be lost or linearised by text extraction;
  mark such content as unverified instead of guessing values.

Paragraph locations are the organiser's JATS paragraph IDs, **not** PDF page
numbers. Never call a self-made page 1 the original PDF page.

## Output

Write `/app/output/result.json` with:

- `case_id`
- `nodes[]` — `id, type (researcher|material|method|task|metric|conclusion), label, aliases, evidence[]`
- `edges[]` — `id, type (uses|compares|supports|contradicts|outperforms), source, target, conditions, evidence[]`
- `merges[]` — `kept, merged[], basis, evidence[]`
- `non_merges[]` — `a, b, reason`
- `queries[]` — `id, question, command, result_nodes[], result_edges[], answer, evidence[]` (at least 3, actually executed by `finalize.py`)
- `status` — `success | partial | unable`
- `uncertainty[]`, `changes[]`

Every `evidence` item is `{source_id, paragraph_id, quote}`. `quote` must be a
verbatim substring of that paragraph. No evidence, no node or edge. Optional
`strength` is `strong|moderate|weak|unverified`; `context` records sample,
condition, dataset or model instance. `finalize.py` adds `quote_start/quote_end`
when the quote is verbatim in the raw text, plus coverage and provenance.

Status is mechanical: `unable` when no evidence-bound node can be produced;
`partial` when nodes exist but relations, required fields or query coverage are
incomplete; `success` only when the graph, required fields and at least three
executed queries all pass validation. Never copy `assets/example` output into
`/app/output`; it is an interface example, not a case answer.

## Workflow

Decision order and budget: index once, read `task.md`, then spend the model
requests on semantic extraction and cross-paper alignment. Use scripts for
indexing, validation, query execution and packaging, not as a substitute for
reading. Within the 64-request/900-second budget, save a valid partial draft
before refining it. Do not call `src/reproduce.py` with the bundled example as
an official case.

Set the installed Skill directory once; never rely on the caller's cwd:

```bash
export SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
```

1. Index the material:
   ```bash
   python "$SKILL_DIR/scripts/index_materials.py" --input /input --out /app/work/materials.index.json
   ```
   Check that every source has a `source_id` and every paragraph a
   `paragraph_id`. Record gaps instead of inventing IDs.
2. Read `task.md`; list the required entity types, relation types, queries and
   evidence scope. For semantic extraction, follow
   `prompts/semantic-extraction.md`; do not substitute keyword rules for reading.
3. Only if the agent cannot extract reliably, run the rule-based fallback and
   label it as a baseline:
   ```bash
   python "$SKILL_DIR/scripts/baseline_extract.py" --index /app/work/materials.index.json \
     --out /app/work/graph_draft.baseline.json --case-id CASE_ID
   ```
   It covers method/metric/sample patterns (English and basic Chinese
   方法/指标/样品), standalone metric names, direct `X outperforms Y` wording,
   and conclusion wording only;
   its `changes` field marks it as generated, and it is not a substitute for
   reading the paper.
4. Extract only what appears in the text. Keep the author's wording in `label`;
   do not add commonsense entities.
5. Bind evidence per node/edge. A cross-paper edge needs `conditions` stating
   what is and is not comparable.
6. Handle aliases conservatively: merge only with an explicit `basis`; record
   `non_merges` for same-name/different-object cases. Never merge different
   physical samples, datasets, model instances or experimental conditions.
7. Write a draft `graph_draft.json`, then:
   ```bash
   python "$SKILL_DIR/scripts/finalize.py" --input /input --index /app/work/materials.index.json \
     --draft /app/work/graph_draft.json --out /app/output/result.json
   python "$SKILL_DIR/scripts/validate_result.py" --result /app/output/result.json \
     --index /app/work/materials.index.json
   ```
8. Run at least three real queries and record their outputs:
   ```bash
   python "$SKILL_DIR/scripts/review_report.py" --result /app/output/result.json \
     --out /app/work/review.json
   python "$SKILL_DIR/scripts/query_graph.py" --result /app/output/result.json neighbors NODE_ID
   python "$SKILL_DIR/scripts/query_graph.py" --result /app/output/result.json evidence EDGE_ID
   python "$SKILL_DIR/scripts/query_graph.py" --result /app/output/result.json search TERM
   ```

9. Run the package check before handing the Skill over:
   ```bash
   python "$SKILL_DIR/scripts/check_package.py" --root "$SKILL_DIR"
   python "$SKILL_DIR/scripts/preflight_package.py" --root "$SKILL_DIR"
   python "$SKILL_DIR/scripts/smoke_test.py"
   ```
   Preflight rejects unsupported resource extensions, a missing top-level
   `SKILL.md`, oversized files and prepared `results/result.json` answers.
   It verifies frontmatter, the 50-file/500KB/2MB limits, no symlinks or cache
   files, UTF-8 text, portable paths and script syntax.

## Export and incremental update

Export a human-readable graph alongside `result.json`:

```bash
python "$SKILL_DIR/scripts/export_graph.py" --result /app/output/result.json \
  --out /app/output/graph
```

Default output is CSV (`nodes.csv`, `edges.csv`, `evidence.csv`, `queries.csv`).
`--graphml` additionally writes `graph.graphml`, but some evaluators reject
GraphML as an unsupported resource type; use it only when the target accepts it.

To add a new paper without renumbering existing nodes, write a new draft and run:

```bash
python "$SKILL_DIR/scripts/update_graph.py" --base /app/output/result.json \
  --draft /app/work/new_paper_draft.json --out /app/work/updated_draft.json
```

The update never merges by label alone. Existing IDs are preserved; conflicting
IDs are reassigned and recorded in `changes`. The updated draft must go through
`finalize.py` again so all queries are re-executed.

## Numeric and status rules

- Any number in a query answer must also appear in that query's evidence
  quotes; otherwise the query is rejected. Do not round a value into existence.
- `status=partial` and `status=unable` both require non-empty `uncertainty`.
- The same label on two nodes needs an explicit `merges` or `non_merges`
  decision; an unresolved duplicate produces a warning.

## Failure semantics

- Missing file or unparseable PDF: `status=partial`, list what is missing, keep
  the local results that are still valid.
- A relation only holds under another paper's conditions: state it in
  `conditions`, do not fold the numbers into one conclusion.
- No evidence for a claim: drop it or mark it `unsupported`; never write an
  inferred value as reported.
- Query with no result: return an empty result plus the reason.

## Limits

At most 50 UTF-8 text files, 500 KB each, 2 MB total, no symlinks. Save a partial
result early and improve incrementally. Do not invent benchmark scores.

See `references/output-schema.md` for the exact field list.
