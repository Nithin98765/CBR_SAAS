"""Chat endpoints used by the website's Messages page.

Only the buyer and the seller of a conversation can read it or write in it.
New messages are fetched by polling (?after=<last message id>).
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Conversation, Message
from .views import StartConversationAPIView

MAX_MESSAGE_LENGTH = 1000
# Spam limit: messages one person can send per minute
MAX_MESSAGES_PER_MINUTE = 30
# Messages returned when a chat is opened
THREAD_LIMIT = 200


def _too_many_messages(user):
    since = timezone.now() - timedelta(minutes=1)
    return Message.objects.filter(sender=user, created_at__gte=since).count() >= MAX_MESSAGES_PER_MINUTE


def _slow_down():
    return Response(
        {"error": "You're sending messages too quickly. Please wait a minute."},
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


def _photo(request, user):
    profile = getattr(user, "profile", None)
    if profile is None or not profile.profile_image:
        return ""
    return request.build_absolute_uri(profile.profile_image.url)


def _ad_image(request, advertisement):
    first = advertisement.images.all()[:1]
    if not first or not first[0].image:
        return ""
    return request.build_absolute_uri(first[0].image.url)


def message_data(message, user):
    return {
        "id": message.id,
        "content": message.content,
        "created_at": message.created_at,
        "mine": message.sender_id == user.id,
        "is_read": message.is_read,
    }


def conversation_data(request, conversation, user, last_message=None, unread_count=0):
    is_buyer = conversation.buyer_id == user.id
    other = conversation.seller if is_buyer else conversation.buyer
    ad = conversation.advertisement
    return {
        "id": conversation.id,
        "role": "buyer" if is_buyer else "seller",
        "other_user": {"id": other.id, "name": other.full_name or "DISCUSS user", "photo": _photo(request, other)},
        "advertisement": {
            "id": ad.id,
            "title": ad.title,
            "price": ad.price,
            "image": _ad_image(request, ad),
            "category": (ad.attributes or {}).get("category_slug") or ad.category,
            "status": ad.status,
        },
        "last_message": message_data(last_message, user) if last_message else None,
        "unread_count": unread_count,
        "last_message_at": conversation.last_message_at,
    }


def _my_conversation(user, pk):
    return Conversation.objects.filter(Q(buyer=user) | Q(seller=user), pk=pk).first()


class ConversationsAPIView(StartConversationAPIView):
    """GET: my chats, newest first. POST: start a chat about an ad (the existing start view)."""

    def get(self, request):
        user = request.user
        last_id = Subquery(
            Message.objects.filter(conversation=OuterRef("pk")).order_by("-created_at", "-id").values("id")[:1]
        )
        conversations = list(
            Conversation.objects.filter(Q(buyer=user) | Q(seller=user))
            .select_related("buyer__profile", "seller__profile", "advertisement")
            .prefetch_related("advertisement__images")
            .annotate(
                last_id=last_id,
                unread=Count("messages", filter=Q(messages__is_read=False) & ~Q(messages__sender=user)),
            )
            .order_by("-last_message_at", "-created_at")
        )
        last_messages = Message.objects.in_bulk([item.last_id for item in conversations if item.last_id])
        return Response(
            [
                conversation_data(request, item, user, last_messages.get(item.last_id), item.unread)
                for item in conversations
            ]
        )

    def post(self, request):
        if _too_many_messages(request.user):
            return _slow_down()
        return super().post(request)


class ConversationMessagesAPIView(APIView):
    """GET: messages in a chat (only newer than ?after=<id> when given). POST: send a message."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        conversation = _my_conversation(request.user, pk)
        if conversation is None:
            return Response({"error": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)

        messages = conversation.messages.all()
        after = request.query_params.get("after")
        if after:
            if not after.isdigit():
                return Response({"error": "Invalid message id."}, status=status.HTTP_400_BAD_REQUEST)
            messages = messages.filter(id__gt=int(after)).order_by("created_at", "id")
        else:
            # The latest messages, oldest first
            messages = reversed(list(messages.order_by("-created_at", "-id")[:THREAD_LIMIT]))
        return Response({"messages": [message_data(message, request.user) for message in messages]})

    def post(self, request, pk):
        user = request.user
        conversation = _my_conversation(user, pk)
        if conversation is None:
            return Response({"error": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)

        content = str(request.data.get("content", "")).strip()
        if not content:
            return Response({"error": "Type a message first."}, status=status.HTTP_400_BAD_REQUEST)
        if len(content) > MAX_MESSAGE_LENGTH:
            return Response(
                {"error": f"Messages can be up to {MAX_MESSAGE_LENGTH} characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if _too_many_messages(user):
            return _slow_down()

        with transaction.atomic():
            message = Message.objects.create(conversation=conversation, sender=user, content=content)
            conversation.last_message_at = message.created_at
            conversation.save(update_fields=["last_message_at", "updated_at"])
        return Response(message_data(message, user), status=status.HTTP_201_CREATED)


class ConversationReadAPIView(APIView):
    """Mark the other person's messages in a chat as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        conversation = _my_conversation(request.user, pk)
        if conversation is None:
            return Response({"error": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)
        updated = (
            conversation.messages.filter(is_read=False)
            .exclude(sender=request.user)
            .update(is_read=True, read_at=timezone.now())
        )
        return Response({"marked_read": updated})


class UnreadCountAPIView(APIView):
    """How many messages in my chats I haven't read yet."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        unread = (
            Message.objects.filter(Q(conversation__buyer=user) | Q(conversation__seller=user), is_read=False)
            .exclude(sender=user)
            .count()
        )
        return Response({"unread": unread})
