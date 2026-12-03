from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from notifications.models import Notification
from notifications.services import log_audit, notify_user
from shifts.models import Shift, Signup
from volunteers.permissions import (
    can_manage_zone_attendance,
    ensure_volunteer_profile,
    zone_lead_or_above_required,
)

from .models import Attendance


@login_required
def my_attendance_view(request):
    """Display the volunteer's own attendance history and logged hours."""
    volunteer = ensure_volunteer_profile(request.user)
    records = (
        Attendance.objects.filter(signup__volunteer=volunteer, signup__status=Signup.REGISTERED)
        .select_related('signup__shift', 'signup__shift__event', 'signup__shift__zone', 'marked_by')
        .order_by('-signup__shift__date', '-signup__shift__start_time')
    )
    total_hours = records.filter(
        status__in=[Attendance.PRESENT, Attendance.COMPLETED, Attendance.LATE]
    ).aggregate(total=Sum('hours_logged'))['total'] or Decimal('0.00')

    return render(
        request,
        'attendance/my_attendance.html',
        {
            'records': records,
            'total_hours': total_hours,
        },
    )


@zone_lead_or_above_required
def manage_attendance_view(request):
    """Allow Zone Leads, Organizers, and Admins to manage shift attendance."""
    shifts_qs = Shift.objects.select_related('event', 'zone').order_by('-date', 'start_time')
    if request.user.is_zone_lead and not request.user.is_admin_role:
        shifts_qs = shifts_qs.filter(zone__lead=request.user)
    elif request.user.is_organizer and not request.user.is_admin_role:
        shifts_qs = shifts_qs.filter(event__organizer=request.user)

    selected_shift_id = request.GET.get('shift')
    selected_shift = None
    signups = []

    if selected_shift_id and selected_shift_id.isdigit():
        selected_shift = shifts_qs.filter(pk=int(selected_shift_id)).first()
    if not selected_shift:
        selected_shift = shifts_qs.first()

    if selected_shift:
        active_signups = (
            Signup.objects.filter(shift=selected_shift, status=Signup.REGISTERED)
            .select_related('volunteer__user', 'attendance')
            .order_by('volunteer__user__first_name', 'volunteer__user__username')
        )
        for signup in active_signups:
            if not hasattr(signup, 'attendance'):
                Attendance.objects.get_or_create(signup=signup)
        signups = (
            Signup.objects.filter(shift=selected_shift, status=Signup.REGISTERED)
            .select_related('volunteer__user', 'attendance')
            .order_by('volunteer__user__first_name', 'volunteer__user__username')
        )

    return render(
        request,
        'attendance/attendance_manage.html',
        {
            'shifts': shifts_qs,
            'selected_shift': selected_shift,
            'signups': signups,
            'status_choices': Attendance.STATUS_CHOICES,
        },
    )


@zone_lead_or_above_required
@require_POST
def mark_attendance_view(request, signup_id):
    """Update a volunteer's attendance status and hours for a shift."""
    signup = get_object_or_404(
        Signup.objects.select_related('shift', 'shift__event', 'shift__zone', 'volunteer__user'),
        pk=signup_id,
        status=Signup.REGISTERED,
    )
    shift = signup.shift

    if not can_manage_zone_attendance(request.user, shift.zone) and not (
        request.user.is_organizer and shift.event.organizer_id == request.user.id
    ):
        messages.error(request, 'You do not have permission to mark attendance for this zone.')
        return redirect('attendance:manage')

    attendance, _ = Attendance.objects.get_or_create(signup=signup)
    prev_state = f'status={attendance.status}, hours={attendance.hours_logged}'

    new_status = request.POST.get('status', attendance.status)
    valid_statuses = {code for code, _ in Attendance.STATUS_CHOICES}
    if new_status not in valid_statuses:
        messages.error(request, 'Invalid attendance status.')
        return redirect(f'{reverse("attendance:manage")}?shift={shift.id}')

    hours_raw = request.POST.get('hours_logged', '').strip()
    if hours_raw:
        try:
            hours_val = Decimal(hours_raw)
            if hours_val < 0 or hours_val > 24:
                raise InvalidOperation()
        except InvalidOperation:
            messages.error(request, 'Hours logged must be between 0 and 24.')
            return redirect(f'{reverse("attendance:manage")}?shift={shift.id}')
    elif new_status in (Attendance.PRESENT, Attendance.COMPLETED, Attendance.LATE):
        hours_val = Decimal(str(shift.duration_hours))
    elif new_status == Attendance.ABSENT:
        hours_val = Decimal('0.00')
    else:
        hours_val = attendance.hours_logged

    now = timezone.now()
    if new_status in (Attendance.CHECKED_IN, Attendance.PRESENT, Attendance.LATE) and not attendance.check_in_time:
        attendance.check_in_time = now
    if new_status == Attendance.COMPLETED:
        if not attendance.check_in_time:
            attendance.check_in_time = now
        attendance.check_out_time = now

    attendance.status = new_status
    attendance.hours_logged = hours_val
    attendance.remarks = request.POST.get('remarks', '').strip()
    attendance.marked_by = request.user
    attendance.save()

    log_audit(
        user=request.user,
        action='ATTENDANCE_UPDATED',
        target_model='Attendance',
        target_id=attendance.id,
        previous_state=prev_state,
        new_state=f'status={attendance.status}, hours={attendance.hours_logged}',
        details=f'Marked {signup.volunteer} as {attendance.get_status_display()} for "{shift.title}"',
    )

    notify_user(
        recipient=signup.volunteer.user,
        notification_type=Notification.ATTENDANCE,
        title=f'Attendance Updated: {shift.title}',
        message=(
            f'Your attendance for "{shift.title}" on {shift.date:%b %d, %Y} was marked as '
            f'{attendance.get_status_display()} ({attendance.hours_logged} hrs).'
        ),
        link=reverse('attendance:my_attendance'),
    )

    messages.success(
        request,
        f'Attendance saved for {signup.volunteer} ({attendance.get_status_display()}).',
    )
    return redirect(f'{reverse("attendance:manage")}?shift={shift.id}')
