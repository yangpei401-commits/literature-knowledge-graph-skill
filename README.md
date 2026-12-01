# Literature Knowledge Graph Skill

Evidence-bound literature knowledge-graph construction for the 阅读15 challenge.
The Skill is installed by the evaluator and run on fixed cases; it never ships
prepared answers.

## Install

```bash
mkdir -p /skills/weekly-skill
cp -r . /skills/weekly-skill/
```

Local Claude Code testing: copy the directory to `~/.claude/skills/literature-knowledge-graph/`.

## Runtime inputs

- `/input/case.json` — case id and materials.
- `/input/task.md` — task and output contract.
- Materials: JSON paragraphs, JATS XML, PDF (text or scanned), DOCX, TXT/MD.

## Quickstart

```bash
export SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python "$SKILL_DIR/src/reproduce.py" --input /input --out /app/output --work /app/work
# Preferred: the agent reads task.md and writes /app/work/graph_draft.json first.
# Without that draft, the runner uses an explicitly marked baseline fallback.
```

Manual stages, when finer control is needed:

```bash
python "$SKILL_DIR/scripts/index_materials.py" --input /input --out /app/work/materials.index.json
python "$SKILL_DIR/scripts/finalize.py" --input /input \
  --index /app/work/materials.index.json \
  --draft /app/work/graph_draft.json --out /app/output/result.json
python "$SKILL_DIR/scripts/validate_result.py" --result /app/output/result.json \
  --index /app/work/materials.index.json
python "$SKILL_DIR/scripts/query_graph.py" --result /app/output/result.json neighbors n1
```

If agent extraction is unavailable, a clearly marked rule-based baseline is
provided:

```bash
python "$SKILL_DIR/scripts/baseline_extract.py" --index /app/work/materials.index.json \
  --out /app/work/graph_draft.baseline.json --case-id CASE_ID
```

## Scripts

| Script | Role |
|---|---|
| `index_materials.py` | PDF (`pdftotext`), scanned PDF (`tesseract`), DOCX, JATS XML, JSON → paragraph index |
| `baseline_extract.py` | Conservative rule-based draft; English + basic Chinese patterns |
| `finalize.py` | Normalise ids, verify every quote against the source paragraph, write `result.json` |
| `validate_result.py` | Independent schema/evidence/numeric checks |
| `query_graph.py` | `neighbors`, `evidence`, `search`, `path`, `stats` |
| `check_package.py` | Frontmatter, file limits, UTF-8, portability, syntax |
| `review_report.py` | Coverage gaps, weak evidence and cross-paper alignment candidates |
| `update_graph.py --canonicalize` | Apply recorded merges, redirect edges, drop merged nodes |
| `preflight_package.py` | Worker-style resource allowlist, top-level SKILL.md, no prepared results |
| `src/reproduce.py` | Case runner: agent draft first, baseline fallback, CSV export |
| `smoke_test.py` | Absolute-path example run from any cwd |
| `export_graph.py` | CSV export (GraphML optional via `--graphml`) |

## Output

`/app/output/result.json`: `case_id`, `nodes`, `edges`, `merges`, `non_merges`,
at least three executed `queries`, `status`, `uncertainty`, `changes`, plus
`coverage` and `provenance`. Evidence may include `strength`, `context` and raw
`quote_start/quote_end`. Missing or unparseable input yields a valid
`status=unable` result rather than a crash.

Every node and edge carries `{source_id, paragraph_id, quote}` evidence. Cross-
paper edges must state `conditions`. Numbers in query answers must appear in the
query's evidence quotes. See `references/output-schema.md`.

## Example

`assets/example/` contains a synthetic two-paper case, a draft, and
`result.example.json` (marked as an example, not an official answer).

## Limits and honest failure

- ≤50 UTF-8 text files, 500 KB each, 2 MB total, no symlinks.
- OCR language packs are not bundled; use the runtime image or `--tessdata DIR`.
- Tables, figures and equations may be lost in extraction; mark them unverified.
- `partial` and `unable` results must state their uncertainty.
