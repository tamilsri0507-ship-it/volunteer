from datetime import time, timedelta
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from events.models import Event, Zone
from shifts.models import Shift
from shifts.services import register_volunteer_for_shift
from volunteers.models import User, UserRole

from .certificates import issue_certificate_if_eligible
from .models import Attendance


class CertificateTests(TestCase):
    def setUp(self):
        self.roles = {r.code: r for r in UserRole.objects.all()}
        self.organizer = User.objects.create_user(
            username='cert_org',
            password='Password123!',
            role=self.roles[UserRole.ORGANIZER],
            organization='Green Earth Foundation',
        )
        self.vol1 = User.objects.create_user(
            username='cert_vol1',
            first_name='Maya',
            last_name='Lin',
            password='Password123!',
            role=self.roles[UserRole.VOLUNTEER],
        )
        self.vol2 = User.objects.create_user(
            username='cert_vol2',
            password='Password123!',
            role=self.roles[UserRole.VOLUNTEER],
        )
        self.zone = Zone.objects.create(name='Cert Zone', code='CZ1', location_description='Main Park')
        today = timezone.localdate()
        self.event = Event.objects.create(
            title='Urban Tree Drive',
            description='Planting native saplings.',
            location='City Arboretum',
            start_date=today,
            end_date=today,
            organizer=self.organizer,
            status=Event.ACTIVE,
        )
        self.shift = Shift.objects.create(
            event=self.event,
            zone=self.zone,
            title='Morning Planting',
            date=today,
            start_time=time(8, 0),
            end_time=time(11, 0),
            max_capacity=5,
            status=Shift.OPEN,
            created_by=self.organizer,
        )
        self.client = Client()

    def test_certificate_auto_issued_and_pdf_downloaded(self):
        signup, _, _ = register_volunteer_for_shift(
            self.vol1.volunteer_profile, self.shift.id, self.vol1
        )
        self.shift.status = Shift.COMPLETED
        self.shift.save(update_fields=['status'])
        self.event.status = Event.COMPLETED
        self.event.save(update_fields=['status'])

        att = Attendance.objects.get(signup=signup)
        att.status = Attendance.COMPLETED
        att.hours_logged = 3
        att.save()

        cert, created = issue_certificate_if_eligible(
            self.vol1.volunteer_profile, self.event, actor=self.organizer
        )
        self.assertTrue(created)
        self.assertIsNotNone(cert)
        self.assertEqual(cert.organization_name, 'Green Earth Foundation')

        cert2, created2 = issue_certificate_if_eligible(self.vol1.volunteer_profile, self.event)
        self.assertFalse(created2)
        self.assertEqual(cert.id, cert2.id)

        self.client.login(username='cert_vol1', password='Password123!')
        list_resp = self.client.get(reverse('attendance:certificates'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, cert.certificate_code)

        dl_resp = self.client.get(reverse('attendance:certificate_download', args=[cert.pk]))
        self.assertEqual(dl_resp.status_code, 200)
        self.assertEqual(dl_resp['Content-Type'], 'application/pdf')
        self.assertTrue(dl_resp.content.startswith(b'%PDF-'))

        self.client.login(username='cert_vol2', password='Password123!')
        unauth_resp = self.client.get(reverse('attendance:certificate_download', args=[cert.pk]))
        self.assertEqual(unauth_resp.status_code, 302)
