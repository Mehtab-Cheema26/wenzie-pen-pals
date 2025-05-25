import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import User
from .models import Message
from channels.middleware import BaseMiddleware
from channels.auth import AuthMiddlewareStack
from django.contrib.auth.models import AnonymousUser
from rest_framework.authtoken.models import Token
import logging

logger = logging.getLogger(__name__)

class TokenAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        try:
            # Get the token from the query string
            query_string = scope.get('query_string', b'').decode()
            query_params = dict(q.split('=') for q in query_string.split('&') if q)
            token_key = query_params.get('token', None)
            
            if token_key:
                # Get the user from the token
                user = await self.get_user(token_key)
                if user:
                    scope['user'] = user
                    return await super().__call__(scope, receive, send)
            
            scope['user'] = AnonymousUser()
            return await super().__call__(scope, receive, send)
        except Exception as e:
            logger.error(f"Error in TokenAuthMiddleware: {str(e)}")
            scope['user'] = AnonymousUser()
            return await super().__call__(scope, receive, send)

    @database_sync_to_async
    def get_user(self, token_key):
        try:
            token = Token.objects.get(key=token_key)
            return token.user
        except Token.DoesNotExist:
            return None

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope["user"]
        if not self.user.is_authenticated:
            await self.close()
            return

        # Get thread_id from URL
        self.thread_id = self.scope['url_route']['kwargs']['thread_id']
        
        # Join room group
        self.room_group_name = f"chat_{self.thread_id}"
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()
        logger.info(f"WebSocket connected for user {self.user.username} to thread {self.thread_id}")

    async def disconnect(self, close_code):
        # Leave room group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        logger.info(f"WebSocket disconnected for user {self.user.username} from thread {self.thread_id}")

    async def receive(self, text_data):
        try:
            text_data_json = json.loads(text_data)
            message = text_data_json["message"]
            receiver_id = text_data_json["receiver_id"]

            logger.info(f"Received message from {self.user.username} to user {receiver_id}: {message}")

            # Save message to database
            await self.save_message(message, receiver_id)

            # Send message to room group
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "chat_message",
                    "message": message,
                    "sender_id": self.user.id,
                    "sender_username": self.user.username,
                    "thread_id": self.thread_id
                }
            )
        except Exception as e:
            logger.error(f"Error in receive: {str(e)}")

    async def chat_message(self, event):
        try:
            message = event["message"]
            sender_id = event["sender_id"]
            sender_username = event["sender_username"]
            thread_id = event["thread_id"]

            # Send message to WebSocket
            await self.send(text_data=json.dumps({
                "message": message,
                "sender_id": sender_id,
                "sender_username": sender_username,
                "thread_id": thread_id
            }))
            logger.info(f"Sent message from {sender_username} to WebSocket")
        except Exception as e:
            logger.error(f"Error in chat_message: {str(e)}")

    @database_sync_to_async
    def save_message(self, message, receiver_id):
        try:
            receiver = User.objects.get(id=receiver_id)
            Message.objects.create(
                sender=self.user,
                receiver=receiver,
                content=message,
                message_type=Message.CHAT,
                status=Message.ACCEPTED
            )
            logger.info(f"Saved message from {self.user.username} to {receiver.username}")
        except Exception as e:
            logger.error(f"Error saving message: {str(e)}")
            raise e 