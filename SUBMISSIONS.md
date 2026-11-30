# Submission record

| Attempt | Result | Cause / fix |
|---|---|---|
| 126573 | Worker did not receive bundle | Platform API upload did not reach the worker; switched to Playground CLI. |
| 128445 | Precheck failed | Removed `graph.graphml`; CSV is now the default export. |
| 128462 | Precheck failed | Removed `run.log` from outputs; CLI supplies `execution/run.log`. |
| 128464 | Precheck failed | Removed `trace/` from outputs; trace is supplied only through CLI `traces/`. |
| 129387 | Precheck failed | Added top-level `SKILL.md`, `scripts/` and `references/` to outputs. |
| 129396 | 53/100, partial, final | Full worker grading succeeded; quality limited by baseline-style output. |

No failed precheck consumed submission quota. The next submission uses the 0.2.0
packaging rules: no prepared case result, no unsupported resource types, and a
top-level `SKILL.md`.
