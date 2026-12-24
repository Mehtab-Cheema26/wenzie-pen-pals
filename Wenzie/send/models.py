from django.db import models
from django.contrib.auth.models import User

# Create your models here.

class Message(models.Model):
    PENDING = 'pending'
    ACCEPTED = 'accepted'
    DECLINED = 'declined'
    
    STATUS_CHOICES = [
        (PENDING, 'Pending'),
        (ACCEPTED, 'Accepted'),
        (DECLINED, 'Declined'),
    ]

    LETTER = 'letter'
    CHAT = 'chat'
    
    MESSAGE_TYPE_CHOICES = [
        (LETTER, 'Letter'),
        (CHAT, 'Chat'),
    ]

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages', null=True)
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages', null=True)
    content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    response = models.TextField(null=True, blank=True)
    is_bot_message = models.BooleanField(default=False)
    message_type = models.CharField(max_length=10, choices=MESSAGE_TYPE_CHOICES, default=LETTER)

    class Meta:
        ordering = ['timestamp']

    @classmethod
    def pending_for(cls, user):
        return cls.objects.filter(
            receiver=user, status=cls.PENDING,
            message_type=cls.LETTER, sender__isnull=False,
        )

    def __str__(self):
        if self.is_bot_message:
            return f"Bot: {self.content[:50]}"
        return f"{self.sender.username if self.sender else 'Bot'} -> {self.receiver.username if self.receiver else 'Bot'}: {self.content[:50]}"

class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='notifications')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Notification for {self.user.username}: {self.message.content[:50]}"

class AcceptedUser(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='accepted_users')
    accepted_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='accepted_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'accepted_user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} accepted {self.accepted_user.username}"
