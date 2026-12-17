"""Build a small, read-only index of main and recent GitHub work for phone Intake."""
import json
import re

from .delivery import check_origin, command


FILES = re.compile(r"(?:orchestrator/(?!test_|__init__)|pilot/(?!test_)|docs/(?:agents|adr|specs|infra)/)"
                   r"[a-zA-Z0-9_./-]+\.(?:py|md|html)$")


def production(api, sha):
    """Only a successful production deployment of this exact revision counts."""
    deployments = api("deployments?environment=production&per_page=1")
    if deployments and deployments[0]["sha"] == sha and deployments[0]["environment"] == "production":
        number = int(deployments[0]["id"])
        statuses = api(f"deployments/{number}/statuses?per_page=1")
        if statuses and statuses[0]["state"] == "success":
            return number
    return None


def collect(root, repo, gh, safe):
    check_origin(root, repo)

    def api(path):
        return json.loads(gh(f"repos/{repo}/{path}"))

    def git(*args):
        return command(root, "git", *args)

    sha = api("commits/main")["sha"]
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Invalid main revision")
    if git("rev-parse", "origin/main") != sha:
        git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main")
        if git("rev-parse", "origin/main") != sha:
            raise ValueError("Main changed during lookup")
    paths = [p for p in git("ls-tree", "-r", "--name-only", sha, "orchestrator", "pilot", "docs").splitlines()
             if FILES.fullmatch(p) and len(p) <= 110]
    catalog = {}
    work = api("issues?state=all&sort=updated&per_page=100")
    for row in work:
        title = " ".join(row["title"].split())
        if not safe(title.replace("#", "")):
            continue
        pr = row.get("pull_request")
        state = "merged" if pr and pr.get("merged_at") else row["state"]
        catalog[str(int(row["number"]))] = dict(kind="PR" if pr else "issue",
                                                state=state, title=title[:140])

    # Index declarations and document headings only. Never send file bodies or chat to search.
    index = {path: [] for path in paths[:60]}
    if index:
        rows = command(root, "git", "grep", "-I", "-E", "^(#{1,3} |(async )?(def|class) )",
                       sha, "--", *index, accepted=(0, 1))
        for row in rows.splitlines():
            _, path, line = row.split(":", 2)
            label = re.match(r"(?:#{1,3} +(.+)|(?:async )?(?:def|class) (\w+))", line)
            if label and safe(name := label[1] or label[2]):
                index[path].append(name)
    lines = ["# PROJECT_MAP.md", f"main {sha}",
             "earsburning helps teams find public discussions, brand mentions and social proof.",
             "Pilot and AI delivery are separate. A file or merged PR does not prove availability."]
    lines.extend(f"- {path}: {', '.join(names)[:100]}" for path, names in index.items())
    try:
        deployment = production(api, sha)
    except (RuntimeError, KeyError, ValueError, IndexError, TypeError):
        deployment = None
    return dict(map="\n".join(lines)[:4200], main=sha, production=deployment,
                catalog=catalog,
                partial_catalog=len(work) >= 100 or len(catalog) < len(work))
