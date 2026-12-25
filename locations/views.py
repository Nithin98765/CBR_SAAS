import requests
import logging

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework import status
from django.core.cache import cache
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated

from accounts.models import UserProfile

from .serializers import ReverseGeocodeSerializer, UserLocationSerializer

logger = logging.getLogger(__name__)


class PincodeLookupAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pincode):
        # Check if the result is already cached
        cached_result = cache.get(f"pincode_{pincode}")
        if cached_result:
            return Response(cached_result)

        url = f"https://api.postalpincode.in/pincode/{pincode}"

        try:
            api_response = requests.get(
                url,
                timeout=20,
                headers={
                    "User-Agent": "Discuss/1.0"
                }
            )

            print("Postal API status:", api_response.status_code)
            print("Postal API response:", api_response.text[:2000])

            api_response.raise_for_status()

            data = api_response.json()

            if not data or data[0].get("Status") != "Success":
                return Response({
                    "success": False,
                    "message": "Invalid PIN code or no postal records found."
                }, status=status.HTTP_404_NOT_FOUND)

            post_offices = data[0].get("PostOffice", [])

            if not post_offices:
                return Response({
                    "success": False,
                    "message": "No post offices found for this PIN code."
                }, status=status.HTTP_404_NOT_FOUND)

            first_office = post_offices[0]
            
            result = {
                "success": True,
                "pincode": pincode,
                "state": first_office.get("State"),
                "district": first_office.get("District"),
                "country": first_office.get("Country"),
                "post_offices": [
                    {
                        "name": office.get("Name"),
                        "branch_type": office.get("BranchType"),
                        "delivery_status": office.get("DeliveryStatus"),
                        "district": office.get("District"),
                        "taluk": office.get("Taluk") or office.get("Block"),
                        "state": office.get("State"),
                        "country": office.get("Country"),
                        "division": office.get("Division"),
                        "region": office.get("Region"),
                        "circle": office.get("Circle"),
                    }
                    for office in post_offices
                ]
            }

            # Cache the result for 24 hours
            cache.set(f"pincode_{pincode}", result, timeout=86400)
            return Response(result)

        except requests.exceptions.Timeout:
            logger.exception("Postal API request timed out")
            return Response({
                "success": False,
                "message": "Postal API request timed out."
            }, status=status.HTTP_504_GATEWAY_TIMEOUT)

        except requests.exceptions.SSLError:
            logger.exception("Postal API SSL error")
            return Response({
                "success": False,
                "message": "SSL verification failed while connecting to Postal API."
            }, status=status.HTTP_502_BAD_GATEWAY)

        except requests.exceptions.RequestException:
            logger.exception("Postal API connection error")
            return Response({
                "success": False,
                "message": "Could not connect to Postal API."
            }, status=status.HTTP_502_BAD_GATEWAY)

        except ValueError:
            logger.exception("Invalid JSON received from Postal API")
            return Response({
                "success": False,
                "message": "Postal API returned an invalid response."
            }, status=status.HTTP_502_BAD_GATEWAY)
class ReverseGeocodeAPIView(APIView):
    permission_classes = [AllowAny]
    
    def post(self, request):
        
        serializer = ReverseGeocodeSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        latitude = serializer.validated_data['latitude']
        longitude = serializer.validated_data['longitude']
        
        # cache coordinates to avoid repeated API calls for the same location
        cache_key = f"reverse_geocode_{latitude:.5f}_{longitude:.5f}"
        
        cached_result = cache.get(cache_key)
        if cached_result:
            return Response(cached_result)
        
        url = "https://nominatim.openstreetmap.org/reverse"
        
        params = {
            "format": "jsonv2",
            "lat": latitude,
            "lon": longitude,
            "addressdetails": 1,
            "zoom": 18,
            
        }
        
        headers = {
            "User-Agent": "Discuss/1.0"
        }
        
        try:
            
            api_response = requests.get(url, params=params, headers=headers, timeout=20)
            
            if api_response.status_code == 404:
                return Response({
                    "success": False,
                    "message": "No address found for the given coordinates."
                }, status=status.HTTP_404_NOT_FOUND)
                
            if api_response.status_code == 429:
                return Response({
                    "success": False,
                    "message": "Rate limit exceeded for the reverse geocoding API."
                }, status=status.HTTP_429_TOO_MANY_REQUESTS)
            
            api_response.raise_for_status()
            
            data = api_response.json()
            address = data.get("address", {})
            
            result = {
                "success" : True,
                "location":{
                    "latitude": latitude,
                    "longitude": longitude,
                    "country": address.get("country", ""),
                    "state": address.get("state", ""),
                    "district": (
                        address.get("state_district")
                        or address.get("county")
                        or ""
                    ),
                    "city": (
                        address.get("city")
                        or address.get("town")
                        or address.get("village")
                        or address.get("municipality")
                        or ""
                    ),
                    "locality": (
                        address.get("suburb")
                        or address.get("neighbourhood")
                        or address.get("quarter")
                        or address.get("residential")
                        or ""
                    ),
                    "pincode": address.get("postcode", "")
                }
            }

            # Cache the result for 24 hours
            cache.set(cache_key, result, timeout=86400)
            return Response(result)

        except requests.exceptions.Timeout:
            logger.exception("Reverse geocoding request timed out")
            return Response({
                "success": False,
                "message": "Reverse geocoding request timed out."
            }, status=status.HTTP_504_GATEWAY_TIMEOUT)
        except requests.exceptions.RequestException:
            logger.exception("Reverse geocoding API connection error")
            return Response({
                "success": False,
                "message": "Could not connect to reverse geocoding API."
            }, status=status.HTTP_502_BAD_GATEWAY)
        except ValueError:
            logger.exception("Invalid JSON received from reverse geocoding API")
            return Response({
                "success": False,
                "message": "Reverse geocoding API returned an invalid response."
            }, status=status.HTTP_502_BAD_GATEWAY)
            


class CurrentUserLocationAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get_profile(self):
        profile, created = UserProfile.objects.get_or_create(
            user=self.request.user
        )
        return profile

    def get(self, request):

        profile = self.get_profile()

        if (
            profile.preferred_latitude is None
            or profile.preferred_longitude is None
        ):
            return Response({
                "success": True,
                "has_location": False,
                "message": "No saved location preference."
            }, status=status.HTTP_200_OK)

        location = {
            "latitude": profile.preferred_latitude,
            "longitude": profile.preferred_longitude,
            "country": profile.preferred_country,
            "state": profile.preferred_state,
            "district": profile.preferred_district,
            "city": profile.preferred_city,
            "locality": profile.preferred_locality,
            "pincode": profile.preferred_pincode,
            "source": profile.preferred_location_source
        }

        return Response({
            "success": True,
            "has_location": True,
            "location": location
        }, status=status.HTTP_200_OK)

    def put(self, request):

        serializer = UserLocationSerializer(data=request.data)

        if not serializer.is_valid():
            return Response({
                "success": False,
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        profile = self.get_profile()
        data = serializer.validated_data

        profile.preferred_latitude = data["latitude"]
        profile.preferred_longitude = data["longitude"]
        profile.preferred_country = data["country"]
        profile.preferred_state = data["state"]
        profile.preferred_district = data["district"]
        profile.preferred_city = data["city"]
        profile.preferred_locality = data["locality"]
        profile.preferred_pincode = data["pincode"]
        profile.preferred_location_source = data["source"]

        profile.save()

        return Response({
            "success": True,
            "message": "Location preference saved successfully.",
            "location": {
                "latitude": profile.preferred_latitude,
                "longitude": profile.preferred_longitude,
                "country": profile.preferred_country,
                "state": profile.preferred_state,
                "district": profile.preferred_district,
                "city": profile.preferred_city,
                "locality": profile.preferred_locality,
                "pincode": profile.preferred_pincode,
                "source": profile.preferred_location_source
            }
        }, status=status.HTTP_200_OK)

    def delete(self, request):

        profile = self.get_profile()

        profile.preferred_latitude = None
        profile.preferred_longitude = None
        profile.preferred_country = ""
        profile.preferred_state = ""
        profile.preferred_district = ""
        profile.preferred_city = ""
        profile.preferred_locality = ""
        profile.preferred_pincode = ""
        profile.preferred_location_source = ""

        profile.save()

        return Response({
            "success": True,
            "message": "Location preference cleared successfully."
        }, status=status.HTTP_200_OK)
        
