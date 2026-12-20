import unittest
from unittest.mock import patch

from infra.standing import deploy as d

SHA = "1" * 40


class Gates(unittest.TestCase):
    def setUp(self):
        self.rows = {
            "pulls/1": dict(state="open", draft=False, base=dict(ref="main"),
                            head=dict(repo=dict(full_name=d.REPO), sha=SHA, ref="issue-2/test")),
            "git/ref/heads/issue-2/test": {"object": dict(sha=SHA)},
            f"commits/{SHA}/statuses?per_page=100": [dict(context=d.QA, creator=dict(login="dystrophyless"),
                                                          state="success")],
            f"commits/{SHA}/check-runs?per_page=100": dict(total_count=2, check_runs=[
                dict(name=name, id=i, app=dict(slug="github-actions"), conclusion="success")
                for i, name in enumerate(["verify", "Issue workflow"])]),
        }
        for i, workflow in enumerate([457251451, 452468777]):
            self.rows[f"actions/jobs/{i}"] = dict(run_id=i)
            self.rows[f"actions/runs/{i}"] = dict(workflow_id=workflow, head_sha=SHA,
                                                 event="pull_request", conclusion="success")
        self.enterContext(patch.object(d, "api", side_effect=self.rows.__getitem__))

    def test_approved(self):
        d.check(1, SHA)

    def test_only_optional_security_workflow_checks_may_be_skipped(self):
        checks = self.rows[f"commits/{SHA}/check-runs?per_page=100"]
        job = dict(name="Terraform validate (pilot)", id=2, app=dict(slug="github-actions"), conclusion="skipped")
        checks["check_runs"].append(job)
        checks["total_count"] += 1
        self.rows["actions/jobs/2"] = dict(run_id=2)
        run = dict(path=".github/workflows/security.yml@refs/pull/1/merge", head_sha=SHA,
                   event="pull_request", conclusion="success")
        self.rows["actions/runs/2"] = run
        d.check(1, SHA)

        for row, key, value in [
            (job, "name", "Gitleaks"),
            (job, "conclusion", "failure"),
            (run, "path", ".github/workflows/other.yml"),
            (run, "conclusion", "failure"),
        ]:
            with patch.dict(row, {key: value}), self.assertRaises(ValueError):
                d.check(1, SHA)

    def test_untrusted(self):
        for row, key, value in [
            (self.rows["pulls/1"]["head"]["repo"], "full_name", "fork"),
            (self.rows["git/ref/heads/issue-2/test"]["object"], "sha", "2" * 40),
            (self.rows["actions/runs/0"], "workflow_id", 0),
            (self.rows["actions/runs/1"], "conclusion", "failure"),
            (self.rows[f"commits/{SHA}/statuses?per_page=100"][0]["creator"], "login", "other"),
        ]:
            with patch.dict(row, {key: value}), self.assertRaises(ValueError):
                d.check(1, SHA)


class Recovery(unittest.TestCase):
    def test_failure(self):
        for broken in [False, True]:
            with (patch.object(d, "check"), patch.object(d, "build"), patch.object(d, "previous", return_value=({}, 0)),
                  patch.object(d, "api", return_value={"id": 4}), patch.object(d, "status") as status,
                  patch.object(d, "run", side_effect=RuntimeError),
                  patch.object(d, "rollout", side_effect=RuntimeError if broken else None) as revert,
                  self.assertRaises(RuntimeError)):
                d.deploy(1, SHA, "example")
            revert.assert_called_once_with(0)
            self.assertEqual(status.call_args.args[:2], (4, "failure"))
            self.assertEqual("Rollback failed" in status.call_args.args[-1], broken)

    def test_wrong_web_digest(self):
        task = dict(lastStatus="RUNNING", containers=[dict(name="web", imageDigest="old"),
                                                     dict(name="proxy", imageDigest="new")])
        with patch.object(d, "aws", side_effect=[dict(taskArns=["one"]), dict(tasks=[task])]):
            with self.assertRaisesRegex(RuntimeError, "digest mismatch"):
                d.verify_running(dict(web="new", proxy="new"))

    def test_failed_initial_releases_stay_stopped(self):
        with (patch.object(d, "check"), patch.object(d, "build"),
              patch.object(d, "api", return_value={"id": 4}), patch.object(d, "status"),
              patch.object(d, "run", side_effect=RuntimeError),
              patch.object(d, "aws", side_effect=[{"Parameter": {"Value": "{}"}},
                                                 {"services": [{"desiredCount": 0}]}] * 2),
              patch.object(d, "rollout") as revert):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    d.deploy(1, SHA, "example")
                revert.assert_called_with(0)
            self.assertEqual(revert.call_count, 2)


class Plan(unittest.TestCase):
    def test_bind_commit_and_changes(self):
        from infra.standing.plan import review

        change = dict(actions=["create"], after={"key": "one"})
        plan = dict(resource_changes=[dict(mode="managed", address="service.dev", change=change)])
        with patch("builtins.print"):
            digest = review(plan, SHA, "")
            self.assertEqual(review(plan, SHA, digest), digest)
            with self.assertRaises(ValueError):
                review(plan, "2" * 40, digest)
            change["after"]["key"] = "two"
            with self.assertRaises(ValueError):
                review(plan, SHA, digest)
            change["actions"] = ["update"]
            with self.assertRaises(ValueError):
                review(plan, SHA, "")


class Queue(unittest.TestCase):
    def test_only_approved_releases_join_the_shared_queue(self):
        workflows = d.ROOT.parents[1] / ".github/workflows"
        gate, release = (workflows / "standing-dev.yml").read_text().split("  deploy:\n")
        self.assertNotIn("concurrency:", gate)
        self.assertNotIn("id-token: write", gate)
        self.assertIn("needs: eligible", release)
        self.assertIn("if: needs.eligible.outputs.approved == 'true'", release)
        for job in [release, (workflows / "provision-dev.yml").read_text()]:
            self.assertIn("group: standing-dev", job)
            self.assertIn("cancel-in-progress: false", job)
            self.assertNotIn("cancel-in-progress: true", job)

        self.assertIn("enqueue(sha)", gate)
        self.assertIn("--drain", release)

    def test_replacement_runner_drains_earlier_pending_releases(self):
        rows = [dict(id=1, sha=SHA), dict(id=2, sha="2" * 40)]
        with (patch.object(d, "pending", return_value=rows),
              patch.object(d, "api", return_value=[dict(state="open", number=r["id"],
                                                        head=dict(sha=r["sha"])) for r in rows]),
              patch.object(d, "deploy") as publish):
            d.drain("registry")
        self.assertEqual([call.args[1] for call in publish.call_args_list], [SHA, "2" * 40])
from infra.standing.test_build_sources import BuildSources  # noqa: E402,F401
