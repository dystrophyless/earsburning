"""Manual HTTPS smoke check. Run again with --verify after replacing the task."""

import argparse
import json
import secrets
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import ops
import pilot


def post(data, expected, origin=ops.ORIGIN):
    request = Request(
        ops.ORIGIN + "/events/suite-v2",
        json.dumps(data).encode(),
        {"Content-Type": "application/json", "Origin": origin},
    )
    try:
        with urlopen(request, timeout=10) as response:
            status = response.status
    except HTTPError as exc:
        status = exc.code
    if status != expected:
        raise RuntimeError(f"Expected {expected}, received {status}")


def exercise(db):
    code = ops.issue(db, qa=True)
    opened = dict(
        version=pilot.VERSION,
        visit=secrets.token_hex(12),
        seq=1,
        event="opened",
        invite=code,
    )
    choice = dict(
        opened, seq=2, event="plan_chosen", plan="Starter", x=True, extra=0, price=48
    )
    confirmation = dict(choice, seq=3, event="intent_confirmed")
    post(opened, 403, origin="https://example.org")
    post(dict(choice, price=49), 400)
    for data in [opened, choice, confirmation, confirmation]:
        post(data, 204)
    return pilot.digest(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", help="SHA-256 from the previous smoke check")
    args = parser.parse_args()
    db = ops.table()
    key = args.verify or exercise(db)
    result = ops.report(db, qa_hash=key)
    if result["first_by_monthly_price_usd"] != {48: 1}:
        raise RuntimeError("Expected one isolated Starter + X confirmation")
    print("Passed. QA hash for restart check (valid one hour)", key)
