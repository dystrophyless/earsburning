# ADR 0003. Verify model-matched requirements and publish a capped match percentage

Status: Proposed. Issue #224, continuing #144.

## Context

Discover already ranks posts using #145. A founder deciding whether to reply needs to know how many explicit buyer requirements their confirmed product facts support. The earlier #157 implementation extracted requirements with Claude and compared words in code. That comparison cannot reliably distinguish generic scheduling from LinkedIn support restricted to paid plans.

The owner supplied this 30-minute OpenRouter endpoint snapshot on 2026-12-18. Prices are dollars per million tokens. Throughput values are tokens per second.

| Endpoint | Input / output / cache read | Discount | Throughput p50 / p75 / p90 / p95 | Latency p50 | Retention |
|---|---|---:|---|---:|---|
| `stepfun/fp8` | 0.075 / 0.30 / 0.0015 | 75% | 212 / 172 / 125 / 96 | 788 ms | Retains prompts |
| `deepinfra/fp8` | 0.098 / 0.294 / 0.00294 | 51% | 90 / 61 / 45 / 39 | 706 ms | Zero data retention |
| `morph/fp8` | 0.10 / 0.40 / 0.003 | None | 190 / 138 / 84 / 55 | 518 ms | Zero data retention |

## Decision

Use DeepSeek V4.1 Flash 1214 through OpenRouter for opt-in checks of #145 requests. Require strict JSON Schema output and disable reasoning. Configure the model ID, ordered provider allowlist, fp8 quantization and maximum prices. Try StepFun, DeepInfra and Morph in that order, subject to input ≤ $0.10 and output ≤ $0.50 per million tokens. Enforce the caps during routing. StepFun’s undiscounted $0.30 / $1.20 rate makes it ineligible.

Send the public title and excerpt and the current account’s confirmed product facts. The model identifies requirements and judges their relationship to facts. Code checks post and fact quotes, applies established hard rules, computes the equal-weight share and caps mandatory contradictions at 49%. Publish one capped number for the card, filter and sort. Cache successful summaries per account, product and input version.

## Alternatives

The Claude extraction and code-only matcher from #157 would retain an unapproved provider and miss semantic restrictions. Asking the model for a final percentage would surrender control of the denominator, cap and band. Dynamic fastest-provider routing would make the approved provider order ineffective. Restricting routing to zero-retention endpoints would exclude the owner’s preferred StepFun route.

## Consequences

StepFun may store submitted post titles, excerpts and product facts. The owner accepted that trade-off and chose no provider data-collection restriction. Price enforcement can leave a post unchecked when all allowed endpoints exceed a cap. The feed remains available and a later refresh can retry.

Literal verification establishes provenance. A model can still misinterpret an authentic quote, so the labeled eval must exercise semantic distinctions. Reasoning stays disabled because its default high effort consumes output tokens. Enabling it later requires evidence of better results. The owner’s snapshot supports the initial order. Runtime enforcement and reported usage establish the route and cost for an actual call.
