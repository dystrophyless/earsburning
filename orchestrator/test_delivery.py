"""Offline delivery tests. Only the temporary worktree/index/commit use real Git."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import delivery

LOGIN = "fixture-owner"
IDENT = "Offline Tester <offline@example.invalid>"


class EnvironmentTests(unittest.TestCase):
    @patch.dict(os.environ, GH_TOKEN="github", BB_THREAD_TOKEN="bb",
                EB_TELEGRAM_TOKEN="telegram", OPENAI_API_KEY="provider", OPENROUTER_API_KEY="voice",
                CLAUDE_CODE_OAUTH_TOKEN="claude", EB_AGENT_IDENT=IDENT, EB_AGENT_LOGIN=LOGIN)
    def test_pass_only_required_credentials(self):
        with patch.object(delivery.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b""
            for tool in ("git", "gh", "gitleaks"):
                delivery.command(Path.cwd(), tool)
                env = run.call_args.kwargs["env"]
                self.assertEqual("GH_TOKEN" in env, tool == "gh")
                for name in ("BB_THREAD_TOKEN", "EB_TELEGRAM_TOKEN", "OPENAI_API_KEY",
                             "OPENROUTER_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "EB_AGENT_LOGIN", "EB_AGENT_IDENT"):
                    self.assertFalse(name in env, name)


@patch.dict(os.environ, EB_GIT_TRANSPORT="product-https", EB_REPOSITORY=delivery.REPO,
            EB_AGENT_LOGIN="Ramung55", EB_AGENT_IDENT=f"Ramung55 <{delivery.PRODUCT_EMAIL}>",
            GH_TOKEN="fixture", EB_TELEGRAM_TOKEN="private")
class ProductTests(unittest.TestCase):
    def test_wrong_publisher_fails_before_phone_issue(self):
        from . import phone
        for setting in ({"EB_AGENT_LOGIN": "other"}, {"EB_AGENT_IDENT": IDENT},
                        {"GH_TOKEN": ""}, {"EB_REPOSITORY": "other/fork"},
                        {"EB_GIT_TRANSPORT": "invalid"}):
            with self.subTest(setting=setting), patch.dict(os.environ, setting), patch.object(phone, "_gh") as gh:
                with self.assertRaises(RuntimeError):
                    phone._create_issue("task", "approved", 1)
                gh.assert_not_called()

    def test_wrong_api_or_permission_stops_before_git_transfer(self):
        for replies in (["other"], ["Ramung55", "false"]):
            with patch.object(delivery, "check_origin"), patch.object(delivery, "command", side_effect=replies):
                with self.assertRaises(RuntimeError):
                    delivery.verify_product(Path.cwd())

    def test_scoped_network_and_commit_identity(self):
        with patch.object(delivery.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b""
            with patch.object(delivery, "check_origin"):
                for op in ("ls-remote", "fetch", "push"):
                    delivery.command(Path.cwd(), "git", op, "origin", "main")
                    args = run.call_args.args[0]
                    env = run.call_args.kwargs["env"]
                    self.assertIn(delivery.PRODUCT_URL, args)
                    self.assertNotIn("origin", args)
                    self.assertNotIn(env["GIT_PRODUCT_AUTH"], str(args))
                    self.assertNotIn("GH_TOKEN", env)
                    self.assertNotIn("EB_TELEGRAM_TOKEN", env)
            delivery.command(Path.cwd(), "git", "commit", "-m", "fixture")
            env = run.call_args.kwargs["env"]
            self.assertNotIn("GIT_PRODUCT_AUTH", env)
            self.assertNotIn("GH_TOKEN", env)
            self.assertEqual(env["GIT_AUTHOR_EMAIL"], delivery.PRODUCT_EMAIL)
            self.assertEqual(env["GIT_COMMITTER_NAME"], "Ramung55")


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, EB_AGENT_LOGIN=LOGIN, EB_AGENT_IDENT=IDENT,
                                     EB_REPOSITORY="example-team/demo.agent"))
        self.origin = "git@github.com:example-team/demo.agent.git"

    def test_uses_selected_fork_for_api(self):
        item = delivery.Delivery(self.root, 123)
        with patch.object(delivery, "command", side_effect=[self.origin, self.origin, "{}"]) as command:
            item._api("issues/123")
            self.assertIn("repos/example-team/demo.agent/issues/123", command.call_args.args)

    def test_invalid_repository_cannot_be_selected(self):
        for value in ("", "../demo", "a/b#extra", "a/b/c", "a/..", "a/evil?extra"):
            with self.subTest(value=value), patch.dict(os.environ, EB_REPOSITORY=value):
                with self.assertRaisesRegex(RuntimeError, "EB_REPOSITORY"):
                    delivery.Delivery(self.root, 123)

    def test_selected_fork_requires_both_origins(self):
        item = delivery.Delivery(self.root, 123)
        good = [self.origin, self.origin, f"Hi {LOGIN}! You've successfully authenticated,",
                IDENT + " 0 +0000", IDENT + " 0 +0000"]
        with patch.object(delivery, "command", side_effect=good):
            item._identity(self.root)
        for i in (0, 1):
            wrong = good.copy()
            wrong[i] = delivery.REMOTE
            with patch.object(delivery, "command", side_effect=wrong), self.assertRaisesRegex(RuntimeError, "origin"):
                item._identity(self.root)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, EB_AGENT_LOGIN=LOGIN, EB_AGENT_IDENT=IDENT, EB_REPOSITORY=delivery.REPO))
        self.item = delivery.Delivery(self.root, 401)
        self.issue = dict(number=401, state="open", labels=[dict(name="ai-agent")],
                          user=dict(login=LOGIN), title="Agent task",
                          body="## Description\nOne change\n## Acceptance criteria\n- [ ] Check")
        self.mock = self.enterContext(patch.object(delivery, "command"))
        self.mock.return_value = LOGIN
        self.api = self.enterContext(patch.object(self.item, "_api", return_value=self.issue))

    def test_missing_or_malformed_identity_blocks_all_lookups(self):
        for key, value in (("EB_AGENT_LOGIN", ""), ("EB_AGENT_IDENT", ""),
                           ("EB_AGENT_LOGIN", "bad login"), ("EB_AGENT_IDENT", "partial")):
            with self.subTest(key=key, value=value), patch.dict(os.environ, {key: value}):
                with self.assertRaisesRegex(RuntimeError, key):
                    self.item.read_issue()
                self.mock.assert_not_called()

    def test_issue_gate(self):
        self.assertEqual(self.item.read_issue()["labels"], ["ai-agent"])
        for change in (dict(labels=[]), dict(state="closed"), dict(pull_request={}),
                       dict(user=dict(login="other")), dict(number=402), dict(body="text")):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                self.api.return_value = self.issue | change
                self.item.read_issue()
        self.mock.return_value = "another-account"
        with self.assertRaisesRegex(RuntimeError, "login"):
            self.item.read_issue()

    def test_wrong_identity_fails_before_fetch(self):
        for index in range(5):
            replies = [delivery.REMOTE] * 2 + [
                f"Hi {LOGIN}! You've successfully authenticated,", IDENT + " 0 +0000",
                IDENT + " 0 +0000"]
            replies[index] = "other"
            self.mock.side_effect = [LOGIN, *replies]
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                self.item.prepare()

    def test_existing_branch(self):
        with patch.object(self.item, "_identity"), self.assertRaisesRegex(RuntimeError, "existing"):
            self.mock.side_effect = [LOGIN, "issue-401/different"]
            self.item.prepare()

    def test_recheck_denies_drift(self):
        sha = "a" * 40
        pr = dict(head=dict(sha=sha, repo=dict(full_name=delivery.REPO), ref=self.item.branch),
                  base=dict(ref="main"), state="open")
        url = f"https://github.com/{delivery.REPO}/pull/123"
        with patch.object(self.item, "_preview", return_value="verified"):
            self.api.side_effect = [self.issue, pr, {"object": {"sha": sha}}]
            self.assertEqual(self.item.recheck(url, sha), "verified")
            self.api.side_effect = [self.issue, pr, {"object": {"sha": "b" * 40}}]
            with self.assertRaisesRegex(RuntimeError, "no longer matches"):
                self.item.recheck(url, sha)
            with self.assertRaisesRegex(RuntimeError, "Invalid"):
                self.item.recheck("https://example.invalid/pull/123", sha)

    @patch.dict(os.environ, EB_DEV_URL="https://dev.earsburning.app")
    def test_preview_requires_deployment_evidence(self):
        url = os.environ["EB_DEV_URL"]
        deployment = dict(sha="abcd", environment="dev", id=4)
        status = dict(state="success", environment_url=url)
        for row, outcome, expected in [
            (deployment, status, url), (deployment | dict(sha="old"), status, ""),
            (deployment, status | dict(state="pending"), ""),
            (deployment, status | dict(environment_url="https://elsewhere.invalid"), "")
        ]:
            self.api.side_effect = [[row], [outcome]]
            self.assertEqual(self.item._preview("abcd"), expected)


class LocalGitTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, EB_REPOSITORY=delivery.REPO))
        self.item = delivery.Delivery(root, 401)
        self.file = root / "example.txt"
        self.git = lambda *args: delivery.command(root, "git", *args)
        self.git("init", "-b", "main")
        self.git("remote", "add", "origin", delivery.REMOTE)
        self.git("config", "user.name", "Offline Tester")
        self.git("config", "user.email", "offline@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.hooksPath", str(root / "disabled-hooks"))
        self.file.write_bytes(b"before\n")
        self.git("add", "example.txt")
        self.git("commit", "-m", "fixture")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.pushes = []
        self.posts = []
        self.scan_ok = True
        self.enterContext(patch.dict(os.environ, EB_DEV_URL="", EB_CI_SECONDS="0"))
        self.enterContext(patch.object(self.item, "_identity"))
        self.enterContext(patch.object(self.item, "read_issue", return_value={"number": 401}))
        self.enterContext(patch.object(self.item, "_api", side_effect=self.api))
        raw = delivery.command

        def local(cwd, *args, data=None):
            if args[0] == "gitleaks":
                if not self.scan_ok:
                    raise RuntimeError("scan refused")
                self.assertIn(b"after", data)
                return ""
            self.assertEqual(args[0], "git")
            if args[1] in ("ls-remote", "fetch"):
                return ""
            if args[1] == "push":
                self.pushes.append(args[2:])
                return ""
            return raw(cwd, *args, data=data)

        self.enterContext(patch.object(delivery, "command", side_effect=local))
        self.tree = self.item.prepare()
        (self.tree / "example.txt").write_bytes(b"after\r\n")

    def api(self, path, *args, data=None):
        if path.startswith("pulls?"):
            return [[]]
        if path.startswith("commits/"):
            return {"check_runs": []}
        self.assertEqual(path, "pulls")
        self.posts.append(json.loads(data))
        return {"html_url": "https://example.invalid/pr/1", "base": {"ref": "main"},
                "user": {"login": os.environ.get("EB_AGENT_LOGIN")},
                "head": {"sha": self.git("-C", str(self.tree), "rev-parse", "HEAD")}}

    def test_product_commit_uses_verified_identity_without_config_changes(self):
        ident = f"Ramung55 <{delivery.PRODUCT_EMAIL}>"
        with patch.dict(os.environ, EB_GIT_TRANSPORT="product-https", GH_TOKEN="fixture",
                        EB_AGENT_LOGIN="Ramung55", EB_AGENT_IDENT=ident):
            result = self.item.publish("Offline check", self.item.snapshot())
        self.assertEqual(self.pushes, [("origin", f"{result['sha']}:refs/heads/{self.item.branch}")])
        self.assertEqual(self.git("show", "-s", "--format=%an <%ae>%n%cn <%ce>", result["sha"]),
                         f"{ident}\n{ident}")
        self.assertEqual(self.git("config", "user.email"), "offline@example.invalid")

    def test_task_copy_holds_candidate_and_returns_only_its_changes(self):
        (self.tree / "new.txt").write_bytes(b"candidate\n")
        with self.item.isolate() as copy:
            self.assertNotEqual(copy, self.tree)
            self.assertEqual((copy / "example.txt").read_bytes(), b"after\r\n")
            before = self.item.changes(copy)
            (copy / "task.txt").write_bytes(b"task\n")
            (copy / "example.txt").unlink()
            from .tasks import delta
            own = delta(before, self.item.changes(copy))
        self.assertFalse(copy.exists())
        self.assertEqual(own, {"task.txt": b"task\n", "example.txt": None})
        self.assertFalse((self.tree / "task.txt").exists())
        self.item.apply(own)
        self.assertEqual((self.tree / "task.txt").read_bytes(), b"task\n")
        self.assertFalse((self.tree / "example.txt").exists())
        self.assertEqual((self.tree / "new.txt").read_bytes(), b"candidate\n")
        with self.assertRaises(RuntimeError):
            self.item.apply({"scripts/x.py": b"x"})

    def test_task_restoring_base_contents_keeps_the_file(self):
        from .tasks import delta
        with self.item.isolate() as copy:
            before = self.item.changes(copy)
            (copy / "example.txt").write_bytes(b"before\n")
            own = delta(before, self.item.changes(copy), lambda name: self.item.read(copy, name))
        self.assertEqual(own, {"example.txt": b"before\n"})
        self.item.apply(own)
        self.assertEqual((self.tree / "example.txt").read_bytes(), b"before\n")

    def test_isolation_resume_and_partial_pr(self):
        self.assertEqual(self.item.prepare(), self.tree)
        (self.tree / "new.txt").write_bytes(b"created\n")
        artifacts = {"docs/specs/features/issue-401/spec.md": b"Approved scope\n"}
        self.item.apply(artifacts)
        self.item.verify_artifacts(artifacts)
        snapshot = self.item.snapshot()
        result = self.item.publish("Verified tests", snapshot)
        self.assertEqual(result["dev_url"], "")
        self.assertEqual(result["ci"], [])
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.posts[0]["body"].splitlines()[0], "Refs #401")
        self.assertIn("## Spec diff", self.posts[0]["body"])
        self.assertIn("docs/specs/features/issue-401/", self.posts[0]["body"])
        self.assertEqual(self.git("show", self.item.branch + ":docs/specs/features/issue-401/spec.md"),
                         "Approved scope")
        self.assertEqual(self.posts[0]["base"], "main")
        self.assertEqual(self.posts[0]["head"], "issue-401/agent-delivery")
        self.assertEqual(len(self.pushes), 1)
        self.assertEqual(self.pushes[0][0], "origin")
        self.assertTrue(self.pushes[0][1].endswith(":refs/heads/issue-401/agent-delivery"))
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.file.read_bytes(), b"before\n")
        self.assertEqual(self.git("show", self.item.branch + ":new.txt"), "created")
        with self.assertRaises(RuntimeError):
            self.item.publish("second attempt", snapshot)
        self.assertEqual(len(self.posts), 1)

    def test_changes_during_review_and_scan_fail_closed(self):
        snapshot = self.item.snapshot()
        (self.tree / "unexpected").write_bytes(b"other change\n")
        with self.assertRaisesRegex(RuntimeError, "Review"):
            self.item.publish("test summary", snapshot)
        self.scan_ok = False
        with self.assertRaisesRegex(RuntimeError, "scan refused"):
            self.item.publish("summary", self.item.snapshot())
        self.assertEqual(self.git("-C", str(self.tree), "diff", "--cached", "--name-only"), "")
        self.assertFalse(self.pushes)

    def test_block_changes_to_existing_checks_and_project_policy(self):
        self.git("-C", str(self.tree), "mv", "example.txt", "test_original.py")
        self.git("-C", str(self.tree), "commit", "-m", "trusted test fixture")
        marker = json.loads(self.item.marker.read_text(encoding="utf8"))
        marker["base"] = self.git("-C", str(self.tree), "rev-parse", "HEAD")
        self.item.marker.write_text(json.dumps(marker), encoding="utf8")
        test = self.tree / "test_original.py"
        test.write_text("weakened", encoding="utf8")
        with self.assertRaisesRegex(RuntimeError, "verification"):
            self.item.snapshot()
        test.write_bytes(b"before\n")
        (self.tree / ".github").mkdir()
        (self.tree / ".github" / "policy.md").write_text("changed", encoding="utf8")
        with self.assertRaisesRegex(RuntimeError, "verification"):
            self.item.snapshot()

    def test_refuse_changes_to_project_automation(self):
        for name in (".bb/roles.json", "scripts/setup-skills.py", "scripts/project_mcp.py",
                     ".mcp.json", ".codex/config.toml", "orchestrator/bb.py"):
            with self.subTest(name=name):
                path = self.tree / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("unreviewed")
                try:
                    with self.assertRaisesRegex(RuntimeError, "verification"):
                        self.item.snapshot()
                finally:
                    path.unlink()

    def test_refuse_sensitive_filename(self):
        (self.tree / ".env.production").write_bytes(b"fixture\n")
        with self.assertRaisesRegex(RuntimeError, "private"):
            self.item.snapshot()
        self.assertFalse(self.pushes)
