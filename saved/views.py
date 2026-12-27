from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Favourite, SavedSearch, UserPreferences

MAX_FAVOURITES = 500
MAX_SAVED_SEARCHES = 50
MAX_PREFERENCE_SECTIONS = 10
MAX_PREFERENCE_KEYS = 30


def _bad(message):
    return Response({"detail": message}, status=status.HTTP_400_BAD_REQUEST)


def _favourite_ids(user):
    return list(user.favourites.values_list("listing_id", flat=True))


class FavouriteListAPIView(APIView):
    """GET: the user's favourite listing ids. POST {"ids": [...]}: add them (also used to merge a guest's favourites)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"ids": _favourite_ids(request.user)})

    def post(self, request):
        ids = request.data.get("ids")
        if not isinstance(ids, list):
            return _bad("Send the listing ids as a list.")
        clean = []
        for value in ids:
            text = str(value).strip()
            if not text or len(text) > 64:
                return _bad("Invalid listing id.")
            if text not in clean:
                clean.append(text)

        user = request.user
        existing = set(_favourite_ids(user))
        new = [value for value in clean if value not in existing]
        if len(existing) + len(new) > MAX_FAVOURITES:
            return _bad(f"You can keep up to {MAX_FAVOURITES} favourites.")
        Favourite.objects.bulk_create(
            [Favourite(user=user, listing_id=value) for value in new],
            ignore_conflicts=True,
        )
        return Response({"ids": _favourite_ids(user)}, status=status.HTTP_200_OK)


class FavouriteDetailAPIView(APIView):
    """DELETE: remove one favourite (no error if it was not there)."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, listing_id):
        request.user.favourites.filter(listing_id=listing_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _search_json(search):
    return {
        "id": search.id,
        "label": search.label,
        "path": search.path,
        "alerts": search.alerts,
        "created_at": search.created_at.isoformat(),
    }


def _clean_search(item):
    """(label, path, alerts) or an error message."""
    if not isinstance(item, dict):
        return "Each saved search must be an object."
    label = str(item.get("label") or "").strip()[:150]
    path = str(item.get("path") or "").strip()
    # Only paths on this website: they are shown as links.
    if not path.startswith("/") or path.startswith("//") or len(path) > 500:
        return "Invalid search link."
    return label or "Saved search", path, bool(item.get("alerts", True))


class SavedSearchListAPIView(APIView):
    """GET: the user's saved searches. POST one search or a list: save them, skipping ones already saved."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response([_search_json(search) for search in request.user.saved_searches.all()])

    def post(self, request):
        items = request.data if isinstance(request.data, list) else [request.data]
        user = request.user
        cleaned = []
        for item in items:
            result = _clean_search(item)
            if isinstance(result, str):
                return _bad(result)
            cleaned.append(result)

        with transaction.atomic():
            saved_paths = set(user.saved_searches.values_list("path", flat=True))
            new = []
            for label, path, alerts in cleaned:
                if path not in saved_paths:
                    saved_paths.add(path)
                    new.append(SavedSearch(user=user, label=label, path=path, alerts=alerts))
            if len(saved_paths) > MAX_SAVED_SEARCHES:
                return _bad(f"You can save up to {MAX_SAVED_SEARCHES} searches. Remove one to save another.")
            SavedSearch.objects.bulk_create(new, ignore_conflicts=True)

        return Response([_search_json(search) for search in user.saved_searches.all()], status=status.HTTP_200_OK)


class SavedSearchDetailAPIView(APIView):
    """PATCH {"alerts": bool, "label": str}: update. DELETE: remove."""

    permission_classes = [IsAuthenticated]

    def _get(self, request, pk):
        return request.user.saved_searches.filter(pk=pk).first()

    def patch(self, request, pk):
        search = self._get(request, pk)
        if not search:
            return Response({"detail": "Saved search not found."}, status=status.HTTP_404_NOT_FOUND)
        fields = []
        if "alerts" in request.data:
            search.alerts = bool(request.data["alerts"])
            fields.append("alerts")
        if "label" in request.data:
            label = str(request.data["label"] or "").strip()[:150]
            if not label:
                return _bad("Enter a name for this search.")
            search.label = label
            fields.append("label")
        if fields:
            search.save(update_fields=fields)
        return Response(_search_json(search))

    def delete(self, request, pk):
        request.user.saved_searches.filter(pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _is_simple(value):
    return value is None or isinstance(value, (bool, int, float)) or (isinstance(value, str) and len(value) <= 200)


class PreferencesAPIView(APIView):
    """GET: all sections. PATCH {"section": {key: value}}: replace those sections."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        preferences = UserPreferences.objects.filter(user=request.user).first()
        return Response(preferences.data if preferences else {})

    def patch(self, request):
        if not isinstance(request.data, dict) or not request.data:
            return _bad("Send the preferences as {section: {setting: value}}.")
        for section, values in request.data.items():
            if not isinstance(section, str) or not section or len(section) > 40:
                return _bad("Invalid preferences section.")
            if not isinstance(values, dict) or len(values) > MAX_PREFERENCE_KEYS:
                return _bad("Invalid preferences.")
            if not all(isinstance(key, str) and len(key) <= 40 and _is_simple(value) for key, value in values.items()):
                return _bad("Invalid preferences.")

        with transaction.atomic():
            try:
                preferences, _ = UserPreferences.objects.select_for_update().get_or_create(user=request.user)
            except IntegrityError:
                preferences = UserPreferences.objects.select_for_update().get(user=request.user)
            data = {**preferences.data, **request.data}
            if len(data) > MAX_PREFERENCE_SECTIONS:
                return _bad("Too many preference sections.")
            preferences.data = data
            preferences.save(update_fields=["data", "updated_at"])
        return Response(preferences.data)
