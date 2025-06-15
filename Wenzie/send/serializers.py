from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Message

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email']

class MessageSerializer(serializers.ModelSerializer):
    sender = UserSerializer(read_only=True)
    recipient = UserSerializer(read_only=True)
    recipient_id = serializers.IntegerField(write_only=True)
    content = serializers.CharField(max_length=1000)
    sender_username = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ['id', 'sender', 'recipient', 'recipient_id', 'content', 'timestamp', 'is_read', 'sender_username']
        read_only_fields = ['sender', 'timestamp', 'is_read']

    def get_sender_username(self, obj):
        return obj.sender.username if obj.sender else None 