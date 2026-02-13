# delivery_partner/management/commands/cleanup_expired_otps.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from ...models import OrderOTP

class Command(BaseCommand):
    help = 'Clean up expired OTPs'

    def handle(self, *args, **options):
        count, _ = OrderOTP.objects.filter(expires_at__lt=timezone.now()).delete()
        self.stdout.write(self.style.SUCCESS(f'Successfully deleted {count} expired OTPs'))