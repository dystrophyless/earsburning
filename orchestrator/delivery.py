"""Issue-scoped delivery for the earsburning agent engineering account."""

import base64
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import stat
import subprocess
import time
from functools import partial
import uuid

from . import diagnostics


REPO = "dystrophyless/earsburning"
REMOTE = f"git@github.com:{REPO}.git"
SSH = ("ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes")
GITHUB_LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
QA_CONTEXT = "earsburning/independent-qa"


# A candidate cannot revise the gate that evaluates it. Changes to the gate need human review.
PROTECTED = re.compile(r"(?i)^(?:\.github/|\.agents/skills/|AGENTS\.md$|\.gitattributes$|"
                       r"\.gitignore$|orchestrator/(?:checks\.py|Verifier\.Dockerfile|__init__\.py)$)"
                       r"|^(?:\.bb/|scripts/|\.mcp\.json$|\.codex/|\.claude/|CLAUDE\.md$|orchestrator/bb\.py$)"
                       r"|(?:^|/)(?:ruff\.toml|\.ruff\.toml|pyproject\.toml|sitecustomize\.py)$")
EXISTING_TEST = re.compile(r"(?i)(?:^|/)(?:tests?/|test[^/]*\.py$)|\.(?:test|spec)\.")
# Required PR checks. Names come from the workflows; failures and gaps block the run.
REQUIRED_CHECKS = ("verify", "Issue workflow")
CI_STATUSES = {"queued", "in_progress", "completed", "waiting", "pending", "requested"}
CI_FAILED = {"failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale"}
CI_OK = {"success", "neutral", "skipped"}
CI_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()/-]{0,59}")
PRIVATE = re.compile(r"(?i)(^|/)(\.env(?!\.example$)|\.git/|\.ssh/|\.runs/|\.worktrees/|"
                     r"credentials|secrets?\.|id_(rsa|ed25519))|\.(pem|key|pfx|p12)$")


def ci_outcome(checks):
    """Return ("pass" | "fail" | "pending", names of failed required checks)."""
    rows = {c["name"]: c for c in checks}
    failed = [n for n in REQUIRED_CHECKS if rows.get(n, {}).get("conclusion") in CI_FAILED]
    if failed:
        return "fail", failed
    done = all(rows.get(n, {}).get("status") == "completed" and rows[n]["conclusion"] in CI_OK
               for n in REQUIRED_CHECKS)
    return ("pass" if done else "pending"), []


def ci_seconds():
    try:
        return min(max(int(os.environ.get("EB_CI_SECONDS", "120")), 0), 1800)
    except ValueError:
        return 120


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def repository():
    repo = os.environ.get("EB_REPOSITORY", REPO)
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}", repo)
            and not repo.lower().endswith(".git"), "Invalid EB_REPOSITORY")
    return repo


def check_origin(cwd, repo):
    require(repo == repository(), "Repository changed during run")
    for flags in ((), ("--push",)):
        remote = command(cwd, "git", "remote", "get-url", *flags, "--all", "origin")
        require(remote == f"git@github.com:{repo}.git", "Unexpected origin")


def trusted_identity():
    login = os.environ.get("EB_AGENT_LOGIN", "")
    ident = os.environ.get("EB_AGENT_IDENT", "")
    require(GITHUB_LOGIN.fullmatch(login), "Missing or invalid EB_AGENT_LOGIN")
    require(re.fullmatch(r"[^<>\s][^<>\r\n]* <[^<>\s@]+@[^<>\s@]+>", ident),
            "Missing or invalid EB_AGENT_IDENT")
    return login, ident


PRODUCT_URL = f"https://github.com/{REPO}.git"
PRODUCT_LOGIN = "Ramung55"
PRODUCT_EMAIL = "147878476+Ramung55@users.noreply.github.com"


def product_transport():
    mode = os.environ.get("EB_GIT_TRANSPORT", "ssh")
    require(mode in ("ssh", "product-https"), "Unknown Git transport")
    if mode == "ssh":
        return False
    require(repository() == REPO and trusted_identity() == (
        PRODUCT_LOGIN, f"{PRODUCT_LOGIN} <{PRODUCT_EMAIL}>"
    ) and os.environ.get("GH_TOKEN"), "Invalid product publisher")
    return True


def verify_product(cwd):
    if not product_transport():
        return
    check_origin(cwd, REPO)
    # The same process token is used for the API and the URL-specific Git header.
    require(command(cwd, "gh", "api", "user", "--jq", ".login") == PRODUCT_LOGIN,
            "Wrong product account")
    require(command(cwd, "gh", "api", f"repos/{REPO}", "--jq", ".permissions.push") == "true",
            "Missing product write access")
    require(command(cwd, "git", "ls-remote", "origin", "refs/heads/main").endswith("\trefs/heads/main"),
            "Product main unavailable")
    verify_commit_identity(cwd, trusted_identity()[1])


def verify_commit_identity(cwd, ident):
    for role in ("AUTHOR", "COMMITTER"):
        require(command(cwd, "git", "var", f"GIT_{role}_IDENT").rsplit(" ", 2)[0] == ident,
                "Wrong commit identity")


def verify_identity(cwd, repo):
    login, ident = trusted_identity()
    if product_transport():
        verify_product(cwd)
        return
    check_origin(cwd, repo)
    require(command(cwd, *SSH, "-T", "git@github.com", accepted=(1,))
            .startswith(f"Hi {login}! You've successfully authenticated,"),
            "Wrong transport account")
    verify_commit_identity(cwd, ident)


class Unauthorized(RuntimeError):
    def __init__(self, check):
        super().__init__(check)
        self.check = check


def gate_login(root: Path) -> str | None:
    try:
        text = (root / "infra" / "standing" / "deploy.py").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    matches = re.findall(r'status\["creator"\]\["login"\] != "([^"\r\n]*)"', text)
    if len(matches) == 1 and GITHUB_LOGIN.fullmatch(matches[0]):
        return matches[0]
    return None


@contextmanager
def _authorization_check(check):
    try:
        yield
    except RuntimeError as error:
        if diagnostics.marked(error):
            raise
        raise diagnostics.carry(error, Unauthorized(check)) from error


def verify_authorized(root: Path) -> str:
    """Verify and return the standing DEV gate's authorized login."""
    with _authorization_check("transport"):
        require(not product_transport(), "Expected SSH transport")
    login = gate_login(root)
    if login is None:
        raise Unauthorized("gate_login")
    with _authorization_check("agent_login"):
        agent, ident = trusted_identity()
        require(agent == login, "Wrong agent login")
    with _authorization_check("api_login"):
        require(command(root, "gh", "api", "user", "--jq", ".login") == login,
                "Wrong GitHub login")
    with _authorization_check("ssh_login"):
        require(command(root, *SSH, "-T", "git@github.com", accepted=(1,))
                .startswith(f"Hi {login}! You've successfully authenticated,"),
                "Wrong transport account")
    with _authorization_check("commit_identity"):
        verify_commit_identity(root, ident)
    with _authorization_check("origin"):
        check_origin(root, REPO)
    return login


def command(cwd, *args, data=None, accepted=(0,)):
    # Do not echo command output, Issue text or scanner findings on failure.
    blocked = ("GIT_", "BB_", "EB_", "ANTHROPIC_", "OPENAI_", "OPENROUTER_", "CLAUDE_")
    if args[0] != "gh":
        blocked += ("GH_", "GITHUB_")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(blocked)}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1",
               GIT_SSH_COMMAND=" ".join(SSH), GIT_TERMINAL_PROMPT="0")
    if args[0] == "git" and product_transport():
        if args[1:2] in (("commit",), ("var",)):
            env.update(GIT_AUTHOR_NAME=PRODUCT_LOGIN, GIT_AUTHOR_EMAIL=PRODUCT_EMAIL,
                       GIT_COMMITTER_NAME=PRODUCT_LOGIN, GIT_COMMITTER_EMAIL=PRODUCT_EMAIL)
        if args[1:2] in (("ls-remote",), ("fetch",), ("push",)):
            require(args.count("origin") == 1, "Unexpected Git destination")
            check_origin(cwd, REPO)
            require(not command(cwd, "git", "config", "--get-regexp", r"^url\..*\.(push)?insteadof$",
                                accepted=(0, 1)), "Git URL rewrites are not supported")
            auth = base64.b64encode(("x-access-token:" + os.environ["GH_TOKEN"]).encode()).decode()
            env["GIT_PRODUCT_AUTH"] = "Authorization: Basic " + auth
            args = ("git", "-c", "credential.helper=", "-c", "http.extraHeader=",
                    "-c", "http.followRedirects=false", "-c", "protocol.allow=never",
                    "-c", "protocol.https.allow=always",
                    f"--config-env=http.{PRODUCT_URL}.extraHeader=GIT_PRODUCT_AUTH",
                    *(PRODUCT_URL if arg == "origin" else arg for arg in args[1:]))
    process = subprocess.run(args, cwd=cwd, env=env, input=data or b"",
                             capture_output=True, timeout=120)
    if process.returncode not in accepted:
        error = RuntimeError(f"{args[0]} failed during delivery")
        status, detail = diagnostics.github_detail(process.stderr) if args[0] == "gh" else (None, None)
        diagnostics.record_once(error, diagnostics.operation(args), "failed", status=status, detail=detail)
        raise error
    output = process.stderr if args[0] == "ssh" else process.stdout
    return output.decode("utf-8").rstrip("\r\n")


def write(tree: Path, files: dict):
    for name, data in files.items():
        path = tree / name
        require(not PRIVATE.search(name) and ".." not in Path(name).parts and not PROTECTED.search(name),
                "Refusing private or protected paths")
        parent = tree
        for part in Path(name).parts[:-1]:
            parent = parent / part
            require(not parent.is_symlink(), "Refusing linked paths")
        require(not path.is_symlink() and path.resolve().is_relative_to(tree.resolve()), "Refusing linked paths")
        if data is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


class Delivery:
    def __init__(self, root: Path, issue: int):
        if type(issue) is not int or issue <= 0:
            raise ValueError("Invalid Issue number")
        self.root = root.resolve()
        self.repo = repository()
        self.issue = issue
        self.branch = f"issue-{issue}/agent-delivery"
        self.tree = self.root / ".worktrees" / f"issue-{issue}"
        self.marker = self.root / ".runs" / f"delivery-{issue}.json"

    def _api(self, path, *args, data=None):
        check_origin(self.root, self.repo)
        return json.loads(command(self.root, "gh", "api", f"repos/{self.repo}/{path}",
                                  *args, data=data))

    def read_issue(self) -> dict:
        login, _ = trusted_identity()
        require(command(self.root, "gh", "api", "user", "--jq", ".login") == login,
                "Wrong GitHub login")
        row = self._api(f"issues/{self.issue}")
        labels = [label["name"] for label in row["labels"]]
        require(row["number"] == self.issue and row["state"] == "open"
                and "pull_request" not in row and row["user"]["login"] == login
                and {"ai-agent", "skills"}.intersection(labels),
                "Expected an open, owner-created, labeled agent engineering Issue")
        body = row["body"] or ""
        sections = re.split(r"(?m)^#{1,6}[ \t]+(.+?)[ \t]*\r?$", body)
        fields = {k.lower(): v.strip() for k, v in zip(sections[1::2], sections[2::2])}
        for name in ("description", "acceptance criteria"):
            require(fields.get(name) not in (None, "", "_No response_"),
                    f"Missing Issue {name}")
        return dict(number=self.issue, title=row["title"], body=body, labels=labels)

    def _identity(self, cwd):
        verify_identity(cwd, self.repo)

    def _pulls(self):
        pages = self._api("pulls?state=all&per_page=100", "--paginate", "--slurp")
        return [pr for page in pages for pr in page
                if pr["head"]["ref"].startswith(f"issue-{self.issue}/")]

    def _check_tree(self):
        require(self.tree.resolve() == self.tree and self.marker.resolve() == self.marker,
                "Unexpected worktree or marker link")
        state = json.loads(self.marker.read_text(encoding="utf-8"))
        git = partial(command, self.tree, "git")
        require(Path(git("rev-parse", "--show-toplevel")).resolve() == self.tree
                and git("branch", "--show-current") == self.branch
                and git("rev-parse", "HEAD") == state["base"]
                and not git("diff", "--cached", "--name-only"),
                "Unexpected branch, commit or staged changes")
        return state

    def prepare(self) -> Path:
        issue = self.read_issue()
        self._identity(self.root)
        fingerprint = hashlib.sha256(json.dumps([self.repo, issue], sort_keys=True).encode()).hexdigest()
        if self.marker.exists():
            require(self._check_tree()["issue"] == fingerprint, "Issue changed during run")
            return self.tree
        require(not self.tree.exists() and self.tree.resolve() == self.tree
                and self.marker.resolve() == self.marker, "Unmanaged worktree")
        prefix = f"issue-{self.issue}/"
        git = partial(command, self.root, "git")
        require(not git("branch", "--list", prefix + "*")
                and not git("ls-remote", "--heads", "origin", f"refs/heads/{prefix}*")
                and not self._pulls(), "Continue the existing Issue branch or PR manually")
        git("fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
        base = git("rev-parse", "refs/remotes/origin/main")
        git("worktree", "add", "-b", self.branch, str(self.tree), base)
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        with self.marker.open("x", encoding="utf-8") as stream:
            json.dump(dict(base=base, issue=fingerprint), stream)
        self._check_tree()
        return self.tree

    def _changes(self, tree=None):
        if tree is None:
            tree = self.tree
            self._check_tree()
        else:
            require(not command(tree, "git", "diff", "--cached", "--name-only"), "Staged task changes")
        changed = command(tree, "git", "diff", "--name-only", "--no-renames", "-z")
        new = command(tree, "git", "ls-files", "--others", "--exclude-standard", "-z")
        for name in (changed + new).split("\0"):
            if PROTECTED.search(name):
                raise RuntimeError("Protected verification path")
        for name in changed.split("\0"):
            if EXISTING_TEST.search(name):
                raise RuntimeError("Existing verification test changed")
        files = {}
        size = 0
        for name in sorted(set((changed + new).split("\0")) - {""}):
            path = tree / name
            require(path.resolve() == path and path.is_relative_to(tree)
                    and ".." not in path.parts and not PRIVATE.search(name), "Refusing private or linked paths")
            if not path.exists():
                files[name] = None
                continue
            info = path.stat()
            size += info.st_size
            require(stat.S_ISREG(info.st_mode) and size <= 4_000_000, "Expected small text changes")
            content = path.read_bytes()
            require(b"\0" not in content, "Binary changes require manual review")
            content.decode("utf-8")
            files[name] = content
        return files

    @staticmethod
    def _digest(files):
        hashes = {name: hashlib.sha256(data).hexdigest() if data is not None else None
                  for name, data in files.items()}
        return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()

    def verify_artifacts(self, artifacts):
        changes = self._changes()
        require(all(changes.get(name) == content for name, content in artifacts.items()),
                "Missing or ignored planning artifacts")
        require(changes.keys() - artifacts.keys(), "No implementation changes")

    def snapshot(self) -> str:
        return self._digest(self._changes())

    def changes(self, tree=None) -> dict:
        """Changed files and their bytes (None for a deletion) in the candidate or a task copy."""
        return self._changes(tree)

    def tree_path(self) -> Path:
        return self.tree

    def review_sources(self, tasks):
        """Read tracked source and validated candidate changes, never arbitrary prompt paths."""
        tracked = set(command(self.tree, "git", "ls-files", "-z").split("\0"))
        changes = self.changes()
        names = dict.fromkeys(name for task in tasks for name in task["files"])
        # The phone adapter consumes receipts and the graph journal together.
        if "orchestrator/phone.py" in names:
            names["orchestrator/graph.py"] = None
        sources = {}
        remaining = 96_000
        for name in names:
            if (name not in tracked and name not in changes
                    or PRIVATE.search(name) or PROTECTED.search(name)
                    or Path(name).suffix not in {".py", ".ts", ".tsx", ".js", ".mjs", ".sql", ".html", ".css"}):
                continue
            if name in changes:
                data = changes[name]
            else:
                data = self.read(self.tree, name)
            if data is None:
                sources[name] = "[deleted]"
            elif len(data) > remaining or b"\0" in data:
                sources[name] = "[omitted: binary or size limit]"
            else:
                sources[name] = data.decode("utf-8")
                remaining -= len(data)
        return sources

    @staticmethod
    def read(tree: Path, name: str):
        """Current bytes of a file in a task copy, or None if it does not exist."""
        path = tree / name
        require(not PRIVATE.search(name) and ".." not in Path(name).parts
                and not path.is_symlink() and path.resolve().is_relative_to(tree.resolve()), "Refusing linked paths")
        return path.read_bytes() if path.is_file() else None

    @contextmanager
    def isolate(self):
        """A private worktree for one task, holding the current candidate changes."""
        base = self._check_tree()["base"]
        current = self._changes()
        path = self.root / ".worktrees" / f"issue-{self.issue}-task-{uuid.uuid4().hex[:12]}"
        command(self.root, "git", "worktree", "add", "--detach", str(path), base)
        try:
            path = path.resolve()
            write(path, current)
            yield path
        finally:
            try:
                command(self.root, "git", "worktree", "remove", "--force", str(path))
            except RuntimeError:
                pass  # a leftover copy holds no candidate state; the next prune removes it

    def apply(self, files: dict):
        """Copy one task's own changes into the candidate."""
        self._check_tree()
        write(self.tree, files)

    def attest(self, pr_url: str, sha: str) -> str:
        match = (re.fullmatch(rf"https://github\.com/{re.escape(self.repo)}/pull/([1-9][0-9]*)", pr_url)
                 if isinstance(pr_url, str) else None)
        if not match or not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{40}", sha):
            diagnostics.record("github:attest", "pr_url")
            return "refused"
        try:
            login = verify_authorized(self.root)
            pr = self._api(f"pulls/{match[1]}")
            head = pr.get("head") or {}
            checks = (
                ("state", pr.get("state") == "open"),
                ("draft", pr.get("draft") is False),
                ("base", (pr.get("base") or {}).get("ref") == "main"),
                ("head_repo", (head.get("repo") or {}).get("full_name") == self.repo),
                ("head_ref", head.get("ref") == self.branch),
                ("head_sha", head.get("sha") == sha),
            )
            for code, passed in checks:
                if not passed:
                    diagnostics.record("github:attest", code)
                    return "refused"
            ref = self._api(f"git/ref/heads/{self.branch}")
            if (ref.get("object") or {}).get("sha") != sha:
                diagnostics.record("github:attest", "branch_ref")
                return "refused"
            pages = self._api(f"commits/{sha}/statuses?per_page=100", "--paginate", "--slurp")
            require(isinstance(pages, list) and all(isinstance(page, list) for page in pages),
                    "Unexpected status pages")
            if any(row.get("state") == "success" and row.get("context") == QA_CONTEXT
                   and (row.get("creator") or {}).get("login") == login for page in pages for row in page):
                return "exists"
            body = {"state": "success", "context": QA_CONTEXT,
                    "description": "Graph QA passed on this exact commit"}
            self._api(f"statuses/{sha}", "--method", "POST", "--input", "-", data=json.dumps(body).encode())
            return "posted"
        except Unauthorized as error:
            diagnostics.record_once(error, "github:attest", "unauthorized")
            return "refused"
        except Exception as error:
            diagnostics.record_once(error, "github:attest", "failed")
            return "failed"

    def _deployment_for(self, sha):
        rows = self._api(f"deployments?environment=dev&sha={sha}&per_page=10")
        return max((row for row in rows if row["sha"] == sha and row["environment"] == "dev"),
                   key=lambda row: int(row["id"]), default=None)

    def preview_for(self, sha: str) -> str:
        url = os.environ.get("EB_DEV_URL", "")
        if not re.fullmatch(r"https://dev\.[a-z0-9.-]+/?", url):
            return ""
        try:
            row = self._deployment_for(sha)
            if row is not None:
                statuses = self._api(f"deployments/{int(row['id'])}/statuses?per_page=1")
                if statuses and statuses[0].get("state") == "success" and statuses[0].get("environment_url") == url:
                    return url
        except (RuntimeError, ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
            return ""
        return ""

    def superseded(self, sha: str) -> bool:
        try:
            row = self._deployment_for(sha)
            if row is None:
                return False
            latest = self._api("deployments?environment=dev&per_page=1")
            return bool(latest and latest[0]["sha"] != sha and int(latest[0]["id"]) > int(row["id"]))
        except (RuntimeError, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            return False

    def _preview(self, sha):
        url = os.environ.get("EB_DEV_URL", "")
        if not url or not re.fullmatch(r"https://dev\.[a-z0-9.-]+/?", url):
            return ""
        rows = self._api("deployments?environment=dev&per_page=1")
        if rows and rows[0]["sha"] == sha and rows[0]["environment"] == "dev":
            statuses = self._api(f"deployments/{int(rows[0]['id'])}/statuses?per_page=1")
            if statuses and statuses[0]["state"] == "success" and statuses[0]["environment_url"] == url:
                return url
        return ""

    def recheck(self, pr_url: str, sha: str) -> str:
        match = re.fullmatch(rf"https://github\.com/{re.escape(self.repo)}/pull/([1-9][0-9]*)", pr_url)
        require(match and re.fullmatch("[a-f0-9]{40}", sha), "Invalid delivery reference")
        self.read_issue()
        preview = self._preview(sha)
        pr = self._api(f"pulls/{match[1]}")
        require(pr["state"] == "open" and pr["head"]["sha"] == sha
                and pr["head"]["repo"]["full_name"] == self.repo
                and pr["head"]["ref"] == self.branch and pr["base"]["ref"] == "main"
                and self._api(f"git/ref/heads/{self.branch}")["object"]["sha"] == sha,
                "PR or branch no longer matches QA")
        return preview

    def ci(self, sha: str, *, seconds=None, sleep=time.sleep, clock=time.monotonic, interval=15) -> list:
        """Read-only poll of the check runs of one commit. Never re-runs or changes anything."""
        require(re.fullmatch("[a-f0-9]{40}", sha), "Invalid delivery reference")
        deadline = clock() + (ci_seconds() if seconds is None else seconds)
        while True:
            rows = self._api(f"commits/{sha}/check-runs?per_page=100")["check_runs"]
            latest = {}
            for row in rows:
                if row["name"] not in latest or row["id"] > latest[row["name"]]["id"]:
                    latest[row["name"]] = row
            checks = []
            for name, row in sorted(latest.items()):
                status, conclusion = row["status"], row.get("conclusion")
                checks.append(dict(name=name if CI_NAME.fullmatch(name) else "other",
                                   status=status if status in CI_STATUSES else "unknown",
                                   conclusion=conclusion if conclusion in CI_OK | CI_FAILED else
                                   ("pending" if conclusion is None else "unknown")))
            if ci_outcome(checks)[0] != "pending" or clock() >= deadline:
                return checks
            sleep(max(0, min(interval, deadline - clock())))

    def publish(self, summary: str, expected_digest: str) -> dict:
        self.prepare()
        self._identity(self.tree)
        files = self._changes()
        require(files and self._digest(files) == expected_digest, "Review no longer matches changes")
        require(summary.strip() and len(summary) <= 2000 and not re.search(r"#\d+", summary),
                "Provide a short, sanitized test summary without Issue references")
        require(not self._pulls(), "Existing Issue PR")
        scan = b"\n".join([summary.encode(), *(data for data in files.values() if data)])
        command(self.root, "gitleaks", "stdin", "--redact", "--no-banner", data=scan)
        git = partial(command, self.tree, "git")
        # Stage exactly the reviewed files. No broad git add. --path applies the same
        # deterministic clean and end-of-line conversion as git add for that path
        # (core.autocrlf, .gitattributes), so a CRLF checkout still commits LF.
        for name, content in files.items():
            if content is None:
                git("update-index", "--force-remove", "--", name)
            else:
                mode = git("--literal-pathspecs", "ls-files", "--stage", "--", name)[:6] or "100644"
                require(mode in ("100644", "100755"), "Invalid file mode")
                blob = git("hash-object", "-w", "--stdin", f"--path={name}", data=content)
                git("update-index", "--add", "--cacheinfo", mode, blob, name)
        tree_id = git("write-tree")
        title = f"Implement reviewed agent task for #{self.issue}"
        git("commit", "-m", title)
        sha = git("rev-parse", "HEAD")
        committed = git("diff-tree", "-r", "--no-renames", "--name-only", "-z", f"{sha}^", sha)
        require(git("rev-parse", f"{sha}^{{tree}}") == tree_id
                and set(committed.split("\0")) - {""} == files.keys()
                and git("branch", "--show-current") == self.branch,
                "Commit differs from reviewed tree")
        check_origin(self.tree, self.repo)
        if product_transport():
            ident = trusted_identity()[1]
            require(git("show", "-s", "--format=%an <%ae>%n%cn <%ce>", sha).splitlines() == [ident, ident],
                    "Unexpected product commit identity")
        git("push", "origin", f"{sha}:refs/heads/{self.branch}")
        body = (f"Refs #{self.issue}\n\nVerification on {sha}\n\n{summary}\n\n"
                "Pending DEV evidence and human review.")
        prefix = f"docs/specs/features/issue-{self.issue}/"
        if prefix + "spec.md" in files:
            body += f"\n\n## Spec diff\n\nReview {prefix} in Files changed.\n\n`git diff {git('rev-parse', 'HEAD^')} {sha} -- {prefix}`"
        payload = dict(title=title, head=self.branch, base="main", body=body)
        pr = self._api("pulls", "--input", "-", data=json.dumps(payload).encode())
        require(pr["head"]["sha"] == sha and pr["base"]["ref"] == "main",
                "Unexpected PR head or base")
        if product_transport():
            require(pr["user"]["login"] == PRODUCT_LOGIN, "Unexpected PR author")
        preview = self.recheck(pr["html_url"], sha) if os.environ.get("EB_DEV_URL") else ""
        try:
            checks = self.ci(sha)
        except RuntimeError:
            checks = []  # the PR exists. A resume at await_dev reads CI again
        return dict(pr_url=pr["html_url"], dev_url=preview, summary=summary, sha=sha, ci=checks)
