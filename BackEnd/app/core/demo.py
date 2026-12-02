"""Public demo mode (DEMO_MODE=true).

Everyone who opens the public demo signs in with the same published accounts, so actions that would break
the demo for the next visitor are refused: changing or resetting passwords, roles and permissions, company
settings, email templates, sending email and file uploads. The demo logins themselves cannot be deactivated
or given a different email. Everything else stays usable; the nightly reset (scripts/demo_reset.py) restores
the demo data.
"""

from fastapi import Depends

from app.core.config import settings
from app.exceptions import PermissionDeniedError

# The one-click logins on the sign-in page (created by app.seed); they must keep working for every visitor.
DEMO_LOGIN_EMAILS = frozenset({"admin@example.com", "hr@example.com", "rahul.verma@example.com"})


def ensure_not_demo(action: str) -> None:
    """Refuse `action` (e.g. "Changing passwords") while the public demo is running."""
    if settings.DEMO_MODE:
        raise PermissionDeniedError(f"{action} is disabled in the public demo.", code="demo_mode")


def forbid_in_demo(action: str):
    """Route dependency form of ensure_not_demo: dependencies=[forbid_in_demo("Changing passwords")]."""

    def _check() -> None:
        ensure_not_demo(action)

    return Depends(_check)


def protect_demo_login(email: str, action: str) -> None:
    """Refuse `action` on one of the shared demo logins (other accounts are unaffected)."""
    if email.lower() in DEMO_LOGIN_EMAILS:
        ensure_not_demo(f"{action} for the demo sign-in accounts")
