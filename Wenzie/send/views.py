from django.shortcuts import render, get_object_or_404, redirect
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.contrib.auth.models import User
from django.contrib.auth import login
from django.contrib import messages
from .models import Message, Notification, AcceptedUser
from .serializers import MessageSerializer, UserSerializer
import logging
from django.db.models import Q
from django.utils import timezone
import random

logger = logging.getLogger(__name__)

# Create your views here.

class MessageViewSet(viewsets.ModelViewSet):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return Message.objects.filter(receiver=user, status=Message.PENDING).order_by('-timestamp')

    def perform_create(self, serializer):
        serializer.save(sender=self.request.user)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_unread_messages(request):
    messages = Message.objects.filter(receiver=request.user, is_read=False).order_by('-timestamp')
    serializer = MessageSerializer(messages, many=True)
    return Response(serializer.data)

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def mark_message_as_read(request, message_id):
    try:
        message = Message.objects.get(id=message_id, receiver=request.user)
        message.is_read = True
        message.save()
        return Response({'status': 'message marked as read'})
    except Message.DoesNotExist:
        return Response({'error': 'Message not found'}, status=status.HTTP_404_NOT_FOUND)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_sent_messages(request):
    messages = Message.objects.filter(sender=request.user).order_by('-timestamp')
    serializer = MessageSerializer(messages, many=True)
    return Response(serializer.data)

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def accept_message(request, message_id):
    try:
        logger.info(f"Attempting to accept message {message_id} for user {request.user}")
        message = Message.objects.get(id=message_id, receiver=request.user, status=Message.PENDING)
        message.status = Message.ACCEPTED
        message.save()
        
        # Add users to each other's accepted lists
        sender = message.sender
        receiver = request.user
        
        # Add sender to receiver's accepted list
        AcceptedUser.objects.get_or_create(user=receiver, accepted_user=sender)
        # Add receiver to sender's accepted list
        AcceptedUser.objects.get_or_create(user=sender, accepted_user=receiver)
        
        logger.info(f"Message {message_id} accepted successfully")
        return Response({
            'status': 'message accepted',
            'message_id': message.id,
            'sender_username': message.sender.username,
            'sender': message.sender.id,
            'content': message.content,
            'timestamp': message.timestamp
        })
    except Message.DoesNotExist:
        logger.error(f"Message not found or not authorized: {message_id}")
        return Response({'error': 'Message not found or not authorized'}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        logger.error(f"Error accepting message: {str(e)}")
        return Response({'error': 'Failed to accept message'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def decline_message(request, message_id):
    try:
        message = Message.objects.get(id=message_id, receiver=request.user, status=Message.PENDING)
        message.status = Message.DECLINED
        message.save()
        return Response({'status': 'message declined'})
    except Message.DoesNotExist:
        return Response({'error': 'Message not found'}, status=status.HTTP_404_NOT_FOUND)

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def respond_to_message(request, message_id):
    try:
        message = Message.objects.get(id=message_id, receiver=request.user, status=Message.ACCEPTED)
        message.response = request.data.get('response', '')
        message.save()
        return Response({'status': 'response sent'})
    except Message.DoesNotExist:
        return Response({'error': 'Message not found'}, status=status.HTTP_404_NOT_FOUND)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_accepted_messages(request):
    try:
        logger.info(f"Getting accepted messages for user: {request.user}")
        messages = Message.objects.filter(
            Q(sender=request.user) | Q(receiver=request.user),
            status=Message.ACCEPTED
        ).select_related('sender', 'receiver').order_by('-timestamp')[:20]
        logger.info(f"Found {messages.count()} accepted messages")
        messages_data = []
        for message in messages:
            message_data = {
                'id': message.id,
                'content': message.content,
                'timestamp': message.timestamp,
                'sender': message.sender.id,
                'receiver': message.receiver.id,
                'sender_username': message.sender.username,
                'receiver_username': message.receiver.username,
                'is_sent': message.sender == request.user
            }
            messages_data.append(message_data)
            logger.debug(f"Message data: {message_data}")
        logger.info(f"Returning {len(messages_data)} messages")
        return Response(messages_data)
    except Exception as e:
        logger.error(f"Error in get_accepted_messages: {str(e)}")
        return Response(
            {'error': 'Failed to load messages', 'detail': str(e)}, 
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

def letter_view(request):
    return render(request, 'send/letter.html')

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_users(request):
    # Get all accepted users for the current user
    accepted_users = AcceptedUser.objects.filter(user=request.user).values_list('accepted_user', flat=True)
    users = User.objects.filter(id__in=accepted_users).exclude(id=request.user.id)
    serializer = UserSerializer(users, many=True)
    return Response(serializer.data)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_all_users(request):
    # Get all users for message sending
    users = User.objects.all().exclude(id=request.user.id)
    serializer = UserSerializer(users, many=True)
    return Response(serializer.data)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def check_auth(request):
    return Response({
        'is_authenticated': True,
        'username': request.user.username,
        'user_id': request.user.id
    })

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_message_thread(request, message_id):
    try:
        original_message = Message.objects.get(id=message_id)
        
        if request.user not in [original_message.sender, original_message.receiver]:
            return Response({'error': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)
        
        thread_messages = Message.objects.filter(
            Q(sender=original_message.sender, receiver=original_message.receiver) |
            Q(sender=original_message.receiver, receiver=original_message.sender)
        ).order_by('timestamp')
        
        messages_data = []
        for msg in thread_messages:
            messages_data.append({
                'id': msg.id,
                'content': msg.content,
                'timestamp': msg.timestamp,
                'is_sent': msg.sender == request.user
            })
        
        return Response(messages_data)
    except Message.DoesNotExist:
        return Response({'error': 'Message not found'}, status=status.HTTP_404_NOT_FOUND)

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def send_message(request):
    try:
        thread_id = request.data.get('thread_id')
        content = request.data.get('content')
        
        if not content:
            return Response({'error': 'Message content is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        original_message = Message.objects.get(id=thread_id)
        receiver = original_message.sender if request.user == original_message.receiver else original_message.receiver
        
        message = Message.objects.create(
            sender=request.user,
            receiver=receiver,
            content=content,
            status=Message.ACCEPTED
        )
        
        return Response({
            'status': 'message sent',
            'message_id': message.id
        })
    except Message.DoesNotExist:
        return Response({'error': 'Thread not found'}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_notifications(request):
    notifications = Notification.objects.filter(
        user=request.user,
        is_read=False
    ).select_related('message', 'message__sender')
    
    return Response([{
        'id': notification.id,
        'message_id': notification.message.id,
        'content': notification.message.content,
        'sender': notification.message.sender.username,
        'created_at': notification.created_at
    } for notification in notifications])

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, id=notification_id, user=request.user)
    notification.is_read = True
    notification.save()
    return Response({'status': 'success'})

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def mark_all_notifications_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return Response({'status': 'success'})

def notifications_view(request):
    return render(request, 'send/notifications.html')

def inbox_view(request):
    return render(request, 'send/inbox.html')

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def send_chat_message(request):
    content = request.data.get('content')
    receiver_id = request.data.get('receiver_id')
    if not content or not receiver_id:
        return Response({'error': 'Content and receiver_id are required'}, status=400)
    receiver = get_object_or_404(User, id=receiver_id)
    message = Message.objects.create(
        sender=request.user,
        receiver=receiver,
        content=content,
        status=Message.ACCEPTED,  # Chat messages are automatically accepted
        message_type=Message.CHAT
    )
    return Response({
        'id': message.id,
        'content': message.content,
        'sender': message.sender.username,
        'receiver': message.receiver.username,
        'timestamp': message.timestamp,
        'status': message.status,
        'message_type': message.message_type
    })

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_chatlog_with_user(request, username):
    try:
        other_user = User.objects.get(username=username)
        messages = Message.objects.filter(
            (
                Q(sender=request.user, receiver=other_user) |
                Q(sender=other_user, receiver=request.user)
            ),
            message_type=Message.CHAT  # Only get chat messages
        ).select_related('sender', 'receiver').order_by('timestamp')
        messages_data = []
        for msg in messages:
            messages_data.append({
                'id': msg.id,
                'content': msg.content,
                'timestamp': msg.timestamp,
                'sender': msg.sender.username,
                'receiver': msg.receiver.username,
                'is_sent': msg.sender == request.user
            })
        return Response(messages_data)
    except User.DoesNotExist:
        return Response({'error': 'User not found'}, status=404)

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def send_new_message(request):
    content = request.data.get('content')
    if not content:
        return Response({'error': 'Content is required'}, status=400)
    sender = request.user
    # Get all users who are already accepted with the sender (in either direction)
    accepted_user_ids = set(
        list(AcceptedUser.objects.filter(user=sender).values_list('accepted_user', flat=True)) +
        list(AcceptedUser.objects.filter(accepted_user=sender).values_list('user', flat=True))
    )
    # Exclude the sender and already accepted users
    eligible_users = User.objects.exclude(id__in=accepted_user_ids.union({sender.id}))
    if not eligible_users.exists():
        return Response({'error': 'No eligible users to send a letter to.'}, status=400)
    receiver = random.choice(list(eligible_users))
    message = Message.objects.create(
        sender=sender,
        receiver=receiver,
        content=content,
        status=Message.PENDING,
        message_type=Message.LETTER  # Explicitly set as letter
    )
    return Response({
        'id': message.id,
        'content': message.content,
        'sender': message.sender.username,
        'receiver': message.receiver.username,
        'timestamp': message.timestamp,
        'status': message.status,
        'message_type': message.message_type
    })

def register_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        password3 = request.POST.get('password3')
        
        # Check if passwords match
        if password1 != password2 or password2 != password3:
            messages.error(request, 'Passwords do not match!')
            return render(request, 'send/register.html')
        
        # Check if username already exists
        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists!')
            return render(request, 'send/register.html')
        
        # Create the user
        try:
            user = User.objects.create_user(username=username, password=password1)
            login(request, user)
            return redirect('inbox')  # Redirect to inbox after successful registration
        except Exception as e:
            messages.error(request, f'Error creating user: {str(e)}')
            return render(request, 'send/register.html')
    
    return render(request, 'send/register.html')

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_unread_chat_senders(request):
    # Get all users who have sent unread chat messages to the current user
    unread_senders = (
        Message.objects.filter(
            receiver=request.user,
            is_read=False,
            message_type=Message.CHAT
        )
        .values_list('sender__username', flat=True)
        .distinct()
    )
    return Response({'unread_senders': list(unread_senders)})

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def mark_chat_with_user_read(request, username):
    # Mark all chat messages from the given user to the current user as read
    try:
        sender = User.objects.get(username=username)
    except User.DoesNotExist:
        return Response({'error': 'User not found'}, status=404)
    Message.objects.filter(
        sender=sender,
        receiver=request.user,
        is_read=False,
        message_type=Message.CHAT
    ).update(is_read=True)
    return Response({'status': 'success'})
