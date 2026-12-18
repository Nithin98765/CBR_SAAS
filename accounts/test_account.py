"""
Temporary test account, used while emailed codes cannot be sent from the server.

The test account (TEST_ACCOUNT_EMAIL / TEST_ACCOUNT_MOBILE, with built-in defaults in
settings) signs in with its normal password, checked against the database, but skips
the emailed code. The password is never in the code. If TEST_ACCOUNT_PASSWORD is set on
the server, the account is also created or updated after every `migrate`.
Set TEST_ACCOUNT_EMAIL=off on the server (or remove this file's use) to switch it off.
"""

import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def test_account_enabled():
    """Sign-in without the emailed code is on whenever a test email is configured."""
    return bool(settings.TEST_ACCOUNT_EMAIL)


def is_test_account(user):
    if not test_account_enabled():
        return False
    if (user.email or "").lower() == settings.TEST_ACCOUNT_EMAIL:
        return True
    return bool(settings.TEST_ACCOUNT_MOBILE) and user.mobile_number == settings.TEST_ACCOUNT_MOBILE


def describe_test_account():
    """One log line saying whether the test account is on (the email is masked, no password)."""
    if not test_account_enabled():
        return "Test account: OFF."
    name, _, domain = settings.TEST_ACCOUNT_EMAIL.partition("@")
    return f"Test account: ON for {name[:2]}***@{domain} (signs in without an emailed code)."


def ensure_test_account(**kwargs):
    """post_migrate hook: create or update the test account, only when a password is set on the server."""
    if not (test_account_enabled() and settings.TEST_ACCOUNT_PASSWORD):
        return

    from .models import CustomUser

    email = settings.TEST_ACCOUNT_EMAIL
    mobile = settings.TEST_ACCOUNT_MOBILE or None

    user = CustomUser.objects.filter(email__iexact=email).first()
    if user is None:
        user = CustomUser(email=email)

    # Use the mobile number only if no other account already has it.
    if mobile and CustomUser.objects.filter(mobile_number=mobile).exclude(pk=user.pk).exists():
        logger.warning("Test account: mobile number already belongs to another account; not set.")
        mobile = user.mobile_number

    user.full_name = settings.TEST_ACCOUNT_NAME or user.full_name or "Test User"
    user.mobile_number = mobile
    user.is_active = True
    user.is_email_verified = True
    user.set_password(settings.TEST_ACCOUNT_PASSWORD)
    user.save()
    logger.warning("Test account ready for %s (signs in without an emailed code).", email)
