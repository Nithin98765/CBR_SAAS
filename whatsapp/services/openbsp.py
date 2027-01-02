import os
import secrets
from datetime import timedelta

import requests

from django.contrib.auth.hashers import make_password
from django.utils import timezone

from whatsapp.models import WhatsappAccount

class OpenBSPError(Exception):
    """Custom exception for OpenBSP API errors."""
    pass

class OpenBSPService:
    
    def __init__(self):
        self.base_url = os.getenv("OPENBSP_SUPABASE_URL", "").strip("/")
        self.publishable_key = os.getenv("OPENBSP_PUBLISHABLE_KEY")
        self.api_key = os.getenv("OPENBSP_API_KEY")
        self.organization_id = os.getenv("OPENBSP_ORGANIZATION_ID")
        
        if not all([self.base_url, self.publishable_key, self.api_key, self.organization_id]):
            raise OpenBSPError("OpenBSP configuration is incomplete. Please check environment variables.")
        
        # Set up headers for API requests
        self.headers = {
            "apikey": self.publishable_key,
            "api-key" : self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
    
    def _request(self, method, endpoint, **kwargs):
        
        url = f"{self.base_url}/rest/v1/{endpoint.lstrip('/')}"
        
        try:
            request_headers = kwargs.pop("headers", self.headers)
            response = requests.request(
                method=method,
                url=url,
                headers=request_headers,
                timeout=20,
                **kwargs,
            )
            
            response.raise_for_status()
            
            if response.status_code == 204 or not response.content:
                return None
            return response.json()
        except requests.exceptions.RequestException as e:
            # Avoid logging credentials or sensitive information
            status = getattr(
                getattr(e, 'response', None), 'status_code', None
            )
            raise OpenBSPError(f"OpenBSP API request failed: {str(e)} (Status code: {status})") from e
        
    def get_organization(self):
        
        result = self._request(
            "GET",
            "organizations",
            params={
                "select" : "id, name",
                "id":f"eq.{self.organization_id}"
            }
        )
        
        if not result:
            raise OpenBSPError("Organization not found in OpenBSP.")
        
        return result[0]  # Assuming the first result is the desired organization
    
    def create_seller_onboarding_token(self, account, public_backend_url, seller_name):
        
        
        if account.account_type != "seller" or not account.owner_id:
            raise OpenBSPError(
                "A valid seller whatsapp account is required to create an onboarding token."
            )
        
        if account.connection_status == "connected":
            raise OpenBSPError(
                "This seller already has a connected WhatsApp account. Please disconnect before creating a new onboarding token."
            )
        if account.onboarding_token_id:
            raise OpenBSPError(
                "An onboarding token already exists for this seller. Please use the existing token or disconnect the account before creating a new one."
            )
        
        public_backend_url = public_backend_url.rstrip("/")
        
        if not public_backend_url.startswith("https://"):
            raise OpenBSPError(
                "The public backend URL must start with 'https://'."
            )
        
        # Unique callback URL for this seller
        callback_url = (
            f"{public_backend_url}/api/whatsapp/webhook/seller/"
            f"{account.webhook_id}/"
        )
        
        # Generate a secret for meta webhook verification
        meta_verify_token = secrets.token_urlsafe(32)
        
        expires_at = timezone.now() + timedelta(days=24)
        
        payload = {
            "name" : seller_name,
            "organization_id" : self.organization_id,
            "callback_url" : callback_url,
            "service" : "whatsapp",
            "expires_at" : expires_at.isoformat(),
            "verify_token" : meta_verify_token,
        }
        
        result = self._request(
            "POST",
            "onboarding_tokens?select=id",
            json=payload,
            headers={
                **self.headers,
                "Prefer": "return=representation"
            }
        )
        
        if not result or "id" not in result[0]:
            raise OpenBSPError("Failed to create onboarding token in OpenBSP.")
        
        
        # save only the hash of the meta verification token
        account.callback_url = callback_url
        account.meta_verify_token_hash = make_password(meta_verify_token)
        account.onboarding_token_id = str(result[0]["id"])
        account.organization_id = self.organization_id
        account.save(update_fields=[
            "callback_url",
            "meta_verify_token_hash",
            "onboarding_token_id",
            "organization_id",
            "updated_at"
        ])
        
        onboarding_url = (
            "https://web.openbsp.dev/onboard/whatsapp/"
            f"{result[0]['id']}"
        )

        return {
            "onboarding_url": onboarding_url,
            "expires_at": expires_at,
        }
