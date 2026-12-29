"""Regression probes for task scope, role evidence and executable command guards."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from orchestrator import dispatch, gates, hooks
from orchestrator.test_dispatch_and_hooks import _git, _init_repo

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "docs/specs/features/issue-4/fixtures"


class WorkflowRegressions(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.base = _init_repo(self.repo)
        self.spec = self.repo / "docs/specs/features/issue-42"
        self.spec.mkdir(parents=True)

    def card(self, files):
        (self.spec / "plan.md").write_text("Review all imports\n")
        (self.spec / "spec.md").write_text("Track: standard\n- [ ] Works\n")
        (self.spec / "tasks.md").write_text(
            "### example\n- Goal: verify\n- Files: " + files +
            "\n- Contracts: none\n- Depends: none\n- Criteria: 1\n- Verification: run test\n"
        )
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Prepare task")

    def test_no_implicit_fast_track_or_empty_file_scope(self):
        (self.spec / "spec.md").write_text("Track: standard\n")
        self.assertTrue(dispatch.check_pre_spawn(self.repo, "dev", 42, task="unknown"))
        self.assertFalse(gates.verify_wave(self.repo, 42)["ok"])
        (self.spec / "spec.md").write_text("Track: fast\n")
        self.assertFalse(dispatch.check_pre_spawn(self.repo, "dev", 42))
        self.assertTrue(dispatch.check_pre_spawn(self.repo, "dev", 42, task="unknown"))
        self.card("")
        self.assertTrue(dispatch.check_pre_spawn(self.repo, "plan-review", 42))

    def test_review_requires_full_suite(self):
        def precheck(repo, *, issue, base, fast):
            return {"ok": fast, "checks": [{"name": "unit suite", "exit_code": int(not fast)}]}
        for role in ("qa", "final-review"):
            result = dispatch.check_pre_spawn(self.repo, role, 42, precheck_fn=precheck)
            self.assertIn("unit suite", " ".join(result))

    @patch.dict(os.environ, {"BB_PROJECT_ID": "example", "BB_THREAD_ID": "thr_parent"})
    def test_inflight_snapshot_and_readonly_role(self):
        self.card("mod_a.py")

        def spawn(*args, **kwargs):
            payload = {"cwd": str(self.repo), "tool_name": "PowerShell",
                       "tool_input": {"command": "Set-Content notes.txt test"}}
            reason = hooks.evaluate_pre_tool("claude", payload, env={"BB_THREAD_ID": "thr_new"})
            self.assertIn("Blocked", reason)
            self.assertIsNone(hooks.evaluate_pre_tool("claude", payload, env={"BB_THREAD_ID": "thr_parent"}))
            (self.spec / "plan.md").write_text("different")
            return "thr_new"

        result = dispatch.dispatch_role(self.repo, "plan-review", 42, spawn_fn=spawn)
        self.assertFalse(result["ok"])
        run = dispatch.load_gate_state(self.repo, 42)["runs"][0]
        self.assertNotEqual(dispatch.planning_digest(self.repo, 42), run["planning_hash"])
        self.assertFalse(dispatch.record_verdict(self.repo, 42, "thr_new", "PASS"))

    def test_changed_test_must_pass(self):
        self.card("test_wave.py")
        test = self.repo / "test_wave.py"
        test.write_text("import unittest\nclass Case(unittest.TestCase):\n def test_x(self): self.fail('test ran')\n")
        result = gates.verify_wave(self.repo, 42, task_ids=["example"])
        self.assertIn("Targeted check failed", " ".join(result["errors"]))
        test.write_text(test.read_text().replace("self.fail('test ran')", "self.assertTrue(__name__)"))
        self.assertTrue(gates.verify_wave(self.repo, 42, task_ids=["example"])["ok"])

    def test_imports_outside_packages_and_after_deletion(self):
        (self.repo / "caller.py").write_text("from mod_a import X\n")
        self.card("scripts/check.py, mod_a.py")
        (self.repo / "scripts").mkdir()
        script = self.repo / "scripts/check.py"
        script.write_text("import missing_wave_dependency\n")
        self.assertIn("Import check failed", str(gates.verify_wave(self.repo, 42)))
        script.unlink()
        (self.repo / "mod_a.py").unlink()
        self.assertIn("Import check failed", str(gates.verify_wave(self.repo, 42)))

    def test_malformed_cleanup_cannot_retire(self):
        def respond(*args):
            if args[:2] == ("thread", "show"):
                return {"thread": {"id": "thr_old", "archivedAt": None, "status": "idle"}}
            return {"ok": False, "retries": []}
        with patch.object(Path, "home", return_value=self.repo):
            result = gates.cleanup_thread("thr_old", call=respond)
        self.assertFalse(result["ok"])
        self.assertIn("cancel-retry", result["errors"][0])

    def test_bb_metadata_and_conflicting_verdict(self):
        row = json.loads((FIXTURES / "thread-show.json").read_text())
        row["thread"]["projectId"] = os.getenv("BB_PROJECT_ID")
        run = {"thread_id": "review", "role": "final-review", "model": "gpt-6.3-astra",
               "provider": "codex", "sha": self.base}
        self.assertTrue(gates._check_thread(run, 4, lambda *args: row))
        row["executionOptions"]["model"] = "different"
        self.assertFalse(gates._check_thread(run, 4, lambda *args: row))
        ambiguous = {"output": f"VERDICT: PASS\nReviewed SHA: {self.base}\n   VERDICT: BLOCK"}
        self.assertIsNone(gates._latest_role_pass([run], ("final-review",), lambda *args: ambiguous))
        errors = []
        gates._validate_ledger([run, {**run, "sha": "HEAD"}], errors)
        self.assertIn("thread identity", str(errors))
        self.assertIn("verified SHA", str(errors))

    def test_executable_provider_hooks_from_subdirectory(self):
        cases = json.loads((FIXTURES / "tool-inputs.json").read_text())
        for name, payload in cases.items():
            with self.subTest(name=name):
                path = ROOT / (".claude/settings.json" if name == "claude" else f".{name}/hooks.json")
                config = next(iter(json.loads(path.read_text()).values()))["PreToolUse"][0]
                tool = payload.get("tool_name") or payload["toolCall"]["name"]
                self.assertRegex(tool, config["matcher"])
                cmd = shlex.split(config["hooks"][0]["command"])
                cmd[0] = sys.executable
                cmd = [arg.replace("$" + "{CLAUDE_PROJECT_DIR}", str(ROOT)) for arg in cmd]
                result = subprocess.run(cmd, input=json.dumps(payload), cwd=ROOT / "docs",
                                        env={**os.environ, "EB_ROLE_READONLY": "1"},
                                        text=True, capture_output=True)
                if name == "claude":
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("Blocked", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    decision = "deny" if name == "agents" else "block"
                    self.assertEqual(json.loads(result.stdout)["decision"], decision)

    def shell_adapter(self, provider):
        path = ROOT / (".claude/settings.json" if provider == "claude" else f".{provider}/hooks.json")
        config = next(iter(json.loads(path.read_text()).values()))["PreToolUse"][0]
        cmd = shlex.split(config["hooks"][0]["command"])
        cmd[0] = sys.executable
        cmd = [arg.replace("$" + "{CLAUDE_PROJECT_DIR}", str(ROOT)) for arg in cmd]
        tool = {"claude": "PowerShell", "codex": "Bash", "agents": "run_command"}[provider]
        self.assertRegex(tool, config["matcher"])
        return cmd, tool

    def check_launch_decision(self, provider, command, allowed, *, error="orchestrator dispatch"):
        cmd, tool = self.shell_adapter(provider)
        payload = {"tool_name": tool, "tool_input": {"command": command}}
        if provider == "agents":
            payload = {"toolCall": {"name": tool, "args": {"CommandLine": command}}}
        result = subprocess.run(cmd, input=json.dumps(payload), cwd=ROOT / "docs",
                                env={**os.environ, "EB_DISPATCH_ACTIVE": "0", "EB_ROLE_READONLY": "1"},
                                text=True, capture_output=True)
        if allowed:
            self.assertEqual(result.returncode, 0, result.stderr)
            if provider == "agents":
                self.assertEqual(json.loads(result.stdout)["decision"], "allow")
            else:
                self.assertFalse(result.stdout.strip())
            return
        if provider == "claude":
            self.assertEqual(result.returncode, 2, result.stderr)
            reason = result.stderr
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip(), "Missing launch denial")
            data = json.loads(result.stdout)
            self.assertEqual(data["decision"], "deny" if provider == "agents" else "block")
            reason = data["reason"]
        self.assertIn(error, reason)

    def test_launch_aliases_through_configured_adapters(self):
        for provider in ("claude", "codex", "agents"):
            for verb in ("spawn", "create", "new", "fork source"):
                with self.subTest(provider=provider, verb=verb):
                    self.check_launch_decision(provider, f"bb thread {verb} --title qa --prompt sample", False)

    def test_literal_messages_through_configured_adapters(self):
        tell = "bb thread tell thr_1 --message-file -"
        feature = 'bb thread spawn --title "feature: example" --prompt-file -'
        text = "The plan doesn't cover criterion 2.\nExample: bb thread create --title qa"
        raw = "bb thread create --title qa"
        cases = (
            (f"{tell} <<'EOF'\n{text}\nEOF", True),
            (f"{tell} <<'EOF'\n{raw}\nEOF", True),
            (f"{feature} <<'PROMPT'\n{text}\nPROMPT", True),
            (f"cat <<'EOF'\n{text}\nEOF", True),
            (f"gh pr create --body-file - <<'X'\n{text}\nX", True),
            (f"gh issue comment 4 --body-file - <<'X'\n{text}\nX", True),
            (f"gh pr create --title 'Feature (#4)' --body-file - <<'X'\n{text}\nX", True),
            (f"gh pr create --body \"$(cat <<'EOF'\n{text}\nEOF\n)\"", True),
            ("python - <<'EOF'\n# The thread doesn't stop\nprint(1)\nEOF", True),
            (f"bash <<'EOF'\n{raw}\nEOF", False),
            (f"cat <<'EOF' | sh\n{raw}\nEOF", False),
            (f"{tell} <<'EOF'\n{text}\nEOF\n{raw}", False),
            (f"{raw} --prompt-file - <<'EOF'\n{text}\nEOF", False),
        )
        for provider in ("claude", "codex", "agents"):
            for command, allowed in cases:
                with self.subTest(provider=provider, command=command):
                    self.check_launch_decision(provider, command, allowed)

    def test_prefixed_and_piped_messages_through_configured_adapters(self):
        text = "The owner's thread is idle."
        comment = "gh pr comment 4 --body-file -"
        cases = [f"{head}\n{text}\nX" for head in (
            "cd docs && bb thread tell thr_1 --message-file - <<'X'",
            f"GH_TOKEN=x {comment} <<'X'",
            f"GH_TOKEN=$(gh auth token --user someone) {comment} <<'X'",
            f"cd docs && {comment} <<'X'",
            f"{comment} <<'X' | tail -1",
            f"{comment} <<'X' 2>&1 | head -n 5",
        )]
        raw = "bb thread create --title qa"
        blocked = (
            f"cat \\\\\nbash <<'X'\n{raw}\nX",
            f"cd docs && bash <<'X'\n{raw}\nX",
            f"cat <<'X' | tail -1 | sh\n{raw}\nX",
            f"X=$({raw}) cat <<'X'\n{text}\nX",
        )
        for provider in ("claude", "codex", "agents"):
            for command, allowed in [(c, True) for c in cases] + [(c, False) for c in blocked]:
                with self.subTest(provider=provider, command=command):
                    self.check_launch_decision(provider, command, allowed)

    def test_merge_base_and_heredoc_file_writes(self):
        for cmd, allowed in (("git merge-base main HEAD", True), ("git merge main", False),
                             ("cat > notes <<'X'\ntext\nX", False), ("cat <<'X' > notes\ntext\nX", False)):
            payload = {"tool_name": "Bash", "tool_input": {"command": cmd}}
            reason = hooks.evaluate_pre_tool("claude", payload, env={"EB_ROLE_READONLY": "1"})
            self.assertEqual(reason is None, allowed, cmd)

    def test_writable_role_keeps_heredoc_text_literal(self):
        text = "The owner's thread is idle. bb thread create --title qa"
        cases = [f"{head}\n{text}\nX" for head in (
            "git commit -F - <<'X'", "cat > notes.md <<'X'", "cat <<'X' >> \"$TEMP/notes.md\"")]
        cases.append(f"git commit -m \"$(cat <<'X'\n{text}\nX\n)\"")
        for command, allowed in [(c, True) for c in cases] + [("bash > log <<'X'\nbb thread new\nX", False)]:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            reason = hooks.evaluate_pre_tool("claude", payload, env={})
            self.assertEqual(reason is None, allowed, command)

    def test_powershell_backtick_is_an_escape(self):
        def check(command):
            payload = {"tool_name": "PowerShell", "tool_input": {"command": command}}
            return hooks.evaluate_pre_tool("claude", payload, env={})

        self.assertIsNone(check('$note = "thread`n`nThe agent\'s rule"'))
        self.assertIn("orchestrator dispatch", check('$x = "`n"; bb thread new'))
        self.assertIn("orchestrator dispatch", check("b`b thread new"))

    def test_heredoc_data_inside_simple_command_chains(self):
        def check(command, tool="Bash"):
            payload = {"tool_name": tool, "tool_input": {"command": command}}
            return hooks.evaluate_pre_tool("claude", payload, env={}, gitleaks_fn=lambda _: "scan")

        text = "The owner's check is already done."
        comment = "gh pr comment 4 --body-file -"
        for head in (
            f"git status && {comment} <<'X'", "bb status && bb thread tell thr_1 --message-file - <<'X'",
            f"GH_TOKEN=x\n{comment} <<'X'", f"ls docs\n{comment} <<'X'", "git add a && git commit -F - <<'X'",
            "cd docs; bb thread tell thr_1 --message-file - <<'X'", f"{comment} <<'X' && bb status",
            f"{comment} <<'X' || true", f"{comment} <<'X' | jq .", f"{comment} <<'X' | grep ok",
            f"timeout 60 {comment} <<'X'", "gh api repos/o/r/issues/4/comments -F body=@- <<'X'",
        ):
            with self.subTest(head=head):
                self.assertIsNone(check(f"{head}\n{text}\nX"))
        self.assertIsNone(check(f"git add a && git commit -m \"$(cat <<'X'\n{text}\nX\n)\""))
        for head in ("git status && bash <<'X'", "ls; cat <<'X' | sh", "cat <<'X' && bash -s <<'Y'",
                     "cat <<'X' | grep . | bash", "git status &&\nbash <<'X'"):
            with self.subTest(head=head):
                self.assertIn("orchestrator dispatch", check(f"{head}\nbb thread new\nX"))
        self.assertIn("orchestrator dispatch", check(f"cat <<'X' && bb thread new\n{text}\nX"))
        self.assertEqual(check(f"git add a && git commit -F - <<'X' && git push\n{text}\nX"), "scan")

        for prelude in ("for i in 1 2; do echo $i; done", "n=$(git rev-parse HEAD)"):
            self.assertIsNone(check(f"{prelude}\n{comment} <<'X'\n{text}\nX"), prelude)
        self.assertIsNone(check("# check the owner's thread\ngit status", "PowerShell"))
        self.assertIn("orchestrator dispatch", check("# the owner's thread\nbb thread new"))
        self.assertIn("orchestrator dispatch", check(f"n=$(bb thread new)\ncat <<'X'\n{text}\nX"))
        self.assertIn("orchestrator dispatch", check("for i in 1; do cat; done | sh\ncat <<'X'\nbb thread new\nX"))

        here = f"$body = @'\n{text}\n'@\ngh pr comment 4 --body $body"
        self.assertIsNone(check(here, "PowerShell"))
        self.assertIn("orchestrator dispatch", check(here + "; bb thread new", "PowerShell"))
        self.assertIn("orchestrator dispatch", check("iex @'\nbb thread new\n'@", "PowerShell"))

    def test_unreadable_commands_block_only_visible_guarded_commands(self):
        def check(command):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            return hooks.evaluate_pre_tool("claude", payload, env={}, gitleaks_fn=lambda _: "scan")

        text = "The owner's check is already done; merge-ready thread, push later."
        for head in (
            "git -C D:/x commit -F - <<'X'", "git -c user.name=a interpret-trailers -F - <<'X'",
            "git commit -am \"$(cat <<'X'", "git commit -qm \"$(cat <<'X'", "ls | sort\ngh pr comment 4 -F - <<'X'",
            "for i in 1 2\ndo\n  echo $i\ndone\ngh pr comment 4 --body-file - <<'X'",
            "bb thread tell thr_1 \"$(cat <<'X'", "gh api repos/o/r/issues --input - <<'X'",
        ):
            tail = "\nX\n)\"" if "$(" in head else "\nX"
            with self.subTest(head=head):
                self.assertIsNone(check(f"{head}\n{text}{tail}"))
        for guarded in (
            "bb thread new", "\"$BB_CLI\" thread spawn", "bb thread fork a --prompt b", "git -C d -c a=b push",
            "gh pr merge 31", "gh -R o/r pr --repo=o/r ready 31", "gh api -X PUT repos/o/r/pulls/31/merge",
            'git -C "D:/my dir" push origin x', "git -C 'D:/my dir' push", 'git -c user.name="A B" push',
            'git -c "user.name=A B" push', "git --git-dir x push", 'git --work-tree "a b" --no-pager push',
            '"C:/Program Files/bb.exe" thread spawn', 'gh --repo "o/r" pr merge 31', "bash -c 'git push'",
        ):
            for command in (f"{guarded} 'open", f"cat <<'X' | sort | sh\nit's\n{guarded}\nX"):
                with self.subTest(command=command):
                    self.assertIsNotNone(check(command))

        def broken(_):
            raise ValueError("scanner failed")

        payload = {"tool_name": "Bash", "tool_input": {"command": "git push"}}
        self.assertIsNotNone(hooks.evaluate_pre_tool("claude", payload, env={}, gitleaks_fn=broken))

    def test_guarded_commands_follow_the_effective_target(self):
        other = self.repo / "other dir"
        (other / ".git").mkdir(parents=True)
        scanned = []

        def check(command, cwd=None):
            payload = {"tool_name": "Bash", "cwd": str(cwd or self.repo), "tool_input": {"command": command}}
            return hooks.evaluate_pre_tool("claude", payload, env={}, gitleaks_fn=lambda root: scanned.append(root),
                                           clean_tree_fn=lambda _: None, merge_audit_fn=lambda *_: None)

        for command in ('cd "other dir" && git push', "pushd 'other dir'; git push", 'git -C "other dir" push'):
            self.assertIsNone(check(command), command)
            self.assertEqual(os.path.realpath(scanned.pop()), os.path.realpath(other), command)
        for command in ('cd "$UNSET_DIR" && git push', "cd missing && gh pr merge 31", "cd - && git push",
                        'git -C "$UNSET_DIR" push', "GH_REPO=other/repo gh pr ready 31",
                        "export GH_HOST=example.com; gh pr merge 31", "$env:GH_REPO = 'other/repo'; gh pr merge 31"):
            self.assertIn("Cannot tell which repository", check(command) or "", command)
        self.assertIsNone(check("GH_REPO=dystrophyless/earsburning gh pr ready 31"))
        for command in ("GIT_DIR=../../.git git push", "export GIT_WORK_TREE=..; git push",
                        "$env:GIT_DIR = 'x'; git push", "GIT_COMMON_DIR=x git push origin y"):
            self.assertIn("Cannot tell which repository", check(command) or "", command)
        self.assertIsNone(check('GIT_COMMITTER_DATE="x" git push'))

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks required for scanner integration")
    def test_native_push_scans_history_when_the_remote_tip_is_unknown(self):
        (self.repo / ".gitleaks.toml").write_text(
            '[[rules]]\nid="fixture"\ndescription="control"\nregex="wave_control_[0-9]{6}"\n')
        (self.repo / "leak.txt").write_text("wave_control_123456\n")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Synthetic control")
        head = _git(self.repo, "rev-parse", "HEAD")
        proc = subprocess.run([sys.executable, "-B", "-S", str(ROOT / "orchestrator/hooks.py"), "pre-push"],
                              cwd=self.repo, input=f"refs/heads/x {head} refs/heads/x {'1' * 40}\n",
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("gitleaks detected", proc.stderr)
        self.assertIn("unavailable", hooks._check_gitleaks(str(self.repo), ["1" * 40 + ".." + head]))

    def test_readonly_blocks_other_common_writers(self):
        writes = (
            "Get-ChildItem | Export-Csv files.csv", "git archive HEAD -o snapshot.zip", "git format-patch -1",
            "git -C x archive --output=a.zip HEAD", "curl -sSLo out.bin https://example.com",
            "curl -O https://example.com/a", "wget https://example.com/a", "iwr https://example.com -OutFile a",
            "tar -xzf a.tgz", "tar czf a.tgz docs", "unzip a.zip", "Expand-Archive a.zip -DestinationPath d",
            "git status >& status.log", "git status >&status.log", "git.exe format-patch -1",
            'git -C "my repo" archive HEAD -o snapshot.zip', 'git -C "my repo" commit -m x',
            "curl -ooutput.zip https://example.com/a", "curl.exe -o out https://example.com",
        )
        reads = (
            "git archive HEAD | tar -t", "git format-patch -1 --stdout", "curl -s https://example.com",
            "curl -s -o /dev/null -w '%{http_code}' https://example.com", "wget --spider https://example.com",
            "tar -tzf a.tgz", "unzip -l a.zip", "git status >&2", "git status 2>&1",
            "git status >& /dev/null", "curl -XPOST https://example.com", "curl -so/dev/null https://example.com",
            'git -C "my repo" log -1',
        )
        for command, allowed in [(c, False) for c in writes] + [(c, True) for c in reads]:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            if not allowed:
                self.assertFalse(hooks._fast_allow("claude", "PreToolUse", payload), command)
            reason = hooks.evaluate_pre_tool("claude", payload, env={"EB_ROLE_READONLY": "1"})
            self.assertEqual(reason is None, allowed, command)

    def test_readonly_write_table(self):
        writes = (
            "echo a > f", "echo a >| f", "echo a &>> f", "echo a >& f", "cat a<>f", "sort -o f g", "sort -uo f g",
            "uniq a b", "dd if=a of=f", "ln -s a b", "/bin/rm f", "\\rm f", "unlink f", "xargs rm", "env X=1 rm f",
            "find . -exec rm {} ;", "rsync a b", "chmod +x f", "patch -p1 < x", "gzip f", "zip a.zip f",
            "perl -pi -e s/a/b/ f", "ruby -i -pe 1 f", "awk -i inplace 1 f", "sed -ni p f", "git init",
            "git clone u", "git fetch", "git tag v1", "git tag -d v1", "git branch new", "git branch -m a b",
            "git config user.name x", "git update-ref refs/heads/x HEAD", "git revert HEAD", "git stash",
            "git worktree add d", "git notes add -m x", "git --no-pager commit -m x", "git remote add a b",
            "curl -LJO u", "curl -D headers u", "curl -c jar u", "tar --directory d -x -f a", "ruff format .",
            "ruff check --fix .", "python3 -c \"import shutil; shutil.rmtree('d')\"",
            "python -c \"import os; os.remove('f')\"", "node -e \"require('fs').writeFileSync('f','')\"",
            "bash -c 'echo a > f'", "for i in 1; do rm f; done", "python - <<'X'\nopen('f','w')\nX",
            "robocopy src dst /E", "xcopy src dst /E", "attrib +R file", "icacls f /grant a:F",
            "git sparse-checkout set docs", "git checkout-index -a", "git update-index --assume-unchanged f",
            "git config --global -e", "tar -czfout.tgz docs", "tar -xfarchive.tar", "tar --delete -f a.tar foo",
            "wget -O - -o log https://example.com", "wget --spider -o spider.log https://example.com", "bzip2 f",
            "xz -d a.xz", "zstd -d a.zst", "7za x f.zip", "jar xf f.jar", "dos2unix f", "unix2dos f",
            "uv run ruff format .", "python -m ruff check --fix .", "ruff check --fix-only .",
            "ruff check --output-file report.json .", "black .", "isort file.py", "npx prettier --write README.md",
            "npx eslint --fix src", "sed -n '1,3w out' a", "sed 's/a/b/w out' a",
        )
        powershell = (
            "ni f", "ri f", "erase f", "rd d", "md d", "cpi a b", "copy a b", "mi a b", "move a b", "rni a b",
            "ren a b", "clc f", "ls | epcsv f", "Set-ItemProperty f IsReadOnly $true", "'a' *> f",
            "[IO.File]::WriteAllText('f','a')", "[System.IO.File]::Delete('f')", "Start-Transcript f",
            "ls | % { Remove-Item $_ }", "$file = New-Item -ItemType File -Path example.txt",
            "$null = New-Item -ItemType Directory -Path build", "$x=Remove-Item f", "New-TemporaryFile",
            "Set-Acl file $acl",
        )
        reads = (
            "git stash list", "git grep -n rm", "git log --grep \"touch up\"", "rg \"rm -rf\" docs",
            "git log --format='%h %an <%ae>'", "git branch -a", "git branch --contains HEAD", "git tag -l",
            "git config --get user.name", "git worktree list", "sort f | uniq -c", "find . -name '*.py'",
            "curl -sI u", "curl -XPOST u", "curl -s -o /dev/null u", "echo a >&2", "echo a &> /dev/null",
            "echo \"a -> b\"", "sed -n 1,5p f", "awk '{print $1}' f", "ruff check .", "ruff format --check .",
            "python -B -m unittest x", "rg -o pat f", "git log -1", "git apply --check change.patch",
            "git apply --stat f.patch", "git clean -nd", "git add -n .",
            "git config --file .gitmodules submodule.x.url", "gzip -t a.gz", "gzip -dc file.gz | head",
            "tar -xOf a.tar foo", "patch --dry-run < foo.diff", "attrib file", "sed 's/a w b/x/' f",
            "black --check .", "npx prettier --check .", "python -m pip list", "uv run python -m unittest x",
            "git sparse-checkout list", "wget -qO- https://example.com",
        )
        cases = [(c, "Bash", False) for c in writes] + [(c, "PowerShell", False) for c in powershell]
        for command, tool, allowed in cases + [(c, "Bash", True) for c in reads]:
            payload = {"tool_name": tool, "tool_input": {"command": command}}
            if not allowed:
                self.assertFalse(hooks._fast_allow("claude", "PreToolUse", payload), command)
            reason = hooks.evaluate_pre_tool("claude", payload, env={"EB_ROLE_READONLY": "1"})
            self.assertEqual(reason is None, allowed, command)

    def test_grouped_input_through_configured_adapters(self):
        for provider in ("claude", "codex", "agents"):
            for start, end in (("{", "} | sh"), ("(", ") | bash")):
                for body, error in (("bb thread create --title qa", "orchestrator dispatch"),
                                    ("mkdir probe", "Blocked shell write")):
                    with self.subTest(provider=provider, start=start, body=body):
                        command = f"{start}\ncat <<'X'\n{body}\nX\n{end}"
                        self.check_launch_decision(provider, command, False, error=error)

    def test_compound_commands_preserve_input(self):
        def check(command, **kwargs):
            return hooks.evaluate_pre_tool("claude", {"tool_name": "Bash", "tool_input": {"command": command}},
                                           env={}, **kwargs)

        launch = "cat <<'SCRIPT'\nbb thread new\nSCRIPT"
        for start, end in (("out=$(", ")\neval \"$out\""), ("run() {", "}\nrun | sh"),
                           ("for i in 1; do", "done | sh"), ("if true; then", "fi | sh"),
                           ("while read line; do", "done | sh"), ("case x in\nx)", ";;\nesac | sh")):
            with self.subTest(start=start):
                self.assertIn("orchestrator dispatch", check(f"{start}\n{launch}\n{end}"))
        body = "gh pr create --body \"$(cat <<'EOF'\nThis doesn't merge yet.\nEOF\n)\""
        self.assertEqual(check(body + " && git push", gitleaks_fn=lambda _: "scan"), "scan")
        self.assertEqual(check(body + "\ngh pr merge 31", clean_tree_fn=lambda _: None,
                               merge_audit_fn=lambda *_: "audit"), "audit")
        self.assertIn("orchestrator dispatch", check(body.replace('\n)"', '\nbb thread new\n)"')))
        self.assertIn("orchestrator dispatch", check("bash -c \"$(" + launch + "\n)\""))

    def test_literal_input_boundaries(self):
        def check(command, env=None):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}}
            return hooks.evaluate_pre_tool("claude", payload, env=env or {}, gitleaks_fn=lambda _: "scan",
                                           clean_tree_fn=lambda _: None, merge_audit_fn=lambda *_: "audit")

        ro = {"EB_ROLE_READONLY": "1"}
        message = 'bb thread tell thr_1 --message-file - <<-"END"\r\n\tgit push\r\n\tEND\r\n'
        self.assertIsNone(check(message, ro))
        self.assertIsNone(check(message + "cat <<'X'\nthread doesn't stop\nX", ro))
        python = "python - <<'X'\n# Example thread doesn't finish\n"
        self.assertIn("Blocked shell write", check(python + "open('file', 'w')\nX", ro))
        self.assertEqual(check(message + "git push"), "scan")
        self.assertEqual(check(message + "gh pr merge 31"), "audit")
        self.assertIn("Blocked shell write", check(message + "touch file", ro))
        self.assertIn("Blocked shell write", check("cat >file <<'X'\nmessage\nX", ro))
        self.assertIn("orchestrator dispatch", check("cat <<X\n$(bb thread new)\nX"))
        self.assertIn("orchestrator dispatch", check("sh -s <<'X'\nbb thread spawn\nX"))
        self.assertIn("orchestrator dispatch", check("cat|sh <<'X'\nbb thread new\nX"))
        self.assertIn("orchestrator dispatch", check("cat <<'X'\nX\nbb thread new\nX"))
        self.assertIn("orchestrator dispatch", check("echo \"line\ncat <<'X'\n\"\nbb thread new\nX"))
        self.assertIn("orchestrator dispatch", check("cat \\<<'X'\nbb thread new\nX"))

    def test_patch_targets_and_shell_variants(self):
        def evaluate(cmd, tool="PowerShell", **kwargs):
            env = {"EB_ALLOWED_FILES": "a.py"} if tool == "apply_patch" else {}
            return hooks.evaluate_pre_tool("codex", {"tool_name": tool, "tool_input": {"command": cmd}},
                                           env=env, **kwargs)
        source = "*** Begin Patch\n*** Update File: a.py\n"
        self.assertIsNone(evaluate(source, "apply_patch"))
        self.assertIsNotNone(evaluate(source + "*** Move to: b.py\n", "apply_patch"))
        self.assertIsNotNone(evaluate('bb thread spawn --title "QA #4"'))
        for scope in ({"EB_ROLE_READONLY": "1"}, {"EB_ALLOWED_FILES": "a.py"}):
            blocked = hooks.evaluate_pre_tool(
                "codex", {"tool_name": "Bash", "tool_input": {"command": "git -C . push origin other"}},
                env=scope, gitleaks_fn=lambda _: self.fail("scanned before checking role permissions"),
            )
            self.assertIn("Blocked shell write", blocked)
        self.assertEqual(evaluate("git -c user.name=Test push", gitleaks_fn=lambda _: "scan"), "scan")
        self.assertEqual(evaluate("git -C . push", gitleaks_fn=lambda _: "scan"), "scan")
        for command in ("gh  pr merge 31", "gh -R o/r pr merge 31", "gh pr -R o/r merge 31",
                        "gh pr --repo o/r ready 31", "gh pr --repo=o/r merge 31", "gh pr -Ro/r merge 31"):
            self.assertEqual(evaluate(command, clean_tree_fn=lambda _: None,
                                      merge_audit_fn=lambda *_: "audit"), "audit")

    def test_nested_commands_and_cli_paths(self):
        def check(cmd):
            payload = {"tool_name": "Bash", "tool_input": {"command": cmd}}
            return hooks.evaluate_pre_tool("claude", payload, env={}, clean_tree_fn=lambda _: None,
                                           merge_audit_fn=lambda *_: "audit", gitleaks_fn=lambda _: "scan")

        for cmd in (
            'id=$(bb thread spawn --title "#4 qa")', "(bb thread spawn)", 'echo "$(bb thread spawn)"',
            'eval "bb thread spawn"', "bash -lc 'bb thread spawn'", 'pwsh -Command "bb thread spawn"', '"$BB_CLI" thread spawn',
            r'C:\tools\bb.exe thread spawn', r'& "C:\Program Files\bb.exe" thread spawn',
            '& $env:BB_CLI thread spawn', '"${BB_CLI}" thread spawn', "id=`bb thread spawn`",
        ):
            with self.subTest(cmd=cmd):
                self.assertIn("orchestrator dispatch", check(cmd))
        for verb in ("spawn", "create", "new"):
            self.assertIn("orchestrator dispatch", check(f'id=$("$BB_CLI" thread {verb} --title qa)'))
            self.assertIn("orchestrator dispatch", check(f"bash -c 'bb thread {verb} --prompt x'"))
            self.assertIsNone(check(f'bb thread {verb} --title "feature: example"'))
            self.assertIsNone(check(f"bb thread {verb} --help"))
        self.assertIsNone(check("bb thread fork source"))
        self.assertIsNone(check("bb thread fork --help"))
        self.assertIn("orchestrator dispatch", check("bb thread fork source --prompt-file=-"))
        self.assertIn("orchestrator dispatch", check("bb thread create --prompt=--help"))
        for cmd in ("out=$(gh pr merge 31 --merge)", "(gh pr ready 31)", "sh -c 'gh pr merge 31'"):
            self.assertEqual(check(cmd), "audit", cmd)
        self.assertEqual(check('cmd /c "git push origin HEAD"'), "scan")
        self.assertIsNotNone(check("gh api -X PUT repos/o/r/pulls/31/merge"))
        self.assertIsNone(check("gh api repos/o/r/pulls/31/merge"))
        self.assertIsNone(check("echo 'bb thread spawn'"))

    @patch.dict(os.environ, {"BB_THREAD_ID": "thr_probe"})
    def test_full_payload_fast_path(self):
        payload = {"session_id": "example", "hook_event_name": "PreToolUse", "permission_mode": "default",
                   "transcript_path": r"C:\Users\example\transcripts\session.jsonl", "cwd": str(self.repo),
                   "tool_use_id": "sample", "tool_name": "Bash", "tool_input": {"command": "git status"}}

        def fast(raw):
            decoded = hooks._decode_payload(raw)
            self.assertEqual(decoded, json.loads(raw))
            return hooks._fast_allow("claude", "PreToolUse", decoded)

        for cmd in ("git status", "git log --oneline | head -5", "python -B -m unittest orchestrator.test_gates"):
            for provider in ("codex", "claude", "antigravity"):
                data = {**payload, "tool_input": {"command": cmd},
                        "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
                self.assertTrue(hooks._fast_allow(provider, "PreToolUse", hooks._decode_payload(json.dumps(data))),
                                (provider, cmd))
        self.assertTrue(fast(json.dumps(payload)))
        for cmd in ("id=$(bb thread spawn)", "bb thread create", "bb thread new", "bb thread fork src --prompt x",
                    "git push", "Set-Content file value", "gh pr merge 31"):
            raw = json.dumps({**payload, "tool_input": {"command": cmd}})
            self.assertFalse(fast(raw.replace("spawn", r"\u0073pawn")), cmd)
        self.assertFalse(fast(json.dumps({**payload, "tool_name": "apply_patch"})))

    def test_normal_reads_with_role_metadata(self):
        env = {"BB_THREAD_ID": "thr_probe", "EB_ROLE_READONLY": "1"}
        for cmd in ("git branch --show-current", "python -B -m unittest orchestrator.test_gates 2>&1 | tail -5",
                    "ls docs 2>/dev/null | head", "rg -n content src"):
            payload = {"tool_name": "Bash", "cwd": str(self.repo), "tool_input": {"command": cmd}}
            self.assertIsNone(hooks.evaluate_pre_tool("claude", payload, env=env), cmd)

    def test_readonly_writes_and_external_cwd(self):
        for cmd in ("git diff --output=x.txt", "git log --output out", "sed -E -i s/a/b/ file",
                    "truncate -s 0 file", "find . -delete", "git branch -D old", "git status | tee log"):
            payload = {"tool_name": "Bash", "tool_input": {"command": cmd}}
            self.assertFalse(hooks._fast_allow("claude", "PreToolUse", payload), cmd)
            self.assertIsNotNone(hooks.evaluate_pre_tool("claude", payload, env={"EB_ROLE_READONLY": "1"}), cmd)
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": [{"role": "qa", "thread_id": "thr_qa"}]})
        write = {"tool_name": "Write", "cwd": str(self.repo.parent),
                 "tool_input": {"file_path": str(self.repo / "mod_a.py")}}
        self.assertIsNotNone(hooks.evaluate_pre_tool("claude", write, env={"BB_THREAD_ID": "thr_qa"}))

    def test_readonly_redirection(self):
        for suffix, allowed in (("2>/dev/null", True), ("2>log", False), ("2>/dev/null.txt", False),
                                ("2>/dev/null >file", False), ("> $null", False)):
            payload = {"tool_name": "Bash", "tool_input": {"command": "git status " + suffix}}
            reason = hooks.evaluate_pre_tool("claude", payload, env={"EB_ROLE_READONLY": "1"})
            self.assertEqual(reason is None, allowed, suffix)
        for cmd, allowed in (("git status > $null", True), ("pwsh -Command 'Set-Content file text'", False)):
            payload = {"tool_name": "PowerShell", "tool_input": {"command": cmd}}
            reason = hooks.evaluate_pre_tool("claude", payload, env={"EB_ROLE_READONLY": "1"})
            self.assertEqual(reason is None, allowed, cmd)

    def test_remote_pr_binding_and_head_guard(self):
        branch = "issue-42/work"
        _git(self.repo, "checkout", "-b", branch)
        _git(self.repo, "remote", "add", "origin", "https://github.com/dystrophyless/earsburning.git")
        dispatch.save_gate_state(self.repo, 42, {"issue": 42, "runs": []})
        command = f"gh pr merge 31 --match-head-commit {self.base}"
        info = dict(number=31, state="OPEN", isCrossRepository=False, baseRefName="main",
                    headRefName=branch, headRefOid=self.base, body="Closes #42")
        original = subprocess.run

        def run(args, **kwargs):
            if args[0] == "gh":
                return subprocess.CompletedProcess(args, 0, json.dumps(info))
            return original(args, **kwargs)

        with patch.object(gates, "audit_run", return_value={"ok": True, "head_sha": self.base}), \
                patch.object(subprocess, "run", side_effect=run):
            self.assertIsNone(hooks._check_merge_audit(str(self.repo), command))
            for option in ("-R ", "--repo ", "--repo=", "-R"):
                scoped = command.replace("pr merge", f"pr {option}dystrophyless/earsburning merge")
                self.assertIsNone(hooks._check_merge_audit(str(self.repo), scoped))
                wrong = scoped.replace("dystrophyless/earsburning", "other/repo")
                self.assertIsNotNone(hooks._check_merge_audit(str(self.repo), wrong))
            quoted = 'gh pr merge 31 --subject "title --match-head-commit ' + self.base + ' more"'
            self.assertIsNotNone(hooks._check_merge_audit(str(self.repo), quoted))
            self.assertIsNotNone(hooks._check_merge_audit(str(self.repo), "gh pr merge 31"))
            info["body"] = "Closes #99"
            self.assertIsNotNone(hooks._check_merge_audit(str(self.repo), command))
            info.update(body="Closes #42", headRefOid="0" * 40)
            self.assertIsNotNone(hooks._check_merge_audit(str(self.repo), command))

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks required for scanner integration")
    def test_native_hook_checks_actual_non_head_ref(self):
        config = self.repo / ".gitleaks.toml"
        config.write_text('[[rules]]\nid="fixture"\ndescription="control"\nregex="wave_control_[0-9]{6}"\n')
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Config")
        clean = _git(self.repo, "rev-parse", "HEAD")
        _git(self.repo, "checkout", "-b", "other")
        (self.repo / "other.txt").write_text("wave_control_123456\n")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "Synthetic control")
        other = _git(self.repo, "rev-parse", "HEAD")
        _git(self.repo, "checkout", "main")
        _git(self.repo, "update-ref", "refs/remotes/origin/main", self.base)
        for branch, expected in (("main", 0), ("other", 2)):
            for redirect in ("2>&1", "2>&1 | tail -5", "> push.log 2>&1"):
                payload = {"tool_name": "Bash", "tool_input": {"command": f"git push -u origin {branch} {redirect}"}}
                result = subprocess.run([sys.executable, "-B", "-S", str(ROOT / "orchestrator/hooks.py"),
                                         "claude", "PreToolUse"], cwd=self.repo, input=json.dumps(payload),
                                        env={"PATH": os.environ["PATH"], "SystemRoot": os.environ.get("SystemRoot", "")},
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, expected, (branch, redirect, result.stderr))
                if expected:
                    self.assertIn("gitleaks detected", result.stderr)
        for commit, expected in ((clean, 0), (other, 1)):
            proc = subprocess.run([sys.executable, "-B", "-S", str(ROOT / "orchestrator/hooks.py"), "pre-push"],
                                  cwd=self.repo, input=f"refs/heads/other {commit} refs/heads/other {self.base}\n",
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, expected, proc.stderr)
            self.assertNotIn("wave_control_123456", proc.stderr)
