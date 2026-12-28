from django.shortcuts import render
import json
from PIL import Image, UnidentifiedImageError
from django.db import transaction
from decimal import Decimal, InvalidOperation

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny, IsAdminUser
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from django.db.models import Q, Count, Sum, F
from rest_framework.throttling import UserRateThrottle
from rest_framework.pagination import PageNumberPagination

from .models import Advertisement, AdvertisementImage
from subscriptions import services as ad_quota
from .serializers import (
    AdvertisementCreateSerializer,
    AdvertisementImageSerializer,
    AdvertisementListSerializer,
    AdminAdvertisementSerializer,
    SellerAdvertisementSerializer,
    SellerAdvertisementUpdateSerializer,
    AIGenerateAdvertisementContentSerializer,
)

from .services.groq_service import (
    GroqConfigurationError,
    GroqGenerationError,
    generate_advertisement_content,    
)
from .services.recommendation_service import (
    get_locations_recommedations
)

import logging

logger = logging.getLogger(__name__)
# Create your views here.


class AdvertisementCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    MAX_IMAGES = 5
    MAX_IMAGE_SIZE_MB = 10 * 1024 * 1024  # 10 MB per photo

    ALLOWED_IMAGE_FORMATS = ["JPEG", "PNG", "AVIF"]

    def post(self, request):

        # step 1 : get Uploaded images
        uploaded_images = request.FILES.getlist("images")

        if not uploaded_images:
            return Response(
                {"error": "At least one image is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # step2 : validate number of images
        if len(uploaded_images) > self.MAX_IMAGES:
            return Response(
                {"error": f"You can upload a maximum of {self.MAX_IMAGES} images."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # step 3: validate each image
        for uploaded_image in uploaded_images:
            if uploaded_image.size > self.MAX_IMAGE_SIZE_MB:
                return Response(
                    {
                        "error": f"Image {uploaded_image.name} exceeds the maximum size of 10 MB."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                image = Image.open(uploaded_image)
                if image.format not in self.ALLOWED_IMAGE_FORMATS:
                    allowed_formats = ", ".join(self.ALLOWED_IMAGE_FORMATS)
                    return Response(
                        {
                            "error": f"Image {uploaded_image.name} is not in an allowed format ({allowed_formats})."
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                image.verify()  # Verify that the image is not corrupted
                uploaded_image.seek(0)  # Reset the file pointer after verification
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
                return Response(
                    {
                        "error": f"Image {uploaded_image.name} is not a valid image file."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # step 4 : Prepare request data for serializer
        # Use a plain dictionary so parsed JSON values stay Python objects.
        # Uploaded files are handled separately from request.FILES above.
        data = request.data.dict()

        # Accept either the stored category key ("car") or its display label
        # ("Cars") in multipart form submissions.
        category = data.get("category")
        if category:
            for value, label in Advertisement.CATEGORY_CHOICES:
                if category.casefold() in (value.casefold(), label.casefold()):
                    data["category"] = value
                    break

        # convert mulitpart data to JSON string into a Python dictionary
        attributes_value = data.get("attributes", "{}")
        try:
            if isinstance(attributes_value, str):
                attributes_dict = json.loads(attributes_value)
            else:
                attributes_dict = attributes_value
            if not isinstance(attributes_dict, dict):
                raise ValueError("Attributes must be a JSON object.")
            data["attributes"] = attributes_dict
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            return Response(
                {"success": False, "errors": {"attributes": [str(e)]}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # step 5 : Validate and save the advertisement
        serializer = AdvertisementCreateSerializer(
            data=data, context={"request": request}
        )

        if not serializer.is_valid():
            return Response(
                {"success": False, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # step 6 : Save the advertisement and images in a transaction atomically
        try:
            with transaction.atomic():
                # Free ad limit: 1 free ad, then a plan for the category is needed.
                quota = ad_quota.get_quota(request.user, lock=True)
                ad_category = serializer.validated_data.get("category")
                if not ad_quota.can_post(request.user, ad_category, quota):
                    category_label = dict(Advertisement.CATEGORY_CHOICES).get(ad_category, ad_category)
                    return Response(
                        {
                            "success": False,
                            "subscription_required": True,
                            "message": f"You've used your free ad. Buy a {category_label} listing package to post more ads.",
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

                advertisement = serializer.save(seller=request.user, status="pending")
                ad_quota.record_post(quota, advertisement)

                for uploaded_image in uploaded_images:
                    AdvertisementImage.objects.create(
                        advertisement=advertisement, image=uploaded_image
                    )
        except Exception as e:
            return Response(
                {
                    "success": False,
                    "message": f"An error occurred while saving the advertisement: {str(e)}",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # step 7 Serialize the advertisement with images for response
        response_serializer = AdvertisementListSerializer(
            advertisement, context={"request": request}
        )
        return Response(
            {
                "success": True,
                "message": "Advertisement created successfully.",
                "data": response_serializer.data,
            },
            status=status.HTTP_201_CREATED,
        )
        
        
class AdvertisementListAPIView(generics.ListAPIView):
    serializer_class = AdvertisementListSerializer
    permission_classes = [AllowAny]
    
    def get_queryset(self):
        return (
            Advertisement.objects
            .filter(status='published')
            .select_related('seller')
            .prefetch_related('images')
            .order_by('-created_at')
        )


class DashboardCountsAPIView(APIView):
    """Return listing counts for the authenticated seller's dashboard."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        counts = Advertisement.objects.filter(seller=request.user).aggregate(
            total_ads=Count("id"),
            active_ads=Count("id", filter=Q(status="published")),
            pending_ads=Count("id", filter=Q(status="pending")),
            total_views=Sum("view_count"),
        )
        counts["total_views"] = counts["total_views"] or 0
        return Response(counts)


class AdvertisementViewAPIView(APIView):
    """Record one view of a published advertisement."""

    permission_classes = [AllowAny]

    def post(self, request, pk):
        advertisement = Advertisement.objects.filter(
            pk=pk, status="published"
        ).only("id", "seller_id", "view_count").first()
        if advertisement is None:
            return Response({"detail": "Advertisement not found."}, status=status.HTTP_404_NOT_FOUND)

        if request.user.is_authenticated and request.user.pk == advertisement.seller_id:
            return Response({"view_count": advertisement.view_count})

        Advertisement.objects.filter(pk=advertisement.pk).update(view_count=F("view_count") + 1)
        advertisement.refresh_from_db(fields=["view_count"])
        return Response({"view_count": advertisement.view_count})


class SellerAdvertisementListAPIView(generics.ListAPIView):
    """List only the authenticated seller's advertisements, including moderation status."""

    serializer_class = SellerAdvertisementSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Advertisement.objects.filter(seller=self.request.user)
            .prefetch_related("images")
            .order_by("-created_at")
        )


class SellerAdvertisementDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, edit, or delete one advertisement owned by the signed-in seller."""

    serializer_class = SellerAdvertisementUpdateSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "put", "delete", "head", "options"]

    def get_queryset(self):
        return Advertisement.objects.filter(seller=self.request.user)


class SellerAdvertisementStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]
    ACTIONS = {
        "mark_sold": ("published", "sold"),
        "pause": ("published", "paused"),
        "renew": ("paused", "published"),
    }

    def patch(self, request, pk):
        advertisement = Advertisement.objects.filter(
            pk=pk, seller=request.user
        ).first()
        if advertisement is None:
            return Response({"detail": "Advertisement not found."}, status=status.HTTP_404_NOT_FOUND)

        action = request.data.get("action")
        transition = self.ACTIONS.get(action)
        if not transition:
            return Response(
                {"action": ["Choose mark_sold, pause, or renew."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        current_status, next_status = transition
        if advertisement.status != current_status:
            return Response(
                {"detail": f"This ad cannot be {action.replace('_', ' ')} while its status is {advertisement.status}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        advertisement.status = next_status
        advertisement.save(update_fields=["status", "updated_at"])
        return Response(SellerAdvertisementSerializer(advertisement, context={"request": request}).data)
        
class AdverstisementSearchAPIView(generics.ListAPIView):
    serializer_class = AdvertisementListSerializer
    permission_classes = [AllowAny]
    
    def get_queryset(self):
        queryset = Advertisement.objects.filter(
            status = "published"
        ).select_related(
            "seller"
        ).prefetch_related(
            "images"
        )
        
        params = self.request.query_params
        
        # 1 keyword search
        search_query = params.get("q", "").strip()
        
        if search_query:
            queryset = queryset.filter(
                Q(title__icontains=search_query) |
                Q(description__icontains=search_query)
            )
        
        # 2 Category filter
        
        category = params.get("category", "").strip()
        
        if category:
            valid_categoires = [
                choice[0]
                for choice in Advertisement.CATEGORY_CHOICES
            ]
            
            if category not in valid_categoires:
                raise ValidationError({
                    "category": "Invalid adverstiment category."
                })
            
            queryset = queryset.filter(category=category)
            
        
        
        # 3 General Location filter
        location = params.get("location", "").strip()
        
        if location and location.lower() != "india":
            queryset = queryset.filter(
                Q(state__icontains=location) |
                Q(city__icontains=location) |
                Q(locality__icontains=location)
            )
        
        
        # 4. Individual location filters
        state = params.get("state", "").strip()
        city = params.get("city", "").strip()
        locality = params.get("locality", "").strip()

        if state:
            queryset = queryset.filter(state__icontains=state)

        if city:
            queryset = queryset.filter(city__icontains=city)

        if locality:
            queryset = queryset.filter(locality__icontains=locality)

        # 5. Minimum price
        min_price = params.get("min_price")

        if min_price is not None:
            try:
                min_price = Decimal(min_price)

                if not min_price.is_finite() or min_price < 0:
                    raise InvalidOperation

            except (InvalidOperation, ValueError):
                raise ValidationError({
                    "min_price": "Enter a valid non-negative price."
                })

            queryset = queryset.filter(price__gte=min_price)

        # 6. Maximum price
        max_price = params.get("max_price")

        if max_price is not None:
            try:
                max_price = Decimal(max_price)

                if not max_price.is_finite() or max_price < 0:
                    raise InvalidOperation

            except (InvalidOperation, ValueError):
                raise ValidationError({
                    "max_price": "Enter a valid non-negative price."
                })

            queryset = queryset.filter(price__lte=max_price)

        # 7. Validate price range
        if (
            min_price is not None
            and max_price is not None
            and min_price > max_price
        ):
            raise ValidationError({
                "price": "Minimum price cannot exceed maximum price."
            })

        # 8. Sorting
        sort = params.get("sort", "newest")

        sorting_options = {
            "newest": "-created_at",
            "oldest": "created_at",
            "price_asc": "price",
            "price_desc": "-price",
        }

        if sort not in sorting_options:
            raise ValidationError({
                "sort": "Invalid sorting option."
            })

        return queryset.order_by(
            sorting_options[sort],
            "-id"
        )


class AdminAdvertisementListAPIView(generics.ListAPIView):
    """All ads for staff moderation; public listing endpoints hide unpublished ads."""
    serializer_class = AdminAdvertisementSerializer
    permission_classes = [IsAuthenticated, IsAdminUser]

    def get_queryset(self):
        queryset = Advertisement.objects.filter(
            status__in=["draft", "pending", "published", "rejected", "paused"]
        ).select_related("seller").prefetch_related("images")
        status_filter = self.request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        return queryset.order_by("-created_at")


class AdminAdvertisementModerationAPIView(APIView):
    permission_classes = [IsAuthenticated, IsAdminUser]
    STATUS_MAP = {"pending": "pending", "approved": "published", "published": "published", "rejected": "rejected", "paused": "paused"}

    def patch(self, request, pk):
        try:
            advertisement = Advertisement.objects.get(pk=pk)
        except Advertisement.DoesNotExist:
            return Response({"detail": "Advertisement not found."}, status=status.HTTP_404_NOT_FOUND)

        next_status = self.STATUS_MAP.get(request.data.get("status"))
        valid_statuses = {value for value, _label in Advertisement.STATUS_CHOICES}
        if not next_status or next_status not in valid_statuses:
            return Response({"status": ["Choose a valid moderation status."]}, status=status.HTTP_400_BAD_REQUEST)

        advertisement.status = next_status
        advertisement.moderation_reason = str(request.data.get("reason", ""))[:250]
        advertisement.save(update_fields=["status", "moderation_reason", "updated_at"])
        return Response(AdminAdvertisementSerializer(advertisement, context={"request": request}).data)



class AIGenerateAdvertisementContentAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        serializer = AIGenerateAdvertisementContentSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        category = serializer.validated_data["category"]
        details = serializer.validated_data["details"]

        try:
            generated_content = generate_advertisement_content(
                category=category,
                details=details,
            )

            return Response(
                {
                    "success": True,
                    "message": "Advertisement content generated successfully.",
                    "data": generated_content,
                },
                status=status.HTTP_200_OK,
            )

        except GroqConfigurationError:
            logger.exception("Groq configuration error.")

            return Response(
                {
                    "success": False,
                    "message": "AI service is not configured properly.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        except GroqGenerationError:
            logger.exception("Groq advertisement generation error.")

            return Response(
                {
                    "success": False,
                    "message": "Unable to generate advertisement content. Please try again.",
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
    

class RecommedationPagination(PageNumberPagination):
    page_size = 12
    page_query_param = "page_size"
    max_page_size = 30
    
class AdvertisementRecommendationsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):

        category = request.query_params.get(
            "category", "all"
        ).strip().lower()

        if category not in ["all", "car", "property"]:
            return Response(
                {
                    "success": False,
                    "message": "Category must be all, car, or property."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            queryset = get_locations_recommedations(
                user=request.user,
                category=category
            )

        except ValidationError as exc:
            return Response(
                {
                    "success": False,
                    "errors": exc.detail
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        paginator = RecommedationPagination()

        page = paginator.paginate_queryset(
            queryset,
            request,
            view=self
        )

        serializer = AdvertisementListSerializer(
            page,
            many=True,
            context={"request": request}
        )

        return paginator.get_paginated_response(
            serializer.data
        )
    
    
     
    

