"""Run from the trusted default branch only. Never check out or execute PR code."""
import json
import sys
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.request

REPO = "dystrophyless/earsburning"
HOST = "https://dev.earsburning.app"
CLUSTER = "earsburning-dev"
VERIFIED = "/earsburning/dev/verified"
SERVICE = "earsburning-dev"
ROOT = Path(__file__).resolve().parent
QA = "earsburning/independent-qa"
# Tracked sources staged into the image build context (#229).
SOURCES = ("discover/", "app/", "design-system/")


def run(*args, data=None):
    return subprocess.check_output(args, input=data).decode().strip()


def api(path, **payload):
    args = ["gh", "api", f"repos/{REPO}/{path}"]
    if payload:
        args += ["--method", "POST", "--input", "-"]
    return json.loads(run(*args, data=json.dumps(payload).encode() if payload else None))


def check_run(job):
    return api("actions/runs/" + str(api("actions/jobs/" + str(job["id"]))["run_id"]))


def check(pr, sha):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Invalid SHA")
    item = api(f"pulls/{pr}")
    head = item["head"]
    if (item["state"] != "open" or item["draft"] or item["base"]["ref"] != "main"
            or head["repo"]["full_name"] != REPO or head["sha"] != sha
            or not re.fullmatch(r"issue-[1-9][0-9]*/[\w.-]+", head["ref"])
            or api("git/ref/heads/" + head["ref"])["object"]["sha"] != sha):
        raise ValueError("Unexpected or stale PR")
    statuses = api(f"commits/{sha}/statuses?per_page=100")
    status = next((s for s in statuses if s["context"] == QA), None)
    if not status or status["creator"]["login"] != "dystrophyless" or status["state"] != "success":
        raise ValueError("Missing QA")
    checks = api(f"commits/{sha}/check-runs?per_page=100")
    rows = checks["check_runs"]
    if checks["total_count"] != len(rows):
        raise ValueError("Checks incomplete")
    for job in rows:
        if job["conclusion"] == "success":
            continue
        if (job["conclusion"] != "skipped" or job["app"]["slug"] != "github-actions"
                or not re.fullmatch(r"terraform(?:-plan)?|Terraform (?:validate|plan)(?: \(.+\))?", job["name"])):
            raise ValueError("Checks incomplete")
        actual = check_run(job)
        if (actual["path"].partition("@")[0] != ".github/workflows/security.yml" or actual["head_sha"] != sha
                or actual["event"] != "pull_request" or actual["conclusion"] != "success"):
            raise ValueError("Unexpected CI source")
    for name, workflow in [("verify", 457251451), ("Issue workflow", 452468777)]:
        job, = [r for r in rows if r["name"] == name and r["app"]["slug"] == "github-actions"]
        actual = check_run(job)
        if (actual["workflow_id"] != workflow or actual["head_sha"] != sha
                or actual["event"] != "pull_request" or actual["conclusion"] != "success"):
            raise ValueError("Unexpected CI source")


def build(sha, repo):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        listing = run("git", "ls-tree", "-rz", sha, "--", *SOURCES).strip("\0")
        for entry in listing.split("\0"):
            meta, path = entry.split("\t", 1)
            mode, kind, obj = meta.split()
            if (mode not in ("100644", "100755") or kind != "blob"
                    or not re.fullmatch(r"(?:discover|app|design-system)/[\w./-]+", path)
                    or any(x.startswith(".") for x in path.split("/"))):
                raise ValueError("Invalid source entry")
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(subprocess.check_output(["git", "cat-file", "blob", obj]))
            os.chmod(file, 0o644)
            for directory in file.parents:
                if directory == root:
                    break
                # Let the non-root container user traverse staged source directories.
                os.chmod(directory, 0o755)  # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions
        config = (ROOT / "nginx.conf").read_text().replace("REVISION", sha)
        staged_config = root / "nginx.conf"
        staged_config.write_text(config)
        os.chmod(staged_config, 0o644)
        # The web recipe installs lockfile-pinned packages without scripts and builds the app with RUN --network=none.
        for name, recipe, network in [("web", "Dockerfile", "default"), ("proxy", "Proxyfile", "none")]:
            run("docker", "build", "--provenance=false", "--network=" + network, "-f", str(ROOT / recipe),
                "-t", repo + ":" + name, tmp)


def aws(*args):
    data = run("aws", *args, "--output", "json")
    return json.loads(data) if data else {}


def image(tag):
    rows = aws("ecr", "batch-get-image", "--repository-name", SERVICE, "--image-ids", "imageTag=" + tag)
    if rows.get("failures") and rows["failures"][0]["failureCode"] != "ImageNotFound":
        raise RuntimeError("Cannot read image")
    return rows["images"][0] if rows["images"] else None


def rollout(count):
    args = ["--cluster", CLUSTER, "--service", SERVICE]
    result = aws("ecs", "update-service", *args, "--desired-count", str(count), "--force-new-deployment")
    wanted = next(d["id"] for d in result["service"]["deployments"] if d["status"] == "PRIMARY")
    for _ in range(45):
        service, = aws("ecs", "describe-services", "--cluster", CLUSTER, "--services", SERVICE)["services"]
        current = next(d for d in service["deployments"] if d["status"] == "PRIMARY")
        if current["id"] != wanted or current["rolloutState"] == "FAILED":
            raise RuntimeError("Rollout failed")
        if current["rolloutState"] == "COMPLETED" and service["runningCount"] == count:
            return
        time.sleep(10)
    raise TimeoutError("Rollout timed out")


def verify_running(expected):
    arns = aws("ecs", "list-tasks", "--cluster", CLUSTER, "--service-name", SERVICE)["taskArns"]
    if len(arns) != 1:
        raise RuntimeError("Expected one task")
    task, = aws("ecs", "describe-tasks", "--cluster", CLUSTER, "--tasks", *arns)["tasks"]
    actual = {row["name"]: row["imageDigest"] for row in task["containers"]}
    if task["lastStatus"] != "RUNNING" or actual != expected:
        raise RuntimeError("Running digest mismatch")


def previous():
    value = aws("ssm", "get-parameter", "--name", VERIFIED)["Parameter"]["Value"]
    data = json.loads(value)
    service, = aws("ecs", "describe-services", "--cluster", CLUSTER, "--services", SERVICE)["services"]
    count = service["desiredCount"]
    if count not in (0, 1) or (count and not data):
        raise RuntimeError("Reconcile service state")
    if count:
        verify_running(data["images"])
    return data, count


def smoke(sha):
    for path in ["/healthz", "/"]:
        with urllib.request.urlopen(HOST + path, timeout=10) as response:
            if (response.url != HOST + path or response.status != 200
                    or response.headers.get("X-Preview-SHA") != sha):
                raise RuntimeError("Wrong live revision")
            if path == "/healthz" and (
                    response.headers.get("Content-Type", "").partition(";")[0].strip().lower() != "text/plain"
                    or response.read().decode("utf-8", "replace").strip() != "ok"):
                raise RuntimeError("Wrong live revision")


def status(dep, state, description):
    api(f"deployments/{dep}/statuses", state=state, environment="dev", environment_url=HOST,
        log_url=f"https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}",
        description=description, auto_inactive=state == "success")


def deploy(pr, sha, repo):
    check(pr, sha)
    build(sha, repo)
    old, count = previous()
    expected = {}
    check(pr, sha)
    dep = api("deployments", ref=sha, environment="dev", auto_merge=False, required_contexts=[],
              production_environment=False, transient_environment=False)["id"]
    status(dep, "in_progress", "Rolling out verified DEV revision")
    try:
        for tag in ("web", "proxy"):
            run("docker", "push", repo + ":" + tag)
            digest = image(tag)["imageId"]["imageDigest"]
            expected[tag] = digest
            if repo + "@" + digest not in json.loads(run("docker", "inspect", "--format",
                                                         "{{json .RepoDigests}}", repo + ":" + tag)):
                raise RuntimeError("Registry digest mismatch")
        rollout(1)
        verify_running(expected)
        smoke(sha)
        check(pr, sha)
        aws("ssm", "put-parameter", "--name", VERIFIED, "--overwrite", "--value",
            json.dumps(dict(sha=sha, images=expected)))
    except Exception:
        outcome = "Rollback failed, operator action required"
        try:
            for tag, digest in old.get("images", {}).items():
                current = image(tag)
                if not current or current["imageId"]["imageDigest"] != digest:
                    saved, = aws("ecr", "batch-get-image", "--repository-name", SERVICE,
                                 "--image-ids", "imageDigest=" + digest)["images"]
                    aws("ecr", "put-image", "--repository-name", SERVICE, "--image-tag", tag,
                        "--image-manifest", saved["imageManifest"])
            rollout(count)
            if count:
                verify_running(old["images"])
                smoke(old["sha"])
            outcome = "Previous service restored" if count else "Initial release stopped"
        finally:
            status(dep, "failure", outcome)
        raise
    status(dep, "success", "Verified Discover HTTPS and revision")


QUEUE = "dev-pending"


def enqueue(sha):
    api("deployments", ref=sha, environment=QUEUE, auto_merge=False, required_contexts=[],
        production_environment=False, transient_environment=True)


def pending():
    page = 1
    rows = []
    while True:
        batch = api(f"deployments?environment={QUEUE}&per_page=100&page={page}")
        rows.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return [r for r in reversed(rows) if r["creator"]["login"] == "github-actions[bot]"
            and not api(f"deployments/{r['id']}/statuses?per_page=1")]


def drain(repo):
    failed = False
    seen = set()
    for row in pending():
        sha = row["sha"]
        result = "inactive"
        try:
            if sha not in seen and re.fullmatch("[0-9a-f]{40}", sha):
                matches = [p for p in api(f"commits/{sha}/pulls")
                           if p["state"] == "open" and p["head"]["sha"] == sha]
                if len(matches) == 1:
                    deploy(matches[0]["number"], sha, repo)
                    seen.add(sha)
                    result = "success"
        except Exception:
            failed = True
            result = "failure"
        api(f"deployments/{row['id']}/statuses", state=result, auto_inactive=False)
    if failed:
        raise RuntimeError("Inspect failed DEV releases")


if __name__ == "__main__":
    if sys.argv[1:] != ["--drain"]:
        raise SystemExit("Expected --drain")
    drain(os.environ["REGISTRY"] + "/" + SERVICE)
