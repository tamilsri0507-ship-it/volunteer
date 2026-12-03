from datetime import time, timedelta
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from attendance.models import Attendance
from events.models import Event, Zone
from notifications.models import AuditLog, Notification
from shifts.models import Shift
from shifts.services import register_volunteer_for_shift
from volunteers.models import User, UserRole


class AuthAndPermissionsTests(TestCase):
    def setUp(self):
        self.roles = {r.code: r for r in UserRole.objects.all()}
        self.admin = User.objects.create_user(
            username='admin_u', password='Password123!', role=self.roles[UserRole.ADMIN]
        )
        self.organizer = User.objects.create_user(
            username='org_u', password='Password123!', role=self.roles[UserRole.ORGANIZER]
        )
        self.zone_lead = User.objects.create_user(
            username='lead_u', password='Password123!', role=self.roles[UserRole.ZONE_LEAD]
        )
        self.volunteer = User.objects.create_user(
            username='vol_u', password='Password123!', role=self.roles[UserRole.VOLUNTEER]
        )
        self.client = Client()

    def test_public_pages_render(self):
        for url in [
            reverse('home'),
            reverse('volunteers:login'),
            reverse('volunteers:register'),
            reverse('shifts:shift_list'),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Failed rendering {url}')

    def test_public_registration_creates_volunteer_role(self):
        response = self.client.post(
            reverse('volunteers:register'),
            {
                'username': 'newvol',
                'first_name': 'Sam',
                'last_name': 'Green',
                'email': 'sam@example.com',
                'phone': '555-1234',
                'skills': 'Logistics',
                'availability': 'Weekends',
                'password1': 'StrongPass99!',
                'password2': 'StrongPass99!',
            },
        )
        self.assertRedirects(response, reverse('volunteers:dashboard'))
        user = User.objects.get(username='newvol')
        self.assertEqual(user.role_code, UserRole.VOLUNTEER)
        self.assertTrue(hasattr(user, 'volunteer_profile'))

    def test_all_four_role_dashboards_render(self):
        for username in ['vol_u', 'org_u', 'lead_u', 'admin_u']:
            self.client.login(username=username, password='Password123!')
            resp = self.client.get(reverse('volunteers:dashboard'))
            self.assertEqual(resp.status_code, 200, f'Dashboard failed for {username}')
            self.client.logout()

    def test_role_based_access_control(self):
        self.client.login(username='vol_u', password='Password123!')

        resp_users = self.client.get(reverse('volunteers:user_management'))
        self.assertEqual(resp_users.status_code, 302)

        resp_event_create = self.client.get(reverse('events:event_create'))
        self.assertEqual(resp_event_create.status_code, 302)

        resp_att_manage = self.client.get(reverse('attendance:manage'))
        self.assertEqual(resp_att_manage.status_code, 302)

    def test_zone_lead_attendance_marking_creates_notification_and_audit(self):
        zone = Zone.objects.create(name='Gate 1', code='G1', location_description='North', lead=self.zone_lead)
        today = timezone.localdate()
        event = Event.objects.create(
            title='Expo', description='Desc', location='Hall', start_date=today, end_date=today + timedelta(days=2),
            organizer=self.organizer,
        )
        shift = Shift.objects.create(
            event=event, zone=zone, title='Door Greeter', date=today + timedelta(days=1),
            start_time=time(9, 0), end_time=time(12, 0), max_capacity=3, created_by=self.organizer,
        )
        signup, _, _ = register_volunteer_for_shift(self.volunteer.volunteer_profile, shift.id, self.volunteer)

        self.client.login(username='lead_u', password='Password123!')
        resp = self.client.post(
            reverse('attendance:mark', args=[signup.id]),
            {'status': Attendance.PRESENT, 'hours_logged': '3.00', 'remarks': 'On time'},
        )
        self.assertEqual(resp.status_code, 302)
        att = Attendance.objects.get(signup=signup)
        self.assertEqual(att.status, Attendance.PRESENT)
        self.assertEqual(str(att.hours_logged), '3.00')
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.volunteer, notification_type=Notification.ATTENDANCE
            ).exists()
        )
        self.assertTrue(AuditLog.objects.filter(action='ATTENDANCE_UPDATED').exists())
