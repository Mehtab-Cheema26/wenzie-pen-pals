import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import JsonWebsocketConsumer
from channels.middleware import BaseMiddleware
from asgiref.sync import async_to_sync
from django.contrib.auth.models import AnonymousUser
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import APIException

from .chat import contacts_for, room_name, send_chat


class TokenAuthMiddleware(BaseMiddleware):
    """Keep token-authenticated clients compatible alongside Django web sessions."""

    async def __call__(self, scope, receive, send):
        query = parse_qs(scope.get("query_string", b"").decode("ascii", errors="replace"))
        token = query.get("token", [None])[0]
        if token:
            user = await self.get_user(token)
            scope = {**scope, "user": user or AnonymousUser()}
        return await super().__call__(scope, receive, send)

    @database_sync_to_async
    def get_user(self, key):
        token = Token.objects.select_related("user").filter(key=key, user__is_active=True).first()
        return token.user if token else None


class ChatConsumer(JsonWebsocketConsumer):
    def connect(self):
        self.user = self.scope["user"]
        if not self.user.is_authenticated:
            self.close(code=4401)
            return
        partner_id = self.scope["url_route"]["kwargs"]["thread_id"]
        self.partner = contacts_for(self.user).filter(pk=partner_id, is_active=True).first()
        if not self.partner:
            self.close(code=4403)
            return
        self.room = room_name(self.user.pk, self.partner.pk)
        async_to_sync(self.channel_layer.group_add)(self.room, self.channel_name)
        self.accept()

    def disconnect(self, close_code):
        if hasattr(self, "room"):
            async_to_sync(self.channel_layer.group_discard)(self.room, self.channel_name)

    def receive(self, text_data=None, bytes_data=None, **kwargs):
        try:
            payload = json.loads(text_data or "")
        except ValueError:
            self.send_json({"error": "Enter a valid chat message."})
            return
        if not isinstance(payload, dict) or (
            str(payload.get("receiver_id", self.partner.pk)) != str(self.partner.pk)
        ):
            self.send_json({"error": "Choose the contact for this conversation."})
            return
        try:
            send_chat(self.user, self.partner, payload.get("message"))
        except APIException as error:
            detail = error.detail
            self.send_json({"error": detail.get("error") if isinstance(detail, dict) else detail})

    def chat_message(self, event):
        payload = {key: value for key, value in event.items() if key != "type"}
        payload["thread_id"] = str(self.partner.pk)
        self.send_json(payload)
