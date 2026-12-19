import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]
AWS_STUB = '''
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
state_path = Path(os.environ["STUB_STATE"])
state = json.loads(state_path.read_text())
with open(os.environ["STUB_CALLS"], "a") as calls:
    calls.write(json.dumps(args) + "\\n")
service, command = args[:2]
reply = {}
if (service, command) == ("sts", "get-caller-identity"):
    reply = {"Account": "123", "Arn": "arn:aws:iam::123:user/test"}
elif (service, command) == ("resourcegroupstaggingapi", "get-resources"):
    scans = state.get("scans", 0)
    state["scans"] = scans + 1
    if scans < state.get("visible_scans", 0):
        reply = {"ResourceTagMappingList": [{"ResourceARN": "arn:aws:sqs:eu-central-1:123:eb-loadtest"}]}
elif (service, command) == ("rds", "describe-db-snapshots") and state.get("snapshot"):
    reply = {"DBSnapshots": [{"DBSnapshotArn": "arn:aws:rds:eu-central-1:123:snapshot:eb-loadtest-manual",
                              "DBSnapshotIdentifier": "eb-loadtest-manual", "DBInstanceIdentifier": "eb-loadtest"}]}
elif (service, command) == ("secretsmanager", "describe-secret"):
    sys.exit("An error occurred (ResourceNotFoundException) when calling DescribeSecret")
elif (service, command) == ("budgets", "describe-budget"):
    sys.exit("An error occurred (NotFoundException) when calling DescribeBudget")
elif (service, command) in {("s3api", "list-object-versions"), ("s3api", "delete-objects")} and state.get("bucket_missing"):
    sys.exit("An error occurred (NoSuchBucket) when calling the S3 API")
elif (service, command) == ("s3api", "list-object-versions"):
    objects = state["objects"]
    start = 0
    if "--key-marker" in args:
        marker = (args[args.index("--key-marker") + 1], args[args.index("--version-id-marker") + 1])
        start = next(i for i, obj in enumerate(objects) if (obj["Key"], obj["VersionId"]) == marker) + 1
    entries = objects[start:start + 500]
    reply = {"Versions": [obj for obj in entries if obj["VersionId"] != "marker"],
             "DeleteMarkers": [obj for obj in entries if obj["VersionId"] == "marker"],
             "IsTruncated": start + len(entries) < len(objects)}
    if reply["IsTruncated"]:
        reply.update(NextKeyMarker=entries[-1]["Key"], NextVersionIdMarker=entries[-1]["VersionId"])
elif (service, command) == ("s3api", "delete-objects"):
    filename = args[args.index("--delete") + 1].removeprefix("file://")
    delete = json.loads(Path(filename).read_text())["Objects"]
    assert 0 < len(delete) <= 1000
    state.setdefault("delete_sizes", []).append(len(delete))
    for obj in delete:
        state["objects"].remove(obj)
state_path.write_text(json.dumps(state))
print(json.dumps(reply))
'''

TERRAFORM_STUB = '''
#!/usr/bin/env bash
set -eu
case "$2" in
  output) printf '%s\\n' '{"results_bucket":{"value":"eb-loadtest-results-test"}}' ;;
  destroy)
    printf '%s\\n' "$@" > "$STUB_DESTROY"
    python -c 'import json, os; assert not json.load(open(os.environ["STUB_STATE"]))["objects"]'
    ;;
  *) exit 89 ;;
esac
'''.lstrip()


class TeardownTests(unittest.TestCase):
    def setUp(self):
        git_bash = Path("C:/Program Files/Git/bin/bash.exe")
        self.bash = str(git_bash) if git_bash.exists() else shutil.which("bash")
        self.assertTrue(self.bash, "Bash is required for the teardown test")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        stand = self.root / "infra" / "loadtest"
        stand.mkdir(parents=True)
        for script in ("teardown.sh", "check_teardown.sh"):
            shutil.copyfile(SOURCE / script, stand / script)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "aws_stub.py").write_text(AWS_STUB, encoding="utf-8")
        if os.name == "nt":
            (self.bin / "aws.cmd").write_text('@python "%~dp0aws_stub.py" %*\n', encoding="utf-8")
        else:
            self.write_executable("aws", '#!/bin/sh\nexec python "$(dirname "$0")/aws_stub.py" "$@"\n')
        self.write_executable("terraform", TERRAFORM_STUB)
        self.state = self.root / "state.json"
        self.calls = self.root / "calls.jsonl"
        self.destroy = self.root / "destroy.txt"
        self.env = {**os.environ, "PATH": os.pathsep.join([str(self.bin), os.environ["PATH"]]),
                    "CHECK_RETRY_SECONDS": "0", "STUB_STATE": str(self.state), "STUB_CALLS": str(self.calls),
                    "STUB_DESTROY": str(self.destroy)}

    def write_executable(self, name, text):
        path = self.bin / name
        path.write_text(text, encoding="utf-8", newline="\n")
        path.chmod(0o755)

    def run_script(self, script="check_teardown.sh", **state):
        self.state.write_text(json.dumps(state), encoding="utf-8")
        return subprocess.run([self.bash, f"infra/loadtest/{script}"], cwd=self.root, env=self.env,
                              capture_output=True, text=True, timeout=90)

    def test_passes_when_no_resources_remain(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.state.read_text())["scans"], 1)

    def test_prints_tagged_and_explicit_residual_arns(self):
        result = self.run_script(visible_scans=2, snapshot=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["arn:aws:rds:eu-central-1:123:snapshot:eb-loadtest-manual",
                                                     "arn:aws:sqs:eu-central-1:123:eb-loadtest"])
        self.assertEqual(json.loads(self.state.read_text())["scans"], 2)

    def test_retries_once_and_observes_disappearance(self):
        result = self.run_script(visible_scans=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.state.read_text())["scans"], 2)

    def test_empties_bucket_before_destroy_and_passes_existing_var_files(self):
        private = self.root / "loadtest" / "private" / "stand"
        private.mkdir(parents=True)
        for file in ("images.auto.tfvars.json", "tuning.auto.tfvars.json"):
            (private / file).write_text("{}", encoding="utf-8")
        objects = [{"Key": f"k {index} + %", "VersionId": version}
                   for index in range(401) for version in ("one", "two", "marker")]
        result = self.run_script("teardown.sh", objects=objects)
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(self.state.read_text())
        self.assertEqual(state["objects"], [])
        self.assertEqual(state["delete_sizes"], [1000, 203])
        args = self.destroy.read_text().splitlines()
        self.assertEqual(args[:6], ["-chdir=infra/loadtest", "destroy", "-auto-approve", "-input=false", "-var", "deploy_compute=false"])
        self.assertEqual(args[6:], [f"-var-file=../../loadtest/private/stand/{file}"
                                    for file in ("images.auto.tfvars.json", "tuning.auto.tfvars.json")])

    def test_destroy_succeeds_after_final_cleanup(self):
        result = self.run_script("teardown.sh", objects=[], bucket_missing=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.destroy.is_file())
        self.assertNotIn("delete-objects", self.calls.read_text())


if __name__ == "__main__":
    unittest.main()
