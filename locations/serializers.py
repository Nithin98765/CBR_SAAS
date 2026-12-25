from rest_framework import serializers


class ReverseGeocodeSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitude = serializers.FloatField(min_value=-180.0, max_value=180.0)
    
    
class UserLocationSerializer(serializers.Serializer):

    latitude = serializers.FloatField(
        min_value=-90,
        max_value=90
    )

    longitude = serializers.FloatField(
        min_value=-180,
        max_value=180
    )

    country = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default=""
    )

    state = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default=""
    )

    district = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default=""
    )

    city = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default=""
    )

    locality = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        default=""
    )

    pincode = serializers.CharField(
        max_length=10,
        required=False,
        allow_blank=True,
        default=""
    )

    source = serializers.ChoiceField(
        choices=["current", "manual"]
    )

    def validate_latitude(self, value):
        return round(value, 4)

    def validate_longitude(self, value):
        return round(value, 4)