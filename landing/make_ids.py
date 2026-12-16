#!/usr/bin/env python3
"""Print personal link ids for the recruitment register (measurement freeze).

    python landing/make_ids.py 30 founder >> register.csv

Each id is 128 random bits as 22 base64url characters. Keep the register
private and outside the repository; freeze it before the first message.
"""

import secrets
import sys

COHORTS = {"founder", "internal", "course", "qa", "friend"}


def main() -> None:
    if len(sys.argv) != 3 or not sys.argv[1].isdigit() or sys.argv[2] not in COHORTS:
        sys.exit(f"usage: make_ids.py COUNT COHORT   (COHORT: {', '.join(sorted(COHORTS))})")
    for _ in range(int(sys.argv[1])):
        print(f"{secrets.token_urlsafe(16)},{sys.argv[2]}")


if __name__ == "__main__":
    main()
