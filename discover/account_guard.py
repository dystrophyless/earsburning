"""Coordinate account-owned writes with cleanup in the database holding users."""
import re

USER_ACCOUNT = re.compile(r"^u[0-9a-f]{16}$")

AUTH_BY_EMAIL = ("sessions", "email_codes", "login_failures")
AUTH_BY_ACCOUNT = ("referral_codes", "signup_attribution", "signup_sessions")
DATA_BY_ACCOUNT = (
    "feeds", "setups", "decisions", "profiles", "post_scores", "fit_matches",
    "brand_competitors", "collected_posts", "collected_channels", "collected_status",
    "collected_gone", "billing_access", "free_checks", "free_check_drafts", "trial_reminders",
)
_ACCOUNT_TABLES = {*AUTH_BY_EMAIL, *AUTH_BY_ACCOUNT, *DATA_BY_ACCOUNT, "product_facts", "users"}
_OTHER_TABLES = {
    "collected_sources", "collected_spend", "discover_schema_migrations",
    "signup_email_sends", "signup_enrollments", "signup_slots",
    "signup_start_slots", "social_budget", "social_phrases", "source_status",
}


class AccountGone(LookupError):
    """The user row is absent when an account-owned write tries to hold it."""


def _postgres(db):
    return getattr(db, "dialect", "sqlite") == "postgres"


def has_users(db):
    if _postgres(db):
        return db.execute("SELECT to_regclass('users') IS NOT NULL").fetchone()[0]
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone() is not None


def _start_hold(db):
    if not _postgres(db) and not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    return has_users(db)


def _key_share(db):
    return " FOR KEY SHARE" if _postgres(db) else ""


def _after_hold():
    """Test hook called once a hold has completed."""


def hold_account(db, account):
    """Hold one user until the caller commits or rolls back."""
    if not USER_ACCOUNT.fullmatch(account):
        return
    if _start_hold(db):
        row = db.execute("SELECT 1 FROM users WHERE account=?" + _key_share(db), (account,)).fetchone()
        if row is None:
            raise AccountGone()
    _after_hold()


def hold_email(db, email) -> str | None:
    """Hold the user at this email and return its account in a database with users."""
    account = None
    if _start_hold(db):
        row = db.execute("SELECT account FROM users WHERE email=?" + _key_share(db), (email,)).fetchone()
        if row is None:
            raise AccountGone()
        account = row[0]
    _after_hold()
    return account


def hold_existing(db, accounts) -> set[str]:
    """Hold living user accounts in account order and keep server accounts."""
    accounts = set(accounts)
    if _start_hold(db):
        for account in sorted(account for account in accounts if USER_ACCOUNT.fullmatch(account)):
            row = db.execute("SELECT 1 FROM users WHERE account=?" + _key_share(db), (account,)).fetchone()
            if row is None:
                accounts.remove(account)
    _after_hold()
    return accounts


def fact_key_account(product):
    """Return the account embedded in a profile fact key, if any."""
    parts = product.split(":", 2)
    if len(parts) == 3 and parts[0] == "profile":
        return parts[1] or None
    return None


def _tables(db):
    if _postgres(db):
        rows = db.execute(
            "SELECT c.relname FROM pg_catalog.pg_class c "
            "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = ANY(current_schemas(false)) AND c.relkind IN ('r', 'p', 'f')"
        )
    else:
        rows = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*'")
    return {row[0] for row in rows}


def unclassified_tables(db) -> list[str]:
    return sorted(_tables(db) - _ACCOUNT_TABLES - _OTHER_TABLES)


def missing_tables(db) -> list[str]:
    return sorted(_ACCOUNT_TABLES - _tables(db))
