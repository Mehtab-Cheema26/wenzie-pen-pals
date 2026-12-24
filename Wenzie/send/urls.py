from django.urls import include, path
from rest_framework.routers import DefaultRouter
from Wenzie.views import register

from . import views

router = DefaultRouter()
router.register("messages", views.MessageViewSet, basename="message")

urlpatterns = [
    path("register/", register, name="api-register"),
    path("messages/send_new/", views.send_new_message, name="send-new-message"),
    path("messages/send_chat/", views.send_chat_message, name="send-chat-message"),
    path("messages/unread/", views.get_unread_messages, name="unread-messages"),
    path("messages/sent/", views.get_sent_messages, name="sent-messages"),
    path("messages/<int:message_id>/mark-read/", views.mark_message_as_read, name="mark-message-read"),
    path("messages/<int:message_id>/accept/", views.accept_message, name="accept-message"),
    path("messages/<int:message_id>/decline/", views.decline_message, name="decline-message"),
    path("messages/<int:message_id>/respond/", views.respond_to_message, name="respond-to-message"),
    path("messages/<int:message_id>/thread/", views.get_message_thread, name="message-thread"),
    path("messages/send/", views.send_message, name="send-message"),
    path("messages/accepted/", views.get_accepted_messages, name="accepted-messages"),
    path("letter/", views.letter_view, name="api-letter"),
    path("inbox/", views.inbox_view, name="api-inbox"),
    path("users/", views.get_users, name="get-users"),
    path("users/all/", views.get_all_users, name="get-all-users"),
    path("check-auth/", views.check_auth, name="check-auth"),
    path("notifications/", views.get_notifications, name="get-notifications"),
    path("notifications/<int:notification_id>/read/", views.mark_notification_read, name="mark-notification-read"),
    path("notifications/read-all/", views.mark_all_notifications_read, name="mark-all-notifications-read"),
    path("messages/chatlog/<str:username>/", views.get_chatlog_with_user, name="chatlog-with-user"),
    path("messages/unread_chat_senders/", views.get_unread_chat_senders, name="unread-chat-senders"),
    path("messages/mark_chat_with_user_read/<str:username>/", views.mark_chat_with_user_read, name="mark-chat-with-user-read"),
    path("", include(router.urls)),
]
