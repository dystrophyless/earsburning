"""Restore a PostgreSQL custom-format dump without ever dropping a database."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import common

DB_NAME_RE = re.compile(r"^discover(?:_(?:before|restore)_[0-9]{8}t[0-9]{6}z)?$")


class _RestoreError(RuntimeError):
    """Internal failure raised after preflight checks pass."""


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")


def _safe_db_name(name: str) -> str:
    if not DB_NAME_RE.fullmatch(name):
        raise _RestoreError(f"refused invalid database name: {name!r}")
    return name


def _psql(
    settings: common.Settings,
    tag: str,
    sql: str,
    run: Callable[..., Any],
    *,
    db: str = "postgres",
    tuples_only: bool = False,
) -> Any:
    args = [
        "exec",
        "-T",
        "postgres",
        "psql",
        "-U",
        "discover",
        "-d",
        db,
        "-v",
        "ON_ERROR_STOP=1",
    ]
    if tuples_only:
        args.extend(["-t", "-A"])
    return run(
        common.compose(settings, tag, *args),
        input=sql,
        capture_output=True,
        text=True,
        check=False,
    )


def _list_databases(
    settings: common.Settings,
    tag: str,
    run: Callable[..., Any],
) -> list[str] | None:
    res = _psql(
        settings,
        tag,
        "SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname;\n",
        run,
        tuples_only=True,
    )
    if res.returncode != 0:
        return None
    return [line.strip() for line in (res.stdout or "").splitlines() if line.strip()]


def _stop_app(
    settings: common.Settings,
    tag: str,
    run: Callable[..., Any],
) -> Any:
    return run(
        common.compose(settings, tag, "stop", "app"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )


def _verify_dump(
    settings: common.Settings,
    tag: str,
    dump: Path,
    run: Callable[..., Any],
) -> str | None:
    if not dump.is_file():
        return f"dump file not found: {dump}"
    try:
        size = dump.stat().st_size
    except OSError:
        return f"cannot read dump file: {dump}"
    if size <= 0:
        return f"dump file is empty: {dump}"
    try:
        with dump.open("rb") as dump_fh:
            list_res = run(
                common.compose(
                    settings,
                    tag,
                    "exec",
                    "-T",
                    "postgres",
                    "pg_restore",
                    "--list",
                ),
                stdin=dump_fh,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=False,
            )
    except OSError:
        return f"cannot open dump file: {dump}"
    if list_res.returncode != 0:
        return f"pg_restore --list failed (exit {list_res.returncode})"
    return None


def _report_failure(
    settings: common.Settings,
    tag: str,
    run: Callable[..., Any],
    *,
    reason: str,
    discover_existed: bool | None,
    renamed_existing: bool,
    promoted: bool,
    before_name: str,
    restore_name: str,
) -> int:
    try:
        stop_res = _stop_app(settings, tag, run)
        stop_note = "" if stop_res.returncode == 0 else f" (stop exited {stop_res.returncode})"
    except Exception:
        stop_note = " (stop raised an error)"

    rename_back_failed = False
    if promoted:
        try:
            back_res = _psql(
                settings,
                tag,
                f"ALTER DATABASE discover RENAME TO {_safe_db_name(restore_name)};\n",
                run,
            )
            rename_back_failed = back_res.returncode != 0
        except Exception:
            rename_back_failed = True

    lines = [
        f"restore failed: {reason}",
        f"app is stopped{stop_note}.",
    ]
    if rename_back_failed:
        detail = (
            f"discover is the unverified restored copy (failed to rename it back to {restore_name})."
        )
        if renamed_existing:
            detail += f" Saved previous database: {before_name}."
        lines.append(detail)
    elif renamed_existing or discover_existed is False:
        if renamed_existing:
            lines.append(f"discover is absent. Saved previous database: {before_name}.")
        else:
            lines.append("discover is absent. No saved discover_before_* database exists.")
    else:
        lines.append("discover is untouched.")

    try:
        dbs = _list_databases(settings, tag, run)
    except Exception:
        dbs = None
    if dbs is None:
        lines.append("Databases: unable to list databases.")
    else:
        lines.append("Databases: " + (", ".join(dbs) if dbs else "(none)"))

    print("\n".join(lines), file=sys.stderr)
    return 1


def restore(
    dump: Path,
    settings: common.Settings,
    run: Callable[..., Any] = subprocess.run,
    check: Callable[..., bool] = common.healthy,
) -> int:
    """Restore dump into a fresh database and switch app to it.

    Never drops a database.

    Exit codes:
      0 - restored, migrated, started, and healthy
      2 - busy or refused before stopping app (nothing changed)
      1 - failed after step 1 (app stopped; state printed to stderr)
    """
    dump_path = Path(dump)
    try:
        lock_ctx = common.operations_lock(settings, wait=0.0)
        lock_ctx.__enter__()
    except common.Busy as exc:
        print(f"restore refused: {exc}", file=sys.stderr)
        return 2

    try:
        try:
            tag = common.current_release(settings)
        except common.Refused as exc:
            print(f"restore refused: {exc}", file=sys.stderr)
            return 2
        if not tag:
            print("restore refused: no active release recorded in release.env", file=sys.stderr)
            return 2

        problem = _verify_dump(settings, tag, dump_path, run)
        if problem is not None:
            print(f"restore refused: {problem}", file=sys.stderr)
            return 2

        stamp = _utc_stamp()
        before_name = _safe_db_name(f"discover_before_{stamp}")
        restore_name = _safe_db_name(f"discover_restore_{stamp}")

        discover_existed: bool | None = None
        renamed_existing = False
        promoted = False

        try:
            stop_res = _stop_app(settings, tag, run)
            if stop_res.returncode != 0:
                raise _RestoreError(f"failed to stop app (exit {stop_res.returncode})")

            exists_res = _psql(
                settings,
                tag,
                "SELECT 1 FROM pg_database WHERE datname = 'discover';\n",
                run,
                tuples_only=True,
            )
            if exists_res.returncode != 0:
                raise _RestoreError(
                    f"failed to check whether discover exists (exit {exists_res.returncode})"
                )
            discover_existed = bool((exists_res.stdout or "").strip())

            if discover_existed:
                rename_old_res = _psql(
                    settings,
                    tag,
                    f"ALTER DATABASE discover RENAME TO {before_name};\n",
                    run,
                )
                if rename_old_res.returncode != 0:
                    raise _RestoreError(
                        f"failed to rename discover to {before_name} "
                        f"(exit {rename_old_res.returncode})"
                    )
                renamed_existing = True

            create_res = _psql(
                settings,
                tag,
                f"CREATE DATABASE {restore_name};\n",
                run,
            )
            if create_res.returncode != 0:
                raise _RestoreError(
                    f"failed to create {restore_name} (exit {create_res.returncode})"
                )

            with dump_path.open("rb") as dump_fh:
                restore_res = run(
                    common.compose(
                        settings,
                        tag,
                        "exec",
                        "-T",
                        "postgres",
                        "pg_restore",
                        "-U",
                        "discover",
                        "-d",
                        restore_name,
                        "--exit-on-error",
                        "--no-owner",
                    ),
                    stdin=dump_fh,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    check=False,
                )
            if restore_res.returncode != 0:
                raise _RestoreError(
                    f"pg_restore into {restore_name} failed (exit {restore_res.returncode})"
                )

            migrate_res = run(
                common.compose(
                    settings,
                    tag,
                    "run",
                    "--rm",
                    "--no-deps",
                    "-e",
                    f"EB_DATABASE_URL=postgresql://discover@127.0.0.1:5432/{restore_name}",
                    "migrate",
                ),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=False,
            )
            if migrate_res.returncode != 0:
                raise _RestoreError(
                    f"migration on {restore_name} failed (exit {migrate_res.returncode})"
                )

            count_res = _psql(
                settings,
                tag,
                "SELECT count(*) FROM users;\n",
                run,
                db=restore_name,
                tuples_only=True,
            )
            if count_res.returncode != 0:
                raise _RestoreError(
                    f"failed to count users in {restore_name} (exit {count_res.returncode})"
                )
            raw_count = (count_res.stdout or "").strip()
            try:
                user_count = int(raw_count)
            except ValueError:
                raise _RestoreError(
                    f"unexpected users count from {restore_name}: {raw_count!r}"
                ) from None

            promote_res = _psql(
                settings,
                tag,
                f"ALTER DATABASE {restore_name} RENAME TO discover;\n",
                run,
            )
            if promote_res.returncode != 0:
                raise _RestoreError(
                    f"failed to rename {restore_name} to discover "
                    f"(exit {promote_res.returncode})"
                )
            promoted = True

            up_res = run(
                common.compose(settings, tag, "up", "-d", "app"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=False,
            )
            if up_res.returncode != 0:
                raise _RestoreError(f"failed to start app (exit {up_res.returncode})")

            if not check(settings, tag, run=run):
                raise _RestoreError("health check failed after restore")
        except Exception as exc:
            return _report_failure(
                settings,
                tag,
                run,
                reason=str(exc),
                discover_existed=discover_existed,
                renamed_existing=renamed_existing,
                promoted=promoted,
                before_name=before_name,
                restore_name=restore_name,
            )

        set_aside = before_name if renamed_existing else "none"
        print(f"restore succeeded: users={user_count} set_aside={set_aside}")
        return 0
    finally:
        lock_ctx.__exit__(None, None, None)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: restore.py <dump-file>", file=sys.stderr)
        return 2
    try:
        settings = common.load_settings()
    except common.Refused as exc:
        print(f"restore refused: {exc}", file=sys.stderr)
        return 2
    return restore(Path(args[0]), settings)


if __name__ == "__main__":
    raise SystemExit(main())
