# Changelog

## 0.5.1

- Removed `coverage.status_reasons` from the result schema; status reasons are
  recorded only in `uncertainty`, keeping the result compatible with strict
  Judge schemas.
- Added a broad exception guard in `src/reproduce.py`; any unexpected runner
  error now produces a valid `status=unable` result with a traceback in run.log.
- Hardened `output_contract` handling when the contract is not a mapping.

## 0.5.0

- Expanded method extraction from model/architecture phrases, proposal wording
  and cross-sentence paragraph context; relation extraction now covers
  `uses/compares/outperforms/supports/contradicts` where the text supports it.
- Added method/task stopword and dataset filters to reduce label noise.
- Evidence strength is assigned from direct numeric results versus interpretation.
- `finalize.py` downgrades `success` to `partial` when edge/type coverage is thin
  or when two papers have no evidence-backed cross-paper edge, with explicit
  `coverage.status_reasons`.

## 0.4.0

- Runner writes a valid `status=unable` result for missing input, empty material
  and unrecoverable extraction/validation errors instead of crashing.
- `review_report.py` treats both directions of merge/non-merge decisions as
  resolved and no longer reports them as open candidates.
- Contract-required fields are filled explicitly only on the baseline path; the
  agent path still has to supply them.

## 0.3.0

- Semantic extraction prompt with entity, evidence-strength, relation and
  cross-paper alignment rules.
- JATS author metadata becomes evidence-bound `researcher` paragraphs; DOCX
  table rows are indexed without duplicating cell paragraphs.
- Baseline adds researcher/task coverage, structured edge context and a
  cross-paper mention query.
- `review_report.py` reports coverage gaps, weak evidence and unresolved
  alignment candidates.
- `update_graph.py --canonicalize` applies recorded merges and redirects edges.
- Results carry `schema_version` and `extraction_mode`.

## 0.2.0

- Agent-written graph drafts are now preferred over the rule-based baseline.
- `src/reproduce.py` never uses the bundled example as an official case answer.
- Evidence supports `strength`, `context` and raw character offsets.
- Finalize adds coverage and manifest provenance.
- Indexing accepts `paragraphId`/`id` variants, keeps `material.json` precedence,
  and reads JATS list items, captions and table rows.
- Default export is CSV; GraphML is optional because some workers reject it.
- Added worker-style preflight for unsupported resource types, top-level
  `SKILL.md`, file limits and prepared results.

## 0.1.0

- Evidence-bound graph schema, executable queries, validation, OCR fallback,
  incremental update and CSV export.
