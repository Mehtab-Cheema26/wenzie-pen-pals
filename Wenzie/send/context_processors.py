from .models import Message


def mailbox(request):
    user = getattr(request, "user", None)
    count = Message.pending_for(user).count() if user and user.is_authenticated else 0
    return {"pending_letter_count": count}
