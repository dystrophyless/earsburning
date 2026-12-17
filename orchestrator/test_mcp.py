"""Project-local MCP checks. No external tools, user configuration or network required."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import patch

from scripts import project_mcp as mcp


class ProjectMcpTests(unittest.TestCase):
    def test_local_configs_have_the_same_three_stdio_launchers(self):
        claude = json.loads((mcp.SOURCE / "claude-config.json").read_bytes())["mcpServers"]
        codex = tomllib.loads((mcp.SOURCE / "codex-config.toml").read_text())["mcp_servers"]
        for server in codex.values():
            self.assertIs(server["enabled"], False)
        for settings in (claude, codex):
            self.assertEqual(set(settings), {"serena", "semble", "context7"})
            for name, server in settings.items():
                self.assertEqual(server["command"], "python")
                self.assertEqual(server["args"], ["scripts/project_mcp.py", "serve", name])
                self.assertNotIn("env", server)

    def test_no_global_fallback_even_with_user_tools_on_path(self):
        with TemporaryDirectory() as tmp, patch.object(mcp, "STATE", Path(tmp)):
            for name in mcp.EXPECTED:
                with self.assertRaisesRegex(SystemExit, "install"):
                    mcp.command(name)

    def test_stale_dependency_set_refuses_serve(self):
        with TemporaryDirectory() as tmp, patch.object(mcp, "STATE", Path(tmp)):
            local = Path(tmp) / "context7/node_modules/@upstash/context7-mcp/dist/index.js"
            local.parent.mkdir(parents=True)
            local.touch()
            marker = Path(tmp) / "installed"
            marker.write_text("bad-lock-hash")
            with self.assertRaisesRegex(SystemExit, "install"):
                mcp.command("context7")
            marker.write_text(mcp.fingerprint())
            self.assertEqual(mcp.command("context7"), ["node", str(local)])

    def test_only_context7_receives_its_own_key(self):
        with patch.dict(os.environ, {"CONTEXT7_API_KEY": "fixture", "BB_THREAD_TOKEN": "priv",
                                     "GH_TOKEN": "priv", "NODE_OPTIONS": "unsafe"}):
            for name in ("install", "serena", "semble", "context7"):
                env = mcp.environment(name)
                self.assertNotIn("priv", env.values())
                self.assertNotIn("NODE_OPTIONS", env)
                self.assertEqual(name == "context7", env.get("CONTEXT7_API_KEY") == "fixture")
                for key in ("SERENA_HOME", "HF_HOME", "SEMBLE_CACHE_LOCATION", "HOME"):
                    self.assertTrue(Path(env[key]).is_relative_to(mcp.STATE))

    def test_no_local_codex_config_overwrite(self):
        with TemporaryDirectory() as tmp, patch.object(mcp, "ROOT", Path(tmp)):
            path = Path(tmp) / ".codex/config.toml"
            path.parent.mkdir()
            path.write_text("preserve local settings")
            with self.assertRaisesRegex(SystemExit, "existing"):
                mcp.configure_codex()
            self.assertEqual(path.read_text(), "preserve local settings")

    def test_configure_fresh_codex_twice(self):
        with TemporaryDirectory() as tmp, patch.object(mcp, "ROOT", Path(tmp)):
            mcp.configure_codex()
            mcp.configure_codex()
            actual = (Path(tmp) / ".codex/config.toml").read_bytes()
            self.assertEqual(actual, (mcp.SOURCE / "codex-config.toml").read_bytes())
