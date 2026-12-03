from django.contrib.auth import get_user_model
from .models import AuditLog, Notification


def log_audit(
    user,
    action,
    target_model,
    target_id='',
    previous_state='',
    new_state='',
    details='',
):
    """Create a structured audit log entry."""
    return AuditLog.objects.create(
        user=user if getattr(user, 'is_authenticated', False) else None,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        previous_state=str(previous_state),
        new_state=str(new_state),
        details=details,
    )


def notify_user(recipient, notification_type, title, message, link=''):
    """Create a single in-app notification for a user."""
    if not recipient:
        return None
    return Notification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        title=title[:160],
        message=message,
        link=link,
    )


def notify_users(recipients, notification_type, title, message, link=''):
    """Bulk-create notifications for a queryset or iterable of users."""
    seen_ids = set()
    batch = []
    for user in recipients:
        if user and user.pk not in seen_ids:
            seen_ids.add(user.pk)
            batch.append(
                Notification(
                    recipient=user,
                    notification_type=notification_type,
                    title=title[:160],
                    message=message,
                    link=link,
                )
            )
    if batch:
        return Notification.objects.bulk_create(batch)
    return []


def notify_volunteers_new_shift(shift, link=''):
    """Notify active volunteers when a new open shift is published."""
    User = get_user_model()
    volunteers = User.objects.filter(
        is_active=True,
        role__code='VOLUNTEER',
    )
    notify_users(
        volunteers,
        Notification.NEW_SHIFT,
        f'New Shift Available: {shift.title}',
        (
            f'{shift.event.title} added a shift in {shift.zone.name} on '
            f'{shift.date:%b %d, %Y} ({shift.start_time:%H:%M} - {shift.end_time:%H:%M}).'
        ),
        link=link,
    )
