"""Unit tests for restore.py (fake runner, cross-platform)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

import common
import restore

TAG = "a" * 40


class RestoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.config_dir = self.root / "config"
        self.state_dir = self.root / "state"
        self.config_dir.mkdir(parents=True)
        self.state_dir.mkdir(parents=True)
        (self.config_dir / "server.env").write_text(
            "EB_DOMAIN=earsburning.test\n"
            "EB_ACME_EMAIL=ops@earsburning.test\n"
            "EB_IMAGE_REPO=eb\n",
            encoding="utf-8",
        )
        (self.state_dir / "release.env").write_text(
            f"EB_IMAGE_TAG={TAG}\n",
            encoding="utf-8",
        )
        self.dump = self.root / "backup.dump"
        self.dump.write_bytes(b"PGDMP-valid-bytes")
        self.settings = common.Settings(
            repo_dir=self.root / "repo",
            config_dir=self.config_dir,
            state_dir=self.state_dir,
            domain="earsburning.test",
            image_repo="eb",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_no_drop(self, commands: list[tuple[list[str], str]]) -> None:
        for cmd, sql in commands:
            joined = " ".join(cmd) + "\n" + sql
            self.assertNotRegex(joined, re.compile(r"\bDROP\b", re.IGNORECASE))

    def _make_fake_pg(
        self,
        *,
        databases: set[str] | None = None,
        list_rc: int = 0,
        exists_rc: int = 0,
        rename_old_rc: int = 0,
        create_rc: int = 0,
        restore_rc: int = 0,
        migrate_rc: int = 0,
        count_rc: int = 0,
        count_out: str = "7\n",
        promote_rc: int = 0,
        rename_back_rc: int = 0,
        stop_rc: int = 0,
        up_rc: int = 0,
    ):
        dbs = set(databases if databases is not None else {"postgres", "discover"})
        events: list[str] = []
        commands: list[tuple[list[str], str]] = []

        def fake_run(cmd, **kwargs):
            sql = kwargs.get("input", "") or ""
            commands.append((list(cmd), sql))

            if "pg_restore" in cmd and "--list" in cmd:
                events.append("list")
                self.assertEqual(kwargs["stdin"].read(), b"PGDMP-valid-bytes")
                return subprocess.CompletedProcess(cmd, list_rc, stderr=b"")

            if cmd[-2:] == ["stop", "app"]:
                events.append("stop")
                return subprocess.CompletedProcess(cmd, stop_rc, stderr=b"")

            if cmd[-3:] == ["up", "-d", "app"]:
                events.append("up")
                return subprocess.CompletedProcess(cmd, up_rc, stderr=b"")

            if "pg_restore" in cmd and "--exit-on-error" in cmd:
                events.append("restore")
                self.assertIn("--no-owner", cmd)
                self.assertEqual(kwargs["stdin"].read(), b"PGDMP-valid-bytes")
                return subprocess.CompletedProcess(cmd, restore_rc, stderr=b"")

            if "migrate" in cmd:
                events.append("migrate")
                self.assertTrue(
                    any(
                        part.startswith(
                            "EB_DATABASE_URL=postgresql://discover@127.0.0.1:5432/discover_restore_"
                        )
                        for part in cmd
                    )
                )
                return subprocess.CompletedProcess(cmd, migrate_rc, stderr=b"")

            if "psql" in cmd:
                if "SELECT 1 FROM pg_database WHERE datname = 'discover'" in sql:
                    events.append("exists")
                    out = "1\n" if "discover" in dbs else ""
                    return subprocess.CompletedProcess(cmd, exists_rc, stdout=out, stderr="")

                if "SELECT datname FROM pg_database" in sql:
                    events.append("dbs")
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout="\n".join(sorted(dbs)) + "\n",
                        stderr="",
                    )

                match_old = re.search(
                    r"ALTER DATABASE discover RENAME TO (discover_before_\S+);",
                    sql,
                )
                if match_old:
                    events.append("rename_old")
                    if rename_old_rc == 0:
                        dbs.discard("discover")
                        dbs.add(match_old.group(1))
                    return subprocess.CompletedProcess(cmd, rename_old_rc, stdout="", stderr="")

                match_create = re.search(
                    r"CREATE DATABASE (discover_restore_\S+);",
                    sql,
                )
                if match_create:
                    events.append("create")
                    if create_rc == 0:
                        dbs.add(match_create.group(1))
                    return subprocess.CompletedProcess(cmd, create_rc, stdout="", stderr="")

                if "SELECT count(*) FROM users;" in sql:
                    events.append("count")
                    return subprocess.CompletedProcess(cmd, count_rc, stdout=count_out, stderr="")

                match_promote = re.search(
                    r"ALTER DATABASE (discover_restore_\S+) RENAME TO discover;",
                    sql,
                )
                if match_promote:
                    events.append("promote")
                    if promote_rc == 0:
                        dbs.discard(match_promote.group(1))
                        dbs.add("discover")
                    return subprocess.CompletedProcess(cmd, promote_rc, stdout="", stderr="")

                match_back = re.search(
                    r"ALTER DATABASE discover RENAME TO (discover_restore_\S+);",
                    sql,
                )
                if match_back:
                    events.append("rename_back")
                    if rename_back_rc == 0:
                        dbs.discard("discover")
                        dbs.add(match_back.group(1))
                    return subprocess.CompletedProcess(cmd, rename_back_rc, stdout="", stderr="")

            self.fail(f"unexpected command: {cmd!r} sql={sql!r}")

        return fake_run, dbs, events, commands

    def test_refuses_when_lock_held(self) -> None:
        fake_run, _dbs, events, commands = self._make_fake_pg()
        stderr = io.StringIO()
        with common.operations_lock(self.settings, wait=0.0):
            with redirect_stderr(stderr):
                rc = restore.restore(self.dump, self.settings, run=fake_run)
        self.assertEqual(rc, 2)
        self.assertEqual(events, [])
        self.assertEqual(commands, [])
        self.assertIn("refused", stderr.getvalue())

    def test_refuses_without_release(self) -> None:
        (self.state_dir / "release.env").unlink()
        fake_run, _dbs, events, commands = self._make_fake_pg()
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            rc = restore.restore(self.dump, self.settings, run=fake_run)
        self.assertEqual(rc, 2)
        self.assertEqual(events, [])
        self.assertEqual(commands, [])
        self.assertIn("release.env", stderr.getvalue())

    def test_refuses_missing_empty_or_invalid_dump(self) -> None:
        missing = self.root / "missing.dump"
        empty = self.root / "empty.dump"
        empty.write_bytes(b"")

        for path, list_rc in ((missing, 0), (empty, 0), (self.dump, 1)):
            fake_run, dbs, events, commands = self._make_fake_pg(list_rc=list_rc)
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = restore.restore(path, self.settings, run=fake_run)
            self.assertEqual(rc, 2)
            self.assertNotIn("stop", events)
            self.assertIn("discover", dbs)
            self.assertIn("refused", stderr.getvalue())
            self._assert_no_drop(commands)

    def test_success_stops_first_and_starts_after_restore_and_migration(self) -> None:
        fake_run, dbs, events, commands = self._make_fake_pg(count_out="42\n")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            rc = restore.restore(
                self.dump,
                self.settings,
                run=fake_run,
                check=lambda *_a, **_kw: events.append("check") or True,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(
            events,
            ["list", "stop", "exists", "rename_old", "create", "restore", "migrate", "count", "promote", "up", "check"],
        )
        self.assertIn("discover", dbs)
        self.assertTrue(any(name.startswith("discover_before_") for name in dbs))
        self.assertIn("42", stdout.getvalue())
        self.assertIn("discover_before_", stdout.getvalue())
        self._assert_no_drop(commands)

    def test_success_when_discover_does_not_exist(self) -> None:
        fake_run, dbs, events, commands = self._make_fake_pg(
            databases={"postgres"},
            count_out="0\n",
        )
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            rc = restore.restore(
                self.dump,
                self.settings,
                run=fake_run,
                check=lambda *_a, **_kw: True,
            )
        self.assertEqual(rc, 0)
        self.assertNotIn("rename_old", events)
        self.assertIn("discover", dbs)
        self.assertIn("users=0", stdout.getvalue())
        self.assertIn("set_aside=none", stdout.getvalue())
        self._assert_no_drop(commands)

    def test_failure_before_rename_leaves_discover_untouched(self) -> None:
        fake_run, dbs, events, commands = self._make_fake_pg(rename_old_rc=1)
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            rc = restore.restore(self.dump, self.settings, run=fake_run)
        self.assertEqual(rc, 1)
        self.assertNotIn("up", events)
        self.assertEqual(dbs, {"postgres", "discover"})
        out = stderr.getvalue()
        self.assertIn("app is stopped", out)
        self.assertIn("discover is untouched", out)
        self.assertIn("Databases:", out)
        self._assert_no_drop(commands)

    def test_failure_after_rename_leaves_no_discover_and_names_saved_copy(self) -> None:
        for kw in ({"restore_rc": 1}, {"migrate_rc": 1}, {"count_rc": 1}):
            fake_run, dbs, events, commands = self._make_fake_pg(**kw)
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = restore.restore(self.dump, self.settings, run=fake_run)
            self.assertEqual(rc, 1)
            self.assertNotIn("up", events)
            self.assertNotIn("discover", dbs)
            saved = [name for name in dbs if name.startswith("discover_before_")]
            self.assertEqual(len(saved), 1)
            out = stderr.getvalue()
            self.assertIn("app is stopped", out)
            self.assertIn("discover is absent", out)
            self.assertIn(saved[0], out)
            self.assertIn("Databases:", out)
            self._assert_no_drop(commands)

    def test_failure_after_promote_renames_copy_back_and_stops_app(self) -> None:
        fake_run, dbs, events, commands = self._make_fake_pg()
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            rc = restore.restore(
                self.dump,
                self.settings,
                run=fake_run,
                check=lambda *_a, **_kw: False,
            )
        self.assertEqual(rc, 1)
        self.assertIn("rename_back", events)
        self.assertEqual(events[-3:], ["stop", "rename_back", "dbs"])
        self.assertNotIn("discover", dbs)
        saved = [name for name in dbs if name.startswith("discover_before_")]
        restored = [name for name in dbs if name.startswith("discover_restore_")]
        self.assertEqual(len(saved), 1)
        self.assertEqual(len(restored), 1)
        out = stderr.getvalue()
        self.assertIn("app is stopped", out)
        self.assertIn("discover is absent", out)
        self.assertIn(saved[0], out)
        self._assert_no_drop(commands)

    def test_failure_when_rename_back_fails_warns_unverified_copy(self) -> None:
        fake_run, dbs, events, commands = self._make_fake_pg(up_rc=1, rename_back_rc=1)
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            rc = restore.restore(self.dump, self.settings, run=fake_run)
        self.assertEqual(rc, 1)
        self.assertIn("rename_back", events)
        self.assertIn("discover", dbs)
        saved = [name for name in dbs if name.startswith("discover_before_")]
        self.assertEqual(len(saved), 1)
        out = stderr.getvalue()
        self.assertIn("app is stopped", out)
        self.assertIn("discover is the unverified restored copy", out)
        self.assertIn(saved[0], out)
        self._assert_no_drop(commands)

    def test_database_names_are_lowercase_everywhere(self) -> None:
        """Unquoted PostgreSQL identifiers fold to lowercase; all references must match."""
        dbs = {"postgres", "discover"}
        seen_names: list[str] = []
        stamp_re = re.compile(r"^discover_(?:before|restore)_[0-9]{8}t[0-9]{6}z$")

        def fold_ident(name: str) -> str:
            return name.lower()

        def fake_pg_folding(cmd, **kwargs):
            sql = kwargs.get("input", "") or ""

            if "pg_restore" in cmd and "--list" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")

            if cmd[-2:] == ["stop", "app"] or cmd[-3:] == ["up", "-d", "app"]:
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")

            if "pg_restore" in cmd and "--exit-on-error" in cmd:
                target_db = cmd[cmd.index("-d") + 1]
                seen_names.append(target_db)
                self.assertIn(target_db, dbs, f"pg_restore target {target_db!r} not in {dbs!r}")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")

            if "migrate" in cmd:
                url = next(part for part in cmd if part.startswith("EB_DATABASE_URL="))
                target_db = url.rsplit("/", 1)[1]
                seen_names.append(target_db)
                self.assertIn(target_db, dbs, f"migrate target {target_db!r} not in {dbs!r}")
                return subprocess.CompletedProcess(cmd, 0, stderr=b"")

            if "psql" in cmd:
                target_db = cmd[cmd.index("-d") + 1]
                self.assertIn(target_db, dbs, f"psql target {target_db!r} not in {dbs!r}")
                if target_db != "postgres":
                    seen_names.append(target_db)

                if "SELECT 1 FROM pg_database WHERE datname = 'discover'" in sql:
                    return subprocess.CompletedProcess(cmd, 0, stdout="1\n", stderr="")

                if "SELECT count(*) FROM users;" in sql:
                    return subprocess.CompletedProcess(cmd, 0, stdout="3\n", stderr="")

                match_old = re.search(
                    r"ALTER DATABASE discover RENAME TO (\S+);",
                    sql,
                )
                if match_old:
                    raw = match_old.group(1)
                    seen_names.append(raw)
                    dbs.discard("discover")
                    dbs.add(fold_ident(raw))
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

                match_create = re.search(r"CREATE DATABASE (\S+);", sql)
                if match_create:
                    raw = match_create.group(1)
                    seen_names.append(raw)
                    dbs.add(fold_ident(raw))
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

                match_promote = re.search(
                    r"ALTER DATABASE (\S+) RENAME TO discover;",
                    sql,
                )
                if match_promote:
                    raw = match_promote.group(1)
                    seen_names.append(raw)
                    self.assertIn(raw, dbs, f"promote source {raw!r} not in {dbs!r}")
                    dbs.discard(raw)
                    dbs.add("discover")
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            self.fail(f"unexpected command: {cmd!r} sql={sql!r}")

        stdout = io.StringIO()
        with redirect_stdout(stdout):
            rc = restore.restore(
                self.dump,
                self.settings,
                run=fake_pg_folding,
                check=lambda *_a, **_kw: True,
            )
        self.assertEqual(rc, 0)
        self.assertTrue(seen_names)
        for name in seen_names:
            self.assertEqual(name, name.lower(), f"non-lowercase database name: {name!r}")
            self.assertRegex(name, stamp_re)
        out = stdout.getvalue()
        printed = re.search(r"set_aside=(\S+)", out)
        self.assertIsNotNone(printed)
        set_aside = printed.group(1)
        self.assertEqual(set_aside, set_aside.lower())
        self.assertIn(set_aside, dbs)

    def test_main_usage_and_dispatch(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(restore.main([]), 2)
        with (
            mock.patch.object(common, "load_settings", return_value=self.settings),
            mock.patch.object(restore, "restore", return_value=0) as mock_restore,
        ):
            self.assertEqual(restore.main([str(self.dump)]), 0)
        mock_restore.assert_called_once_with(self.dump, self.settings)


if __name__ == "__main__":
    unittest.main()
