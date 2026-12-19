#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
export AWS_REGION=eu-central-1 AWS_DEFAULT_REGION=eu-central-1 AWS_PAGER="" AWS_CLI_OUTPUT_ENCODING=UTF-8

# Use the bucket recorded in this stand's Terraform state.
outputs=$(terraform -chdir=infra/loadtest output -json)
bucket=$(python -c 'import json, sys; print(json.load(sys.stdin).get("results_bucket", {}).get("value", ""))' <<< "$outputs")
if [[ -n "$bucket" ]]; then
  python - "$bucket" <<'PY'
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

bucket = sys.argv[1]
if not bucket.startswith("eb-loadtest-results-"):
    sys.exit(f"Unexpected stand bucket name: {bucket}")


def s3(*args):
    result = subprocess.run(
        [shutil.which("aws") or "aws", "s3api", *args, "--bucket", bucket, "--output", "json"],
        capture_output=True, encoding="utf-8",
    )
    if result.returncode:
        if "(NoSuchBucket)" in result.stderr:
            return {}
        sys.exit(result.stderr.strip() or f"AWS CLI failed for {args[0]}")
    return json.loads(result.stdout or "{}")


objects = []
markers = []
while True:
    page = s3("list-object-versions", "--no-paginate", *markers)
    objects.extend({"Key": entry["Key"], "VersionId": entry["VersionId"]}
                   for kind in ("Versions", "DeleteMarkers") for entry in page.get(kind, ()))
    if not page.get("IsTruncated"):
        break
    markers = ["--key-marker", page["NextKeyMarker"]]
    if page.get("NextVersionIdMarker") is not None:
        markers += ["--version-id-marker", page["NextVersionIdMarker"]]

if objects:
    with tempfile.TemporaryDirectory() as temporary:
        payload = Path(temporary) / "objects.json"
        for start in range(0, len(objects), 1000):
            payload.write_text(json.dumps({"Objects": objects[start:start + 1000], "Quiet": True}), encoding="utf-8")
            response = s3("delete-objects", "--delete", f"file://{payload}")
            failures = [error for error in response.get("Errors", ()) if error["Code"] not in {"NoSuchKey", "NoSuchVersion"}]
            if failures:
                sys.exit(f"S3 deletion failed for {len(failures)} object versions: {failures[0]['Code']}")
PY
fi

args=(-chdir=infra/loadtest destroy -auto-approve -input=false -var deploy_compute=false)
for file in images.auto.tfvars.json tuning.auto.tfvars.json; do
  if [[ -f "loadtest/private/stand/$file" ]]; then
    args+=(-var-file="../../loadtest/private/stand/$file")
  fi
done
# Terraform still validates required variables during destroy.
export TF_VAR_budget_alert_email="${TF_VAR_budget_alert_email:-teardown@example.invalid}"
terraform "${args[@]}"
exec bash infra/loadtest/check_teardown.sh
