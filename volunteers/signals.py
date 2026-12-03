from django.db.models.signals import post_migrate, post_save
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


def ensure_default_roles(sender, **kwargs):
    from .models import UserRole

    for code, name, description in DEFAULT_ROLES:
        UserRole.objects.get_or_create(
            code=code,
            defaults={'name': name, 'description': description},
        )


@receiver(post_save, sender='volunteers.User')
def create_volunteer_profile_on_user_save(sender, instance, created, **kwargs):
    from .models import Volunteer

    if created:
        Volunteer.objects.get_or_create(user=instance)
