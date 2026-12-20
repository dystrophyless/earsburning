"""Standalone role-policy CLI for earsburning."""
import argparse

from . import policy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m orchestrator", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("roles", help="Validate and list the repository role policy offline")
    commands.add_parser("bb-check", help="Verify the role catalog in this bb environment")
    args = parser.parse_args(argv)
    if args.command == "roles":
        return policy.cli_roles()
    return policy.cli_bb_check()


if __name__ == "__main__":
    raise SystemExit(main())
