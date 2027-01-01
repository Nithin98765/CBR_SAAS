from django.db import models
from django.conf import settings
from django.db.models import Q, F

from advertisements.models import Advertisement


# Create your models here.

class Conversation(models.Model):
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="buyer_conversations"
    )
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="seller_conversations"
    )
    advertisement = models.ForeignKey(
        Advertisement, on_delete=models.CASCADE, related_name="conversations"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    last_message_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ["-last_message_at", "-created_at"]
        
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "seller", "advertisement"],
                name="unique_conversation",
            ),
            models.CheckConstraint(
                condition=~Q(buyer=F("seller")),
                name="conversation_buyer_not_seller"
                
            ),
        ]
        
        indexes = [
            models.Index(
                fields=["buyer", "-last_message_at"],
                name="conversation_buyer_recent_idx",
            ),
            models.Index(
                fields=["seller", "-last_message_at"],
                name="conversation_seller_recent_idx",
            ),
        ]
        
    def __str__(self):
        return f"Conversation between {self.buyer} and {self.seller} about {self.advertisement}"
        
        
class Message(models.Model):

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages",
    )

    content = models.TextField()

    is_read = models.BooleanField(default=False)

    read_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        ordering = ["created_at"]

        indexes = [
            models.Index(
                fields=["conversation", "created_at"],
                name="message_conversation_time_idx",
            ),
            models.Index(
                fields=["conversation", "is_read"],
                name="message_unread_idx",
            ),
        ]

    def __str__(self):
        return f"Message {self.id} - Conversation {self.conversation_id}"