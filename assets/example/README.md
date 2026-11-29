# Example (local test only)

This is a synthetic two-paper case used to exercise the Skill locally. It is
**not** an official case and its output is **not** a formal answer.

Files:

- `case.json` — two sources, six paragraphs, organiser-style paragraph IDs.
- `task.md` — example task requirements.
- `graph_draft.json` — a draft graph with 6 nodes, 6 edges, 3 queries, one
  cross-paper edge and one `non_merges` decision.

Run:

```bash
python scripts/index_materials.py --input assets/example --out build/materials.index.json
python scripts/finalize.py --input assets/example \
  --index build/materials.index.json \
  --draft assets/example/graph_draft.json --out build/result.json
python scripts/validate_result.py --result build/result.json \
  --index build/materials.index.json
```

Expected summary (illustrative):

```text
sources: 2 paragraphs: 6
OK: build/result.json nodes=6 edges=6 queries=3
PASS: 0 error(s), 0 warning(s)
```

Queries to try:

```bash
python scripts/query_graph.py --result build/result.json neighbors n1
python scripts/query_graph.py --result build/result.json evidence e2
python scripts/query_graph.py --result build/result.json path n2 n6
```
