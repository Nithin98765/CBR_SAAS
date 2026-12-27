from unittest.mock import patch
from types import SimpleNamespace

from django.test import SimpleTestCase
from google.genai import errors
import httpx2
from rest_framework.test import APIRequestFactory, force_authenticate

from .serializers import AIGenerateAdvertisementContentSerializer
from .views import AIGenerateAdvertisementContentAPIView
from .services.groq_service import (
    GeminiGenerationError,
    generate_advertisement_content,
)


class GeminiGenerationErrorTests(SimpleTestCase):
    def test_serializer_accepts_mixed_simple_ad_details(self):
        serializer = AIGenerateAdvertisementContentSerializer(
            data={
                "category": "car",
                "details": {"brand": "Example", "year": 2024, "automatic": True},
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    @patch("advertisements.services.ai_generator_service.genai.Client")
    def test_upstream_503_becomes_retryable_service_unavailable(self, client_class):
        client_class.return_value.models.generate_content.side_effect = errors.ServerError(
            503,
            {"error": {"code": 503, "message": "High demand", "status": "UNAVAILABLE"}},
        )

        with self.settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model"):
            with self.assertRaises(GeminiGenerationError) as raised:
                generate_advertisement_content("car", {"brand": "Example"})

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.retry_after, 30)
        self.assertIn("temporarily unavailable", str(raised.exception))

    @patch("advertisements.views.generate_advertisement_content")
    def test_endpoint_returns_503_and_retry_after_for_gemini_outage(self, generate):
        generate.side_effect = GeminiGenerationError(
            "Gemini is temporarily unavailable. Please try again shortly.",
            status_code=503,
            retry_after=30,
        )
        request = APIRequestFactory().post(
            "/api/advertisements/ai/generate-content/",
            {"category": "car", "details": {"brand": "Example"}},
            format="json",
        )
        force_authenticate(request, user=SimpleNamespace(is_authenticated=True, pk=1))

        response = AIGenerateAdvertisementContentAPIView.as_view()(request)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Retry-After"], "30")
        self.assertIn("temporarily unavailable", response.data["message"])

    @patch("advertisements.views.generate_advertisement_content")
    def test_endpoint_returns_generated_content(self, generate):
        generate.return_value = {
            "title": "Example car for sale",
            "description": "A car offered by its seller.",
        }
        request = APIRequestFactory().post(
            "/api/advertisements/ai/generate-content/",
            {"category": "car", "details": {"brand": "Example"}},
            format="json",
        )
        force_authenticate(request, user=SimpleNamespace(is_authenticated=True, pk=2))

        response = AIGenerateAdvertisementContentAPIView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["title"], "Example car for sale")

    @patch("advertisements.services.ai_generator_service.genai.Client")
    def test_upstream_429_becomes_retryable_service_unavailable(self, client_class):
        client_class.return_value.models.generate_content.side_effect = errors.ClientError(
            429,
            {"error": {"code": 429, "message": "Rate limit", "status": "RESOURCE_EXHAUSTED"}},
        )

        with self.settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model"):
            with self.assertRaises(GeminiGenerationError) as raised:
                generate_advertisement_content("property", {"type": "flat"})

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.retry_after, 30)

    @patch("advertisements.services.ai_generator_service.genai.Client")
    def test_connection_failure_becomes_retryable_service_unavailable(self, client_class):
        client_class.return_value.models.generate_content.side_effect = httpx2.ConnectError(
            "temporary DNS failure"
        )

        with self.settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model"):
            with self.assertRaises(GeminiGenerationError) as raised:
                generate_advertisement_content("car", {"brand": "Example"})

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.retry_after, 30)
