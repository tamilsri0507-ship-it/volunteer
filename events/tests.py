from datetime import time, timedelta
from decimal import Decimal
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event, EventFeedback, Zone
from notifications.models import Notification
from shifts.models import Shift, Signup
from shifts.services import register_volunteer_for_shift
from volunteers.models import User, UserRole


class PlatformExtendedFeaturesTests(TestCase):
    def setUp(self):
        self.roles = {r.code: r for r in UserRole.objects.all()}
        self.admin = User.objects.create_user(
            username='ext_admin', password='Password123!', role=self.roles[UserRole.ADMIN]
        )
        self.organizer = User.objects.create_user(
            username='ext_org', password='Password123!', role=self.roles[UserRole.ORGANIZER]
        )
        self.volunteer = User.objects.create_user(
            username='ext_vol', password='Password123!', role=self.roles[UserRole.VOLUNTEER]
        )
        self.zone = Zone.objects.create(name='East Hub', code='EH1', location_description='Main Street')
        today = timezone.localdate()
        self.event = Event.objects.create(
            title='Beach Cleanup Drive',
            description='Coastal cleanup event.',
            location='Marina Beach',
            city='Chennai',
            latitude=Decimal('13.050000'),
            longitude=Decimal('80.282400'),
            start_date=today,
            end_date=today + timedelta(days=3),
            organizer=self.organizer,
            status=Event.ACTIVE,
        )
        self.shift = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='Sunrise Cleanup',
            date=today + timedelta(days=1),
            start_time=time(7, 0),
            end_time=time(10, 0),
            max_capacity=4,
            created_by=self.organizer,
        )
        self.client = Client()

    def test_smart_notifications_reminders_approval_and_cancellation(self):
        signup, _, _ = register_volunteer_for_shift(
            self.volunteer.volunteer_profile, self.shift.id, self.volunteer
        )

        # Management command sends event reminder
        call_command('send_event_reminders')
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.volunteer, notification_type=Notification.EVENT_REMINDER
            ).exists()
        )

        # Organizer rejects registration -> volunteer notified & slot freed
        self.client.login(username='ext_org', password='Password123!')
        resp_dec = self.client.post(
            reverse('shifts:registration_decision', args=[signup.id]),
            {'decision': Signup.REJECTED},
        )
        self.assertEqual(resp_dec.status_code, 302)
        signup.refresh_from_db()
        self.assertEqual(signup.approval_status, Signup.REJECTED)
        self.assertEqual(signup.status, Signup.CANCELLED)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.volunteer, notification_type=Notification.APPROVAL_STATUS
            ).exists()
        )

        # Re-register and delete event -> cancellation alert sent
        signup.status = Signup.REGISTERED
        signup.approval_status = Signup.APPROVED
        signup.save()
        resp_del = self.client.post(reverse('events:event_delete', args=[self.event.pk]))
        self.assertEqual(resp_del.status_code, 302)
        self.assertFalse(Event.objects.filter(pk=self.event.pk).exists())
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.volunteer, notification_type=Notification.EVENT_CANCELLED
            ).exists()
        )

    def test_location_map_and_event_feedback_and_reports(self):
        register_volunteer_for_shift(
            self.volunteer.volunteer_profile, self.shift.id, self.volunteer
        )
        self.client.login(username='ext_vol', password='Password123!')

        # Map page renders with city filter
        resp_map = self.client.get(reverse('events:event_map'), {'city': 'Chennai'})
        self.assertEqual(resp_map.status_code, 200)
        self.assertContains(resp_map, 'Beach Cleanup Drive')

        # Feedback submission
        resp_fb = self.client.post(
            reverse('events:event_feedback', args=[self.event.pk]),
            {'rating': 5, 'comment': 'Great event coordination!'},
        )
        self.assertEqual(resp_fb.status_code, 302)
        fb = EventFeedback.objects.get(event=self.event, volunteer=self.volunteer.volunteer_profile)
        self.assertEqual(fb.rating, 5)

        # Admin CSV & PDF reports
        self.client.login(username='ext_admin', password='Password123!')
        resp_csv = self.client.get(reverse('attendance:report_csv'))
        self.assertEqual(resp_csv.status_code, 200)
        self.assertEqual(resp_csv['Content-Type'], 'text/csv')

        resp_pdf = self.client.get(reverse('attendance:report_pdf'))
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertTrue(resp_pdf.content.startswith(b'%PDF-'))
