#!/bin/bash
set -eu
trap 'shutdown -h now' ERR
shutdown -h 60
iface=$(ip route show default | awk 'NR==1 {print $5}')
tc qdisc replace dev "$iface" root tbf rate 1mbit burst 64kb latency 400ms
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq caddy python3-waitress
install -d /opt/preview
cd /opt/preview
for file in pilot.py public_app.py index.html; do
    curl --fail --max-time 30 -o "$file" "https://raw.githubusercontent.com/dystrophyless/earsburning/@SHA@/pilot/$file"
done
sha256sum -c <<'HASHES'
@HASHES@
HASHES
cat >/opt/preview/start.py <<'PY'
from pathlib import Path
import pilot
from public_app import make_app
from waitress import serve

db = Path('/var/lib/preview/dev.db')
pilot.initialize(db)
serve(make_app(db, 'https://dev.earsburning.app'), host='127.0.0.1', port=8766,
      trusted_proxy='127.0.0.1', trusted_proxy_headers={'x-forwarded-for'},
      max_request_body_size=2048, max_request_header_size=8192)
PY
systemd-run --unit=preview --working-directory=/opt/preview \
  -p DynamicUser=yes -p StateDirectory=preview -p ProtectSystem=strict \
  -p NoNewPrivileges=yes -p IPAddressDeny=any -p IPAddressAllow=localhost \
  /usr/bin/python3 -B /opt/preview/start.py
cat >/etc/caddy/Caddyfile <<'CADDY'
dev.earsburning.app {
    header X-Robots-Tag "noindex, nofollow"
    header X-Preview-SHA "@SHA@"
    reverse_proxy 127.0.0.1:8766
}
CADDY
systemctl restart caddy
trap - ERR
