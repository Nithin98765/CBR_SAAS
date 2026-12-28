from django.db.models import Q, Case, When, Value, IntegerField
from rest_framework.exceptions import ValidationError

from advertisements.models import Advertisement

def get_locations_recommedations(user, category="all"):
    
    
    # Retrieve the user's saved location
    profile = getattr(user, "profile", None)
    
    if profile is None:
        raise ValidationError({
            "location": "Please save your preferred location first"
        })
    
    locality = (profile.preferred_locality or "").strip()
    pincode = (profile.preferred_pincode or "").strip()
    city = (profile.preferred_city or "").strip()
    state = (profile.preferred_state or "").strip()
    
    if not any([locality,pincode, city, state]):
        raise ValidationError({
            "location": "No saved location found. Please update your location"
        })
    
    # published adverstiment only
    queryset = Advertisement.objects.filter(
        status="published"
    ).select_related(
        "seller"
    ).prefetch_related(
        "images"
    )
    
    #category filtering
    if category == "car":
        queryset = queryset.filter(category="car")
    elif category == "property":
        queryset = queryset.filter(category="property")
    else:
        queryset = queryset.filter(
            category__in=["car", "property"]
        )
    
    
    # Build locations matching comditions
    location_conditions = Q()
    ranking_conditions = []
    
    # 1. Same locality and city
    if locality and city:
        condition = Q(
            locality__iexact = locality,
            city__iexact=city
        )
        location_conditions |= condition
        ranking_conditions.append(
            When(condition, then=Value(100))
        )
    
    # 2. same PIN code 
    if pincode:
        condition = Q(
            pincode__iexact=pincode
        )
        location_conditions |= condition
        ranking_conditions.append(
            When(condition, then=Value(90))
        )
    
    # 3. Same city
    if city:
        condition = Q(city__iexact=city)

        location_conditions |= condition
        ranking_conditions.append(
            When(condition, then=Value(80))
        )

    # 4. Same state
    if state:
        condition = Q(state__iexact=state)

        location_conditions |= condition
        ranking_conditions.append(
            When(condition, then=Value(40))
        )

    if not ranking_conditions:
        return Advertisement.objects.none()
    
    # filter and rank advertisements
    queryset = queryset.filter(
        location_conditions
    ).annotate(
        location_score=Case(
            *ranking_conditions,
            default=Value(0),
            output_field=IntegerField()
        )
    ).order_by(
        "-location_score",
        "-created_at",
        "-id"
    )
    
    return queryset
