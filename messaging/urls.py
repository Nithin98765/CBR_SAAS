from django.urls import path

from .chat_views import (
    ConversationMessagesAPIView,
    ConversationReadAPIView,
    ConversationsAPIView,
    UnreadCountAPIView,
)

urlpatterns = [
    # GET: my chats; POST: start a chat about an ad (StartConversationAPIView)
    path(
        "conversations/",
        ConversationsAPIView.as_view(),
        name="start-conversation"
    ),
    path("conversations/<int:pk>/messages/", ConversationMessagesAPIView.as_view(), name="conversation-messages"),
    path("conversations/<int:pk>/read/", ConversationReadAPIView.as_view(), name="conversation-read"),
    path("unread-count/", UnreadCountAPIView.as_view(), name="unread-messages"),
]
