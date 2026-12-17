#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
# gstack recognizes this as a project source and places only the Codex
# runtime and generated skills in .agents/skills. Codex scans recursively.
source_dir=.claude/skills/gstack
release=v1.110.3.0
revision=be20e6f4fc329c3b0be59cb9243e42aad029c3fc

for tool in git bun node; do
  command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done

if [[ ! -e "$source_dir" ]]; then
  git -c core.autocrlf=false clone --depth 1 --branch "$release" \
    https://github.com/garrytan/gstack.git "$source_dir"
fi
if [[ ! -d "$source_dir/.git" || $(git -C "$source_dir" rev-parse HEAD) != "$revision" ]]; then
  echo "Expected gstack $release at $source_dir. Leaving existing files alone." >&2
  exit 1
fi

node scripts/gstack-refs.mjs before
(cd "$source_dir" && bash ./setup --host codex --add-include plan-design-review --no-browser --no-harness-auto)
node scripts/gstack-refs.mjs after
