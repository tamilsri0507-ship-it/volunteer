from django.test import Client, TestCase
from django.urls import reverse

from notifications.models import DirectMessage, Notification
from volunteers.models import User, UserRole


class DirectMessagingTests(TestCase):
    def setUp(self):
        self.roles = {r.code: r for r in UserRole.objects.all()}
        self.organizer = User.objects.create_user(
            username='msg_org', password='Password123!', role=self.roles[UserRole.ORGANIZER]
        )
        self.volunteer = User.objects.create_user(
            username='msg_vol', password='Password123!', role=self.roles[UserRole.VOLUNTEER]
        )
        self.client = Client()

    def test_volunteer_and_organizer_messaging(self):
        self.client.login(username='msg_vol', password='Password123!')
        resp = self.client.post(
            reverse('notifications:messages'),
            {
                'recipient': self.organizer.pk,
                'subject': 'Shift arrival question',
                'body': 'Where should I check in tomorrow morning?',
            },
        )
        self.assertEqual(resp.status_code, 302)
        msg = DirectMessage.objects.get(sender=self.volunteer, recipient=self.organizer)
        self.assertFalse(msg.is_read)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.organizer, notification_type=Notification.DIRECT_MESSAGE
            ).exists()
        )

        self.client.login(username='msg_org', password='Password123!')
        inbox_resp = self.client.get(reverse('notifications:messages'))
        self.assertEqual(inbox_resp.status_code, 200)
        self.assertContains(inbox_resp, 'Shift arrival question')

        read_resp = self.client.post(reverse('notifications:message_read', args=[msg.pk]))
        self.assertEqual(read_resp.status_code, 302)
        msg.refresh_from_db()
        self.assertTrue(msg.is_read)
