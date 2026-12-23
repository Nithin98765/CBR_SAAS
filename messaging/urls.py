from django.urls import path
from .views import StartConversationAPIView

urlpatterns = [
    path(
        "conversations/",
        StartConversationAPIView.as_view(),
        name="start-conversation"
    ),
]