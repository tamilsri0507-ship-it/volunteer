from datetime import timedelta
from django.core.management.base import BaseCommand
from django.urls import reverse
from django.utils import timezone

from notifications.models import Notification
from notifications.services import notify_user
from shifts.models import Shift, Signup


class Command(BaseCommand):
    help = 'Send smart reminders to volunteers with upcoming shifts in the next 48 hours.'

    def handle(self, *args, **options):
        today = timezone.localdate()
        window_end = today + timedelta(days=2)

        signups = (
            Signup.objects.filter(
                status=Signup.REGISTERED,
                approval_status=Signup.APPROVED,
                shift__date__gte=today,
                shift__date__lte=window_end,
            )
            .exclude(shift__status=Shift.CANCELLED)
            .select_related('volunteer__user', 'shift', 'shift__event', 'shift__zone')
        )

        sent = 0
        for signup in signups:
            shift = signup.shift
            title = f'Reminder: {shift.title} ({shift.date:%b %d})'
            already_sent = Notification.objects.filter(
                recipient=signup.volunteer.user,
                notification_type=Notification.EVENT_REMINDER,
                title=title,
            ).exists()
            if not already_sent:
                notify_user(
                    recipient=signup.volunteer.user,
                    notification_type=Notification.EVENT_REMINDER,
                    title=title,
                    message=(
                        f'Upcoming shift reminder for "{shift.event.title}" in {shift.zone.name} on '
                        f'{shift.date:%b %d, %Y} from {shift.start_time:%H:%M} to {shift.end_time:%H:%M}.'
                    ),
                    link=reverse('shifts:shift_detail', args=[shift.pk]),
                )
                sent += 1

        self.stdout.write(self.style.SUCCESS(f'Sent {sent} event reminder notification(s).'))
