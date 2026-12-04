from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from events.models import Zone
from notifications.models import Notification
from notifications.services import log_audit, notify_user, notify_users, notify_volunteers_new_shift
from volunteers.permissions import (
    can_manage_shift,
    ensure_volunteer_profile,
    organizer_or_admin_required,
)

from .forms import ShiftForm
from .models import Shift, Signup
from .services import register_volunteer_for_shift, serialize_shift, withdraw_volunteer_from_shift


def _filtered_shifts_queryset(params):
    """Apply search and filter query parameters consistently for HTML and live JSON API."""
    q = params.get('q', '').strip()
    date_str = params.get('date', '').strip()
    zone_id = params.get('zone', '').strip()
    availability = params.get('availability', '').strip()
    status = params.get('status', '').strip()

    qs = (
        Shift.objects.select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time', 'title')
    )

    if q:
        qs = qs.filter(
            Q(event__title__icontains=q)
            | Q(title__icontains=q)
            | Q(zone__name__icontains=q)
            | Q(description__icontains=q)
        )
    if date_str:
        qs = qs.filter(date=date_str)
    if zone_id and zone_id.isdigit():
        qs = qs.filter(zone_id=int(zone_id))
    if status:
        qs = qs.filter(status=status)

    shifts = list(qs)
    if availability == 'available':
        shifts = [s for s in shifts if s.status == Shift.OPEN and s.available_slots > 0]
    elif availability == 'almost_full':
        shifts = [s for s in shifts if s.is_almost_full]
    elif availability == 'full':
        shifts = [s for s in shifts if s.is_full]

    return shifts


def _get_registered_shift_ids(user):
    if not user.is_authenticated:
        return set()
    volunteer = ensure_volunteer_profile(user)
    return set(
        Signup.objects.filter(volunteer=volunteer, status=Signup.REGISTERED).values_list(
            'shift_id', flat=True
        )
    )


def shift_list_view(request):
    """Public/authenticated Live Shift Explorer with search and filters."""
    shifts = _filtered_shifts_queryset(request.GET)
    zones = Zone.objects.filter(is_active=True).order_by('name')
    registered_shift_ids = _get_registered_shift_ids(request.user)

    context = {
        'shifts': shifts,
        'zones': zones,
        'registered_shift_ids': registered_shift_ids,
        'status_choices': Shift.STATUS_CHOICES,
        'filters': {
            'q': request.GET.get('q', '').strip(),
            'date': request.GET.get('date', '').strip(),
            'zone': request.GET.get('zone', '').strip(),
            'availability': request.GET.get('availability', '').strip(),
            'status': request.GET.get('status', '').strip(),
        },
        'last_updated': timezone.localtime().strftime('%H:%M:%S'),
    }
    return render(request, 'shifts/shift_list.html', context)


def shift_detail_view(request, pk):
    """View details for a shift, live capacity, and authorized roster."""
    shift = get_object_or_404(
        Shift.objects.select_related('event', 'zone', 'zone__lead', 'event__organizer').annotate(
            active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED))
        ),
        pk=pk,
    )
    user_signup = None
    if request.user.is_authenticated:
        volunteer = ensure_volunteer_profile(request.user)
        user_signup = Signup.objects.filter(
            shift=shift,
            volunteer=volunteer,
            status=Signup.REGISTERED,
        ).first()

    can_view_roster = request.user.is_authenticated and (
        request.user.is_admin_role
        or (request.user.is_organizer and shift.event.organizer_id == request.user.id)
        or (request.user.is_zone_lead and shift.zone.lead_id == request.user.id)
    )
    roster = (
        shift.signups.filter(status=Signup.REGISTERED)
        .select_related('volunteer__user', 'attendance')
        .order_by('volunteer__user__first_name', 'volunteer__user__username')
        if can_view_roster
        else []
    )

    return render(
        request,
        'shifts/shift_detail.html',
        {
            'shift': shift,
            'user_signup': user_signup,
            'can_manage': request.user.is_authenticated and can_manage_shift(request.user, shift),
            'can_view_roster': can_view_roster,
            'roster': roster,
            'last_updated': timezone.localtime().strftime('%H:%M:%S'),
        },
    )


@organizer_or_admin_required
def shift_create_view(request):
    """Create a new shift and notify active volunteers."""
    initial = {}
    if request.GET.get('event'):
        initial['event'] = request.GET.get('event')

    if request.method == 'POST':
        form = ShiftForm(request.POST, user=request.user)
        if form.is_valid():
            shift = form.save(commit=False)
            shift.created_by = request.user
            shift.save()

            shift_url = reverse('shifts:shift_detail', args=[shift.pk])
            log_audit(
                user=request.user,
                action='SHIFT_CREATED',
                target_model='Shift',
                target_id=shift.id,
                new_state=f'title={shift.title}, date={shift.date}, capacity={shift.max_capacity}',
                details=f'Created shift "{shift.title}" in {shift.zone.name}',
            )
            if shift.status == Shift.OPEN:
                notify_volunteers_new_shift(shift, link=shift_url)
            if shift.zone.lead:
                notify_user(
                    recipient=shift.zone.lead,
                    notification_type=Notification.NEW_SHIFT,
                    title=f'New Shift in {shift.zone.name}: {shift.title}',
                    message=(
                        f'A new shift for {shift.event.title} was scheduled in your zone on '
                        f'{shift.date:%b %d, %Y} ({shift.start_time:%H:%M}-{shift.end_time:%H:%M}).'
                    ),
                    link=shift_url,
                )

            messages.success(request, f'Shift "{shift.title}" created and published.')
            return redirect('shifts:shift_detail', pk=shift.pk)
    else:
        form = ShiftForm(user=request.user, initial=initial)

    return render(request, 'shifts/shift_form.html', {'form': form, 'is_edit': False})


@organizer_or_admin_required
def shift_update_view(request, pk):
    """Update shift schedule, capacity, or status, notifying affected volunteers."""
    shift = get_object_or_404(Shift.objects.select_related('event', 'zone'), pk=pk)
    if not can_manage_shift(request.user, shift):
        messages.error(request, 'You can only edit shifts for events that you organize.')
        return redirect('shifts:shift_detail', pk=shift.pk)

    prev_snapshot = {
        'date': str(shift.date),
        'start': shift.start_time.strftime('%H:%M'),
        'end': shift.end_time.strftime('%H:%M'),
        'zone': shift.zone.name,
        'capacity': shift.max_capacity,
        'status': shift.status,
    }

    if request.method == 'POST':
        form = ShiftForm(request.POST, instance=shift, user=request.user)
        if form.is_valid():
            updated = form.save()
            updated.sync_capacity_status(save=True)

            new_snapshot = {
                'date': str(updated.date),
                'start': updated.start_time.strftime('%H:%M'),
                'end': updated.end_time.strftime('%H:%M'),
                'zone': updated.zone.name,
                'capacity': updated.max_capacity,
                'status': updated.status,
            }

            log_audit(
                user=request.user,
                action='SHIFT_UPDATED',
                target_model='Shift',
                target_id=updated.id,
                previous_state=str(prev_snapshot),
                new_state=str(new_snapshot),
                details=f'Updated shift "{updated.title}"',
            )

            schedule_changed = (
                prev_snapshot['date'] != new_snapshot['date']
                or prev_snapshot['start'] != new_snapshot['start']
                or prev_snapshot['end'] != new_snapshot['end']
                or prev_snapshot['zone'] != new_snapshot['zone']
                or prev_snapshot['status'] != new_snapshot['status']
            )
            if schedule_changed:
                registered_users = [
                    s.volunteer.user
                    for s in updated.signups.filter(status=Signup.REGISTERED).select_related('volunteer__user')
                ]
                if updated.zone.lead:
                    registered_users.append(updated.zone.lead)
                notify_users(
                    registered_users,
                    Notification.SCHEDULE_CHANGE,
                    title=f'Schedule Update: {updated.title}',
                    message=(
                        f'"{updated.title}" ({updated.event.title}) was updated: '
                        f'{updated.date:%b %d, %Y} {updated.start_time:%H:%M}-{updated.end_time:%H:%M} '
                        f'in {updated.zone.name} (Status: {updated.get_status_display()}).'
                    ),
                    link=reverse('shifts:shift_detail', args=[updated.pk]),
                )

            messages.success(request, f'Shift "{updated.title}" updated successfully.')
            return redirect('shifts:shift_detail', pk=updated.pk)
    else:
        form = ShiftForm(instance=shift, user=request.user)

    return render(
        request,
        'shifts/shift_form.html',
        {'form': form, 'shift': shift, 'is_edit': True},
    )


@login_required
@require_POST
def shift_register_view(request, pk):
    """Register the authenticated user for a shift safely inside an atomic transaction."""
    volunteer = ensure_volunteer_profile(request.user)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    try:
        signup, shift, became_full = register_volunteer_for_shift(
            volunteer=volunteer,
            shift_id=pk,
            actor_user=request.user,
            notes=request.POST.get('notes', '').strip(),
        )
        msg = f'Successfully registered for "{shift.title}".'
        if became_full:
            msg += ' This shift is now full.'
        if is_ajax:
            return JsonResponse(
                {
                    'ok': True,
                    'message': msg,
                    'shift': serialize_shift(shift, {shift.id}),
                }
            )
        messages.success(request, msg)
    except ValidationError as exc:
        err_msg = '; '.join(exc.messages)
        if is_ajax:
            shift_obj = Shift.objects.select_related('event', 'zone').filter(pk=pk).first()
            return JsonResponse(
                {
                    'ok': False,
                    'error': err_msg,
                    'shift': serialize_shift(shift_obj, _get_registered_shift_ids(request.user))
                    if shift_obj
                    else None,
                },
                status=400,
            )
        messages.error(request, err_msg)

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or reverse('shifts:shift_detail', args=[pk])
    return redirect(next_url)


@login_required
@require_POST
def shift_withdraw_view(request, pk):
    """Withdraw the authenticated user from a shift and reopen slots if needed."""
    volunteer = ensure_volunteer_profile(request.user)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    try:
        signup, shift, reopened = withdraw_volunteer_from_shift(
            volunteer=volunteer,
            shift_id=pk,
            actor_user=request.user,
        )
        msg = f'You have withdrawn from "{shift.title}".'
        if is_ajax:
            return JsonResponse(
                {
                    'ok': True,
                    'message': msg,
                    'shift': serialize_shift(shift, set()),
                }
            )
        messages.info(request, msg)
    except ValidationError as exc:
        err_msg = '; '.join(exc.messages)
        if is_ajax:
            return JsonResponse({'ok': False, 'error': err_msg}, status=400)
        messages.error(request, err_msg)

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or reverse('shifts:shift_detail', args=[pk])
    return redirect(next_url)


@login_required
def my_shifts_view(request):
    """List the volunteer's active and past signups."""
    volunteer = ensure_volunteer_profile(request.user)
    signups = (
        Signup.objects.filter(volunteer=volunteer)
        .select_related('shift', 'shift__event', 'shift__zone', 'attendance')
        .order_by('-shift__date', 'shift__start_time')
    )
    active_signups = [s for s in signups if s.status == Signup.REGISTERED]
    history_signups = [s for s in signups if s.status != Signup.REGISTERED]
    return render(
        request,
        'shifts/my_shifts.html',
        {
            'active_signups': active_signups,
            'history_signups': history_signups,
        },
    )


def live_shifts_api(request):
    """JSON polling endpoint returning live shift availability and slot counts."""
    shifts = _filtered_shifts_queryset(request.GET)
    registered_ids = _get_registered_shift_ids(request.user)
    payload = [serialize_shift(s, registered_ids) for s in shifts]

    return JsonResponse(
        {
            'ok': True,
            'server_time': timezone.localtime().strftime('%H:%M:%S'),
            'total_count': len(payload),
            'open_count': sum(1 for item in payload if item['status'] == Shift.OPEN),
            'full_count': sum(1 for item in payload if item['is_full']),
            'shifts': payload,
        }
    )


@login_required
def live_dashboard_api(request):
    """JSON polling endpoint for dashboard live metrics and unread notifications."""
    today = timezone.localdate()
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    open_shifts_count = Shift.objects.filter(status=Shift.OPEN, date__gte=today).count()

    data = {
        'ok': True,
        'server_time': timezone.localtime().strftime('%H:%M:%S'),
        'unread_notifications': unread_count,
        'open_shifts_count': open_shifts_count,
    }

    if request.user.is_volunteer:
        volunteer = ensure_volunteer_profile(request.user)
        data['my_registered_count'] = Signup.objects.filter(
            volunteer=volunteer, status=Signup.REGISTERED
        ).count()
        data['upcoming_shifts_count'] = Signup.objects.filter(
            volunteer=volunteer, status=Signup.REGISTERED, shift__date__gte=today
        ).count()

    return JsonResponse(data)


@organizer_or_admin_required
def registrations_manage_view(request):
    """Allow Organizers and Admins to review, approve, or reject volunteer registrations."""
    approval_filter = request.GET.get('approval', '').strip()
    signups_qs = (
        Signup.objects.filter(status=Signup.REGISTERED)
        .select_related('volunteer__user', 'shift', 'shift__event', 'shift__zone')
        .order_by('-registered_at')
    )
    if not request.user.is_admin_role:
        signups_qs = signups_qs.filter(shift__event__organizer=request.user)
    if approval_filter:
        signups_qs = signups_qs.filter(approval_status=approval_filter)

    return render(
        request,
        'shifts/registrations_manage.html',
        {
            'signups': signups_qs[:100],
            'approval_filter': approval_filter,
            'approval_choices': Signup.APPROVAL_CHOICES,
        },
    )


@organizer_or_admin_required
@require_POST
def registration_decision_view(request, signup_id):
    """Approve or reject a volunteer shift registration and send a smart notification."""
    signup = get_object_or_404(
        Signup.objects.select_related('shift', 'shift__event', 'volunteer__user'),
        pk=signup_id,
    )
    if not can_manage_shift(request.user, signup.shift):
        messages.error(request, 'You do not have permission to manage this registration.')
        return redirect('shifts:registrations_manage')

    decision = request.POST.get('decision', '').strip().upper()
    prev_state = f'status={signup.status}, approval={signup.approval_status}'
    shift = signup.shift

    if decision == Signup.APPROVED:
        signup.approval_status = Signup.APPROVED
        signup.status = Signup.REGISTERED
        signup.save(update_fields=['approval_status', 'status', 'updated_at'])
        shift.sync_capacity_status(save=True)
        notify_user(
            recipient=signup.volunteer.user,
            notification_type=Notification.APPROVAL_STATUS,
            title=f'Registration Approved: {shift.title}',
            message=f'Your registration for "{shift.title}" ({shift.event.title}) has been approved.',
            link=reverse('shifts:shift_detail', args=[shift.pk]),
        )
        messages.success(request, f'Approved {signup.volunteer} for {shift.title}.')
    elif decision == Signup.REJECTED:
        signup.approval_status = Signup.REJECTED
        signup.status = Signup.CANCELLED
        signup.save(update_fields=['approval_status', 'status', 'updated_at'])
        shift.sync_capacity_status(save=True)
        notify_user(
            recipient=signup.volunteer.user,
            notification_type=Notification.APPROVAL_STATUS,
            title=f'Registration Declined: {shift.title}',
            message=f'Your registration for "{shift.title}" ({shift.event.title}) was declined by the coordinator.',
            link=reverse('shifts:shift_list'),
        )
        messages.info(request, f'Rejected registration for {signup.volunteer}.')
    else:
        messages.error(request, 'Invalid decision.')
        return redirect('shifts:registrations_manage')

    log_audit(
        user=request.user,
        action=f'REGISTRATION_{decision}',
        target_model='Signup',
        target_id=signup.id,
        previous_state=prev_state,
        new_state=f'status={signup.status}, approval={signup.approval_status}',
        details=f'{request.user.username} marked {signup.volunteer} as {decision} for "{shift.title}"',
    )
    return redirect('shifts:registrations_manage')
