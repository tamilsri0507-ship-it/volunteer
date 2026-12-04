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


class AdvancedVolunteerFeaturesTests(TestCase):
    def setUp(self):
        self.roles = {r.code: r for r in UserRole.objects.all()}
        self.organizer = User.objects.create_user(
            username='adv_org', password='Password123!', role=self.roles[UserRole.ORGANIZER]
        )
        self.volunteer = User.objects.create_user(
            username='adv_vol',
            first_name='Ari',
            last_name='K',
            password='Password123!',
            role=self.roles[UserRole.VOLUNTEER],
        )
        self.volunteer.volunteer_profile.skills = 'First Aid, Registration'
        self.volunteer.volunteer_profile.save()

        self.zone = Zone.objects.create(name='Medical Tent', code='MEDT', location_description='Center')
        today = timezone.localdate()
        self.event = Event.objects.create(
            title='First Aid Marathon Support',
            description='Provide hydration and first aid assistance.',
            location='Civic Park',
            start_date=today,
            end_date=today + timedelta(days=3),
            organizer=self.organizer,
            status=Event.ACTIVE,
            people_helped_estimate=120,
        )
        self.shift_past = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='Check-In & Hydration',
            date=today,
            start_time=time(8, 0),
            end_time=time(11, 0),
            max_capacity=5,
            created_by=self.organizer,
        )
        self.shift_open = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='First Aid Aid-Station',
            date=today + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(12, 0),
            max_capacity=4,
            created_by=self.organizer,
        )
        self.client = Client()

    def test_impact_analytics_and_leaderboard_rewards(self):
        signup, _, _ = register_volunteer_for_shift(
            self.volunteer.volunteer_profile, self.shift_past.id, self.volunteer
        )
        att = Attendance.objects.get(signup=signup)
        att.status = Attendance.COMPLETED
        att.hours_logged = 3
        att.save()

        self.client.login(username='adv_vol', password='Password123!')

        # Impact analytics page renders with KPIs and charts
        resp_impact = self.client.get(reverse('volunteers:impact_analytics'))
        self.assertEqual(resp_impact.status_code, 200)
        self.assertContains(resp_impact, '120')
        self.assertContains(resp_impact, 'impactEventHoursChart')

        # Leaderboard & badges awarded
        resp_lb = self.client.get(reverse('volunteers:leaderboard'))
        self.assertEqual(resp_lb.status_code, 200)
        self.volunteer.volunteer_profile.refresh_from_db()
        self.assertGreaterEqual(self.volunteer.volunteer_profile.points, 50)
        self.assertTrue(
            self.volunteer.volunteer_profile.earned_badges.filter(badge__code='FIRST_SHIFT').exists()
        )

    def test_ai_volunteer_assistant_recommendations_and_stats(self):
        self.client.login(username='adv_vol', password='Password123!')

        resp_page = self.client.get(reverse('volunteers:assistant_page'))
        self.assertEqual(resp_page.status_code, 200)

        resp_rec = self.client.post(
            reverse('volunteers:assistant_ask'),
            data='{"message": "Recommend shifts for my skills"}',
            content_type='application/json',
        )
        self.assertEqual(resp_rec.status_code, 200)
        data = resp_rec.json()
        self.assertTrue(data['ok'])
        self.assertGreaterEqual(len(data['recommendations']), 1)
        titles = [r['title'] for r in data['recommendations']]
        self.assertIn('First Aid Aid-Station', titles)

        resp_stats = self.client.post(
            reverse('volunteers:assistant_ask'),
            data='{"message": "How many hours and points do I have?"}',
            content_type='application/json',
        )
        self.assertEqual(resp_stats.status_code, 200)
        self.assertIn('reward point', resp_stats.json()['reply'])
