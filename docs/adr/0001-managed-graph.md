# ADR 0001. Persist an Issue graph in SQLite

Accepted for the engineering bootstrap under #37. Superseded by [ADR 0002](0002-markdown-orchestrator.md) for work started from chat, and fully Superseded by ADR 0015 ([0015-remove-deterministic-graph.md](0015-remove-deterministic-graph.md)) when the graph was removed in #309.

The runner has a fixed sequence of specialist roles and a small set of retry edges. A Python state machine makes these edges testable without external services. SQLite keeps one private file per Issue and atomically records the next checkpoint and trace event. An optimistic revision check prevents two workers claiming one transition. A pending marker precedes external effects. After a crash the operator reconciles uncertain actions instead of replaying them.

Each stage has a fresh headless process. The orchestrator keeps write access to GitHub. Only Dev receives editing tools. Independent checks run against a read-only bind mount with a digest-pinned container and no network. The pre-commit worktree digest and per-criterion report bind acceptance to the reviewed bytes.

This design assumes a single trusted host with durable local storage. A worktree shares Git metadata. It does not isolate hostile workloads. The coordinator must keep secrets out of candidate files and restrict the worker environment. Multi-host scheduling, provider-enforced token ceilings, a live deployment pipeline and production credentials are outside this bootstrap. Revisit the storage choice before moving execution across hosts.
