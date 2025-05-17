import json
from datetime import datetime
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Message, User

class ChatBot:
    def __init__(self):
        self.commands = {
            'help': self.help_command,
            'hello': self.hello_command,
            'time': self.time_command,
        }
    
    async def process_message(self, message_text):
        """Process incoming message and return bot response"""
        # Convert message to lowercase for command matching
        message_lower = message_text.lower().strip()
        
        # Check if it's a command
        if message_lower.startswith('/'):
            command = message_lower[1:].split()[0]  # Get the command part
            if command in self.commands:
                return await self.commands[command](message_text)
            return "Unknown command. Type /help for available commands."
        
        # Default response for non-command messages
        return "I'm a simple chatbot. Type /help to see what I can do!"

    async def help_command(self, message):
        """Show available commands"""
        help_text = """
Available commands:
/help - Show this help message
/hello - Get a greeting
/time - Get current time
"""
        return help_text.strip()

    async def hello_command(self, message):
        """Return a greeting"""
        return "Hello! How can I help you today?"

    async def time_command(self, message):
        """Return current time"""
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return f"Current time is: {current_time}"

# Create a singleton instance
chatbot = ChatBot() 