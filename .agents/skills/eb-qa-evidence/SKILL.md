---
name: eb-qa-evidence
description: Audit a QA report against a groomed earsburning Issue and the exact tested revision before handing a PR to DEV or returning it to engineering.
---

# Check independent QA evidence

1. Use a fresh reviewer. Read the approved Issue and its checklist from `eb-groom-issue`. For a PR, obtain the full 40-character SHA independently from its head and verify a clean checkout. Before commit, the managed graph supplies the reviewed worktree's 64-character SHA-256 digest instead. Compare the Issue with the checklist before testing.
2. Exercise each criterion, including negative paths, and check security and scope. Record commands actually run and their exit codes. Preserve sanitized observations or artifact references for each criterion. A missing live test keeps its criterion open. Mark it FAIL for full acceptance and explain the gap. Judge only the criteria and the spec's scope. Record deferred or out-of-scope observations as follow-ups, not failures.
3. Save a private UTF-8 JSON report in this shape. Copy criterion text exactly. Replace the example values with observations.

   ```json
   {
     "issue": 42,
     "sha": "0123456789abcdef0123456789abcdef01234567",
     "checks": [
       {"criterion":"A repeated event emits no second alert","verdict":"FAIL","evidence":"Two alerts for one event in the replay"}
     ],
     "tests": [{"command":"python -m unittest","exit_code":0}]
   }
   ```

4. Run `python .agents/skills/eb-qa-evidence/scripts/check.py groomed.json report.json EXPECTED_SHA` at repository root. The helper only reads the report. It never runs commands found in a JSON file.
5. On nonzero exit, report FAIL with the discrepancy. Return implementation failures to engineering within budget. Escalate blocked external checks. On a new commit, rerun QA. Only report PASS after confirming the actual evidence and a successful helper result. Leave merging and release approval to the workflow.
