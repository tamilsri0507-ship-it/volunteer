from django.db.models.signals import post_save
from django.dispatch import receiver


DEFAULT_ROLES = [
    (
        'VOLUNTEER',
        'Volunteer',
        'Browse open shifts, register or withdraw safely, and track personal attendance.',
    ),
    (
        'ORGANIZER',
        'Organizer',
        'Create events and shifts, manage capacity, inspect signups, and publish announcements.',
    ),
    (
        'ZONE_LEAD',
        'Zone Lead',
        'Monitor assigned zones, track live shift capacity, and manage volunteer attendance.',
    ),
    (
        'ADMIN',
        'Administrator',
        'Full platform oversight: user role management, analytics, zones, and audit history.',
    ),
]

DEFAULT_BADGES = [
    (
        'FIRST_SHIFT',
        'First Impact',
        'Attended your first volunteer shift.',
        'bi-stars',
        20,
        'bg-purple-soft text-primary',
    ),
    (
        'MULTI_EVENT',
        'Active Helper',
        'Attended 3 or more volunteer shifts.',
        'bi-calendar2-check-fill',
        60,
        'bg-success-soft text-success',
    ),
    (
        'TEN_HOURS',
        '10+ Hours Helper',
        'Contributed 10 or more verified volunteer hours.',
        'bi-clock-history',
        100,
        'bg-lavender-soft text-primary',
    ),
    (
        'CERTIFIED',
        'Certified Changemaker',
        'Earned an official VolunteerConnect completion certificate.',
        'bi-patch-check-fill',
        45,
        'bg-pink-soft text-accent',
    ),
    (
        'CHAMPION_150',
        'Gold Champion',
        'Reached 150+ volunteer reward points.',
        'bi-trophy-fill',
        150,
        'bg-warning-soft text-warning',
    ),
]


def ensure_default_roles(sender, **kwargs):
    from .models import Badge, UserRole

    Badge.objects.filter(code='QR_PIONEER').delete()
    for code, name, description in DEFAULT_ROLES:
        UserRole.objects.get_or_create(
            code=code,
            defaults={'name': name, 'description': description},
        )
    for code, name, description, icon, pts, color_cls in DEFAULT_BADGES:
        Badge.objects.get_or_create(
            code=code,
            defaults={
                'name': name,
                'description': description,
                'icon': icon,
                'points_required': pts,
                'color_class': color_cls,
            },
        )


@receiver(post_save, sender='volunteers.User')
def create_volunteer_profile_on_user_save(sender, instance, created, **kwargs):
    from .models import Volunteer

    if created:
        Volunteer.objects.get_or_create(user=instance)
