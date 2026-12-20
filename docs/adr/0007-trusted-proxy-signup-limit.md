# ADR 0007. Limit signups per client using a proxy-supplied address only when explicitly trusted

Status: Superseded by 0015. Issue #284.

## Context

Red-team finding RT-2 showed that one client can create any number of accounts. That multiplies quotas counted per account, such as the reply and draft limiters. The Discover server listens on `127.0.0.1` behind nginx, which is itself behind the pilot load balancer. So the socket address the backend sees is always the proxy, and it can't tell clients apart. The `X-Forwarded-For` header can be forged by clients. Only its last entry, the one the load balancer appends, reflects the real peer. Production's proxy (`infra/app/nginx.conf`) works out the real client address for its own coarse rate limit but does not send it to the backend, and it is outside this change. A per-client limit keyed on the socket address would put every production user in one counter, so 5 signups per hour would apply to everyone.

## Decision

- The backend uses a per-client signup limit (5 accounts per client per rolling hour, then 429) only when it is started with `--trust-proxy-client-ip`.
- In that mode, the client is the `X-Real-IP` request header: an IPv4 address as-is, an IPv6 address reduced to its `/64`. A missing or invalid value is counted under one shared key, so it fails closed.
- Only a proxy that sets the header itself may sit in front of a backend running in this mode. DEV's nginx takes the last `X-Forwarded-For` entry from the load balancer's network only (`set_real_ip_from 172.16.0.0/12`, `real_ip_recursive off`) and overwrites `X-Real-IP` with it.
- The limiter is in memory per process, like `reply.Limiter`. DEV turns the mode on. Production does not, until a follow-up changes its proxy.

## Alternatives

- Key on the socket address: rejected, because behind a proxy every user shares one counter.
- Trust `X-Forwarded-For` directly in the backend: rejected, because clients control everything except the last entry, and the backend can't know how many proxies are in front of it.
- One global signup limit: rejected, because one attacker could block all signups.
- Store the signup counters in the database: rejected for now. It needs a schema migration for the managed PostgreSQL schema, and DEV runs one task. Revisit when more than one web task serves signups.
- Change the production proxy in the same change: deferred. It needs production deploy approval and belongs to another track.

## Consequences

- DEV gets real per-client signup protection that forged headers can't get around. Production behaviour doesn't change, and RT-2 stays open there until the follow-up.
- Running the backend with the flag but without a header-setting proxy in front is a misconfiguration. It fails closed: all clients share 5 signups per hour.
- Counters reset on restart and are not shared between tasks. Scaling signups past one task needs shared storage first.
- Any future proxy or load-balancer change must keep the `X-Forwarded-For` append mode and the trusted network range in sync with this setup.
