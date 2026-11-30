# Changelog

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
