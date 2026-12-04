from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class Shift(models.Model):
    """Scheduled volunteer shift belonging to an event and zone."""

    OPEN = 'OPEN'
    FULL = 'FULL'
    IN_PROGRESS = 'IN_PROGRESS'
    COMPLETED = 'COMPLETED'
    CANCELLED = 'CANCELLED'

    STATUS_CHOICES = [
        (OPEN, 'Open'),
        (FULL, 'Full'),
        (IN_PROGRESS, 'In Progress'),
        (COMPLETED, 'Completed'),
        (CANCELLED, 'Cancelled'),
    ]

    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='shifts',
    )
    zone = models.ForeignKey(
        'events.Zone',
        on_delete=models.PROTECT,
        related_name='shifts',
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    max_capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=OPEN)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_shifts',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['date', 'start_time', 'title']
        constraints = [
            models.CheckConstraint(
                condition=Q(max_capacity__gte=1),
                name='shift_max_capacity_gte_1',
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=F('start_time')),
                name='shift_end_time_gt_start_time',
            ),
        ]

    def clean(self):
        super().clean()
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({'end_time': 'End time must be after start time.'})
        if self.event_id and self.date:
            if self.date < self.event.start_date or self.date > self.event.end_date:
                raise ValidationError(
                    {
                        'date': (
                            f'Shift date must fall within event dates '
                            f'({self.event.start_date} to {self.event.end_date}).'
                        )
                    }
                )
        if self.pk:
            active_count = self.signups.filter(status=Signup.REGISTERED).count()
            if self.max_capacity < active_count:
                raise ValidationError(
                    {
                        'max_capacity': (
                            f'Capacity cannot be lower than current active registrations ({active_count}).'
                        )
                    }
                )

    @property
    def registered_count(self):
        if hasattr(self, 'active_signup_count'):
            return self.active_signup_count
        return self.signups.filter(status=Signup.REGISTERED).count()

    @property
    def available_slots(self):
        return max(0, self.max_capacity - self.registered_count)

    @property
    def capacity_percentage(self):
        if not self.max_capacity:
            return 0
        return min(100, round((self.registered_count / self.max_capacity) * 100))

    @property
    def is_full(self):
        return self.available_slots == 0 or self.status == self.FULL

    @property
    def is_almost_full(self):
        return not self.is_full and self.available_slots <= max(1, self.max_capacity // 4)

    @property
    def duration_hours(self):
        start_mins = self.start_time.hour * 60 + self.start_time.minute
        end_mins = self.end_time.hour * 60 + self.end_time.minute
        return round(max(0, end_mins - start_mins) / 60, 2)

    def sync_capacity_status(self, save=True):
        """Automatically keeps OPEN / FULL synchronized with active signups."""
        if self.status in (self.OPEN, self.FULL):
            active = self.signups.filter(status=Signup.REGISTERED).count()
            desired = self.FULL if active >= self.max_capacity else self.OPEN
            if self.status != desired:
                self.status = desired
                if save:
                    self.save(update_fields=['status', 'updated_at'])
                return True
        return False

    def __str__(self):
        return f'{self.title} ({self.event.title} - {self.date})'


class Signup(models.Model):
    """Volunteer registration for a specific shift."""

    REGISTERED = 'REGISTERED'
    WITHDRAWN = 'WITHDRAWN'
    CANCELLED = 'CANCELLED'

    STATUS_CHOICES = [
        (REGISTERED, 'Registered'),
        (WITHDRAWN, 'Withdrawn'),
        (CANCELLED, 'Cancelled'),
    ]

    APPROVED = 'APPROVED'
    PENDING = 'PENDING'
    REJECTED = 'REJECTED'

    APPROVAL_CHOICES = [
        (APPROVED, 'Approved'),
        (PENDING, 'Pending Review'),
        (REJECTED, 'Rejected'),
    ]

    shift = models.ForeignKey(
        Shift,
        on_delete=models.CASCADE,
        related_name='signups',
    )
    volunteer = models.ForeignKey(
        'volunteers.Volunteer',
        on_delete=models.CASCADE,
        related_name='signups',
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=REGISTERED)
    approval_status = models.CharField(max_length=20, choices=APPROVAL_CHOICES, default=APPROVED)
    notes = models.CharField(max_length=255, blank=True)
    registered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-registered_at']
        constraints = [
            models.UniqueConstraint(
                fields=['shift', 'volunteer'],
                name='unique_shift_volunteer_signup',
            )
        ]

    def __str__(self):
        return f'{self.volunteer} -> {self.shift.title} ({self.status})'
