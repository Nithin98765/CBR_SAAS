from django.shortcuts import render
from django.db import transaction
from django.utils import timezone

from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from advertisements.models import Advertisement
from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer



class StartConversationAPIView(APIView):
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        advertisement_id = request.data.get("advertisement_id")
        content = request.data.get("content", "").strip()
        
        # validate adverstisement_id
        if not advertisement_id:
            return Response(
                {"error": "advertisement_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        # validate initial message
        if not content:
            return Response(
                {"error": "Initial message content is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        if len(content) > 1000:
            return Response(
                {"error": "Message content exceeds maximum length of 1000 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        
        # find a published adverstiment
        try:
            advertisement = Advertisement.objects.select_related(
                "seller"
            ).get(id=advertisement_id, status="published")
        except Advertisement.DoesNotExist:
            return Response(
                {"error": "Advertisement not found or not published."},
                status=status.HTTP_404_NOT_FOUND,
            )
        
        
        buyer = request.user
        seller = advertisement.seller
        
        # Prevent users from starting a conversation with themselves
        if buyer.id == seller.id:
            return Response(
                {"error": "You cannot start a conversation with yourself."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        
        with transaction.atomic():
            
            #create a conversation or retrieve an existing one
            conversation, created = Conversation.objects.get_or_create(
                buyer=buyer,
                seller=seller,
                advertisement=advertisement,
                defaults={"last_message_at": timezone.now()},
            )
            
            # create the initial message
            message = Message.objects.create(
                conversation=conversation,
                sender=buyer,
                content=content,
            )
            
            # update the last_message_at timestamp
            conversation.last_message_at = message.created_at
            
            conversation.save(update_fields=["last_message_at", "updated_at"])
        
        return Response(
            {
                "message" :(
                    "Conversation started successfully."
                    if created else "Message sent to existing conversation."
                ),
                "conversation": ConversationSerializer(conversation).data,
                "last_message": MessageSerializer(message).data,
                "is_new_conversation": created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )