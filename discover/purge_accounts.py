"""Check or remove the accounts created by one signup-limit live check."""
import argparse
import os
import re
import sys
import time
from hashlib import sha256

from . import db as database
from .account_guard import (
    AUTH_BY_ACCOUNT, AUTH_BY_EMAIL, DATA_BY_ACCOUNT, USER_ACCOUNT,
    has_users, missing_tables, unclassified_tables,
)
from .auth import EMAIL_RE, _write


class Refused(Exception):
    """A database or account does not qualify for cleanup."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default errors can echo addresses and other supplied values.
        self.exit(2, "Invalid cleanup arguments. See --help.\n")


def _arguments(argv):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--domain", required=True, help="domain used for the live check")
    parser.add_argument("--run", required=True, metavar="RUN", help="12 lowercase hex characters")
    parser.add_argument("--since", required=True, type=float, metavar="EPOCH", help="run start in Unix seconds")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--precheck", action="store_true", help="require all six run addresses to be unused")
    mode.add_argument("--email", action="extend", nargs="+", metavar="EMAIL=PROOF",
                      help="address and signup session proof for each HTTP 201 response")
    parser.add_argument("--apply", action="store_true", help="delete eligible accounts after checking the whole batch")
    args = parser.parse_args(argv)
    now = time.time()
    if (not re.fullmatch(r"[0-9a-f]{12}", args.run)
            or not now - 86400 <= args.since <= now + 300
            or args.precheck and args.apply):
        parser.error("")
    domain = args.domain.lower()
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", domain):
        parser.error("")
    allowed = [f"rt2-{args.run}-{index}@{domain}" for index in range(1, 7)]
    if any(len(email) > 254 or not EMAIL_RE.fullmatch(email) for email in allowed):
        parser.error("")
    proofs = dict.fromkeys(allowed) if args.precheck else {}
    for entry in args.email or ():
        email, _, proof = entry.partition("=")
        email = email.lower()
        if email not in allowed or email in proofs or not re.fullmatch(r"[0-9a-f]{64}", proof):
            parser.error("")
        proofs[email] = proof
    if not args.precheck and len(set(proofs.values())) != len(proofs):
        parser.error("")
    return args, proofs


def _users(db, emails):
    placeholders = ", ".join("?" for _ in emails)
    return db.execute(
        f"SELECT email, account, created FROM users WHERE email IN ({placeholders}) ORDER BY account", emails,
    ).fetchall()


def _lock_users(db, users):
    accounts = [account for _, account, _ in users]
    placeholders = ", ".join("?" for _ in accounts)
    db.execute(
        f"SELECT account FROM users WHERE account IN ({placeholders}) ORDER BY account FOR UPDATE", accounts,
    ).fetchall()


def _check_signup_proof(db, email, account, proof):
    sessions = db.execute("SELECT s.token FROM sessions s JOIN signup_sessions g ON g.token_hash=s.token "
                          "WHERE s.email=? AND g.account=?", (email, account)).fetchall()
    if not any(sha256(f"earsburning-signup-cleanup:{token_hash}".encode()).hexdigest() == proof
               for token_hash, in sessions):
        raise Refused("A listed account has no matching signup session.")


def _check_user(db, account, created, since):
    if not USER_ACCOUNT.fullmatch(account) or not created >= since:
        raise Refused("A listed account predates the run or has an invalid account ID.")
    for table in DATA_BY_ACCOUNT:
        if db.execute(f"SELECT 1 FROM {table} WHERE account=? LIMIT 1", (account,)).fetchone():
            raise Refused(f"A listed account has data in {table}.")
    prefix = f"profile:{account}:"
    if db.execute("SELECT 1 FROM product_facts WHERE substr(product, 1, ?)=? LIMIT 1",
                  (len(prefix), prefix)).fetchone():
        raise Refused("A listed account has profile facts.")
    if db.execute(
        "SELECT 1 FROM referral_codes AS code JOIN signup_attribution AS attribution ON attribution.ref=code.code "
        "WHERE code.account=? AND attribution.account<>? LIMIT 1", (account, account),
    ).fetchone():
        raise Refused("Another account used a listed account's referral code.")


def _auth_rows(db, users, operation):
    counts = {}
    for column, tables, values in (
        ("email", AUTH_BY_EMAIL, [email for email, _, _ in users]),
        ("account", AUTH_BY_ACCOUNT, [account for _, account, _ in users]),
    ):
        placeholders = ", ".join("?" for _ in values)
        for table in tables:
            cursor = db.execute(f"{operation} FROM {table} WHERE {column} IN ({placeholders})", values)
            if operation == "SELECT COUNT(*)":
                counts[table] = cursor.fetchone()[0]
    return counts


def _delete(db, users):
    _auth_rows(db, users, "DELETE")
    db.executemany("DELETE FROM users WHERE account=?", [(account,) for _, account, _ in users])


def _purge(path, proofs, since, *, precheck, apply):
    with _write(path) as db:
        if not has_users(db) or missing_tables(db):
            raise Refused("The database is missing required account tables.")
        if unclassified_tables(db):
            raise Refused("The database contains unclassified tables.")
        emails = tuple(proofs)
        users = _users(db, emails)
        if precheck:
            db.execute("SELECT token_hash FROM signup_sessions LIMIT 0")
            if users:
                raise Refused("At least one address for this run is already registered.")
            return {"users": 0}
        if len(users) != len(emails):
            raise Refused("At least one listed account is missing.")
        if database.is_postgres(path):
            _lock_users(db, users)
            if _users(db, emails) != users:
                raise Refused("A listed account changed while locking the batch.")
        for email, account, created in users:
            _check_user(db, account, created, since)
            _check_signup_proof(db, email, account, proofs[email])
        counts = _auth_rows(db, users, "SELECT COUNT(*)")
        counts["users"] = len(users)
        if apply:
            _delete(db, users)
        return counts


def main(argv=None):
    args, proofs = _arguments(argv)
    path = os.environ.get("EB_DATABASE_URL")
    if not path or database.is_postgres(path) and database.psycopg is None:
        print("Cleanup requires EB_DATABASE_URL and a working database driver.", file=sys.stderr)
        return 2
    try:
        counts = _purge(path, proofs, args.since, precheck=args.precheck, apply=args.apply)
    except Refused as exc:
        print(f"Cleanup refused. {exc}", file=sys.stderr)
        return 3
    except database.Error:
        print("Cleanup failed. The database operation did not complete.", file=sys.stderr)
        return 3
    for table, count in counts.items():
        print(f"{table} {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
