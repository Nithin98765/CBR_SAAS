from rest_framework import serializers
from .models import Message, Conversation

class MessageSerializer(serializers.ModelSerializer):
    
    sender_name = serializers.CharField(source='sender.full_name', read_only=True)
    
    class Meta:
        model = Message
        fields =[
            "id",
            "sender",
            "sender_name",
            "content",
            "is_read",
            "read_at",
            "created_at",
        ]
        read_only_fields = ["id", "sender", "sender_name", "is_read", "read_at", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    
    buyer_name = serializers.CharField(source='buyer.full_name', read_only=True)
    seller_name = serializers.CharField(source='seller.full_name', read_only=True)
    
    advertisement_title = serializers.CharField(source='advertisement.title', read_only=True)
    
    class Meta:
        model = Conversation
        fields = [
            "id",
            "buyer",
            "buyer_name",
            "seller",
            "seller_name",
            "advertisement",
            "advertisement_title",
            "created_at",
            "updated_at",
            "last_message_at",
        ]
        read_only_fields = fields
        
        
        