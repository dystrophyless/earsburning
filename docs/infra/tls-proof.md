History: describes the retired AWS setup. Current guide: [server.md](server.md).

# Public TLS proof for earsburning.app

Qualys SSL Labs completed its assessment on **17 December 2026 at 04:46:56 UTC**. The API returned `READY` with engine `2.4.3` and criteria `2009q`. Both public apex endpoints earned **A+**. The addresses identify the endpoints observed at test time and may rotate. [SSL Labs API result](https://api.ssllabs.com/api/v3/analyze?host=earsburning.app&publish=off&fromCache=on&all=done)

| Assessed endpoint | Grade | Supported protocols reported | HSTS reported |
| --- | --- | --- | --- |
| `63.176.200.167:443` | A+ | TLS 1.2, TLS 1.3 | `max-age=31536000` |
| `18.158.166.215:443` | A+ | TLS 1.2, TLS 1.3 | `max-age=31536000` |

Direct OpenSSL checks on the same date negotiated TLS 1.2 and TLS 1.3 on the apex and www, with successful certificate chain and hostname verification. The certificate contained both DNS names and was valid from 16 December 2026 at 22:58:34 UTC through 2 July 2027 at 23:58:34 UTC.

## Redirect and header evidence

Public requests on 17 December 2026 returned these first-hop responses. HTTP redirects were checked with curl. HTTPS responses were checked with Python's default certificate verification and redirect following disabled.

| Request | Status | Location | Strict-Transport-Security |
| --- | --- | --- | --- |
| `http://earsburning.app/` | 301 | `https://earsburning.app:443/` | Absent |
| `http://www.earsburning.app/` | 301 | `https://earsburning.app:443/` | Absent |
| `https://www.earsburning.app/` | 301 | `https://earsburning.app:443/` | Absent |
| `https://earsburning.app/` | 200 | — | `max-age=31536000` |
| `https://earsburning.app/healthz` | 200 | — | `max-age=31536000` |

## Repeat the public checks

```sh
curl -fsS 'https://api.ssllabs.com/api/v3/analyze?host=earsburning.app&publish=off&fromCache=on&all=done'
for host in earsburning.app www.earsburning.app; do
  curl -sSI "http://$host/"
  curl -sSI "https://$host/"
  for version in -tls1_2 -tls1_3; do
    openssl s_client -connect "$host:443" -servername "$host" "$version" \
      -brief -verify_hostname "$host" -verify_return_error </dev/null
  done
done
curl -sSI 'https://earsburning.app/healthz'
```

Use a client with a working trusted CA store. For SSL Labs, poll the same URL until the status is `READY`, then compare endpoint grades, protocol lists and HSTS. The cached result can be refreshed by a later assessment. This evidence covers the public listener at test time. Certificate renewal still needs a separate observation.
