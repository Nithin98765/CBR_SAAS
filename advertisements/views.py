from django.shortcuts import render
import json
from PIL import Image, UnidentifiedImageError
from django.db import transaction

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import generics

from .models import Advertisement, AdvertisementImage
from .serializers import (
    AdvertisementCreateSerializer,
    AdvertisementImageSerializer,
    AdvertisementListSerializer,
)

# Create your views here.


class AdvertisementCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    MAX_IMAGES = 5
    MAX_IMAGE_SIZE_MB = 5 * 1024 * 1024  # 5 MB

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
                        "error": f"Image {uploaded_image.name} exceeds the maximum size of 5 MB."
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
                advertisement = serializer.save(seller=request.user, status="pending")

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


