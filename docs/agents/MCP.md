# Project MCP tools

These three optional integrations serve distinct purposes. Use Serena for semantic navigation, Semble for finding implementation locations, and Context7 for library documentation. Count each integration once. A successful handshake demonstrates tool availability only.

## Install once per checkout

Review the pinned manifests under [scripts/mcp](../../scripts/mcp) and [the launcher](../../scripts/project_mcp.py) before trusting a fork. Use Python 3.11 to 3.13 on PATH as `python`, uv, Node 22 and npm. Run from the checkout root. Use an ordinary terminal before opening Codex on Windows.

```sh
python scripts/project_mcp.py install --codex-config
python scripts/project_mcp.py smoke
```

The install locks Python and npm dependencies to this checkout. A change to either manifest or lockfile requires reinstalling. The launcher refuses missing or stale installations. The packages, isolated home directories, caches and install marker live under ignored `.project-mcp/`. Serena also creates ignored `.serena/` metadata. No global MCP registration, shared token file or personal skill directory is required.

- **Claude Code** starts without project servers. Copy only the desired entry from [the template](../../scripts/mcp/claude-config.json) into an ignored root `.mcp.json` under `mcpServers`. Preserve unrelated entries. Remove the entry to turn it off.
- **Codex** installs [disabled entries](../../scripts/mcp/codex-config.toml) with `--codex-config`. Set `enabled = true` for one server in `.codex/config.toml` and restart the client. Set it back to false after use. Existing configs are never overwritten. For older installs manually set each of these three entries to false before enabling one.
- **bb** can run a provider that reads the checkout's configuration. The HTTP gateway and local stdio servers are distinct. This setup leaves the shared gateway untouched. A restricted worker that disables MCP stays restricted.
- **Other clients** can launch an individual stdio server with `python scripts/project_mcp.py serve NAME` from the root. Names are `serena`, `semble` and `context7`. Start only the tools needed for the task. To limit startup overhead, select the relevant server in the client.

Follow the [selection rules](../../AGENTS.md#tool-selection). Check that Serena lists the target language before symbol lookup. If empty, use local search or configure the matching language in ignored `.serena/project.yml` and restart Serena. Full bootstrap runs all three checks once during installation.

## Verify

`smoke` sends MCP initialization and lists exposed tools through the actual launch commands. Pass an optional server name to test one. The tests expect the following interfaces.

| Component | Locked release | Required tools |
|---|---|---|
| [Serena](https://github.com/oraios/serena) | serena-agent 1.6.1 | initial_instructions, activate_project |
| [Semble](https://pypi.org/project/semble/0.5.2/) | semble 0.5.2 with MCP extras | search, find_related |
| [Context7](https://github.com/upstash/context7) | @upstash/context7-mcp 4.9.13 | resolve-library-id, query-docs |

First-time dependency resolution requires internet access. Semble can fetch its public embedding model from Hugging Face on startup and Serena can acquire language-specific tooling. Those auxiliary downloads are outside the package locks. Context7 sends documentation queries to its service. Keep secrets and private source out of queries. If the provider permits a key, inject `CONTEXT7_API_KEY` through the client environment only. The smoke test makes no documentation query, checks no model quality and grants no production permissions.

Run `python -B -m unittest orchestrator.test_mcp` for offline launcher, environment and config checks.
