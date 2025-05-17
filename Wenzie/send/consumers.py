import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Message, User
from .bot import chatbot

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_name = self.scope['url_route']['kwargs']['room_name']
        self.room_group_name = f'chat_{self.room_name}'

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
        receiver_id = text_data_json['receiver_id']

        # Save message to database
        await self.save_message(sender_id, receiver_id, message)

        # Check if the message is for the bot
        if receiver_id == 'bot':
            # Process message with chatbot
            bot_response = await chatbot.process_message(message)
            
            # Save bot's response to database
            await self.save_message('bot', sender_id, bot_response)
            
            # Send bot's response back to the sender
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_message',
                    'message': bot_response,
                    'sender_id': 'bot',
                    'receiver_id': sender_id
                }
            )
        else:
            # Send message to room group
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_message',
                    'message': message,
                    'sender_id': sender_id,
                    'receiver_id': receiver_id
                }
            )

    async def chat_message(self, event):
        message = event['message']
        sender_id = event['sender_id']
        receiver_id = event['receiver_id']

        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'message': message,
            'sender_id': sender_id,
            'receiver_id': receiver_id
        }))

    @database_sync_to_async
    def save_message(self, sender_id, receiver_id, message):
        if sender_id == 'bot':
            sender = None
        else:
            sender = User.objects.get(id=sender_id)
        
        if receiver_id == 'bot':
            receiver = None
        else:
            receiver = User.objects.get(id=receiver_id)
            
        Message.objects.create(
            sender=sender,
            receiver=receiver,
            content=message,
            is_bot_message=(sender_id == 'bot')
        ) 