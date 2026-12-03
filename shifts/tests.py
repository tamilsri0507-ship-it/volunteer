from datetime import date, time, timedelta
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from attendance.models import Attendance
from events.models import Event, Zone
from notifications.models import AuditLog, Notification
from shifts.models import Shift, Signup
from shifts.services import register_volunteer_for_shift, withdraw_volunteer_from_shift
from volunteers.models import User, UserRole


class ShiftWorkflowTests(TestCase):
    def setUp(self):
        self.roles = {r.code: r for r in UserRole.objects.all()}
        self.organizer = User.objects.create_user(
            username='org_test', password='Password123!', role=self.roles[UserRole.ORGANIZER]
        )
        self.zone_lead = User.objects.create_user(
            username='lead_test', password='Password123!', role=self.roles[UserRole.ZONE_LEAD]
        )
        self.vol1 = User.objects.create_user(
            username='vol_test1', password='Password123!', role=self.roles[UserRole.VOLUNTEER]
        )
        self.vol2 = User.objects.create_user(
            username='vol_test2', password='Password123!', role=self.roles[UserRole.VOLUNTEER]
        )

        self.zone = Zone.objects.create(
            name='Main Hall',
            code='MAIN',
            location_description='Building A',
            lead=self.zone_lead,
        )
        today = timezone.localdate()
        self.event = Event.objects.create(
            title='Community Tech Fair',
            description='Helping attendees and students.',
            location='Downtown Center',
            start_date=today,
            end_date=today + timedelta(days=5),
            organizer=self.organizer,
            status=Event.ACTIVE,
        )
        self.shift_morning = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='Morning Check-In',
            date=today + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(12, 0),
            max_capacity=1,
            created_by=self.organizer,
        )
        self.shift_overlap = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='Overlapping Logistics',
            date=today + timedelta(days=1),
            start_time=time(11, 0),
            end_time=time(14, 0),
            max_capacity=3,
            created_by=self.organizer,
        )
        self.shift_afternoon = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='Afternoon Cleanup',
            date=today + timedelta(days=1),
            start_time=time(13, 0),
            end_time=time(16, 0),
            max_capacity=2,
            created_by=self.organizer,
        )

    def test_atomic_capacity_and_full_notification(self):
        signup, shift, became_full = register_volunteer_for_shift(
            self.vol1.volunteer_profile, self.shift_morning.id, self.vol1
        )
        self.assertEqual(signup.status, Signup.REGISTERED)
        self.assertTrue(became_full)
        shift.refresh_from_db()
        self.assertEqual(shift.status, Shift.FULL)
        self.assertEqual(shift.available_slots, 0)

        # Organizer & Zone Lead notified of full capacity
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.organizer, notification_type=Notification.CAPACITY_FULL
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.zone_lead, notification_type=Notification.CAPACITY_FULL
            ).exists()
        )

        # Second volunteer blocked when full
        with self.assertRaises(ValidationError):
            register_volunteer_for_shift(self.vol2.volunteer_profile, self.shift_morning.id, self.vol2)

    def test_overlap_prevention_and_non_overlap_allowed(self):
        register_volunteer_for_shift(self.vol1.volunteer_profile, self.shift_morning.id, self.vol1)

        # Overlapping shift on same date should fail
        with self.assertRaises(ValidationError) as ctx:
            register_volunteer_for_shift(self.vol1.volunteer_profile, self.shift_overlap.id, self.vol1)
        self.assertIn('Time conflict', str(ctx.exception))

        # Non-overlapping shift later that day should succeed
        signup, _, _ = register_volunteer_for_shift(
            self.vol1.volunteer_profile, self.shift_afternoon.id, self.vol1
        )
        self.assertEqual(signup.status, Signup.REGISTERED)

    def test_withdrawal_reopens_full_shift_and_creates_audit(self):
        register_volunteer_for_shift(self.vol1.volunteer_profile, self.shift_morning.id, self.vol1)
        self.shift_morning.refresh_from_db()
        self.assertEqual(self.shift_morning.status, Shift.FULL)

        signup, shift, reopened = withdraw_volunteer_from_shift(
            self.vol1.volunteer_profile, self.shift_morning.id, self.vol1
        )
        self.assertTrue(reopened)
        self.assertEqual(signup.status, Signup.WITHDRAWN)
        self.assertEqual(shift.status, Shift.OPEN)
        self.assertTrue(AuditLog.objects.filter(action='SHIFT_WITHDRAWN').exists())

    def test_live_shifts_api_and_filter(self):
        client = Client()
        response = client.get(reverse('shifts:live_shifts_api'), {'q': 'Morning'})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['total_count'], 1)
        self.assertEqual(payload['shifts'][0]['title'], 'Morning Check-In')
        # Ensure private volunteer data is never exposed in live API
        self.assertNotIn('volunteers', payload['shifts'][0])
        self.assertNotIn('email', str(payload))
