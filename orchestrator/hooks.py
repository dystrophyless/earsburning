"""Unified zero-token PreToolUse and Stop command hooks for Claude, Codex and Antigravity."""
import os
import sys

SHELL_TOOLS = frozenset({"bash", "powershell", "run_command", "shell", "command", "exec_command"})
WRITE_TOOLS = frozenset({
    "edit", "write", "edit_file", "write_file", "multiedit", "notebookedit", "apply_patch",
    "write_to_file", "replace_file_content", "multi_replace_file_content",
})
DEV_ROLES = frozenset({"dev", "dev-critical", "dev_critical"})
DESIGNER_ROLES = frozenset({"designer", "designer-senior", "designer_senior"})
# Ledger fields that only a component-only dispatch writes.
COMPONENT_FIELDS = frozenset({
    "mode", "component", "component_kind", "scope_digest", "baseline_sha", "dispatch_sha",
    "environment_id", "host_id",
})
# Set by role resolution only. Inherited values are discarded.
IDENTITY_KEYS = ("EB_COMPONENT_RUN", "EB_COMPONENT_ROOT", "EB_IDENTITY_UNRESOLVED")
THREAD_MUTATIONS = frozenset({"update", "regenerate-title", "edit-message", "archive", "delete"})


def is_component_row(row):
    return bool(row.keys() & COMPONENT_FIELDS)


def _root(cwd):
    current = os.path.abspath(cwd)
    while not os.path.exists(os.path.join(current, ".git")):
        parent = os.path.dirname(current)
        if parent == current:
            return cwd
        current = parent
    return current


def _load_gates():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from orchestrator import gates

    return gates


def _extract_tool_info(provider: str, payload: dict) -> tuple[str, str, str]:
    """Return normalized (tool_name_lower, shell_command, target_file_path)."""
    if provider == "antigravity":
        tc = payload.get("toolCall") or {}
        name = str(tc.get("name") or "").lower()
        args = tc.get("args") or {}
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        path = str(args.get("Path") or args.get("TargetFile") or args.get("file_path") or "")
        return name, cmd, path
    name = str(payload.get("tool_name") or payload.get("toolName") or "").lower()
    inp = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(inp, dict):
        inp = {}
    cmd = str(inp.get("command") or inp.get("CommandLine") or "")
    path = str(inp.get("file_path") or inp.get("path") or inp.get("Path") or "")
    return name, cmd, path


def _cwd_from_payload(payload: dict) -> str:
    raw = payload.get("cwd") or ""
    if raw and os.path.exists(raw):
        return raw
    return os.getcwd()


def _role_roots(payload):
    # The hook belongs to a trusted checkout even when the command runs elsewhere.
    yield os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cwd = _cwd_from_payload(payload)
    yield _root(cwd)
    for provider in ("claude", "antigravity"):
        _, _, target = _extract_tool_info(provider, payload)
        if target:
            yield _root(os.path.dirname(os.path.realpath(os.path.join(cwd, target))))


def _ledger_rows(roots, thread_id):
    """Collect this thread's rows per ledger and the pending reservations. Report unreadable files."""
    rows, pending, broken = [], [], False
    seen = set()
    for root in roots:
        folder = os.path.join(root, ".runtime", "gates")
        key = os.path.normcase(os.path.realpath(folder))
        if key in seen:
            continue
        seen.add(key)
        try:
            names = os.listdir(folder) if os.path.isdir(folder) else []
        except OSError:
            broken = True
            continue
        for name in names:
            if not name.startswith("issue-") or not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(folder, name), encoding="utf8") as ledger:
                    data = _decode_payload(ledger.read())
                pending.extend(data.get("pending", []))
                matched = [run for run in data["runs"] if run["thread_id"] == thread_id]
                if matched:
                    rows.append((name, data.get("issue"), matched))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                broken = True
    return rows, pending, broken


def _legacy_role(env, rows):
    """The latest row of each ledger must grant the same role, or nothing is granted."""
    grants = []
    for _name, _issue, matched in rows:
        run = matched[-1]
        grant = {"EB_ROLE": run["role"]}
        if run.get("readonly", run["role"] not in DEV_ROLES | DESIGNER_ROLES):
            grant["EB_ROLE_READONLY"] = "1"
        if run.get("allowed_files"):
            grant["EB_ALLOWED_FILES"] = ",".join(run["allowed_files"])
        if grant not in grants:
            grants.append(grant)
    if len(grants) != 1:
        raise ValueError("Conflicting role rows")
    return {**env, **grants[0]}


def _foreign_pending(pending, thread_id):
    return any(not isinstance(item, dict) or item.get("parent_thread_id") != thread_id for item in pending)


def _component_role(env, rows, binding):
    """Grant the declared files only from the single valid active row of the registered worktree."""
    denied = {**env, "EB_ROLE_READONLY": "1", "EB_COMPONENT_RUN": "1"}
    found = [(name, issue, run) for name, issue, matched in rows for run in matched]
    if len(found) != 1:
        return denied
    name, issue, run = found[0]
    denied["EB_ROLE"] = str(run.get("role"))
    gates = _load_gates()
    if (name != f"issue-{issue}.json" or run.get("status") != "active" or run.get("verdict") == "INVALID"
            or run.get("readonly") is True or gates.component_run_errors(issue, run)
            or gates.component_binding_errors(issue, run, binding)):
        return denied
    return {**env, "EB_ROLE": run["role"], "EB_COMPONENT_RUN": "1", "EB_COMPONENT_ROOT": binding["root"],
            "EB_ALLOWED_FILES": ",".join(run["allowed_files"])}


def _remote_role(env, thread_id, local, call):
    """Locate the authorizing ledger through the thread's registered bb environment."""
    gates = _load_gates()
    binding = gates.thread_binding((call or gates.bb_read)("thread", "show", thread_id), thread_id)
    rows, pending, broken = _ledger_rows([binding["root"]], thread_id)
    if broken:
        raise ValueError("Unreadable gate state in the registered worktree")
    component = (any(is_component_row(run) for _n, _i, matched in [*local, *rows] for run in matched)
                 or "component:affect:" in binding["title"] or "component:custom:" in binding["title"])
    if component:
        registered = [run for _n, _i, matched in rows for run in matched]
        if any(run not in registered for _n, _i, matched in local for run in matched):
            return {**env, "EB_ROLE_READONLY": "1", "EB_COMPONENT_RUN": "1"}
        return _component_role(env, rows, binding)
    if rows:
        return _legacy_role(env, rows)
    if _foreign_pending(pending, thread_id):
        return {**env, "EB_ROLE_READONLY": "1"}
    return env


def _role_environment(payload: dict, env: dict[str, str], call=None) -> dict[str, str]:
    env = {key: value for key, value in env.items() if key not in IDENTITY_KEYS}
    thread_id = env.get("BB_THREAD_ID")
    if not thread_id:
        return env
    local = []
    try:
        local, pending, broken = _ledger_rows(_role_roots(payload), thread_id)
        component = any(is_component_row(run) for _n, _i, matched in local for run in matched)
        # Established non-component paths need no bb call.
        if not component:
            if local:
                return _legacy_role(env, local)
            if broken or _foreign_pending(pending, thread_id):
                return {**env, "EB_ROLE_READONLY": "1"}
            if pending and not any(is_component_row(item) for item in pending):
                return env
        return _remote_role(env, thread_id, local, call)
    except Exception:
        # A managed identity that cannot be established never becomes an unrestricted chat.
        result = {**env, "EB_ROLE_READONLY": "1", "EB_IDENTITY_UNRESOLVED": "1"}
        if any(is_component_row(run) for _n, _i, matched in local for run in matched):
            result["EB_COMPONENT_RUN"] = "1"
        return result


def _check_gitleaks(cwd: str, refs=None) -> str | None:
    import shutil
    import subprocess

    cwd = _root(cwd)
    if not os.path.isfile(os.path.join(cwd, ".gitleaks.toml")) or not shutil.which("gitleaks"):
        return "Blocked git push: missing gitleaks or project configuration."
    for ref in refs if refs is not None else ["origin/main..HEAD"]:
        # gitleaks exits 0 after scanning nothing when a revision is missing.
        if ref != "--all" and not all(_has_commit(cwd, rev) for rev in ref.split("..")):
            return "Blocked git push: an outgoing revision is unavailable. Fetch and retry."
        proc = subprocess.run(
            ["gitleaks", "git", "--config", ".gitleaks.toml", f"--log-opts={ref}",
             "--redact=100", "--exit-code", "1", "."],
            cwd=cwd, capture_output=True, timeout=90,
        )
        if proc.returncode:
            return "Blocked git push: gitleaks detected a possible secret or the scan failed."
    return None


def _has_commit(cwd, rev):
    import subprocess

    return not subprocess.run(["git", "rev-parse", "--verify", "--quiet", "--end-of-options", rev + "^{commit}"],
                              cwd=cwd, capture_output=True, timeout=10).returncode


def _native_push(stream):
    """Read Git's actual updates. New refs are scanned through their entire reachable history."""
    import re

    revisions = []
    for line in stream:
        parts = line.split()
        if len(parts) != 4 or not all(re.fullmatch("[0-9a-f]{40}", parts[i]) for i in (1, 3)):
            return "Invalid Git pre-push update."
        new, old = parts[1], parts[3]
        if new != "0" * 40:
            known = old != "0" * 40 and _has_commit(os.getcwd(), old)
            revisions.append(f"{old}..{new}" if known else new)
    return _check_gitleaks(os.getcwd(), revisions) if revisions else None


def _push(cwd, args, scan):
    import subprocess

    cwd = _root(cwd)
    if scan is not _check_gitleaks:
        return scan(cwd)
    values = [v for v in args if not v.startswith("-")]
    refs = [v.split(":", 1)[0].lstrip("+") for v in values[1:]]
    if any(v in args for v in ("--all", "--branches", "--tags", "--mirror", "--follow-tags")):
        refs.append("--all")
    ranges = []
    for ref in refs or ["HEAD"]:
        if ref == "--all":
            ranges.append(ref)
        elif ref:
            result = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
                                    cwd=cwd, capture_output=True, text=True, timeout=10)
            if result.returncode:
                return "Blocked git push: cannot resolve outgoing revision."
            ranges.append("origin/main.." + result.stdout.strip())
    return scan(cwd, ranges)


def _check_clean_tree(cwd: str) -> str | None:
    import subprocess

    safe_cwd = cwd.replace("\\", "/")
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={safe_cwd}", "status", "--porcelain"],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=15,
    )
    if proc.returncode != 0:
        return "Blocked gh pr merge/ready: git status failed."
    dirty = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        rel = line[3:].strip().replace("\\", "/")
        if rel.startswith(".runtime/") or rel == ".runtime":
            continue
        dirty.append(rel)
    if dirty:
        return "Blocked gh pr merge/ready: worktree has uncommitted changes."
    return None


def _pr_arguments(args):
    """Remove repository selectors regardless of their position in the gh command."""
    repos = []
    rest = []
    tokens = iter(args)
    for arg in tokens:
        if arg in ("-R", "--repo"):
            repos.append(next(tokens, ""))
        elif arg.startswith("--repo="):
            repos.append(arg.partition("=")[2])
        elif arg.startswith("-R"):
            repos.append(arg[2:].removeprefix("="))
        else:
            rest.append(arg)
    return (rest[rest.index("pr") + 1:] if "pr" in rest else []), repos


def _head_guards(args):
    guards = []
    for index, arg in enumerate(args):
        if arg == "--":
            break
        if arg == "--match-head-commit":
            guards.append(args[index + 1] if index + 1 < len(args) else "")
        elif arg.startswith("--match-head-commit="):
            guards.append(arg.partition("=")[2])
    return guards


def _check_merge_audit(cwd: str, cmd: str) -> str | None:
    import json
    from pathlib import Path
    import re
    import shlex
    import subprocess

    repo = Path(_root(cwd))
    gates = _load_gates()
    branch = gates._git(repo, "branch", "--show-current").stdout.strip()
    match = re.fullmatch(r"issue-(\d+)/.+", branch)
    if not match:
        return "Blocked gh pr merge/ready: checkout must be on the target Issue branch."
    issue = int(match[1])
    if not (repo / ".runtime/gates" / f"issue-{issue}.json").is_file():
        return f"Blocked unverified gh pr merge/ready: missing gate state for #{issue}."
    res = gates.audit_run(repo, issue)
    if not res["ok"]:
        return "Blocked unverified gh pr merge/ready: " + "; ".join(res["errors"])

    argv = shlex.split(cmd)
    target = "dystrophyless/earsburning"
    origin = gates._git(repo, "remote", "get-url", "origin").stdout.strip().removesuffix(".git")
    if origin not in (f"git@github.com:{target}", f"https://github.com/{target}"):
        return "Unverified origin"
    if os.environ.get("GH_REPO", target) != target or os.environ.get("GH_HOST", "github.com") != "github.com":
        return "Unexpected GitHub repository or host"
    sub, repos = _pr_arguments(argv[1:])
    if any(value != target for value in repos):
        return "Unexpected target repository"
    if len(sub) < 2 or sub[0] not in ("merge", "ready") or not sub[1].isdecimal():
        return "Specify the PR number immediately after the action"
    number = sub[1]
    sha = res["head_sha"]
    if sub[0] == "merge" and _head_guards(sub[2:]) != [sha]:
        return "Merge must specify --match-head-commit with the audited SHA"
    result = subprocess.run(
        ["gh", "pr", "view", number, "--repo", target, "--json",
         "number,state,headRefName,headRefOid,baseRefName,isCrossRepository,body"],
        cwd=cwd, capture_output=True, text=True, encoding="utf8", timeout=20, check=True,
    )
    data = json.loads(result.stdout)
    issues = re.findall(r"(?im)^(?:Closes|Refs)[ \t]+#(\d+)[ \t]*\r?$", data["body"])
    if (str(data["number"]) != number or data["state"] != "OPEN" or data["isCrossRepository"] is not False
            or data["baseRefName"] != "main" or data["headRefName"] != branch
            or data["headRefOid"] != sha or issues != [str(issue)]):
        return "Requested PR does not match the audited Issue, branch and commit"
    return None


def _check_write_guard(cwd: str, file_path: str, env: dict[str, str]) -> str | None:
    if env.get("EB_ROLE_READONLY") == "1":
        return "Blocked file write: active role is read-only."
    allowed_raw = env.get("EB_ALLOWED_FILES", "").strip()
    if not allowed_raw or not file_path:
        return None
    allowed = {p.strip().replace("\\", "/") for p in allowed_raw.split(",") if p.strip()}
    if os.path.isabs(file_path):
        try:
            rel = os.path.relpath(os.path.realpath(file_path), os.path.realpath(cwd)).replace("\\", "/")
        except ValueError:
            rel = file_path.replace("\\", "/")
    else:
        rel = file_path.replace("\\", "/")
    from fnmatch import fnmatchcase

    if not any(rel == entry or (rel.count("/") == entry.count("/") and fnmatchcase(rel, entry)) for entry in allowed):
        return f"Blocked file write: '{rel}' is outside EB_ALLOWED_FILES ({', '.join(sorted(allowed))})."
    return None


def _executable(token):
    name = token.replace("\\", "/").rsplit("/", 1)[-1].casefold().removesuffix(".exe").removesuffix(".cmd")
    return "bb" if name in ("$bb_cli", "${bb_cli}", "$env:bb_cli", "${env:bb_cli}") else name


def _nested_commands(args):
    """Inspect shell programs passed as an argument and quoted substitutions."""
    for i, arg in enumerate(args):
        name = _executable(arg)
        if name in ("eval", "invoke-expression", "iex") and args[i + 1:]:
            yield " ".join(args[i + 1:])
        if name in ("sh", "bash", "dash", "zsh", "ksh", "cmd", "pwsh", "powershell"):
            for j in range(i + 1, len(args) - 1):
                flag = args[j].casefold()
                if flag in ("/c", "/k", "-command", "-c") or (flag.startswith("-") and flag.endswith("c")):
                    yield args[j + 1]
                    break
        if "$(" in arg or chr(96) in arg:
            yield arg


# A file redirection of the command itself. Substitutions stay ambiguous.
_QUOTED = r"""'[^']*'|"(?:\\.|[^"\\])*\""""
_REDIRECT = r"""(?<!\S)\d*>(?:&\d+|>?[ \t]*(?:"(?:[^"$\x60]|\$\w+)*"|'[^']*'|[^\s;&|()<>'"$\x60]+))(?=$|[\s;&|])"""
# Words that open a compound command or can redefine what a later word runs.
_OPENERS = frozenset((
    "if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac",
    "select", "function", "coproc", "!", "eval", "exec", "alias",
))


def _segments(line):
    """Split a line of simple commands on &&, || and ;. Return None for any other shell syntax."""
    import re
    import shlex

    # A substitution closed on this line cannot capture later input. The caller keeps its text visible.
    line = re.sub(r"\$\([^()$\x60<>]*\)", "x", line)
    line = re.sub(_QUOTED + "|(" + _REDIRECT + ")", lambda m: " " if m[1] else m[0], line)
    if line.rstrip().endswith("\\") or "$(" in line or chr(96) in line:
        return None
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        words = list(lexer)
        if "#" in line and words != shlex.split(line, comments=True):
            # Punctuation splits words differently. Only a real comment is ambiguous.
            if any(word.startswith("#") for word in words):
                return None
    except ValueError:
        return None
    segments, joiners = [[]], [";"]
    for word in words:
        if word in ("&&", "||", ";", "|"):
            segments.append([])
            joiners.append(word)
        elif word and not word.strip("();<>&|"):
            return None
        else:
            segments[-1].append(word)
    if len(segments) > 1 and not segments[-1] and joiners[-1] == ";":
        segments.pop()
    result = []
    for joiner, segment in zip(joiners, segments):
        if not segment:
            return None
        while segment and re.match(r"[A-Za-z_]\w*=", segment[0]):
            segment = segment[1:]
        if segment[:1] == ["timeout"]:
            segment = segment[2:]
        if segment and (segment[0] in _OPENERS or "{" in segment or "}" in segment):
            return None
        # A pipe may only feed a program that reads its input as data.
        if joiner == "|" and (not segment or _executable(segment[0]) not in ("head", "tail", "grep", "jq", "wc")):
            return None
        result.append(segment)
    return result


def _literal_input(line):
    """Identify the consumer and delimiter, never a general command substitution."""
    import re

    marker = re.search(r"""(?<!<)<<(-?)[ \t]*(?:'([\w.-]+)'|"([\w.-]+)"|\\([\w.-]+))(?=$|[ \t;&|])""", line)
    if not marker:
        return None
    header, rest = line[:marker.start()], line[marker.end():]
    nested = re.search(r"""(?<!\S)(--body|-b|--message|-m)(?:[ \t]+|=)"\$\(cat[ \t]*$""", header)
    if nested:
        header = header[:nested.start()] + nested[1] + ' ""'
        if rest.strip():
            return None
    before = _segments(header)
    header += rest
    segments = _segments(header)
    if not before or not segments or not segments[len(before) - 1]:
        return None
    words = segments[len(before) - 1]
    tool = _executable(words[0])
    flag = nested[1] if nested else None
    if tool == "gh" and ("pr" in words or "issue" in words):
        if flag not in (None, "--body", "-b"):
            return None
        if not flag and not any(arg in ("--body-file", "--body-file=-", "-F") for arg in words):
            return None
    elif tool == "gh" and "api" in words:
        if nested or not any(arg.endswith("=@-") for arg in words):
            return None
    elif tool == "git" and words[1:2] in (["commit"], ["interpret-trailers"]):
        if flag not in (None, "--message", "-m"):
            return None
    elif nested or tool not in ("bb", "cat", "python", "python3"):
        return None
    return header, marker[2] or marker[3] or marker[4], bool(marker[1]), tool, bool(nested)


def _python_input(body):
    """Keep executable Python visible, ignoring only full-line comment tokens."""
    import io
    import tokenize

    source = "\n".join(body)
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT and not token.line[:token.start[1]].strip():
                body[token.start[0] - 1] = ""
    except (IndentationError, tokenize.TokenError):
        return source
    return "\n".join(body)


def _standalone_line(line):
    """A complete line of simple commands cannot capture a later here-document."""
    import re

    if not line.strip() or line.lstrip().startswith("#"):
        return True
    if re.match(r"[ \t]*(?:(?:for|while)\b.*;[ \t]*done|if\b.*;[ \t]*fi)[ \t]*$", line):
        return True
    return _segments(line) is not None


def _powershell_data(cmd):
    """Here-strings are data unless the same command can run them."""
    import re

    stripped = re.sub(r"""(?s)@'[ \t]*\r?\n.*?\r?\n'@|@"[ \t]*\r?\n(?:(?!\$\().)*?\r?\n"@""", "''", cmd)
    if re.search(r"(?i)(?<![\w.-])(iex|invoke-expression|pwsh|powershell|cmd|bash|sh|python3?|node)(?![\w-])", stripped):
        return cmd
    return stripped


def _commands_only(command):
    """Consume a proven top-level prefix. Keep all input from the first ambiguous context."""
    if "<<" not in command:
        return command
    lines = iter(command.replace("\r\n", "\n").split("\n"))
    result = []
    for line in lines:
        # An even number of backslashes is literal text, not a continuation.
        while (len(line) - len(line.rstrip("\\"))) % 2:
            line = line[:-1] + next(lines, "")
        if "<<" not in line and _standalone_line(line):
            result.append(line)
            continue
        literal = _literal_input(line)
        if not literal:
            result.append(line)
            result.extend(lines)
            break
        header, delimiter, strip_tabs, tool, nested = literal
        body = []
        for body_line in lines:
            if (body_line.lstrip("\t") if strip_tabs else body_line) == delimiter:
                break
            body.append(body_line)
        else:
            return command
        if nested:
            end = next(lines, "").lstrip()
            if not end.startswith(')"'):
                # Extra commands within the substitution are executable.
                result.extend((header, end))
                result.extend(lines)
                break
            header += end[2:]
        result.append(header)
        if tool in ("python", "python3"):
            result.append(_python_input(body))
        if not _standalone_line(header):
            result.extend(lines)
            break
    return "\n".join(result)


def _shell_text(command):
    """Keep quoted arguments intact. Descriptor duplication is not a pipeline or a ref."""
    import re

    quoted = r"""'[^']*'|"(?:\\.|[^"\\])*\""""
    redirect = r"""(?<!\S)(?:\d+|\*)?(?:>&\d+|>>?[ \t]*(?:"[^"$\x60]*"|'[^']*'|[^\s;&|()$'"\x60]+))(?=$|[\s;&|)])"""
    command = re.sub(quoted + "|(" + redirect + ")",
                     lambda m: " " if m[1] else m[0], command)
    # shlex consumes backslashes in unquoted Windows executable paths.
    return re.sub(r"""\\(?!["'\\])""", r"\\\\", command)


def _shell_segments(command, depth=0):
    """Keep quoted arguments together and also examine nested shell programs."""
    import shlex

    if depth > 8:
        raise ValueError("Shell nesting too deep")
    separators = ";&|\n()" + chr(96)
    lexer = shlex.shlex(_shell_text(command) + "\n",
                        posix=True, punctuation_chars=separators)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    segment = []
    for token in lexer:
        if token and not token.strip(separators):
            if segment:
                yield segment
                for nested in _nested_commands(segment):
                    yield from _shell_segments(nested, depth + 1)
                segment = []
        else:
            segment.append(token)


def _command_segments(command):
    """Yield segments as they parse, so an early guarded command is still found."""
    try:
        yield from _shell_segments(command)
    except ValueError:
        import re

        # An apostrophe in a full-line comment is not an open quote.
        yield from _shell_segments(re.sub(r"(?m)^[ \t]*#.*$", "", command))


def _visibly_guarded(command):
    """Search text the shell parser cannot read for a complete guarded command."""
    import re

    # Also read each quoted value as one word, so a path with a space stays an option value.
    joined = re.sub(r"""(?<![^\s=])(?:"[^"\n]*"|'[^'\n]*')""", lambda m: m[0].replace(" ", "_"), command)
    texts = [re.sub(r"""['"\x60]""", "", value) for value in (command, joined)]
    end = r"(?![\w-])"
    bb = r"(?:(?<![\w.-])bb(?:\.exe|\.cmd)?|\$\{?(?:env:)?bb_cli\}?)"
    git = (r"(?<![\w.-])git(?:\.exe)?(?:\s+(?:-[cC]|--git-dir|--work-tree|--namespace)\s+\S+"
           r"|\s+--?[\w-]+(?:=\S+)?)*")
    repo = r"(?:\s+(?:-R|--repo)(?:=|\s*)\S+)*"
    gh = r"(?<![\w.-])gh(?:\.exe)?" + repo
    pattern = re.compile(
        rf"(?i){bb}\s+thread\s+(?:(?:spawn|create|new){end}|fork{end}[^\n;&|]*--prompt)"
        rf"|{git}\s+push{end}"
        rf"|{gh}\s+pr{repo}\s+(?:merge|ready){end}"
        rf"|{gh}\s+api{end}(?=[^\n;&|]*PUT)[^\n;&|]*/pulls/[^\s/]+/merge"
    )
    return any(pattern.search(text) for text in texts)


def _commits(command):
    """Find git commit or push. Roles that are read-only or file-scoped never run either."""
    import re

    try:
        for args in _command_segments(command):
            for index, value in enumerate(args):
                if _executable(value) != "git":
                    continue
                rest = args[index + 1:]
                while rest and rest[0].startswith("-"):
                    takes_value = rest[0] in ("-c", "-C", "--git-dir", "--work-tree", "--namespace")
                    rest = rest[2 if takes_value else 1:]
                if rest[:1] in (["commit"], ["push"]):
                    return True
    except ValueError:
        return bool(re.search(r"(?i)\bgit(?:\.exe)?(?:\s+-[cC]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+(?:commit|push)(?![\w-])",
                              re.sub(r"""['"]""", "", command)))
    return False


def _needs_inspection(lower):
    # Both entry points must route thread commands through the same argument parser.
    return "thread" in lower or any(word in lower for word in ("spawn", "push", "merge", "ready"))


def _raw_role_launch(args):
    if len(args) < 2 or args[0] != "thread":
        return False
    verb, options = args[1], args[2:]
    if options in (["-h"], ["--help"]):
        return False
    if verb == "fork":
        if not any(arg.partition("=")[0] in ("--prompt", "--prompt-file") for arg in options):
            return False  # No first turn on an idle fork.
    elif verb not in ("spawn", "create", "new"):
        return False
    titles = []
    for i, arg in enumerate(options):
        if arg == "--title":
            titles.append(options[i + 1] if i + 1 < len(options) else "")
        elif arg.startswith("--title="):
            titles.append(arg.partition("=")[2])
    return len(titles) != 1 or not titles[0].startswith(("feature: ", "advisor: "))


def _directory(cwd, target):
    """Resolve a literal directory argument. Return None when the shell alone knows it."""
    import re

    path = os.path.expandvars(os.path.expanduser(target))
    if cwd is None or path == "-" or "$" in path or "%" in path or chr(96) in path:
        return None
    if os.name == "nt":
        path = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:/", path)
    path = os.path.abspath(os.path.join(cwd, path))
    return path if os.path.isdir(path) else None


def _moved(args, cwd):
    """The directory after this segment."""
    import re

    words = list(args)
    while words and re.match(r"[A-Za-z_]\w*=", words[0]):
        words = words[1:]
    verb = words[0].casefold() if words else ""
    if verb == "popd":
        return None
    if verb not in ("cd", "pushd", "set-location", "sl", "chdir"):
        return cwd
    paths = [word for word in words[1:] if word == "-" or not word.startswith("-")]
    return _directory(cwd, paths[-1] if paths else "~")


UNKNOWN_TARGET = "Cannot tell which repository this targets. Use a literal directory and the default repository."


def _mutation_guard(identity):
    role = identity()
    if role.get("EB_COMPONENT_RUN") or role.get("EB_IDENTITY_UNRESOLVED"):
        return "Blocked bb thread change: this role cannot change thread metadata or state."
    return None


def _inspect_segment(args, cwd, env, scan, clean, audit, foreign=False, identity=None):
    import shlex

    for i, value in enumerate(args):
        tool = _executable(value)
        tail = args[i + 1:]
        if tool == "bb" and _raw_role_launch(tail) and env.get("EB_DISPATCH_ACTIVE") != "1":
            return "Blocked raw role launch. Use python -B -m orchestrator dispatch."
        if identity and tool == "bb" and tail[:1] == ["thread"]:
            verb = next((word for word in tail[1:] if not word.startswith("-")), "")
            if verb in THREAD_MUTATIONS and (reason := _mutation_guard(identity)):
                return reason
        if tool == "git" and "push" in tail:
            while tail and tail[0].startswith("-"):
                option = tail.pop(0)
                if option in ("-c", "-C") and tail:
                    arg = tail.pop(0)
                    if option == "-C":
                        cwd = _directory(cwd, arg)
                elif option.startswith(("--git-dir", "--work-tree")):
                    return "Push from the target worktree directly"
            if tail and tail[0] == "push":
                if cwd is None or foreign:
                    return UNKNOWN_TARGET
                reason = _push(cwd, tail[1:], scan)
                if reason:
                    return reason
        if tool == "gh" and "api" in tail and any("/pulls/" in a and a.rstrip("/").endswith("/merge")
                                                   for a in tail):
            if any(a.upper().split("=")[-1] in ("PUT", "-XPUT") for a in tail):
                return "Use gh pr merge with the audited head commit."
        if tool == "gh" and "pr" in tail:
            sub, _ = _pr_arguments(tail)
            if sub and (sub[0] == "merge" or (sub[0] == "ready" and "--undo" not in sub)):
                if cwd is None or foreign:
                    return UNKNOWN_TARGET
                root = _root(cwd)
                reason = clean(root) or audit(root, shlex.join(args[i:]))
                if reason:
                    return reason
    return None


def _component_writes(paths, env, payload):
    """Exact spelling, exact membership, no links, and no checkout other than the authorizing one."""
    root = env["EB_COMPONENT_ROOT"]
    inside = os.path.normcase(root)
    cwd = payload.get("cwd") or os.getcwd()
    if (not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd)
            or os.path.normcase(_root(os.path.realpath(cwd))) != inside):
        return "Blocked file write: the working directory is outside the component worktree."
    allowed = set(env["EB_ALLOWED_FILES"].split(","))
    for target in paths:
        refused = f"Blocked file write: '{target}' is outside the component scope."
        if not target or ".." in target.replace("\\", "/").split("/"):
            return refused
        absolute = os.path.normpath(os.path.join(cwd, target))
        try:
            relative = os.path.relpath(absolute, root).replace("\\", "/")
        except ValueError:
            return refused
        expected = os.path.join(root, *relative.split("/"))
        if relative not in allowed or os.path.normcase(os.path.realpath(absolute)) != os.path.normcase(expected):
            return refused
    return None


def _writes(tool, cmd, path, env, payload):
    if env.get("EB_ROLE_READONLY") == "1":
        if env.get("EB_IDENTITY_UNRESOLVED"):
            return "Blocked file write: active role is read-only; the bb identity of this thread is unresolved."
        return "Blocked file write: active role is read-only."
    if not env.get("EB_ALLOWED_FILES"):
        return None
    paths = [path] if path else []
    if tool == "apply_patch":
        import re
        paths = re.findall(r"(?m)^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", cmd)
    if not paths:
        return "Missing write target"
    if env.get("EB_COMPONENT_ROOT"):
        return _component_writes([target.rstrip("\r") for target in paths], env, payload)
    cwd = _cwd_from_payload(payload)
    for target in paths:
        reason = _check_write_guard(_root(cwd), os.path.join(cwd, target.strip()), env)
        if reason:
            return reason
    return None


def evaluate_pre_tool(
    provider: str,
    payload: dict,
    *,
    env: dict[str, str] | None = None,
    gitleaks_fn=_check_gitleaks,
    clean_tree_fn=_check_clean_tree,
    merge_audit_fn=_check_merge_audit,
    bb_call=None,
) -> str | None:
    """Return a block reason string, or None to allow."""
    cur_env = env if env is not None else os.environ
    tool_name, cmd, file_path = _extract_tool_info(provider, payload)
    resolved = []

    def identity():
        # At most one role resolution, so at most one bb lookup, per hook.
        if not resolved:
            resolved.append(_role_environment(payload, cur_env, bb_call))
        return resolved[0]

    if tool_name in WRITE_TOOLS:
        return _writes(tool_name, cmd, file_path, identity(), payload)
    if tool_name not in SHELL_TOOLS or not cmd:
        return None
    if tool_name == "powershell" and ("@'" in cmd or '@"' in cmd):
        cmd = _powershell_data(cmd)
    cmd = _commands_only(cmd)
    if "\\\n" in cmd:
        import re

        cmd = re.sub(r"(?<!\\)((?:\\\\)*)\\\n", r"\1", cmd)
    cmd = cmd.replace(chr(96) + "\n", "")
    if tool_name == "powershell":
        # A backtick escapes a character here. It never starts a substitution.
        for quote in "\"'":
            cmd = cmd.replace(chr(96) + quote, " ")
        cmd = cmd.replace(chr(96), "")
    lower = cmd.casefold()
    scoped = cur_env.get("BB_THREAD_ID") or cur_env.get("EB_ROLE_READONLY") == "1" or cur_env.get("EB_ALLOWED_FILES")
    if scoped and ("commit" in lower or "push" in lower) and _commits(cmd):
        role = identity()
        if role.get("EB_ROLE") or role.get("EB_ROLE_READONLY") == "1" or role.get("EB_ALLOWED_FILES"):
            return "Blocked git commit/push: this role does not commit."
    if not _needs_inspection(cmd.casefold()):
        return None
    cwd = _cwd_from_payload(payload)
    try:
        segments = _command_segments(cmd)
        foreign = False
        if "GH_" in cmd or "GIT_" in cmd:
            import re

            # These point git at another repository or history than the one scanned.
            foreign = bool(re.search(r"\bGIT_(?:DIR|WORK_TREE|COMMON_DIR|NAMESPACE)\b\s*=", cmd))
            for name, value in re.findall(r"""\bGH_(REPO|HOST)\b\s*=\s*["']?([^\s"';&|]*)""", cmd):
                foreign = foreign or value != ("dystrophyless/earsburning" if name == "REPO" else "github.com")
        while True:
            try:
                args = next(segments, None)
            except ValueError:
                # Only the parser failed. Words in message text are no reason to block.
                if _visibly_guarded(cmd):
                    return "Cannot verify command or required evidence. Run the guarded command on its own."
                break
            if args is None:
                break
            reason = _inspect_segment(args, cwd, cur_env, gitleaks_fn, clean_tree_fn, merge_audit_fn, foreign,
                                      identity if cur_env.get("BB_THREAD_ID") else None)
            if reason:
                return reason
            cwd = _moved(args, cwd)
    except Exception:
        return "Cannot verify command or required evidence"
    return None


def evaluate_stop(
    provider: str,
    payload: dict,
    *,
    env: dict[str, str] | None = None,
    base: str = "origin/main",
    bb_call=None,
) -> str | None:
    """Return a continuation reason if Dev left test-theater defects, else None."""
    if payload.get("continuationActive") or payload.get("stop_hook_active"):
        return None
    cur_env = _role_environment(payload, env if env is not None else os.environ, bb_call)
    if cur_env.get("EB_ROLE") not in DEV_ROLES:
        return None
    from pathlib import Path

    cwd = Path(cur_env.get("EB_COMPONENT_ROOT") or _root(_cwd_from_payload(payload)))
    gates = _load_gates()
    errors = gates.check_test_quality(cwd, base=base, include_uncommitted=True)
    if errors:
        return "Fix test-quality gate findings before finishing:\n" + "\n".join(errors)
    return None


def format_response(provider: str, event: str, block_reason: str | None) -> tuple[int, str, str]:
    """Return (exit_code, stdout, stderr) in the provider's exact hook protocol."""
    if not block_reason:
        return 0, '{"decision": "allow"}' if provider == "antigravity" else "", ""
    if provider == "claude":
        return 2, "", block_reason + "\n"
    import json

    decision = "block"
    if provider == "antigravity":
        decision = "deny" if event == "PreToolUse" else "continue"
    return 0, json.dumps({"decision": decision, "reason": block_reason}), ""


def _decode_payload(raw):
    """Use CPython's JSON scanner without importing the encoder on every tool call."""
    try:
        from _json import make_scanner

        class Decoder:
            strict = True
            object_hook = object_pairs_hook = None
            parse_float = parse_constant = float
            parse_int = int

        data = raw.strip()
        payload, end = make_scanner(Decoder)(data, 0)
        if end == len(data) and isinstance(payload, dict):
            return payload
    except (ImportError, AttributeError, TypeError, ValueError, StopIteration):
        pass
    import json

    try:
        payload = json.loads(raw)
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _fast_allow(provider, event, payload):
    """Only skip policy checks for simple reads, independent of provider metadata."""
    if event == "Stop":
        return not os.environ.get("BB_THREAD_ID") and os.environ.get("EB_ROLE") not in DEV_ROLES
    if event != "PreToolUse":
        return True
    tool, cmd, _ = _extract_tool_info(provider, payload)
    if tool not in SHELL_TOOLS or not cmd:
        return False
    lower = cmd.casefold()
    # Conservative prefilter only. Send every potential integration to the full
    # checks, regardless of where it occurs in a pipeline.
    return not (_needs_inspection(lower) or any(word in lower for word in ("commit", "\\\n", chr(96))))


def main(argv: list[str] | None = None, *, stdin_text: str | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["pre-push"]:
        reason = _native_push(sys.stdin)
        if reason:
            print(reason, file=sys.stderr)
            return 1
        return 0
    if len(args) < 2 or args[0] not in ("claude", "codex", "antigravity"):
        return 0
    provider, event = args[0], args[1]
    raw = stdin_text if stdin_text is not None else sys.stdin.read()
    payload = _decode_payload(raw)
    if _fast_allow(provider, event, payload):
        if provider == "antigravity":
            sys.stdout.write('{"decision": "allow"}')
        return 0

    if event == "PreToolUse":
        reason = evaluate_pre_tool(provider, payload)
    elif event == "Stop":
        reason = evaluate_stop(provider, payload)
    else:
        reason = None

    code, out, err = format_response(provider, event, reason)
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
