from django.contrib.auth.models import User
from rest_framework import serializers

from .models import Message


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username"]


class MessageSerializer(serializers.ModelSerializer):
    sender = UserSerializer(read_only=True)
    recipient = UserSerializer(source="receiver", read_only=True)
    sender_username = serializers.CharField(source="sender.username", default=None)
    receiver_username = serializers.CharField(source="receiver.username", default=None)

    class Meta:
        model = Message
        fields = [
            "id", "sender", "recipient", "content", "timestamp", "is_read",
            "sender_username", "receiver_username", "status", "message_type",
        ]
        read_only_fields = fields
