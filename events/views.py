from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from notifications.models import Announcement
from notifications.services import log_audit
from shifts.models import Shift, Signup
from volunteers.permissions import (
    admin_required,
    can_manage_event,
    ensure_volunteer_profile,
    organizer_or_admin_required,
    zone_lead_or_above_required,
)

from .forms import EventForm, ZoneForm
from .models import Event, Zone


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

    return render(
        request,
        'events/event_detail.html',
        {
            'event': event,
            'shifts': shifts,
            'registered_shift_ids': registered_shift_ids,
            'announcements': announcements,
            'can_manage': can_manage_event(request.user, event),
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

    prev_state = f'title={event.title}, status={event.status}, dates={event.start_date}..{event.end_date}'
    if request.method == 'POST':
        form = EventForm(request.POST, instance=event, user=request.user)
        if form.is_valid():
            updated = form.save()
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
