# Submission record

| Attempt | Result | Cause / fix |
|---|---|---|
| 126573 | Worker did not receive bundle | Platform API upload did not reach the worker; switched to Playground CLI. |
| 128445 | Precheck failed | Removed `graph.graphml`; CSV is now the default export. |
| 128462 | Precheck failed | Removed `run.log` from outputs; CLI supplies `execution/run.log`. |
| 128464 | Precheck failed | Removed `trace/` from outputs; trace is supplied only through CLI `traces/`. |
| 129387 | Precheck failed | Added top-level `SKILL.md`, `scripts/` and `references/` to outputs. |
| 129396 | 53/100, partial, final | Full worker grading succeeded; quality limited by baseline-style output. |
| 129772 | 54.3333/100, partial, final | v0.2 packaging and coverage; only +1.33, so extraction quality remains the bottleneck. |

No failed precheck consumed submission quota. The next submission uses the 0.3.0
rules: semantic prompt, researcher/task coverage, review report, no prepared
case result and no unsupported resource types.
