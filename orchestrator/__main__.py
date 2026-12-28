"""Standalone role-policy and watchdog CLI for earsburning."""
import sys


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "hook":
        from . import hooks

        return hooks.main(raw[1:])
    if raw and raw[0] == "watch":
        from . import watchdog

        return watchdog.main(raw[1:])
    if raw and raw[0] == "gate":
        from . import gates

        return gates.main(raw[1:])
    if raw and raw[0] == "dispatch":
        from . import dispatch

        return dispatch.main(raw[1:])
    if raw and raw[0] == "bridge":
        from .bridge import app  # loaded only for this command

        return app.main(raw[1:])
    import argparse
    from . import policy

    parser = argparse.ArgumentParser(prog="python -m orchestrator", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("roles", help="Validate and list the repository role policy offline")
    commands.add_parser("bb-check", help="Verify the role catalog in this bb environment")
    args = parser.parse_args(raw)
    if args.command == "roles":
        return policy.cli_roles()
    return policy.cli_bb_check()


if __name__ == "__main__":
    raise SystemExit(main())
