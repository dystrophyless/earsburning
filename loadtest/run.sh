#!/usr/bin/env bash
set -euo pipefail

suite="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --plan ) ]]; then
  echo "Usage: bash loadtest/run.sh [--plan]" >&2
  exit 2
fi
node "$suite/preflight.mjs"
if [[ ${1:-} == --plan ]]; then
  exit 0
fi

: "${BASE_URL:?Set BASE_URL to the fixture deployment origin}"
: "${TOKENS_FILE:?Set TOKENS_FILE to a private fixture session manifest}"
[[ -f "$TOKENS_FILE" ]] || { echo "TOKENS_FILE must exist" >&2; exit 2; }
manifest="$(cd -- "$(dirname -- "$TOKENS_FILE")" && pwd -P)/$(basename -- "$TOKENS_FILE")"
args=(--rm -i --shm-size=1g -w /suite)
if [[ $OSTYPE == msys* || $OSTYPE == cygwin* ]]; then
  suite="$(cygpath -am "$suite")"
  export MSYS_NO_PATHCONV=1
else
  args+=(--user "$(id -u):$(id -g)" -e HOME=/tmp)
fi
args+=(-v "$suite:/suite:ro")
for key in BASE_URL TIER RAMP HOLD ARRIVAL_RATE PERSONA; do
  if [[ -v $key ]]; then args+=(-e "$key=${!key}"); fi
done
if [[ -n ${K6_NETWORK:-} ]]; then args+=(--network "$K6_NETWORK"); fi
if [[ -n ${RESULTS_DIR:-} ]]; then
  [[ -d "$RESULTS_DIR" ]] || { echo "RESULTS_DIR must exist" >&2; exit 2; }
  results="$(cd -- "$RESULTS_DIR" && pwd -P)"
  if [[ $OSTYPE == msys* || $OSTYPE == cygwin* ]]; then results="$(cygpath -am "$results")"; fi
  args+=(-v "$results:/results")
  output=(--out json=/results/metrics.json)
else
  output=()
fi
# Copy via stdin so the private file remains readable only by its owner on the host.
exec docker run "${args[@]}" -e TOKENS_FILE=/tmp/eb-tokens.json --entrypoint sh grafana/k6:1.4.0-with-browser \
  -ec 'umask 077; cat > "$TOKENS_FILE"; exec k6 "$@"' k6 run "${output[@]}" hybrid.js < "$manifest"
