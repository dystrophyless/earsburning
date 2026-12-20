from pathlib import Path
import unittest
from unittest.mock import patch

from infra.standing import deploy as d

SHA = "1" * 40
OBJ = "2" * 40


def listing(*paths, mode="100644"):
    return "".join(f"{mode} blob {OBJ}\t{path}\0" for path in paths)


def make_fake_run(git_output):
    docker_calls = []

    def fake(*args, data=None):
        if args[0] == "git":
            return git_output
        if args[0] == "docker":
            root = Path(args[-1])
            staged = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
            docker_calls.append((args, staged))
            return ""
        raise AssertionError(f"Unexpected command: {args!r}")

    return fake, docker_calls


class BuildSources(unittest.TestCase):
    def test_nested_gitignore_is_rejected_before_any_blob_read(self):
        fake, docker_calls = make_fake_run(listing("app/tools/openapi-gen/.gitignore"))
        with (patch.object(d, "run", side_effect=fake),
              patch.object(d.subprocess, "check_output", return_value=b"x") as check_output,
              self.assertRaisesRegex(ValueError, "^Invalid source entry$")):
            d.build(SHA, "repo")
        check_output.assert_not_called()
        self.assertEqual(docker_calls, [])

    def test_nested_gitignore_first_is_rejected_before_any_blob_read(self):
        fake, docker_calls = make_fake_run(listing("app/tools/openapi-gen/.gitignore", "app/package.json"))
        with (patch.object(d, "run", side_effect=fake),
              patch.object(d.subprocess, "check_output", return_value=b"x") as check_output,
              self.assertRaisesRegex(ValueError, "^Invalid source entry$")):
            d.build(SHA, "repo")
        check_output.assert_not_called()
        self.assertEqual(docker_calls, [])

    def test_nested_gitignore_is_rejected_before_staging(self):
        fake, docker_calls = make_fake_run(listing("app/package.json", "app/tools/openapi-gen/.gitignore"))
        with (patch.object(d, "run", side_effect=fake),
              patch.object(d.subprocess, "check_output", return_value=b"x") as check_output,
              self.assertRaisesRegex(ValueError, "^Invalid source entry$")):
            d.build(SHA, "repo")
        self.assertLessEqual(check_output.call_count, 1)
        self.assertEqual(docker_calls, [])

    def test_other_dotfiles_are_rejected(self):
        for path in [
            "app/.env",
            "discover/.hidden/x.py",
            "design-system/.npmrc",
            "app/.gitignore",
        ]:
            with self.subTest(path=path):
                fake, docker_calls = make_fake_run(listing(path))
                with (patch.object(d, "run", side_effect=fake),
                      patch.object(d.subprocess, "check_output", return_value=b"x") as check_output,
                      self.assertRaisesRegex(ValueError, "^Invalid source entry$")):
                    d.build(SHA, "repo")
                check_output.assert_not_called()
                self.assertEqual(docker_calls, [])

    def test_ordinary_sources_are_staged(self):
        output = listing("discover/app.py", "app/src/main.ts") + listing("design-system/tokens.css", mode="100755")
        fake, docker_calls = make_fake_run(output)
        with (patch.object(d, "run", side_effect=fake),
              patch.object(d.subprocess, "check_output", return_value=b"x")):
            d.build(SHA, "repo")
        self.assertEqual(len(docker_calls), 2)
        first_args, first_staged = docker_calls[0]
        self.assertIn("-f", first_args)
        self.assertTrue({"discover/app.py", "app/src/main.ts", "design-system/tokens.css"}.issubset(first_staged))

    def test_head_listing_passes_source_check(self):
        orig_run = d.run
        head_listing = orig_run("git", "ls-tree", "-rz", "HEAD", "--", *d.SOURCES).strip("\0")
        entries = [entry for entry in head_listing.split("\0") if entry]
        self.assertTrue(entries)
        for entry in entries:
            _, path = entry.split("\t", 1)
            self.assertFalse(any(part.startswith(".") for part in path.split("/")), path)

        docker_calls = []

        def fake(*args, data=None):
            if args[0] == "git":
                return orig_run(*args, data=data)
            if args[0] == "docker":
                root = Path(args[-1])
                staged = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
                docker_calls.append((args, staged))
                return ""
            raise AssertionError(f"Unexpected command: {args!r}")

        with patch.object(d, "run", side_effect=fake):
            d.build("HEAD", "repo")
        self.assertEqual(len(docker_calls), 2)
