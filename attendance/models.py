from django.conf import settings
from django.db import models


class Attendance(models.Model):
    """Tracks volunteer attendance and logged hours for a shift signup."""

    PENDING = 'PENDING'
    CHECKED_IN = 'CHECKED_IN'
    PRESENT = 'PRESENT'
    LATE = 'LATE'
    ABSENT = 'ABSENT'
    COMPLETED = 'COMPLETED'

    STATUS_CHOICES = [
        (PENDING, 'Pending'),
        (CHECKED_IN, 'Checked In'),
        (PRESENT, 'Present'),
        (LATE, 'Late'),
        (ABSENT, 'Absent'),
        (COMPLETED, 'Completed'),
    ]

    signup = models.OneToOneField(
        'shifts.Signup',
        on_delete=models.CASCADE,
        related_name='attendance',
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=PENDING)
    check_in_time = models.DateTimeField(null=True, blank=True)
    check_out_time = models.DateTimeField(null=True, blank=True)
    hours_logged = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    remarks = models.CharField(max_length=255, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_attendances',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.signup.volunteer} - {self.signup.shift.title}: {self.get_status_display()}'
