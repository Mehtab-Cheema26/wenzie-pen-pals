import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Message, User

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.thread_id = self.scope['url_route']['kwargs']['thread_id']
        self.room_group_name = f'chat_{self.thread_id}'

        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()

    async def disconnect(self, close_code):
        # Leave room group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data):
        text_data_json = json.loads(text_data)
        message = text_data_json['message']
        sender_id = text_data_json['sender_id']
        thread_id = text_data_json['thread_id']

        # Get the original message to find the receiver
        original_message = await self.get_original_message(thread_id)
        if not original_message:
            return

        # Determine receiver based on the original message
        receiver_id = original_message['sender_id'] if sender_id == original_message['receiver_id'] else original_message['receiver_id']

        # Save message to database
        await self.save_message(sender_id, receiver_id, message)

        # Send message to room group
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'message': message,
                'sender_id': sender_id,
                'receiver_id': receiver_id,
                'thread_id': thread_id
            }
        )

    async def chat_message(self, event):
        message = event['message']
        sender_id = event['sender_id']
        receiver_id = event['receiver_id']
        thread_id = event['thread_id']

        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'message': message,
            'sender_id': sender_id,
            'receiver_id': receiver_id,
            'thread_id': thread_id
        }))

    @database_sync_to_async
    def get_original_message(self, thread_id):
        try:
            message = Message.objects.get(id=thread_id)
            return {
                'sender_id': message.sender.id,
                'receiver_id': message.receiver.id
            }
        except Message.DoesNotExist:
            return None

    @database_sync_to_async
    def save_message(self, sender_id, receiver_id, message):
        sender = User.objects.get(id=sender_id)
        receiver = User.objects.get(id=receiver_id)
        
        Message.objects.create(
            sender=sender,
            receiver=receiver,
            content=message,
            status=Message.ACCEPTED
        ) 