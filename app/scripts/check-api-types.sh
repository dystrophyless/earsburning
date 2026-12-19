#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

npm run gen:api

changes=$(git status --porcelain -- src/generated)
if [ -n "$changes" ]; then
  git diff -- src/generated
  echo "::error::Generated API types differ from docs/specs/openapi.yaml. Run 'npm run gen:api' in app/ and commit src/generated/openapi.ts."
  exit 1
fi

echo "Generated API types match docs/specs/openapi.yaml"
