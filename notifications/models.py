from django.conf import settings
from django.db import models


class Announcement(models.Model):
    """Broadcast announcement from organizers or administrators."""

    INFO = 'INFO'
    IMPORTANT = 'IMPORTANT'
    URGENT = 'URGENT'

    PRIORITY_CHOICES = [
        (INFO, 'Information'),
        (IMPORTANT, 'Important'),
        (URGENT, 'Urgent'),
    ]

    title = models.CharField(max_length=160)
    message = models.TextField()
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default=INFO)
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='announcements',
    )
    zone = models.ForeignKey(
        'events.Zone',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='announcements',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='announcements',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Notification(models.Model):
    """Targeted in-app notification for shift, capacity, schedule, and attendance updates."""

    NEW_SHIFT = 'NEW_SHIFT'
    REGISTRATION = 'REGISTRATION'
    WITHDRAWAL = 'WITHDRAWAL'
    SCHEDULE_CHANGE = 'SCHEDULE_CHANGE'
    CAPACITY_FULL = 'CAPACITY_FULL'
    ATTENDANCE = 'ATTENDANCE'
    ANNOUNCEMENT = 'ANNOUNCEMENT'

    TYPE_CHOICES = [
        (NEW_SHIFT, 'New Shift'),
        (REGISTRATION, 'Registration'),
        (WITHDRAWAL, 'Withdrawal'),
        (SCHEDULE_CHANGE, 'Schedule Change'),
        (CAPACITY_FULL, 'Capacity Full'),
        (ATTENDANCE, 'Attendance Update'),
        (ANNOUNCEMENT, 'Announcement'),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    notification_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    title = models.CharField(max_length=160)
    message = models.TextField()
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.recipient.username}: {self.title}'


class AuditLog(models.Model):
    """Immutable audit log tracking state changes across the platform."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=100)
    target_model = models.CharField(max_length=60)
    target_id = models.CharField(max_length=60, blank=True)
    previous_state = models.TextField(blank=True)
    new_state = models.TextField(blank=True)
    details = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        actor = self.user.username if self.user else 'System'
        return f'[{self.timestamp:%Y-%m-%d %H:%M}] {actor} - {self.action}'
