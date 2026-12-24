from collections.abc import Mapping

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import serializers, viewsets
from rest_framework.decorators import api_view
from rest_framework.exceptions import ParseError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from .chat import contacts_for, message_text, send_chat
from .models import AcceptedUser, Message, Notification
from .serializers import MessageSerializer, UserSerializer


def messages_with_people():
    return Message.objects.select_related("sender", "receiver")


def between(first, second):
    return Q(sender=first, receiver=second) | Q(sender=second, receiver=first)


def form_data(request):
    if not isinstance(request.data, Mapping):
        raise ParseError("Send a JSON object or form fields.")
    return request.data


def outgoing_data(message):
    return {
        "id": message.pk,
        "content": message.content,
        "sender": message.sender.username,
        "receiver": message.receiver.username,
        "timestamp": message.timestamp,
        "status": message.status,
        "message_type": message.message_type,
        "is_sent": True,
    }


@transaction.atomic
def post_letter(sender, content):
    content = message_text(content)
    pending = Message.objects.filter(status=Message.PENDING, message_type=Message.LETTER)
    eligible = User.objects.filter(is_active=True).exclude(pk=sender.pk).exclude(
        pk__in=contacts_for(sender).values("pk")
    ).exclude(
        pk__in=pending.filter(sender=sender, receiver__isnull=False).values("receiver_id")
    ).exclude(
        pk__in=pending.filter(receiver=sender, sender__isnull=False).values("sender_id")
    )
    receiver = eligible.order_by("?").first()
    if receiver is None:
        return Response({"error": "No new pen pals are available right now. Try again later."}, status=400)
    letter = Message.objects.create(sender=sender, receiver=receiver, content=content)
    Notification.objects.create(user=receiver, message=letter)
    return Response(outgoing_data(letter))


class MessageViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = MessageSerializer

    def get_queryset(self):
        return Message.pending_for(self.request.user).select_related("sender", "receiver").order_by("-timestamp", "-pk")

    def create(self, request):
        return post_letter(request.user, form_data(request).get("content"))


@api_view(["POST"])
def send_new_message(request):
    return post_letter(request.user, form_data(request).get("content"))


@api_view(["GET"])
def get_unread_messages(request):
    rows = messages_with_people().filter(receiver=request.user, is_read=False).order_by("-timestamp", "-pk")
    return Response(MessageSerializer(rows, many=True).data)


@api_view(["POST"])
def mark_message_as_read(request, message_id):
    updated = Message.objects.filter(pk=message_id, receiver=request.user).update(is_read=True)
    if not updated:
        return Response({"error": "Message not found."}, status=404)
    return Response({"status": "message marked as read"})


@api_view(["GET"])
def get_sent_messages(request):
    rows = messages_with_people().filter(sender=request.user)
    message_type = request.query_params.get("message_type")
    if message_type in (Message.LETTER, Message.CHAT):
        rows = rows.filter(message_type=message_type)
    return Response(MessageSerializer(rows.order_by("-timestamp", "-pk"), many=True).data)


@transaction.atomic
def decide_letter(user, message_id, decision):
    letters = messages_with_people().filter(
        pk=message_id, receiver=user, message_type=Message.LETTER, sender__isnull=False,
    )
    letters.filter(status__in=(Message.PENDING, decision)).update(status=decision, is_read=True)
    letter = get_object_or_404(letters)
    if letter.status != decision:
        return Response({"error": "This letter has already been answered."}, status=409)
    Notification.objects.filter(message=letter, user=user, is_read=False).update(is_read=True)
    if decision == Message.DECLINED:
        return Response({"status": "message declined"})
    AcceptedUser.objects.get_or_create(user=user, accepted_user=letter.sender)
    AcceptedUser.objects.get_or_create(user=letter.sender, accepted_user=user)
    return Response({
        "status": "message accepted", "message_id": letter.pk,
        "sender_username": letter.sender.username, "sender": letter.sender_id,
        "content": letter.content, "timestamp": letter.timestamp,
    })


@api_view(["POST"])
def accept_message(request, message_id):
    return decide_letter(request.user, message_id, Message.ACCEPTED)


@api_view(["POST"])
def decline_message(request, message_id):
    return decide_letter(request.user, message_id, Message.DECLINED)


@api_view(["POST"])
def respond_to_message(request, message_id):
    letter = get_object_or_404(
        Message, pk=message_id, receiver=request.user,
        status=Message.ACCEPTED, message_type=Message.LETTER,
    )
    letter.response = message_text(form_data(request).get("response"))
    letter.save(update_fields=["response"])
    return Response({"status": "response sent"})


@api_view(["GET"])
def get_accepted_messages(request):
    rows = messages_with_people().filter(
        Q(sender=request.user) | Q(receiver=request.user), status=Message.ACCEPTED,
    ).order_by("-timestamp", "-pk")[:20]
    return Response([{
        "id": row.pk, "content": row.content, "timestamp": row.timestamp,
        "sender": row.sender_id, "receiver": row.receiver_id,
        "sender_username": row.sender.username if row.sender else None,
        "receiver_username": row.receiver.username if row.receiver else None,
        "is_sent": row.sender_id == request.user.pk,
    } for row in rows])


@ensure_csrf_cookie
def letter_view(request):
    return render(request, "send/letter.html")


@login_required
@ensure_csrf_cookie
def inbox_view(request):
    return render(request, "send/inbox.html")


@login_required
@ensure_csrf_cookie
def notifications_view(request):
    return render(request, "send/notifications.html")


@api_view(["GET"])
def get_users(request):
    users = contacts_for(request.user).order_by("username", "pk")
    return Response(UserSerializer(users, many=True).data)


@api_view(["GET"])
def get_all_users(request):
    users = User.objects.filter(is_active=True).exclude(pk=request.user.pk).order_by("username")
    return Response(UserSerializer(users, many=True).data)


@api_view(["GET"])
def check_auth(request):
    return Response({"is_authenticated": True, "username": request.user.username, "user_id": request.user.pk})


@api_view(["GET"])
def get_message_thread(request, message_id):
    original = get_object_or_404(
        Message, Q(sender=request.user) | Q(receiver=request.user), pk=message_id,
    )
    rows = Message.objects.filter(between(original.sender_id, original.receiver_id))
    # Legacy messages may reference a removed or unassigned correspondent.
    if original.sender_id is None or original.receiver_id is None:
        rows = rows.filter(pk=original.pk)
    return Response([{
        "id": row.pk, "content": row.content, "timestamp": row.timestamp,
        "is_sent": row.sender_id == request.user.pk,
    } for row in rows.order_by("timestamp", "pk")])


def integer_id(value, minimum=1):
    return serializers.IntegerField(min_value=minimum, max_value=2**63 - 1).run_validation(value)


@api_view(["POST"])
def send_message(request):
    data = form_data(request)
    original = get_object_or_404(
        messages_with_people(), Q(sender=request.user) | Q(receiver=request.user),
        pk=integer_id(data.get("thread_id")),
    )
    receiver = original.sender if original.receiver_id == request.user.pk else original.receiver
    if receiver is None:
        return Response({"error": "This conversation is unavailable."}, status=400)
    message = send_chat(request.user, receiver, data.get("content"))
    return Response({"status": "message sent", "message_id": message.pk})


@api_view(["POST"])
def send_chat_message(request):
    data = form_data(request)
    receiver = get_object_or_404(User, pk=integer_id(data.get("receiver_id")))
    message = send_chat(request.user, receiver, data.get("content"))
    return Response(outgoing_data(message))


@api_view(["GET"])
def get_chatlog_with_user(request, username):
    partner = get_object_or_404(contacts_for(request.user), username=username)
    rows = messages_with_people().filter(between(request.user, partner))
    if "after_id" in request.query_params:
        rows = rows.filter(pk__gt=integer_id(request.query_params["after_id"], minimum=0))
    if request.query_params.get("include_letter") == "1":
        rows = rows.filter(
            Q(message_type=Message.CHAT) | Q(message_type=Message.LETTER, status=Message.ACCEPTED)
        )
    else:
        rows = rows.filter(message_type=Message.CHAT)
    return Response([{
        "id": row.pk, "content": row.content, "timestamp": row.timestamp,
        "sender": row.sender.username, "receiver": row.receiver.username,
        "is_sent": row.sender_id == request.user.pk, "message_type": row.message_type,
    } for row in rows.order_by("timestamp", "pk")])


@api_view(["GET"])
def get_unread_chat_senders(request):
    senders = Message.objects.filter(
        receiver=request.user, is_read=False, message_type=Message.CHAT,
        sender__in=contacts_for(request.user),
    ).order_by("sender__username").values_list("sender__username", flat=True).distinct()
    return Response({"unread_senders": list(senders)})


@api_view(["POST"])
def mark_chat_with_user_read(request, username):
    data = form_data(request)
    sender = get_object_or_404(contacts_for(request.user), username=username)
    unread = Message.objects.filter(
        sender=sender, receiver=request.user, is_read=False, message_type=Message.CHAT,
    )
    if "through_id" in data:
        unread = unread.filter(pk__lte=integer_id(data["through_id"]))
    unread.update(is_read=True)
    return Response({"status": "success"})


@api_view(["GET"])
def get_notifications(request):
    rows = Notification.objects.filter(user=request.user, is_read=False).select_related("message__sender")
    return Response([{
        "id": row.pk, "message_id": row.message_id, "content": row.message.content,
        "sender": row.message.sender.username if row.message.sender else None,
        "created_at": row.created_at,
    } for row in rows])


@api_view(["POST"])
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    return Response({"status": "success"})


@api_view(["POST"])
def mark_all_notifications_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return Response({"status": "success"})
