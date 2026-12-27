"""Daily saved-search alerts: one email per user with new ads that match their saved searches.

The filters follow the website's filter rules (CBP-REACT src/utils/filters.js):
?sub=SUV&state=Karnataka&brand=Tata,Honda&price=500000-1000000&q=nexon&minPrice=&maxPrice=
"""

import logging
from urllib.parse import parse_qs, urlsplit

from django.db.models import Q
from django.utils import timezone

from advertisements.models import Advertisement
from myads.models import AdLifetime
from myads.services import frontend_url
from myaccount.services import send_email

from .models import SavedSearch

logger = logging.getLogger(__name__)

MAX_ADS_PER_SEARCH = 10

# Backend category -> website category slug (as in advertisementApi.js)
CATEGORY_SLUGS = {
    "property": "properties",
    "car": "cars",
    "bike": "bikes",
    "electronics": "electronics",
    "appliances": "appliances",
    "services": "services",
    "interior": "services",
}
NUMERIC_FIELDS = (
    "year", "km", "area", "bathrooms", "experience", "builtUp", "carpet",
    "plotLength", "plotWidth", "commercialArea", "washrooms", "deposit", "price",
)
AD_TYPE_LISTING = {"Sell": "For Sale", "Rent out": "For Rent", "Lease out": "For Rent"}
# Query parameters that are not filters
IGNORED_PARAMS = {"sort", "page", "ad", "view", "contact"}


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def listing_item(ad):
    """The ad as the website's filters see it (attributes plus the main fields)."""
    item = dict(ad.attributes or {})
    if "kilometres" in item and "km" not in item:
        item["km"] = item["kilometres"]
    for key in NUMERIC_FIELDS:
        if key in item and _number(item[key]) is not None:
            item[key] = _number(item[key])
    if item.get("adType") and not item.get("listing"):
        item["listing"] = AD_TYPE_LISTING.get(item["adType"])
    if not item.get("area"):
        length, width = item.get("plotLength"), item.get("plotWidth")
        plot = length * width if isinstance(length, float) and isinstance(width, float) else 0
        area = item.get("builtUp") or item.get("commercialArea") or plot
        if area:
            item["area"] = area
    item.update(
        {
            "category": item.get("category_slug") or CATEGORY_SLUGS.get(ad.category, ad.category),
            "title": ad.title,
            "price": float(ad.price or 0),
            "state": ad.state,
            "city": ad.city,
            "locality": ad.locality,
        }
    )
    return item


def _values(params, key):
    return [value.strip() for raw in params.get(key, []) for value in raw.split(",") if value.strip()]


def _in_range(value, text):
    number = _number(value)
    if number is None:
        return False
    low, _, high = text.partition("-")
    if low != "" and number < (_number(low) or 0):
        return False
    if high != "" and number >= (_number(high) or 0):
        return False
    return True


def _is_range(text):
    low, dash, high = text.partition("-")
    return bool(dash) and all(part == "" or _number(part) is not None for part in (low, high))


def parse_search(path):
    """Split a saved path into (category slug or None, is_search_page, params)."""
    parts = urlsplit(path)
    params = parse_qs(parts.query, keep_blank_values=False)
    segments = [segment for segment in parts.path.split("/") if segment]
    if len(segments) >= 2 and segments[0] == "categories":
        return segments[1], False, params
    if segments and segments[0] == "search":
        category = (_values(params, "category") or [None])[0]
        return category, True, params
    return None, False, params


def matches(item, category, is_search, params):
    if category and item["category"] != category:
        return False
    # On a category page "sub" is the type; on the search page it is the category
    subs = _values(params, "sub")
    if subs and str(item.get("category" if is_search else "type")) not in subs:
        return False
    states = _values(params, "state")
    if states and item.get("state") not in states:
        return False
    keyword = " ".join(params.get("q", [])).strip().lower()
    if keyword:
        haystack = " ".join(str(item.get(key) or "") for key in ("title", "brand", "type", "locality", "city")).lower()
        if not all(word in haystack for word in keyword.split()):
            return False
    location = " ".join(params.get("location", [])).strip().lower()
    if location and not any(location in str(item.get(key) or "").lower() for key in ("locality", "city", "state")):
        return False
    min_price = _number((params.get("minPrice") or [None])[0])
    max_price = _number((params.get("maxPrice") or [None])[0])
    if min_price and item["price"] < min_price:
        return False
    if max_price and item["price"] > max_price:
        return False
    if (params.get("verified") or [""])[0] == "true":
        # Ads are not marked verified yet, so nothing matches
        return False

    for key in params:
        if key in IGNORED_PARAMS or key in ("sub", "state", "q", "location", "minPrice", "maxPrice", "verified", "category"):
            continue
        selected = _values(params, key)
        if not selected:
            continue
        value = item.get(key)
        if all(_is_range(text) for text in selected):
            if not any(_in_range(value, text) for text in selected):
                return False
        elif str(value if not isinstance(value, float) or not value.is_integer() else int(value)) not in selected:
            return False
    return True


def _price(value):
    return f"Rs {int(value):,}" if value else "Price on request"


def send_saved_search_alerts(now=None):
    """Email each user once with new ads (approved since their last alert) that match their searches."""
    now = now or timezone.now()
    searches = (
        SavedSearch.objects.filter(alerts=True, user__is_active=True)
        .exclude(user__email__isnull=True)
        .exclude(user__email="")
        .filter(Q(user__account_extras__isnull=True) | Q(user__account_extras__delete_after__isnull=True))
        .select_related("user")
        .order_by("user_id", "id")
    )
    by_user = {}
    for search in searches:
        by_user.setdefault(search.user, []).append(search)

    emails = 0
    for user, user_searches in by_user.items():
        sections = []
        for search in user_searches:
            since = search.last_alerted_at or search.created_at
            ad_ids = AdLifetime.objects.filter(published_at__gt=since, published_at__lte=now).values_list("advertisement_id", flat=True)
            new_ads = (
                Advertisement.objects.filter(id__in=ad_ids, status="published")
                .exclude(seller=user)
                .order_by("-id")
            )
            category, is_search, params = parse_search(search.path)
            found = [ad for ad in new_ads if matches(listing_item(ad), category, is_search, params)]
            if found:
                lines = [f"- {ad.title} | {_price(ad.price)} | {ad.locality}, {ad.city}\n  {frontend_url(f'/listing/{ad.pk}')}" for ad in found[:MAX_ADS_PER_SEARCH]]
                more = len(found) - MAX_ADS_PER_SEARCH
                if more > 0:
                    lines.append(f"...and {more} more: {frontend_url(search.path)}")
                sections.append(f"{search.label} ({len(found)} new)\n" + "\n".join(lines))

        if sections:
            body = (
                f"Hi {user.full_name},\n\nNew ads match your saved searches on DISCUSS:\n\n"
                + "\n\n".join(sections)
                + f"\n\nTo stop these emails, turn off alerts in Saved Searches: {frontend_url('/account/saved-searches')}\n"
            )
            try:
                send_email(user.email, user.full_name, "New ads for your saved searches", body)
                emails += 1
            except Exception:
                logger.exception("Could not send the saved search alert to user %s", user.pk)
                continue  # try again tomorrow with the same window
        SavedSearch.objects.filter(pk__in=[search.pk for search in user_searches]).update(last_alerted_at=now)
    return emails
