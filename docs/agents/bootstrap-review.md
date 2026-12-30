# Bootstrap review for Issue 37

[PR 39](https://github.com/dystrophyless/earsburning/pull/39) introduces the managed workflow. The first iteration used separate IDE sessions for PM and architecture, headless adapter implementation, and independent QA. Other workers owned phone, delivery and skill checks. The coordinator integrated their work on the same Issue branch. This bootstrap predates any live run of the new headless pipeline.

## Findings and reproductions

The first independent review returned **FAIL**. These are the checks that changed the outcome.

| Finding | Reproduction and root cause | Change and evidence |
|---|---|---|
| Invalid JSON after redaction | A QA evidence value ending in `Authorization: x` lost its closing quote and brackets because the scrubber matched non-space characters in serialized JSON. | Parse first and redact the evidence fields separately. See `test_valid_qa_evidence_survives_redaction`. |
| PM could remove an acceptance criterion | Run the fixture with two additional Issue checkboxes. The PM plan used to advance to architecture without either. | Require all original checkboxes or return for clarification. See `test_pm_must_keep_original_checks`. |
| Candidate timeout | Process exit 124 used to stop the entire run as an infrastructure error. | Preserve the failure for the next Dev attempt. See `test_candidate_timeout_is_a_failed_check`. |
| Budget rounding | A small positive amount formatted to zero in CLI arguments. | Refuse values below the supported precision. See `test_subcent_rounding_cannot_disable_cli_limit`. |
| Uncertain external effects | Interrupt execution inside an agent. Automatic repetition risks duplicate charges or writes. | Retire the inspected pending node to a terminal escalation. See `test_operator_can_retire_only_the_inspected_node`. |
| Private settings in source | Reviewed the local policy and process environment, then removed personal settings from the implementation. | Missing operator settings stop execution. Delivery tests (`orchestrator/test_delivery.py`) and phone tests (`orchestrator/test_phone.py`, both removed in #309; see [HISTORY.md](HISTORY.md)) checked the boundaries. |

The first four graph regression cases failed together before the fixes. The corrected graph tests (`orchestrator/test_graph.py`, removed in #309; see [HISTORY.md](HISTORY.md)) then passed. Separate workers prepared the image and GitHub workflow. The integrated [Linux check](https://github.com/dystrophyless/earsburning/actions/runs/49939472628) built the image and executed the isolated suite. The [Issue check](https://github.com/dystrophyless/earsburning/actions/runs/49939472508) passed. Local verification also read the real labeled Issue, checked repository identity and scanned the changed files with Gitleaks 8.30.1.

## Independent recheck

A fresh reviewer checked the [first implementation commit](https://github.com/dystrophyless/earsburning/commit/2f24d2fd7650b0e887e1475def20ec04b792a582) against base `3377b06`. Verdict **PASS for offline bootstrap**. The reviewer reran 64 Python tests, Node policy tests, Ruff and the scripted proof. Two items mattered for live use.

1. Dev could weaken the existing test suite. A follow-up regression reproduced this on a disposable branch. The adapter now refuses changes to existing runner tests and policy files. The same follow-up covers redaction of a complete bearer header and delayed DEV notification.
2. Restricted CLI flags alone do not establish filesystem isolation. Validate the real worker boundary on a disposable host without private files before enabling live calls. Neither a real CLI boundary test nor a provider-side token ceiling was verified.

The offline trace (`offline-trace.json`, removed in #309; see [HISTORY.md](HISTORY.md)) recorded scripted roles. No phone delivery, production alert, deployment, measured AI spend or shipped-feature cost is claimed. Check [the latest CI results](https://github.com/dystrophyless/earsburning/pull/39/checks) for the current revision.
