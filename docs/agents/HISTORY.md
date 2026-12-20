# Orchestration history

Issue [#309](https://github.com/dystrophyless/earsburning/issues/309) removed the deterministic Python graph runner, its Telegram phone runner, its read-only phone incident query, its offline proof and trace, and the graph-only QA skills (`eb-groom-issue` and `eb-qa-evidence`).

- **Last `main` revision containing the graph, phone runner and offline proof:** [`a14aa43`](https://github.com/dystrophyless/earsburning/commit/a14aa43faead2a91e75359e8db10c44cf4defabe)
- **ADR status:** [ADR 0015](../adr/0015-remove-deterministic-graph.md) supersedes [ADR 0001](../adr/0001-managed-graph.md).
- **Current orchestration path:** all managed changes run through the chat-session orchestrator with Markdown role threads in bb ([PROCESS.md](PROCESS.md), [ADR 0002](../adr/0002-markdown-orchestrator.md)).
- **Phone path:** unavailable while being rebuilt on bb in [#317](https://github.com/dystrophyless/earsburning/issues/317).
- **Standalone tools kept in `orchestrator/`:** `python -B -m orchestrator roles`, `python -B -m orchestrator bb-check`, the CI sandbox verifier (`orchestrator/checks.py` and `orchestrator/Verifier.Dockerfile`), and private diagnostics (`orchestrator/diagnostics.py`).
