from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse

from attendance.models import Attendance
from notifications.models import Notification
from notifications.services import log_audit, notify_user, notify_users
from .models import Shift, Signup


def register_volunteer_for_shift(volunteer, shift_id, actor_user=None, notes=''):
    """
    Atomically register a volunteer for a shift inside a database transaction.

    Enforces:
    - Shift is open and not cancelled/completed
    - No duplicate active signup
    - Capacity is not full
    - No overlapping active shift on the same date
    """
    actor = actor_user or volunteer.user

    with transaction.atomic():
        shift = (
            Shift.objects.select_for_update()
            .select_related('event', 'zone', 'event__organizer', 'zone__lead')
            .get(pk=shift_id)
        )

        if shift.status in (Shift.CANCELLED, Shift.COMPLETED):
            raise ValidationError(
                f'This shift is {shift.get_status_display().lower()} and is no longer accepting signups.'
            )

        existing = (
            Signup.objects.select_for_update()
            .filter(shift=shift, volunteer=volunteer)
            .first()
        )
        if existing and existing.status == Signup.REGISTERED:
            raise ValidationError('You are already registered for this shift.')

        active_count = Signup.objects.filter(shift=shift, status=Signup.REGISTERED).count()
        if active_count >= shift.max_capacity or shift.status == Shift.FULL:
            raise ValidationError('This shift has reached maximum volunteer capacity.')

        overlapping = (
            Signup.objects.select_related('shift', 'shift__event')
            .filter(
                volunteer=volunteer,
                status=Signup.REGISTERED,
                shift__date=shift.date,
                shift__start_time__lt=shift.end_time,
                shift__end_time__gt=shift.start_time,
            )
            .exclude(shift=shift)
            .exclude(shift__status=Shift.CANCELLED)
            .first()
        )
        if overlapping:
            conflict = overlapping.shift
            raise ValidationError(
                f'Time conflict with "{conflict.title}" ({conflict.event.title}) on '
                f'{conflict.date:%b %d, %Y} from {conflict.start_time:%H:%M} to {conflict.end_time:%H:%M}.'
            )

        prev_state = f'status={existing.status}' if existing else 'none'
        if existing:
            existing.status = Signup.REGISTERED
            if notes:
                existing.notes = notes
            existing.save(update_fields=['status', 'notes', 'updated_at'])
            signup = existing
        else:
            signup = Signup.objects.create(
                shift=shift,
                volunteer=volunteer,
                status=Signup.REGISTERED,
                notes=notes,
            )

        Attendance.objects.get_or_create(
            signup=signup,
            defaults={'status': Attendance.PENDING},
        )

        new_count = active_count + 1
        became_full = False
        if new_count >= shift.max_capacity and shift.status == Shift.OPEN:
            shift.status = Shift.FULL
            shift.save(update_fields=['status', 'updated_at'])
            became_full = True

        shift_url = reverse('shifts:shift_detail', args=[shift.pk])

        log_audit(
            user=actor,
            action='SHIFT_REGISTERED',
            target_model='Signup',
            target_id=signup.id,
            previous_state=prev_state,
            new_state=f'status=REGISTERED, shift_slots={new_count}/{shift.max_capacity}',
            details=f'{volunteer} registered for "{shift.title}" on {shift.date}',
        )

        notify_user(
            recipient=volunteer.user,
            notification_type=Notification.REGISTRATION,
            title=f'Registration Confirmed: {shift.title}',
            message=(
                f'You are confirmed for {shift.title} ({shift.event.title}) in {shift.zone.name} '
                f'on {shift.date:%b %d, %Y} ({shift.start_time:%H:%M} - {shift.end_time:%H:%M}).'
            ),
            link=shift_url,
        )

        if became_full:
            stakeholders = [shift.event.organizer, shift.zone.lead]
            notify_users(
                stakeholders,
                Notification.CAPACITY_FULL,
                title=f'Shift Full: {shift.title}',
                message=(
                    f'"{shift.title}" ({shift.event.title}) in {shift.zone.name} has reached '
                    f'full capacity ({shift.max_capacity}/{shift.max_capacity}).'
                ),
                link=shift_url,
            )

        return signup, shift, became_full


def withdraw_volunteer_from_shift(volunteer, shift_id, actor_user=None):
    """Atomically withdraw a volunteer from a shift and reopen capacity if applicable."""
    actor = actor_user or volunteer.user

    with transaction.atomic():
        shift = (
            Shift.objects.select_for_update()
            .select_related('event', 'zone')
            .get(pk=shift_id)
        )
        signup = (
            Signup.objects.select_for_update()
            .filter(shift=shift, volunteer=volunteer, status=Signup.REGISTERED)
            .first()
        )
        if not signup:
            raise ValidationError('You do not have an active registration for this shift.')

        if shift.status == Shift.COMPLETED:
            raise ValidationError('You cannot withdraw from a completed shift.')

        signup.status = Signup.WITHDRAWN
        signup.save(update_fields=['status', 'updated_at'])

        reopened = False
        if shift.status == Shift.FULL:
            active_count = Signup.objects.filter(shift=shift, status=Signup.REGISTERED).count()
            if active_count < shift.max_capacity:
                shift.status = Shift.OPEN
                shift.save(update_fields=['status', 'updated_at'])
                reopened = True

        shift_url = reverse('shifts:shift_detail', args=[shift.pk])

        log_audit(
            user=actor,
            action='SHIFT_WITHDRAWN',
            target_model='Signup',
            target_id=signup.id,
            previous_state='status=REGISTERED',
            new_state=f'status=WITHDRAWN, shift_status={shift.status}',
            details=f'{volunteer} withdrew from "{shift.title}" on {shift.date}',
        )

        notify_user(
            recipient=volunteer.user,
            notification_type=Notification.WITHDRAWAL,
            title=f'Withdrawn: {shift.title}',
            message=f'You have withdrawn from {shift.title} on {shift.date:%b %d, %Y}.',
            link=shift_url,
        )

        return signup, shift, reopened


def serialize_shift(shift, registered_shift_ids=None):
    """Serialize a Shift instance into a clean JSON-safe dictionary for live polling."""
    registered_ids = registered_shift_ids or set()
    registered_count = shift.registered_count
    available_slots = max(0, shift.max_capacity - registered_count)
    capacity_pct = min(100, round((registered_count / shift.max_capacity) * 100)) if shift.max_capacity else 0

    return {
        'id': shift.id,
        'title': shift.title,
        'event_id': shift.event_id,
        'event_title': shift.event.title,
        'zone_id': shift.zone_id,
        'zone_name': shift.zone.name,
        'date': shift.date.strftime('%Y-%m-%d'),
        'date_display': shift.date.strftime('%b %d, %Y'),
        'start_time': shift.start_time.strftime('%H:%M'),
        'end_time': shift.end_time.strftime('%H:%M'),
        'max_capacity': shift.max_capacity,
        'registered_count': registered_count,
        'available_slots': available_slots,
        'capacity_percentage': capacity_pct,
        'status': shift.status,
        'status_display': shift.get_status_display(),
        'is_full': available_slots == 0 or shift.status == Shift.FULL,
        'is_almost_full': (
            available_slots > 0
            and shift.status == Shift.OPEN
            and available_slots <= max(1, shift.max_capacity // 4)
        ),
        'is_registered': shift.id in registered_ids,
        'detail_url': reverse('shifts:shift_detail', args=[shift.id]),
        'register_url': reverse('shifts:shift_register', args=[shift.id]),
        'withdraw_url': reverse('shifts:shift_withdraw', args=[shift.id]),
    }
