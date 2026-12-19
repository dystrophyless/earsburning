#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

fail() {
  git diff HEAD -- src/generated
  echo "::error::Generated API types differ from docs/specs/openapi.yaml. Run 'npm run gen:api' in app/ and commit src/generated/openapi.ts."
  exit 1
}

# Check the working tree and index before regenerating, so a hand edit or a
# deletion is reported instead of being overwritten by the generator.
if [ -n "$(git status --porcelain -- src/generated)" ]; then
  fail
fi

npm run gen:api

if [ -n "$(git status --porcelain -- src/generated)" ]; then
  fail
fi

echo "Generated API types match docs/specs/openapi.yaml"
