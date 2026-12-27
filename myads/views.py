import json
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from advertisements.models import Advertisement, AdvertisementImage
from advertisements.serializers import AdvertisementCreateSerializer
from subscriptions import services as quota_services

from .models import AdLifetime
from .services import AD_LIFETIME, EDITABLE_STATUSES, EXPIRED, renew_cost

# Same photo rules as posting an ad
MAX_IMAGES = 5
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = ("JPEG", "PNG", "AVIF")

NOT_EDITABLE = {
    "sold": "Sold ads can't be edited.",
    EXPIRED: "This ad has expired. Renew it first, then you can edit it.",
}


def _photo_url(request, image):
    if not image.image:
        return None
    return request.build_absolute_uri(image.image.url)


def _image_problem(uploaded):
    if uploaded.size > MAX_IMAGE_BYTES:
        return f"Image {uploaded.name} exceeds the maximum size of 10 MB."
    try:
        picture = Image.open(uploaded)
        if picture.format not in ALLOWED_IMAGE_FORMATS:
            return f"Image {uploaded.name} is not in an allowed format ({', '.join(ALLOWED_IMAGE_FORMATS)})."
        picture.verify()
        uploaded.seek(0)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return f"Image {uploaded.name} is not a valid image file."
    return None


class MyAdsInfoAPIView(APIView):
    """Extra details for the seller's ads: expiry date, rejection reason and how a renewal is paid."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        ads = Advertisement.objects.filter(seller=user)
        lifetimes = {item.advertisement_id: item for item in AdLifetime.objects.filter(advertisement__seller=user)}
        info = {}
        for ad in ads:
            lifetime = lifetimes.get(ad.pk)
            info[str(ad.pk)] = {
                "status": ad.status,
                "expires_at": lifetime.expires_at if lifetime else None,
                "rejection_reason": ad.moderation_reason if ad.status == "rejected" else "",
                "renew": renew_cost(user, ad, lifetime) if ad.status == EXPIRED else None,
            }
        return Response({"ads": info})


class MyAdDetailAPIView(APIView):
    """GET one of my ads for the edit form; PATCH saves the changes and sends the ad back to review."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _get_ad(self, request, pk):
        return Advertisement.objects.filter(pk=pk, seller=request.user).prefetch_related("images").first()

    def get(self, request, pk):
        ad = self._get_ad(request, pk)
        if ad is None:
            return Response({"detail": "Advertisement not found."}, status=status.HTTP_404_NOT_FOUND)
        lifetime = AdLifetime.objects.filter(advertisement=ad).first()
        return Response(
            {
                "id": ad.pk,
                "title": ad.title,
                "description": ad.description,
                "category": ad.category,
                "price": ad.price,
                "negotiable": ad.negotiable,
                "state": ad.state,
                "city": ad.city,
                "locality": ad.locality,
                "pincode": ad.pincode,
                "contact_name": ad.contact_name,
                "contact_mobile": ad.contact_mobile,
                "attributes": ad.attributes or {},
                "status": ad.status,
                "images": [{"id": image.pk, "url": _photo_url(request, image)} for image in ad.images.all()],
                "editable": ad.status in EDITABLE_STATUSES,
                "not_editable_reason": NOT_EDITABLE.get(ad.status, "" if ad.status in EDITABLE_STATUSES else "This ad can't be edited."),
                "rejection_reason": ad.moderation_reason if ad.status == "rejected" else "",
                "expires_at": lifetime.expires_at if lifetime else None,
            }
        )

    def patch(self, request, pk):
        user = request.user
        new_images = request.FILES.getlist("images")
        for uploaded in new_images:
            problem = _image_problem(uploaded)
            if problem:
                return Response({"error": problem}, status=status.HTTP_400_BAD_REQUEST)

        data = {key: request.data.get(key) for key in request.data.keys() if key not in ("images", "photo_order")}
        attributes = data.get("attributes")
        if isinstance(attributes, str):
            try:
                data["attributes"] = json.loads(attributes)
            except json.JSONDecodeError:
                return Response({"errors": {"attributes": ["Attributes must be a JSON object."]}}, status=status.HTTP_400_BAD_REQUEST)

        try:
            order = json.loads(request.data.get("photo_order") or "null")
        except (json.JSONDecodeError, TypeError):
            return Response({"error": "Invalid photo order."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            ad = Advertisement.objects.select_for_update().filter(pk=pk, seller=user).first()
            if ad is None:
                return Response({"detail": "Advertisement not found."}, status=status.HTTP_404_NOT_FOUND)
            if ad.status not in EDITABLE_STATUSES:
                return Response(
                    {"detail": NOT_EDITABLE.get(ad.status, "This ad can't be edited.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Resubmitting a rejected ad is free: it needs no free ad or listing credit

            # The category of an existing ad does not change
            data["category"] = ad.category
            serializer = AdvertisementCreateSerializer(ad, data=data, partial=True, context={"request": request})
            if not serializer.is_valid():
                return Response({"success": False, "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            # Work out the final photos: kept ones by id, new ones by their place in "images"
            existing = {image.pk: image for image in ad.images.all()}
            if order is None:
                order = [f"existing:{image_id}" for image_id in existing] + [f"new:{i}" for i in range(len(new_images))]
            if not isinstance(order, list):
                return Response({"error": "Invalid photo order."}, status=status.HTTP_400_BAD_REQUEST)
            final, used_new = [], set()
            for token in order:
                kind, _, value = str(token).partition(":")
                if kind == "existing" and value.isdigit() and int(value) in existing:
                    final.append(("existing", int(value)))
                elif kind == "new" and value.isdigit() and int(value) < len(new_images) and int(value) not in used_new:
                    used_new.add(int(value))
                    final.append(("new", int(value)))
                else:
                    return Response({"error": "Invalid photo order."}, status=status.HTTP_400_BAD_REQUEST)
            if not final:
                return Response({"error": "At least one image is required."}, status=status.HTTP_400_BAD_REQUEST)
            if len(final) > MAX_IMAGES:
                return Response({"error": f"You can upload a maximum of {MAX_IMAGES} images."}, status=status.HTTP_400_BAD_REQUEST)

            ad = serializer.save()
            ad.status = "pending"
            ad.moderation_reason = ""
            ad.save(update_fields=["status", "moderation_reason", "updated_at"])

            kept = {value for kind, value in final if kind == "existing"}
            removed = [image for image_id, image in existing.items() if image_id not in kept]
            created = {}
            for kind, value in final:
                if kind == "new":
                    created[value] = AdvertisementImage.objects.create(advertisement=ad, image=new_images[value])
            # Photos are shown in created_at order: number them in the final order
            start = timezone.now() - timedelta(seconds=len(final))
            for position, (kind, value) in enumerate(final):
                image_id = value if kind == "existing" else created[value].pk
                AdvertisementImage.objects.filter(pk=image_id).update(created_at=start + timedelta(seconds=position))

            files = [(image.image.storage, image.image.name) for image in removed if image.image]
            AdvertisementImage.objects.filter(pk__in=[image.pk for image in removed]).delete()

            def delete_files():
                for storage, name in files:
                    try:
                        storage.delete(name)
                    except Exception:
                        pass

            transaction.on_commit(delete_files)

        return Response({"id": ad.pk, "status": ad.status, "message": "Changes saved. Your ad is back in review."})


class RenewAdAPIView(APIView):
    """Renew an expired ad for another 90 days: free once for the free ad, otherwise 1 credit."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        user = request.user
        with transaction.atomic():
            ad = Advertisement.objects.select_for_update().filter(pk=pk, seller=user).first()
            if ad is None:
                return Response({"detail": "Advertisement not found."}, status=status.HTTP_404_NOT_FOUND)
            if ad.status != EXPIRED:
                return Response({"detail": "Only expired ads can be renewed."}, status=status.HTTP_400_BAD_REQUEST)

            lifetime, _ = AdLifetime.objects.select_for_update().get_or_create(advertisement=ad)
            cost = renew_cost(user, ad, lifetime)
            if cost == "credit":
                if not quota_services.use_credit(user, ad.pk, ad.category, kind="renewal"):
                    cost = "none"
            if cost == "none":
                label = dict(Advertisement.CATEGORY_CHOICES).get(ad.category, ad.category)
                return Response(
                    {
                        "subscription_required": True,
                        "message": f"Buy a {label} listing package to renew this ad.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            now = timezone.now()
            if cost == "free" and not user.is_staff:
                lifetime.free_renewal_used = True
            lifetime.published_at = now
            lifetime.expires_at = now + AD_LIFETIME
            lifetime.expired_at = None
            lifetime.renew_count += 1
            lifetime.save()
            # Already approved before, so it goes live straight away
            ad.status = "published"
            ad.save(update_fields=["status", "updated_at"])

        return Response(
            {
                "status": "published",
                "expires_at": lifetime.expires_at,
                "renew": renew_cost(user, ad, lifetime),
                "message": "Ad renewed for 90 days." + (" 1 listing credit was used." if cost == "credit" else ""),
            }
        )
