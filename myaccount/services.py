import logging
import secrets
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from accounts.services import OTPError, _send_via_brevo
from advertisements.models import Advertisement

from .models import AccountCode, AccountExtras

logger = logging.getLogger(__name__)

CODE_VALIDITY = timedelta(minutes=5)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_ATTEMPTS = 5
DELETE_GRACE = timedelta(days=30)

# Ad statuses hidden while an account waits to be deleted
HIDE_STATUSES = ("published", "pending")

SUBJECTS = {
    AccountCode.Purpose.EMAIL: "Confirm your new DISCUSS email",
    AccountCode.Purpose.MOBILE: "Confirm your new DISCUSS mobile number",
    AccountCode.Purpose.DELETE: "Confirm deleting your DISCUSS account",
}


def extras_for(user, lock=False):
    queryset = AccountExtras.objects.select_for_update() if lock else AccountExtras.objects
    extras, _ = queryset.get_or_create(user=user)
    return extras


def mask_email(email):
    name, _, domain = (email or "").partition("@")
    return f"{name[:1]}{'*' * max(len(name) - 1, 2)}@{domain}"


def send_email(to_email, name, subject, body):
    """Send one plain-text email (Brevo when configured, otherwise Django's mail backend)."""
    if settings.BREVO_API_KEY:
        _send_via_brevo(SimpleNamespace(email=to_email, full_name=name), subject, body)
    else:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to_email], fail_silently=False)


def issue_code(user, purpose, to_email, new_value=""):
    """Create a code for this purpose, email it to to_email, and replace any older one."""
    now = timezone.now()
    previous = AccountCode.objects.filter(user=user, purpose=purpose).first()
    if previous and now - previous.created_at < RESEND_COOLDOWN:
        wait = int((RESEND_COOLDOWN - (now - previous.created_at)).total_seconds()) + 1
        raise OTPError(f"Please wait {wait} seconds before requesting a new code.", 429, wait)

    code = f"{secrets.randbelow(1000000):06d}"
    with transaction.atomic():
        AccountCode.objects.filter(user=user, purpose=purpose).delete()
        AccountCode.objects.create(
            user=user,
            purpose=purpose,
            new_value=new_value,
            code_hash=make_password(code),
            expires_at=now + CODE_VALIDITY,
        )

        minutes = int(CODE_VALIDITY.total_seconds() // 60)
        what = {
            AccountCode.Purpose.EMAIL: "to make this your DISCUSS email address",
            AccountCode.Purpose.MOBILE: f"to change your DISCUSS mobile number to {new_value}",
            AccountCode.Purpose.DELETE: "to delete your DISCUSS account",
        }[purpose]
        body = (
            f"Hi {user.full_name},\n\n"
            f"Your DISCUSS code is: {code}\n\n"
            f"Enter it {what}. It is valid for {minutes} minutes.\n"
            "If you did not ask for this, ignore this email and consider changing your password."
        )
        try:
            send_email(to_email, user.full_name, SUBJECTS[purpose], body)
        except Exception:
            logger.exception("Could not send %s code email", purpose)
            # Rolls back the new code so the user can try again straight away
            raise OTPError("We could not send the code right now. Please try again in a moment.", 503)


def check_code(user, purpose, code):
    """Return the code record when the code is right. Raises OTPError otherwise."""
    record = AccountCode.objects.filter(user=user, purpose=purpose).first()
    if not record or record.expires_at <= timezone.now():
        raise OTPError("The code has expired. Request a new code.")
    if record.attempts >= MAX_ATTEMPTS:
        raise OTPError("Too many wrong attempts. Request a new code.", 429)
    if not check_password(str(code or ""), record.code_hash):
        record.attempts += 1
        record.save(update_fields=["attempts"])
        left = MAX_ATTEMPTS - record.attempts
        if left <= 0:
            raise OTPError("Too many wrong attempts. Request a new code.", 429)
        raise OTPError(f"Invalid code. {left} attempts left.")
    return record


# ---------- Delete account ----------

def schedule_deletion(user):
    """Hide the user's ads now; the account is deleted for good after DELETE_GRACE."""
    now = timezone.now()
    with transaction.atomic():
        extras = extras_for(user, lock=True)
        ads = Advertisement.objects.select_for_update().filter(seller=user, status__in=HIDE_STATUSES)
        hidden = dict(extras.hidden_ads or {})
        for ad_id, ad_status in ads.values_list("id", "status"):
            hidden[str(ad_id)] = ad_status
        ads.update(status="paused")

        extras.hidden_ads = hidden
        extras.deletion_requested_at = now
        extras.delete_after = now + DELETE_GRACE
        extras.deletion_cancelled_notice = False
        extras.save()
    return extras


def cancel_deletion(user):
    """Bring the account back: show the hidden ads again. Returns True if a deletion was pending."""
    with transaction.atomic():
        extras = AccountExtras.objects.select_for_update().filter(user=user).first()
        if not extras or not extras.deletion_pending:
            return False

        for ad_id, ad_status in (extras.hidden_ads or {}).items():
            # Only ads that are still hidden; anything changed since is left alone
            Advertisement.objects.filter(pk=ad_id, seller=user, status="paused").update(status=ad_status)

        extras.hidden_ads = {}
        extras.deletion_requested_at = None
        extras.delete_after = None
        extras.deletion_cancelled_notice = True
        extras.save()
    return True


def purge_user(user):
    """Delete an account for good, with its ads' photo files."""
    files = []
    for ad in Advertisement.objects.filter(seller=user).prefetch_related("images"):
        files.extend(image.image for image in ad.images.all() if image.image)
    profile = getattr(user, "profile", None)
    if profile is not None and profile.profile_image:
        files.append(profile.profile_image)

    names = [(field.storage, field.name) for field in files]
    user.delete()

    for storage, name in names:
        try:
            storage.delete(name)
        except Exception:
            logger.warning("Could not delete file %s of a removed account", name)


def purge_due_accounts(now=None):
    """Delete every account whose 30 days are over. Returns how many were deleted."""
    now = now or timezone.now()
    count = 0
    for extras_id in AccountExtras.objects.filter(delete_after__lte=now).values_list("id", flat=True):
        with transaction.atomic():
            # Re-check under a lock: the user may have signed in a moment ago
            extras = (
                AccountExtras.objects.select_for_update()
                .filter(id=extras_id, delete_after__lte=now)
                .select_related("user")
                .first()
            )
            if extras is None:
                continue
            purge_user(extras.user)
        count += 1
    return count
