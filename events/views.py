from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from attendance.certificates import issue_certificates_for_completed_event

from notifications.models import Announcement, Notification
from notifications.services import log_audit, notify_user, notify_users
from shifts.models import Shift, Signup
from volunteers.permissions import (
    admin_required,
    can_manage_event,
    ensure_volunteer_profile,
    organizer_or_admin_required,
    zone_lead_or_above_required,
)

from .feedback_forms import EventFeedbackForm
from .forms import EventForm, ZoneForm
from .models import Event, EventFeedback, Zone


@login_required
def event_list_view(request):
    """Browse and search volunteering events."""
    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()

    events = (
        Event.objects.select_related('organizer')
        .annotate(shift_count=Count('shifts', distinct=True))
        .order_by('start_date', 'title')
    )
    if q:
        events = events.filter(
            Q(title__icontains=q) | Q(location__icontains=q) | Q(description__icontains=q)
        )
    if status:
        events = events.filter(status=status)

    return render(
        request,
        'events/event_list.html',
        {
            'events': events,
            'q': q,
            'status': status,
            'status_choices': Event.STATUS_CHOICES,
        },
    )


@login_required
def event_detail_view(request, pk):
    """Detailed view of an event, its shifts, and related announcements."""
    event = get_object_or_404(Event.objects.select_related('organizer'), pk=pk)
    shifts = (
        event.shifts.select_related('zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )
    volunteer = ensure_volunteer_profile(request.user)
    registered_shift_ids = set(
        Signup.objects.filter(
            volunteer=volunteer,
            shift__event=event,
            status=Signup.REGISTERED,
        ).values_list('shift_id', flat=True)
    )
    announcements = Announcement.objects.filter(event=event, is_active=True)[:5]

    feedbacks = (
        EventFeedback.objects.filter(event=event)
        .select_related('volunteer__user')
        .order_by('-created_at')
    )
    avg_rating = feedbacks.aggregate(avg=Avg('rating'))['avg']
    user_feedback = feedbacks.filter(volunteer=volunteer).first()
    can_submit_feedback = Signup.objects.filter(
        volunteer=volunteer,
        shift__event=event,
        status=Signup.REGISTERED,
    ).exists()
    feedback_form = EventFeedbackForm(instance=user_feedback) if can_submit_feedback else None

    return render(
        request,
        'events/event_detail.html',
        {
            'event': event,
            'shifts': shifts,
            'registered_shift_ids': registered_shift_ids,
            'announcements': announcements,
            'can_manage': can_manage_event(request.user, event),
            'feedbacks': feedbacks,
            'avg_rating': round(avg_rating, 1) if avg_rating else None,
            'user_feedback': user_feedback,
            'can_submit_feedback': can_submit_feedback,
            'feedback_form': feedback_form,
        },
    )


@organizer_or_admin_required
def event_create_view(request):
    """Create a new volunteering event."""
    if request.method == 'POST':
        form = EventForm(request.POST, user=request.user)
        if form.is_valid():
            event = form.save(commit=False)
            event.organizer = request.user
            event.save()
            log_audit(
                user=request.user,
                action='EVENT_CREATED',
                target_model='Event',
                target_id=event.id,
                new_state=f'title={event.title}, status={event.status}',
                details=f'Created event "{event.title}" ({event.start_date} to {event.end_date})',
            )
            messages.success(request, f'Event "{event.title}" created successfully.')
            return redirect('events:event_detail', pk=event.pk)
    else:
        form = EventForm(user=request.user)

    return render(request, 'events/event_form.html', {'form': form, 'is_edit': False})


@organizer_or_admin_required
def event_update_view(request, pk):
    """Update an existing event."""
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        messages.error(request, 'You can only edit events that you organize.')
        return redirect('events:event_detail', pk=event.pk)

    prev_status = event.status
    prev_state = f'title={event.title}, status={event.status}, dates={event.start_date}..{event.end_date}'
    if request.method == 'POST':
        form = EventForm(request.POST, instance=event, user=request.user)
        if form.is_valid():
            updated = form.save()
            if updated.status == Event.COMPLETED:
                issue_certificates_for_completed_event(updated, actor=request.user)
            if updated.status == Event.CANCELLED and prev_status != Event.CANCELLED:
                updated.shifts.filter(status__in=[Shift.OPEN, Shift.FULL]).update(status=Shift.CANCELLED)
                recipients = [
                    s.volunteer.user
                    for s in Signup.objects.filter(shift__event=updated, status=Signup.REGISTERED)
                    .select_related('volunteer__user')
                ]
                notify_users(
                    recipients,
                    Notification.EVENT_CANCELLED,
                    title=f'Event Cancelled: {updated.title}',
                    message=f'"{updated.title}" scheduled for {updated.start_date:%b %d, %Y} has been cancelled.',
                    link=reverse('events:event_detail', args=[updated.pk]),
                )
            log_audit(
                user=request.user,
                action='EVENT_UPDATED',
                target_model='Event',
                target_id=updated.id,
                previous_state=prev_state,
                new_state=f'title={updated.title}, status={updated.status}, dates={updated.start_date}..{updated.end_date}',
                details=f'Updated event "{updated.title}"',
            )
            messages.success(request, f'Event "{updated.title}" updated.')
            return redirect('events:event_detail', pk=updated.pk)
    else:
        form = EventForm(instance=event, user=request.user)

    return render(
        request,
        'events/event_form.html',
        {'form': form, 'event': event, 'is_edit': True},
    )


@zone_lead_or_above_required
def zone_list_view(request):
    """List operational zones and shift capacity summaries."""
    zones = (
        Zone.objects.select_related('lead')
        .annotate(
            shift_count=Count('shifts', distinct=True),
            open_shift_count=Count('shifts', filter=Q(shifts__status=Shift.OPEN), distinct=True),
        )
        .order_by('name')
    )
    if request.user.is_zone_lead and not request.user.is_admin_role:
        assigned_only = request.GET.get('scope', 'mine') == 'mine'
        if assigned_only:
            zones = zones.filter(lead=request.user)
    return render(request, 'events/zone_list.html', {'zones': zones})


@admin_required
def zone_create_view(request):
    """Create a new operational zone."""
    if request.method == 'POST':
        form = ZoneForm(request.POST)
        if form.is_valid():
            zone = form.save()
            log_audit(
                user=request.user,
                action='ZONE_CREATED',
                target_model='Zone',
                target_id=zone.id,
                new_state=f'name={zone.name}, lead={zone.lead.username if zone.lead else "None"}',
                details=f'Created zone {zone.name} ({zone.code})',
            )
            messages.success(request, f'Zone "{zone.name}" created.')
            return redirect('events:zone_list')
    else:
        form = ZoneForm()

    return render(request, 'events/zone_form.html', {'form': form, 'is_edit': False})


@admin_required
def zone_update_view(request, pk):
    """Update a zone or assign its Zone Lead."""
    zone = get_object_or_404(Zone, pk=pk)
    prev_state = f'name={zone.name}, lead={zone.lead.username if zone.lead else "None"}, active={zone.is_active}'
    if request.method == 'POST':
        form = ZoneForm(request.POST, instance=zone)
        if form.is_valid():
            updated = form.save()
            if updated.status == Event.COMPLETED:
                issue_certificates_for_completed_event(updated, actor=request.user)
            log_audit(
                user=request.user,
                action='ZONE_UPDATED',
                target_model='Zone',
                target_id=updated.id,
                previous_state=prev_state,
                new_state=f'name={updated.name}, lead={updated.lead.username if updated.lead else "None"}, active={updated.is_active}',
                details=f'Updated zone {updated.name}',
            )
            messages.success(request, f'Zone "{updated.name}" updated.')
            return redirect('events:zone_list')
    else:
        form = ZoneForm(instance=zone)

    return render(request, 'events/zone_form.html', {'form': form, 'zone': zone, 'is_edit': True})


@organizer_or_admin_required
def event_delete_view(request, pk):
    """Delete an event and send cancellation alerts to registered volunteers."""
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        messages.error(request, 'You can only delete events that you organize.')
        return redirect('events:event_detail', pk=event.pk)

    if request.method == 'POST':
        event_title = event.title
        event_id = event.id
        recipients = [
            s.volunteer.user
            for s in Signup.objects.filter(shift__event=event, status=Signup.REGISTERED)
            .select_related('volunteer__user')
        ]
        notify_users(
            recipients,
            Notification.EVENT_CANCELLED,
            title=f'Event Removed: {event_title}',
            message=f'The event "{event_title}" has been cancelled and removed by the organizer.',
            link=reverse('events:event_list'),
        )
        log_audit(
            user=request.user,
            action='EVENT_DELETED',
            target_model='Event',
            target_id=event_id,
            previous_state=f'title={event_title}, status={event.status}',
            details=f'Deleted event "{event_title}"',
        )
        event.delete()
        messages.success(request, f'Event "{event_title}" deleted and registered volunteers notified.')
        return redirect('events:event_list')

    return render(request, 'events/event_confirm_delete.html', {'event': event})


@organizer_or_admin_required
@require_POST
def send_event_reminders_view(request, pk):
    """Send smart event reminder notifications to all registered volunteers for an event."""
    event = get_object_or_404(Event, pk=pk)
    if not can_manage_event(request.user, event):
        messages.error(request, 'You can only send reminders for events you organize.')
        return redirect('events:event_detail', pk=event.pk)

    signups = Signup.objects.filter(
        shift__event=event,
        status=Signup.REGISTERED,
        approval_status=Signup.APPROVED,
    ).select_related('volunteer__user', 'shift', 'shift__zone')

    sent = 0
    for signup in signups:
        shift = signup.shift
        notify_user(
            recipient=signup.volunteer.user,
            notification_type=Notification.EVENT_REMINDER,
            title=f'Reminder: {event.title}',
            message=(
                f'Reminder for "{shift.title}" in {shift.zone.name} on '
                f'{shift.date:%b %d, %Y} ({shift.start_time:%H:%M}–{shift.end_time:%H:%M}) at {event.location}.'
            ),
            link=reverse('shifts:shift_detail', args=[shift.pk]),
        )
        sent += 1

    log_audit(
        user=request.user,
        action='EVENT_REMINDERS_SENT',
        target_model='Event',
        target_id=event.id,
        details=f'Sent {sent} reminder notification(s) for "{event.title}"',
    )
    messages.success(request, f'Sent reminder alerts to {sent} registered volunteer(s).')
    return redirect('events:event_detail', pk=event.pk)


@login_required
def event_map_view(request):
    """Location-based event finder with interactive Leaflet map and city search."""
    q = request.GET.get('q', '').strip()
    city = request.GET.get('city', '').strip()

    events_qs = (
        Event.objects.exclude(status=Event.CANCELLED)
        .annotate(
            open_shift_count=Count('shifts', filter=Q(shifts__status=Shift.OPEN), distinct=True)
        )
        .order_by('start_date', 'title')
    )
    if q:
        events_qs = events_qs.filter(
            Q(title__icontains=q) | Q(location__icontains=q) | Q(city__icontains=q)
        )
    if city:
        events_qs = events_qs.filter(city__iexact=city)

    cities = (
        Event.objects.exclude(city='')
        .values_list('city', flat=True)
        .distinct()
        .order_by('city')
    )

    map_events = []
    for ev in events_qs:
        map_events.append({
            'id': ev.id,
            'title': ev.title,
            'location': ev.location,
            'city': ev.city or 'Community Area',
            'status': ev.get_status_display(),
            'dates': f'{ev.start_date:%b %d} - {ev.end_date:%b %d, %Y}',
            'open_shifts': ev.open_shift_count,
            'lat': float(ev.latitude) if ev.latitude is not None else None,
            'lng': float(ev.longitude) if ev.longitude is not None else None,
            'url': reverse('events:event_detail', args=[ev.pk]),
        })

    return render(
        request,
        'events/event_map.html',
        {
            'events': events_qs,
            'map_events': map_events,
            'cities': cities,
            'q': q,
            'city': city,
        },
    )


@login_required
@require_POST
def event_feedback_submit_view(request, pk):
    """Allow participating volunteers to submit or update event rating and feedback."""
    event = get_object_or_404(Event, pk=pk)
    volunteer = ensure_volunteer_profile(request.user)

    has_participated = Signup.objects.filter(
        volunteer=volunteer,
        shift__event=event,
        status=Signup.REGISTERED,
    ).exists()
    if not has_participated:
        messages.error(request, 'You can submit feedback for events you have registered for.')
        return redirect('events:event_detail', pk=event.pk)

    existing = EventFeedback.objects.filter(event=event, volunteer=volunteer).first()
    form = EventFeedbackForm(request.POST, instance=existing)
    if form.is_valid():
        fb = form.save(commit=False)
        fb.event = event
        fb.volunteer = volunteer
        fb.save()
        log_audit(
            user=request.user,
            action='EVENT_FEEDBACK_SUBMITTED',
            target_model='EventFeedback',
            target_id=fb.id,
            new_state=f'rating={fb.rating}/5',
            details=f'{volunteer} rated "{event.title}" ({fb.rating}/5)',
        )
        notify_user(
            recipient=event.organizer,
            notification_type=Notification.ANNOUNCEMENT,
            title=f'New Feedback ({fb.rating}/5): {event.title}',
            message=f'{volunteer} left a {fb.rating}-star review on "{event.title}".',
            link=reverse('events:event_detail', args=[event.pk]),
        )
        messages.success(request, 'Thank you! Your rating and feedback have been saved.')
    else:
        messages.error(request, 'Please select a valid rating between 1 and 5.')

    return redirect('events:event_detail', pk=event.pk)
