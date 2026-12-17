"""Install and launch this checkout's pinned stdio servers, with no global tool fallback."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "mcp"
STATE = ROOT / ".project-mcp"
EXPECTED = {
    "serena": {"initial_instructions", "activate_project"},
    "semble": {"search", "find_related"},
    "context7": {"resolve-library-id", "query-docs"},
}


def environment(name):
    keep = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
            "LANG", "LC_ALL", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS"}
    if name == "context7":
        keep.add("CONTEXT7_API_KEY")
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    home = str(STATE / "home")
    env.update(HOME=home, USERPROFILE=home, APPDATA=home, LOCALAPPDATA=home,
               XDG_CACHE_HOME=str(STATE / "cache"), SERENA_HOME=str(STATE / "serena"),
               HF_HOME=str(STATE / "hf"), SEMBLE_CACHE_LOCATION=str(STATE / "semble"),
               PYTHONUTF8="1", PYTHONNOUSERSITE="1")
    return env


def configure_codex():
    target = ROOT / ".codex" / "config.toml"
    config = (SOURCE / "codex-config.toml").read_bytes()
    if target.exists():
        if target.read_bytes() != config:
            raise SystemExit("Refusing to replace existing .codex/config.toml. Merge MCP settings manually.")
        return
    target.parent.mkdir(exist_ok=True)
    with target.open("xb") as stream:
        stream.write(config)


def fingerprint():
    digest = hashlib.sha256()
    for name in ("uv.lock", "pyproject.toml", "package-lock.json", "package.json"):
        digest.update((SOURCE / name).read_bytes())
    return digest.hexdigest()


def install():
    node_dir = STATE / "context7"
    node_dir.mkdir(parents=True, exist_ok=True)
    (STATE / "home").mkdir(exist_ok=True)
    (STATE / "installed").unlink(missing_ok=True)
    env = environment("install")
    env.update(UV_PROJECT_ENVIRONMENT=str(STATE / "venv"), UV_CACHE_DIR=str(STATE / "uv-cache"),
               npm_config_cache=str(STATE / "npm-cache"))
    subprocess.run(["uv", "sync", "--project", str(SOURCE), "--python", sys.executable,
                    "--no-python-downloads", "--locked", "--no-install-project"],
                   cwd=ROOT, env=env, check=True)
    for file in ("package.json", "package-lock.json"):
        shutil.copyfile(SOURCE / file, node_dir / file)
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("Node 22 and npm are required")
    subprocess.run([npm, "ci", "--ignore-scripts", "--no-fund", "--no-audit"],
                   cwd=node_dir, env=env, check=True)
    (STATE / "installed").write_text(fingerprint(), encoding="ascii")


def command(name):
    if name == "context7":
        binary = STATE / "context7/node_modules/@upstash/context7-mcp/dist/index.js"
        args = ["node", str(binary)]
    else:
        binary = STATE / "venv" / (f"Scripts/{name}.exe" if os.name == "nt" else f"bin/{name}")
        args = [str(binary)]
        if name == "serena":
            args.extend(["start-mcp-server", "--context", "codex", "--project", str(ROOT),
                         "--enable-web-dashboard", "false", "--open-web-dashboard", "false",
                         "--enable-gui-log-window", "false", "--log-level", "WARNING"])
    marker = STATE / "installed"
    if not binary.is_file() or not marker.is_file() or marker.read_text(encoding="ascii") != fingerprint():
        raise SystemExit(f"Missing project {name}. Run python scripts/project_mcp.py install")
    return args


def smoke(name):
    """Check actual MCP negotiation and tool discovery without querying private data."""
    messages = queue.Queue()

    def reader(stream):
        for line in stream:
            messages.put(line)
        messages.put(None)

    def exchange(method, request_id=None, params=None):
        request = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            request["params"] = params
        if request_id is not None:
            request["id"] = request_id
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.flush()
        if request_id is None:
            return None
        for _ in range(50):
            line = messages.get(timeout=75)
            if not line:
                raise RuntimeError(f"{name} exited during {method}")
            data = json.loads(line)
            if data.get("id") == request_id:
                return data["result"]
        raise RuntimeError(f"{name} did not answer {method}")

    command(name)  # Report missing dependencies before opening pipes.
    # Third-party startup diagnostics can include signed download URLs.
    with subprocess.Popen([sys.executable, __file__, "serve", name], cwd=ROOT, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8") as proc:
        thread = threading.Thread(target=reader, args=(proc.stdout,), daemon=True)
        thread.start()
        try:
            exchange("initialize", 1, {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "eb-smoke", "version": "1"}})
            exchange("notifications/initialized")
            tools = {tool["name"] for tool in exchange("tools/list", 2)["tools"]}
            missing = EXPECTED[name] - tools
            if missing:
                raise RuntimeError(f"{name} missing tools {sorted(missing)}. Found {sorted(tools)}")
            print(name, "OK", ", ".join(sorted(EXPECTED[name])))
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            thread.join(timeout=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install").add_argument("--codex-config", action="store_true")
    commands.add_parser("smoke").add_argument("name", choices=EXPECTED, nargs="?")
    commands.add_parser("serve").add_argument("name", choices=EXPECTED)
    args = parser.parse_args()
    if args.action == "install":
        install()
        if args.codex_config:
            configure_codex()
    elif args.action == "smoke":
        for name in ([args.name] if args.name else EXPECTED):
            smoke(name)
    else:
        os.chdir(ROOT)
        args_list = command(args.name)
        # The parser selects a known MCP server; command() builds its fixed argv.
        if os.name == "nt":
            raise SystemExit(subprocess.call(args_list, env=environment(args.name)))  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args
        os.execvpe(args_list[0], args_list, environment(args.name))  # nosemgrep: python.lang.security.audit.dangerous-os-exec-tainted-env-args.dangerous-os-exec-tainted-env-args


if __name__ == "__main__":
    main()
