# ADR 0027: Agents get only provider-capped development keys

## Status

Superseded by [ADR 0029](0029-agents-spend-by-task-estimate.md)

## Context

Agents run with little supervision and can read local files and the environment. The owner wants to prevent unreasonable spending without approving single calls. Rules in the repository can be skipped. A provider's per-key limit stops new requests but does not bound requests already running, and offers no per-task budget without giving agents key-management rights.

## Decision

Agents get a paid key only where the provider enforces a per-key daily limit. The default is 0.50 USD in total per day and acts as a fuse. The key lives in a separate prepaid organization with a small balance, no automatic top-up and no own provider keys. Services without such a limit, and all production credentials, stay out of agents' reach; this is verified once when access is set up. One local command records an estimate and cap for each paid task, runs one paid command at a time, keeps the last known usage so that interrupted spend is counted, and stops a task at its cap. Only the owner changes a limit or adds money.

## Consequences

- A day can exceed 0.50 USD when requests run together; the development balance bounds the loss.
- Task caps hold only for work run through the command.
- Agents have no paid access until the owner funds the organization.
- A credential added to the laptop later is prevented by rule, not detected.
- A signed-in provider account is protected only by rule.
- A new paid service needs an owner decision and a provider-enforced limit.
