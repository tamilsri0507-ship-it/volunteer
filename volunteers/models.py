from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.Model):
    """Represents one of the four platform roles."""

    VOLUNTEER = 'VOLUNTEER'
    ORGANIZER = 'ORGANIZER'
    ZONE_LEAD = 'ZONE_LEAD'
    ADMIN = 'ADMIN'

    ROLE_CHOICES = [
        (VOLUNTEER, 'Volunteer'),
        (ORGANIZER, 'Organizer'),
        (ZONE_LEAD, 'Zone Lead'),
        (ADMIN, 'Administrator'),
    ]

    code = models.CharField(max_length=20, unique=True, choices=ROLE_CHOICES)
    name = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name


class User(AbstractUser):
    """Custom user model supporting role-based access control."""

    role = models.ForeignKey(
        UserRole,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='users',
    )
    phone = models.CharField(max_length=20, blank=True)
    organization = models.CharField(max_length=120, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def role_code(self):
        if self.role_id:
            return self.role.code
        if self.is_superuser:
            return UserRole.ADMIN
        return UserRole.VOLUNTEER

    @property
    def role_display(self):
        if self.role_id:
            return self.role.name
        if self.is_superuser:
            return 'Administrator'
        return 'Volunteer'

    @property
    def is_volunteer(self):
        return self.role_code == UserRole.VOLUNTEER

    @property
    def is_organizer(self):
        return self.role_code == UserRole.ORGANIZER

    @property
    def is_zone_lead(self):
        return self.role_code == UserRole.ZONE_LEAD

    @property
    def is_admin_role(self):
        return self.role_code == UserRole.ADMIN or self.is_superuser

    def __str__(self):
        full_name = self.get_full_name().strip()
        return f'{full_name or self.username} ({self.role_display})'


class Volunteer(models.Model):
    """Extended profile for volunteers participating in shifts."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='volunteer_profile',
    )
    skills = models.CharField(
        max_length=255,
        blank=True,
        help_text='Comma-separated skills (e.g., First Aid, Registration, Logistics)',
    )
    availability = models.CharField(
        max_length=120,
        blank=True,
        default='Weekends & Evenings',
    )
    emergency_contact = models.CharField(max_length=120, blank=True)
    bio = models.TextField(blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['user__first_name', 'user__username']

    def __str__(self):
        return self.user.get_full_name().strip() or self.user.username

    @property
    def active_signups_count(self):
        return self.signups.filter(status='REGISTERED').count()

    @property
    def completed_shifts_count(self):
        return self.signups.filter(
            status='REGISTERED',
            shift__status='COMPLETED',
        ).count()

    @property
    def total_hours(self):
        from attendance.models import Attendance

        total = Attendance.objects.filter(
            signup__volunteer=self,
            status__in=['PRESENT', 'COMPLETED', 'LATE'],
        ).aggregate(total=models.Sum('hours_logged'))['total']
        return total or 0
