from django.core.management.base import BaseCommand
from send.models import Message

class Command(BaseCommand):
    help = 'Clears all messages from the database'

    def handle(self, *args, **options):
        count = Message.objects.count()
        Message.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(f'Successfully deleted {count} messages')) 