from datetime import time, timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from attendance.certificates import issue_eligible_certificates_for_volunteer
from attendance.models import Attendance
from events.models import Event, EventFeedback, Zone
from notifications.models import Announcement, AuditLog, DirectMessage, Notification
from shifts.models import Shift, Signup
from shifts.services import register_volunteer_for_shift
from volunteers.gamification import sync_volunteer_rewards
from volunteers.models import User, UserRole, Volunteer
from volunteers.signals import ensure_default_roles


class Command(BaseCommand):
    help = 'Populate sample demonstration data for VolunteerConnect – Live Shift Planner.'

    def handle(self, *args, **options):
        with transaction.atomic():
            ensure_default_roles(sender=None)

            roles = {r.code: r for r in UserRole.objects.all()}

            def get_or_create_user(username, role_code, first_name, last_name, email, phone='', is_staff=False, is_superuser=False):
                user, created = User.objects.get_or_create(
                    username=username,
                    defaults={
                        'role': roles[role_code],
                        'first_name': first_name,
                        'last_name': last_name,
                        'email': email,
                        'phone': phone,
                        'is_staff': is_staff,
                        'is_superuser': is_superuser,
                    },
                )
                if created:
                    user.set_password('DemoPass123!')
                    user.save()
                return user

            admin_user = get_or_create_user(
                'admin1', UserRole.ADMIN, 'Aarav', 'Mehta', 'admin@volunteerconnect.local', '+1-555-0100', is_staff=True, is_superuser=True
            )
            organizer1 = get_or_create_user(
                'organizer1', UserRole.ORGANIZER, 'Priya', 'Sharma', 'organizer@volunteerconnect.local', '+1-555-0101'
            )
            zone_lead1 = get_or_create_user(
                'zonelead1', UserRole.ZONE_LEAD, 'Daniel', 'Rivera', 'zonelead@volunteerconnect.local', '+1-555-0102'
            )
            zone_lead2 = get_or_create_user(
                'zonelead2', UserRole.ZONE_LEAD, 'Neha', 'Kapoor', 'zonelead2@volunteerconnect.local', '+1-555-0103'
            )
            vol1 = get_or_create_user(
                'volunteer1', UserRole.VOLUNTEER, 'Maya', 'Lin', 'volunteer1@volunteerconnect.local', '+1-555-0104'
            )
            vol2 = get_or_create_user(
                'volunteer2', UserRole.VOLUNTEER, 'Lucas', 'Bennett', 'volunteer2@volunteerconnect.local', '+1-555-0105'
            )
            vol3 = get_or_create_user(
                'volunteer3', UserRole.VOLUNTEER, 'Sofia', 'Patel', 'volunteer3@volunteerconnect.local', '+1-555-0106'
            )

            Volunteer.objects.filter(user=vol1).update(
                skills='First Aid, Registration Desk, Guest Support',
                availability='Weekends & Mornings',
                emergency_contact='Jordan Lin (+1-555-0199)',
            )
            Volunteer.objects.filter(user=vol2).update(
                skills='Logistics, Supply Distribution',
                availability='All Week',
            )
            Volunteer.objects.filter(user=vol3).update(
                skills='Medical Triage, Crowd Guidance',
                availability='Afternoons',
            )

            z_north, _ = Zone.objects.get_or_create(
                code='NORTH-GATE',
                defaults={
                    'name': 'North Entrance & Check-In',
                    'location_description': 'Main Pavilion North Gate, Booths 1-4',
                    'lead': zone_lead1,
                },
            )
            z_med, _ = Zone.objects.get_or_create(
                code='MED-AID',
                defaults={
                    'name': 'Medical & Hydration Station',
                    'location_description': 'Central Lawn Tent B',
                    'lead': zone_lead1,
                },
            )
            z_pantry, _ = Zone.objects.get_or_create(
                code='FOOD-HUB',
                defaults={
                    'name': 'Community Pantry Hub',
                    'location_description': 'East Hall Distribution Bay',
                    'lead': zone_lead2,
                },
            )

            today = timezone.localdate()

            ev1, _ = Event.objects.get_or_create(
                title='City Green Marathon & Eco Fair',
                defaults={
                    'description': 'Annual community 10K run and sustainability expo supporting urban parks.',
                    'location': 'Central Civic Park',
                    'city': 'Chennai',
                    'latitude': Decimal('13.082700'),
                    'longitude': Decimal('80.270700'),
                    'people_helped_estimate': 150,
                    'start_date': today - timedelta(days=2),
                    'end_date': today + timedelta(days=7),
                    'organizer': organizer1,
                    'status': Event.ACTIVE,
                },
            )
            if not ev1.latitude:
                ev1.city, ev1.latitude, ev1.longitude, ev1.people_helped_estimate = 'Chennai', Decimal('13.082700'), Decimal('80.270700'), 150
                ev1.save(update_fields=['city', 'latitude', 'longitude', 'people_helped_estimate'])

            ev2, _ = Event.objects.get_or_create(
                title='Neighborhood Food & Supply Drive',
                defaults={
                    'description': 'Sorting and distributing fresh produce and essential kits to local families.',
                    'location': 'Eastside Community Center',
                    'city': 'Chennai',
                    'latitude': Decimal('13.060400'),
                    'longitude': Decimal('80.249600'),
                    'people_helped_estimate': 90,
                    'start_date': today + timedelta(days=1),
                    'end_date': today + timedelta(days=10),
                    'organizer': organizer1,
                    'status': Event.UPCOMING,
                },
            )
            if not ev2.latitude:
                ev2.city, ev2.latitude, ev2.longitude, ev2.people_helped_estimate = 'Chennai', Decimal('13.060400'), Decimal('80.249600'), 90
                ev2.save(update_fields=['city', 'latitude', 'longitude', 'people_helped_estimate'])

            ev3, _ = Event.objects.get_or_create(
                title='Campus Health & Blood Donation Camp',
                defaults={
                    'description': 'Supporting donor registration, refreshments, and post-donation care.',
                    'location': 'University Student Union',
                    'city': 'Bengaluru',
                    'latitude': Decimal('12.971600'),
                    'longitude': Decimal('77.594600'),
                    'people_helped_estimate': 120,
                    'start_date': today + timedelta(days=3),
                    'end_date': today + timedelta(days=12),
                    'organizer': organizer1,
                    'status': Event.UPCOMING,
                },
            )
            if not ev3.latitude:
                ev3.city, ev3.latitude, ev3.longitude, ev3.people_helped_estimate = 'Bengaluru', Decimal('12.971600'), Decimal('77.594600'), 120
                ev3.save(update_fields=['city', 'latitude', 'longitude', 'people_helped_estimate'])

            def get_or_create_shift(event, zone, title, date, start_t, end_t, cap, status=Shift.OPEN, desc=''):
                shift, created = Shift.objects.get_or_create(
                    event=event,
                    title=title,
                    date=date,
                    defaults={
                        'zone': zone,
                        'start_time': start_t,
                        'end_time': end_t,
                        'max_capacity': cap,
                        'status': status,
                        'description': desc,
                        'created_by': organizer1,
                    },
                )
                return shift

            s_past = get_or_create_shift(
                ev1, z_north, 'Pre-Race Kit Packing', today - timedelta(days=1),
                time(9, 0), time(12, 0), 5, Shift.COMPLETED,
                'Assemble runner bib packets and volunteer lanyards.'
            )
            s_open1 = get_or_create_shift(
                ev1, z_north, 'Morning Volunteer Check-In Desk', today + timedelta(days=1),
                time(8, 0), time(11, 0), 6, Shift.OPEN,
                'Greet incoming volunteers, verify signups, and issue zone badges.'
            )
            s_overlap_demo = get_or_create_shift(
                ev1, z_med, 'Hydration & First Aid Support', today + timedelta(days=1),
                time(9, 30), time(12, 30), 4, Shift.OPEN,
                'Manage water cups, electrolyte stations, and basic runner support.'
            )
            s_almost_full = get_or_create_shift(
                ev2, z_pantry, 'Fresh Produce Sorting', today + timedelta(days=2),
                time(10, 0), time(13, 0), 3, Shift.OPEN,
                'Inspect, weigh, and crate donated produce boxes.'
            )
            s_full = get_or_create_shift(
                ev2, z_pantry, 'Family Pickup Curbside Team', today + timedelta(days=3),
                time(14, 0), time(17, 0), 2, Shift.OPEN,
                'Load supply hampers safely into community vehicles.'
            )
            s_health = get_or_create_shift(
                ev3, z_med, 'Donor Welcome & Refreshments', today + timedelta(days=4),
                time(9, 0), time(13, 0), 8, Shift.OPEN,
                'Assist donors at check-in and staff the recovery snack table.'
            )

            # Seed sample registrations cleanly using service layer if not already present
            v1_profile = vol1.volunteer_profile
            v2_profile = vol2.volunteer_profile
            v3_profile = vol3.volunteer_profile

            if not Signup.objects.filter(shift=s_past, volunteer=v1_profile).exists():
                past_signup = Signup.objects.create(shift=s_past, volunteer=v1_profile, status=Signup.REGISTERED)
                Attendance.objects.create(
                    signup=past_signup,
                    status=Attendance.COMPLETED,
                    hours_logged=Decimal('3.00'),
                    remarks='Excellent leadership during kit packing.',
                    marked_by=zone_lead1,
                )

            if not Signup.objects.filter(shift=s_open1, volunteer=v1_profile).exists():
                register_volunteer_for_shift(v1_profile, s_open1.id, vol1)

            if not Signup.objects.filter(shift=s_almost_full, volunteer=v2_profile).exists():
                register_volunteer_for_shift(v2_profile, s_almost_full.id, vol2)
            if not Signup.objects.filter(shift=s_almost_full, volunteer=v3_profile).exists():
                register_volunteer_for_shift(v3_profile, s_almost_full.id, vol3)

            if not Signup.objects.filter(shift=s_full, volunteer=v2_profile).exists():
                register_volunteer_for_shift(v2_profile, s_full.id, vol2)
            if not Signup.objects.filter(shift=s_full, volunteer=v3_profile).exists():
                register_volunteer_for_shift(v3_profile, s_full.id, vol3)

            Announcement.objects.get_or_create(
                title='Orientation Briefing for Eco Fair Volunteers',
                defaults={
                    'message': 'Please arrive 15 minutes before your shift at North Entrance Booth 1 for badge pickup and zone briefing.',
                    'priority': Announcement.IMPORTANT,
                    'event': ev1,
                    'zone': z_north,
                    'created_by': organizer1,
                },
            )
            Announcement.objects.get_or_create(
                title='Hydration & Sun Safety Reminder',
                defaults={
                    'message': 'Refillable water bottles and sunscreen stations are available at Central Lawn Tent B throughout the weekend.',
                    'priority': Announcement.INFO,
                    'event': ev1,
                    'created_by': admin_user,
                },
            )

            AuditLog.objects.get_or_create(
                action='DEMO_SEED_COMPLETED',
                target_model='System',
                defaults={
                    'user': admin_user,
                    'new_state': 'events=3, zones=3, shifts=6',
                    'details': 'Initialized VolunteerConnect demonstration dataset.',
                },
            )

            Notification.objects.get_or_create(
                recipient=vol1,
                title='Welcome to VolunteerConnect!',
                defaults={
                    'notification_type': Notification.ANNOUNCEMENT,
                    'message': 'Explore live shifts, check overlap protection, and track your volunteer hours in one place.',
                    'link': '/shifts/',
                },
            )

            for v_prof in (v1_profile, v2_profile, v3_profile):
                issue_eligible_certificates_for_volunteer(v_prof)
                sync_volunteer_rewards(v_prof, notify=False)

            EventFeedback.objects.get_or_create(
                event=ev1,
                volunteer=v1_profile,
                defaults={
                    'rating': 5,
                    'comment': 'Well-organized volunteer briefing and smooth shift coordination!',
                },
            )
            DirectMessage.objects.get_or_create(
                sender=organizer1,
                recipient=vol1,
                event=ev1,
                subject='Welcome to the Eco Fair Team!',
                defaults={
                    'body': 'Thank you for joining the Morning Volunteer Check-In Desk. Reach out here if you have any questions.',
                },
            )

        self.stdout.write(self.style.SUCCESS('Demo data seeded successfully!'))
        self.stdout.write('Demo credentials (password: DemoPass123!):')
        self.stdout.write('  Volunteer:   volunteer1')
        self.stdout.write('  Organizer:   organizer1')
        self.stdout.write('  Zone Lead:   zonelead1')
        self.stdout.write('  Admin:       admin1')
