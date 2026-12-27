
import json
import logging
import secrets
import urllib.error
import urllib.request

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import CustomUser, MobileOTP

logger = logging.getLogger(__name__)

OTP_VALIDITY = timedelta(minutes=5)
MAX_OTP_ATTEMPTS = 5
RESEND_COOLDOWN = timedelta(seconds=60)


class OTPError(Exception):
    """An OTP problem that the API can show to the user."""

    def __init__(self, message, status_code=400, retry_after=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after


EMAIL_SUBJECTS = {
    MobileOTP.OTPPurpose.EMAIL_VERIFICATION: "Verify your DISCUSS account",
    MobileOTP.OTPPurpose.LOGIN_OTP: "Your DISCUSS login code",
    MobileOTP.OTPPurpose.PASSWORD_RESET: "Your DISCUSS password code",
}


BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"


def _send_via_brevo(user, subject, body):
    """Send one plain-text email through Brevo's transactional email API."""
    payload = {
        "sender": {"name": settings.BREVO_SENDER_NAME, "email": settings.BREVO_SENDER_EMAIL},
        "to": [{"email": user.email, "name": user.full_name}],
        "subject": subject,
        "textContent": body,
    }
    request = urllib.request.Request(
        BREVO_SEND_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": settings.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
    except urllib.error.HTTPError as error:
        # Brevo explains the problem (bad key, unverified sender...) in the body; never log the key.
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Brevo rejected the email (HTTP {error.code}): {detail}") from None


def _send_otp_email(user, otp, purpose):
    minutes = int(OTP_VALIDITY.total_seconds() // 60)
    body = (
        f"Hi {user.full_name},\n\n"
        f"Your DISCUSS code is: {otp}\n\n"
        f"It is valid for {minutes} minutes. If you did not request this, you can ignore this email."
    )
    try:
        if settings.BREVO_API_KEY:
            # HTTPS email API: works on hosts that block SMTP ports (e.g. Render free plan)
            _send_via_brevo(user, EMAIL_SUBJECTS[purpose], body)
        else:
            send_mail(
                EMAIL_SUBJECTS[purpose],
                body,
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )
    except Exception:
        logger.exception("Could not send OTP email to %s", user.email)
        raise OTPError(
            "We could not send the code to your email right now. Please try again in a moment.",
            status_code=503,
        )


def issue_email_otp(user, purpose):
    """Create a new 6-digit code, email it, and retire any older unused code for this purpose."""
    now = timezone.now()
    latest = user.otp_records.filter(purpose=purpose, is_used=False).first()
    if latest and now - latest.created_at < RESEND_COOLDOWN:
        wait = int((RESEND_COOLDOWN - (now - latest.created_at)).total_seconds()) + 1
        raise OTPError(
            f"Please wait {wait} seconds before requesting a new code.",
            status_code=429,
            retry_after=wait,
        )

    user.otp_records.filter(purpose=purpose, is_used=False).update(is_used=True)

    otp = f"{secrets.randbelow(1000000):06d}"
    MobileOTP.objects.create(
        user=user,
        otp_hash=make_password(otp),
        purpose=purpose,
        expires_at=now + OTP_VALIDITY,
    )
    _send_otp_email(user, otp, purpose)


def verify_email_otp(user, purpose, otp):
    """Check a code. Raises OTPError when it is expired, locked, or wrong."""
    record = user.otp_records.filter(purpose=purpose, is_used=False).first()
    if not record or record.expires_at <= timezone.now():
        raise OTPError("The code has expired. Request a new code.")
    if record.attempts >= MAX_OTP_ATTEMPTS:
        raise OTPError("Too many wrong attempts. Request a new code.", status_code=429)
    if not check_password(otp, record.otp_hash):
        record.attempts += 1
        record.save(update_fields=["attempts"])
        left = MAX_OTP_ATTEMPTS - record.attempts
        if left <= 0:
            raise OTPError("Too many wrong attempts. Request a new code.", status_code=429)
        raise OTPError(f"Invalid code. {left} attempts left.")

    record.is_used = True
    record.save(update_fields=["is_used"])


@transaction.atomic
def create_pending_user(*, full_name, email, mobile_number, password):
    """Create an inactive account and email its verification code.

    If the email has a pending (inactive, never verified) account, that account is reused
    with the new details. If the email cannot be sent, or the 60-second wait is not over,
    the transaction rolls back so nothing changes.
    """
    user = CustomUser.objects.filter(
        email__iexact=email, is_active=False, is_email_verified=False
    ).first()

    if user:
        user.full_name = full_name
        user.mobile_number = mobile_number or None
        user.set_password(password)
        user.save(update_fields=["full_name", "mobile_number", "password"])
    else:
        user = CustomUser.objects.create_user(
            mobile_number=mobile_number,
            password=password,
            full_name=full_name,
            email=email,
            is_active=False,
            is_mobile_verified=False,
            is_email_verified=False,
        )

    issue_email_otp(user, MobileOTP.OTPPurpose.EMAIL_VERIFICATION)

    return user
