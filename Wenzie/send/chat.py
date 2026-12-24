"""Shared contact and message handling for HTTP and WebSocket chat."""
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import AcceptedUser, Message


MAX_MESSAGE_LENGTH = 4000


def message_text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError({"error": "Write a message before sending."})
    content = value.strip()
    if len(content) > MAX_MESSAGE_LENGTH:
        raise ValidationError({"error": f"Keep your message within {MAX_MESSAGE_LENGTH} characters."})
    return content


def contacts_for(user):
    # Read older one-sided contact records as well as the current reciprocal pairs.
    outgoing = AcceptedUser.objects.filter(user=user).values("accepted_user_id")
    incoming = AcceptedUser.objects.filter(accepted_user=user).values("user_id")
    return User.objects.filter(Q(pk__in=outgoing) | Q(pk__in=incoming)).exclude(pk=user.pk)


def room_name(first_id, second_id):
    low, high = sorted((first_id, second_id))
    return f"chat_{low}_{high}"


def send_chat(sender, receiver, content):
    content = message_text(content)
    if not contacts_for(sender).filter(pk=receiver.pk).exists():
        raise PermissionDenied("You can chat after a letter is accepted.")
    if not receiver.is_active:
        raise PermissionDenied("This pen pal is no longer receiving messages.")
    message = Message.objects.create(
        sender=sender, receiver=receiver, content=content,
        status=Message.ACCEPTED, message_type=Message.CHAT,
    )
    event = {
        "type": "chat_message",
        "message_id": message.pk,
        "message": message.content,
        "sender_id": sender.pk,
        "sender_username": sender.username,
        "receiver_id": receiver.pk,
        "timestamp": message.timestamp.isoformat(),
    }

    def publish():
        layer = get_channel_layer()
        if layer:
            async_to_sync(layer.group_send)(room_name(sender.pk, receiver.pk), event)

    # History remains authoritative if the realtime transport is unavailable.
    transaction.on_commit(publish, robust=True)
    return message
