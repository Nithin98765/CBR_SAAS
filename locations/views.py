import requests
import logging

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework import status

logger = logging.getLogger(__name__)


class PincodeLookupAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pincode):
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

            return Response({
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
            })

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