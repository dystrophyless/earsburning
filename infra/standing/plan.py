"""Review DEV-only additive plans without publishing account data."""
import hashlib
import json
import os
import sys


def review(plan, commit, approved):
    changes = {}
    for row in plan["resource_changes"]:
        if row["mode"] != "managed" or row["change"]["actions"] == ["no-op"]:
            continue
        if row["change"]["actions"] != ["create"]:
            raise ValueError("Review drift and non-additive changes manually")
        print("create", row["address"])
        changes[row["address"]] = row["change"]
    if not changes:
        raise ValueError("No additions")
    payload = json.dumps([commit, changes], sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    print("Plan fingerprint", digest)
    if approved and approved != digest:
        raise ValueError("Changed plan or commit")
    return digest


if __name__ == "__main__":
    review(json.load(sys.stdin), os.environ["GITHUB_SHA"], os.environ["APPROVED"])
