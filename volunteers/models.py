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
    points = models.PositiveIntegerField(default=0)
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

    @property
    def reward_level(self):
        if self.points >= 300:
            return 'Platinum Leader'
        if self.points >= 150:
            return 'Gold Champion'
        if self.points >= 50:
            return 'Silver Advocate'
        return 'Bronze Starter'

    @property
    def next_level_target(self):
        if self.points >= 300:
            return 300
        if self.points >= 150:
            return 300
        if self.points >= 50:
            return 150
        return 50

    @property
    def level_progress_pct(self):
        target = self.next_level_target
        if self.points >= 300:
            return 100
        return min(100, round((self.points / target) * 100)) if target else 0


class Badge(models.Model):
    """Achievement badge awarded to volunteers for milestones."""

    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    icon = models.CharField(max_length=50, default='bi-award-fill')
    points_required = models.PositiveIntegerField(default=0)
    color_class = models.CharField(max_length=40, default='bg-purple-soft text-primary')

    class Meta:
        ordering = ['points_required', 'name']

    def __str__(self):
        return self.name


class VolunteerBadge(models.Model):
    """Tracks badges earned by a volunteer."""

    volunteer = models.ForeignKey(
        Volunteer,
        on_delete=models.CASCADE,
        related_name='earned_badges',
    )
    badge = models.ForeignKey(
        Badge,
        on_delete=models.CASCADE,
        related_name='volunteer_awards',
    )
    earned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-earned_at']
        constraints = [
            models.UniqueConstraint(
                fields=['volunteer', 'badge'],
                name='unique_volunteer_badge',
            )
        ]

    def __str__(self):
        return f'{self.volunteer} - {self.badge.name}'
