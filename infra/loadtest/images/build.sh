#!/usr/bin/env bash
# Phase 2: build or copy the seven stand images, check them, push by tag and
# record the pushed digests with the tuning they were built for.
set -euo pipefail

usage() {
  echo "Usage: $0 --commit <sha> --config before|after [--from-release <release>]" >&2
  exit 2
}

commit="" config="" release=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --commit) commit=${2:-}; shift 2 ;;
    --config) config=${2:-}; shift 2 ;;
    --from-release) release=${2:-}; shift 2 ;;
    *) usage ;;
  esac
done
[[ -n "$commit" && "$config" =~ ^(before|after)$ ]] || usage
[[ -z "$release" || "$release" =~ ^[0-9a-f]{12}$ ]] || { echo "Release must be 12 lowercase hex characters" >&2; exit 2; }

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.."
export AWS_REGION=eu-central-1 AWS_DEFAULT_REGION=eu-central-1 AWS_PAGER="" AWS_CLI_OUTPUT_ENCODING=UTF-8
images=infra/loadtest/images
tuning=infra/loadtest/tuning/$config.json
state=loadtest/private/stand
K6_IMAGE=${K6_IMAGE:-grafana/k6:1.4.0-with-browser}
AWSCLI_IMAGE=${AWSCLI_IMAGE:-public.ecr.aws/aws-cli/aws-cli:2.27.50}
ADOT_IMAGE=${ADOT_IMAGE:-public.ecr.aws/aws-observability/aws-otel-collector:v0.51.0}
platform=linux/amd64

registry=$(terraform -chdir=infra/loadtest output -json registry 2>/dev/null) || registry=""
if [[ -z "$registry" || "$registry" == "null" || "$registry" == "{}" ]]; then
  echo "Apply phase 1 first (deploy_compute=false)" >&2
  exit 1
fi
repo() { python -c 'import json, sys; print(json.loads(sys.argv[1])[sys.argv[2]])' "$registry" "$1"; }
digest_of() { # <repo key> <tag>
  local url name
  url=$(repo "$1"); name=${url#*/}
  aws ecr describe-images --repository-name "$name" --image-ids "imageTag=$2" \
    --query 'imageDetails[0].imageDigest' --output text
}

mkdir -p "$state"
work=$(mktemp -d "$PWD/$state/build.XXXXXX")
trap 'rm -rf "$work"' EXIT
short=${commit:0:12}

git archive "$commit" | tar -x -C "$work"
mkdir -p "$work/ctx"
cp "$images/pgbouncer.py" "$images/Pgbouncerfile" "$images/Proxyfile" "$work/ctx/"

# Render and hash the proxy configuration before building anything.
nginx_sha=$(python "$images/pgbouncer.py" render_nginx "$images/nginx.conf.tmpl" "$tuning" "$work/ctx/nginx.conf")
nginx_sha=${nginx_sha//$'\r'/}

registry_host=$(repo app); registry_host=${registry_host%%/*}
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry_host" >/dev/null

tag_app=app-$short tag_proxy=proxy-$short-$config tag_pool=pgbouncer-$short-$config
tag_seed=seed-$short-$config tag_k6=k6-1.4.0 tag_awscli=awscli tag_adot=adot-v0.51.0
declare -A ref=(
  [app]="$(repo app):$tag_app"
  [proxy-stand]="$(repo proxy-stand):$tag_proxy"
  [pgbouncer-stand]="$(repo pgbouncer-stand):$tag_pool"
  [seed]="$(repo seed):$tag_seed"
  [k6]="$(repo k6):$tag_k6"
  [awscli]="$(repo awscli):$tag_awscli"
  [adot]="$(repo adot):$tag_adot"
)

if [[ -n "$release" ]]; then
  pilot=$(terraform -chdir=infra/pilot output -raw app_repository)
  for kind in app proxy pgbouncer; do
    docker pull --platform "$platform" "$pilot:$kind-$release"
  done
  docker tag "$pilot:app-$release" "${ref[app]}"
  docker tag "$pilot:proxy-$release" "ebload-base-proxy:$short"
  docker tag "$pilot:pgbouncer-$release" "ebload-base-pgbouncer:$short"
else
  docker build --platform "$platform" -f "$work/infra/app/Dockerfile" -t "${ref[app]}" "$work"
  docker build --platform "$platform" -f "$work/infra/app/Proxyfile" -t "ebload-base-proxy:$short" "$work/infra/app"
  docker build --platform "$platform" -f "$work/infra/app/Pgbouncerfile" -t "ebload-base-pgbouncer:$short" "$work/infra/app"
fi

docker build --platform "$platform" -f "$work/ctx/Proxyfile" \
  --build-arg "PROXY_IMAGE=ebload-base-proxy:$short" --build-arg "NGINX_SHA256=$nginx_sha" \
  -t "${ref[proxy-stand]}" "$work/ctx"
in_image=$(docker run --rm --entrypoint cat "${ref[proxy-stand]}" /etc/nginx/nginx.conf | python -c 'import hashlib, sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')
label_sha=$(docker image inspect --format '{{ index .Config.Labels "eb.loadtest.nginx.sha256" }}' "${ref[proxy-stand]}")
if [[ "$in_image" != "$nginx_sha" || "$label_sha" != "$nginx_sha" ]]; then
  echo "nginx config in image does not match render" >&2
  exit 1
fi

docker build --platform "$platform" -f "$work/ctx/Pgbouncerfile" \
  --build-arg "PGBOUNCER_IMAGE=ebload-base-pgbouncer:$short" -t "${ref[pgbouncer-stand]}" "$work/ctx"
docker build --platform "$platform" -f "$work/$images/Seedfile" \
  --build-arg "APP_IMAGE=${ref[app]}" -t "${ref[seed]}" "$work"

for source in "$K6_IMAGE:k6" "$AWSCLI_IMAGE:awscli" "$ADOT_IMAGE:adot"; do
  docker pull --platform "$platform" "${source%:*}"
  docker tag "${source%:*}" "${ref[${source##*:}]}"
done
for key in k6 app seed; do
  docker run --rm --entrypoint timeout "${ref[$key]}" 1 true || { echo "timeout is missing in the $key image" >&2; exit 1; }
done

for key in "${!ref[@]}"; do docker push "${ref[$key]}"; done

declare -A tag=(
  [app_digest]="app:$tag_app" [proxy_stand_digest]="proxy-stand:$tag_proxy"
  [pgbouncer_stand_digest]="pgbouncer-stand:$tag_pool" [seed_digest]="seed:$tag_seed"
  [k6_digest]="k6:$tag_k6" [awscli_digest]="awscli:$tag_awscli" [adot_digest]="adot:$tag_adot"
)
for key in "${!tag[@]}"; do
  value=$(digest_of "${tag[$key]%%:*}" "${tag[$key]#*:}")
  [[ "$value" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "Could not read the pushed digest for $key" >&2; exit 1; }
  printf '%s\t%s\n' "$key" "$value"
done | python -c '
import json, sys
print(json.dumps(dict(line.rstrip("\n").split("\t") for line in sys.stdin)))
' > "$work/digests.json"

python - "$work/digests.json" "$state/images.auto.tfvars.json" <<'PY'
import json, sys
digests = json.load(open(sys.argv[1]))
open(sys.argv[2], "w").write(json.dumps(digests, indent=2, sort_keys=True) + "\n")
PY
python "$images/pgbouncer.py" tfvars "$tuning" "$config" "$state/tuning.auto.tfvars.json"
python "$images/pgbouncer.py" record_config "$state/images.json" "$config" "$commit" "$tuning" \
  "$work/ctx/nginx.conf" "$label_sha" "$work/digests.json"

echo "Images published for $config. Phase 3:"
echo "terraform -chdir=infra/loadtest apply -var deploy_compute=true -var-file=../../$state/images.auto.tfvars.json -var-file=../../$state/tuning.auto.tfvars.json"
