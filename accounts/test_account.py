"""
Temporary test account, used while emailed codes cannot be sent from the server.

The account details come only from environment variables (TEST_ACCOUNT_EMAIL,
TEST_ACCOUNT_MOBILE, TEST_ACCOUNT_PASSWORD, optional TEST_ACCOUNT_NAME), never from
the code. After every `migrate` the account is created or updated to match them,
and it signs in with email/mobile + password only (no emailed code).
Remove the variables (or set them empty) to switch this off.
"""

import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def test_account_enabled():
    return bool(settings.TEST_ACCOUNT_EMAIL and settings.TEST_ACCOUNT_PASSWORD)


def is_test_account(user):
    return test_account_enabled() and (user.email or "").lower() == settings.TEST_ACCOUNT_EMAIL


def ensure_test_account(**kwargs):
    """post_migrate hook: create or update the test account from the environment."""
    if not test_account_enabled():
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
