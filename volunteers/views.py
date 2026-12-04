import json
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from attendance.models import Attendance, Certificate
from events.models import Event, Zone
from notifications.models import Announcement, AuditLog, Notification
from notifications.services import log_audit
from shifts.models import Shift, Signup

from .assistant import answer_volunteer_query
from .forms import AdminUserRoleForm, CustomLoginForm, ProfileUpdateForm, RegistrationForm
from .gamification import sync_volunteer_rewards
from .models import Badge, User, UserRole, Volunteer, VolunteerBadge
from .permissions import admin_required, ensure_volunteer_profile


def home_view(request):
    """Public landing page for VolunteerConnect."""
    today = timezone.localdate()
    open_shifts_qs = (
        Shift.objects.filter(status__in=[Shift.OPEN, Shift.FULL], date__gte=today)
        .select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )
    if request.user.is_authenticated:
        volunteer = ensure_volunteer_profile(request.user)
        user_signups = Signup.objects.filter(volunteer=volunteer, status=Signup.REGISTERED)
        registered_count = user_signups.count()
        upcoming_count = user_signups.filter(shift__date__gte=today).count()
        completed_count = user_signups.filter(shift__status=Shift.COMPLETED).count()
    else:
        registered_count = Signup.objects.filter(status=Signup.REGISTERED).count()
        upcoming_count = Shift.objects.filter(
            date__gte=today, status__in=[Shift.OPEN, Shift.FULL, Shift.IN_PROGRESS]
        ).count()
        completed_count = Shift.objects.filter(status=Shift.COMPLETED).count()

    stats = {
        'available_shifts': Shift.objects.filter(status=Shift.OPEN, date__gte=today).count(),
        'registered_shifts': registered_count,
        'upcoming_shifts': upcoming_count,
        'completed_shifts': completed_count,
    }
    return render(
        request,
        'home.html',
        {
            'featured_shifts': open_shifts_qs[:3],
            'stats': stats,
            'hide_sidebar': True,
        },
    )


def register_view(request):
    """Volunteer account registration."""
    if request.user.is_authenticated:
        return redirect('volunteers:dashboard')

    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            log_audit(
                user=user,
                action='USER_REGISTERED',
                target_model='User',
                target_id=user.id,
                new_state=f'role={user.role_code}',
                details=f'New volunteer account created for {user.username}',
            )
            login(request, user)
            messages.success(request, f'Welcome to VolunteerConnect, {user.first_name or user.username}!')
            return redirect('volunteers:dashboard')
    else:
        form = RegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = CustomLoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Signed in as {self.request.user.role_display}.')
        return response


class CustomLogoutView(LogoutView):
    next_page = 'home'


@login_required
def dashboard_view(request):
    """Route the user to their role-specific dashboard."""
    role_code = request.user.role_code
    if role_code == UserRole.ADMIN or request.user.is_superuser:
        return admin_dashboard_view(request)
    if role_code == UserRole.ORGANIZER:
        return organizer_dashboard_view(request)
    if role_code == UserRole.ZONE_LEAD:
        return zone_lead_dashboard_view(request)
    return volunteer_dashboard_view(request)


@login_required
def volunteer_dashboard_view(request):
    """Dashboard tailored for Volunteers."""
    volunteer = ensure_volunteer_profile(request.user)
    today = timezone.localdate()

    available_shifts = (
        Shift.objects.filter(status=Shift.OPEN, date__gte=today)
        .select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )
    dashboard_shifts = (
        Shift.objects.filter(status__in=[Shift.OPEN, Shift.FULL], date__gte=today)
        .select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )
    my_signups = (
        Signup.objects.filter(volunteer=volunteer, status=Signup.REGISTERED)
        .select_related('shift', 'shift__event', 'shift__zone', 'attendance')
        .order_by('shift__date', 'shift__start_time')
    )
    upcoming_signups = my_signups.filter(shift__date__gte=today)
    completed_shifts_count = my_signups.filter(shift__status=Shift.COMPLETED).count()
    registered_shift_ids = set(my_signups.values_list('shift_id', flat=True))
    recent_announcements = Announcement.objects.filter(is_active=True).select_related('event', 'zone')[:3]
    recent_activities = Notification.objects.filter(recipient=request.user)[:4]

    total_hours = volunteer.total_hours
    monthly_goal_hours = 24
    progress_percentage = min(100, round((float(total_hours) / monthly_goal_hours) * 100)) if monthly_goal_hours else 0

    context = {
        'volunteer': volunteer,
        'total_available_shifts': available_shifts.count(),
        'my_registered_count': my_signups.count(),
        'upcoming_shifts_count': upcoming_signups.count(),
        'completed_shifts_count': completed_shifts_count,
        'upcoming_signups': upcoming_signups[:6],
        'available_shifts': available_shifts[:6],
        'dashboard_shifts': dashboard_shifts[:4],
        'registered_shift_ids': registered_shift_ids,
        'recent_announcements': recent_announcements,
        'recent_activities': recent_activities,
        'total_hours': total_hours,
        'monthly_goal_hours': monthly_goal_hours,
        'progress_percentage': progress_percentage,
    }
    return render(request, 'dashboards/volunteer_dashboard.html', context)


@login_required
def organizer_dashboard_view(request):
    """Dashboard tailored for Organizers."""
    if not (request.user.is_organizer or request.user.is_admin_role):
        messages.error(request, 'Organizer access required.')
        return redirect('volunteers:dashboard')

    events_qs = Event.objects.all() if request.user.is_admin_role else Event.objects.filter(organizer=request.user)
    shifts_qs = (
        Shift.objects.filter(event__in=events_qs)
        .select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )
    active_signups_count = Signup.objects.filter(shift__in=shifts_qs, status=Signup.REGISTERED).count()
    recent_announcements = Announcement.objects.filter(is_active=True).select_related('event', 'zone')[:4]
    full_or_near_shifts = [s for s in shifts_qs if s.status in (Shift.OPEN, Shift.FULL) and (s.is_full or s.is_almost_full)]

    context = {
        'my_events': events_qs[:6],
        'total_events': events_qs.count(),
        'total_shifts': shifts_qs.count(),
        'open_shifts': shifts_qs.filter(status=Shift.OPEN).count(),
        'active_signups_count': active_signups_count,
        'managed_shifts': shifts_qs[:8],
        'full_or_near_shifts': full_or_near_shifts[:5],
        'recent_announcements': recent_announcements,
    }
    return render(request, 'dashboards/organizer_dashboard.html', context)


@login_required
def zone_lead_dashboard_view(request):
    """Dashboard tailored for Zone Leads."""
    if not (request.user.is_zone_lead or request.user.is_admin_role):
        messages.error(request, 'Zone Lead access required.')
        return redirect('volunteers:dashboard')

    zones_qs = Zone.objects.all() if request.user.is_admin_role else Zone.objects.filter(lead=request.user)
    zone_shifts = (
        Shift.objects.filter(zone__in=zones_qs)
        .select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )
    assignments = (
        Signup.objects.filter(shift__zone__in=zones_qs, status=Signup.REGISTERED)
        .select_related('volunteer__user', 'shift', 'shift__zone', 'attendance')
        .order_by('shift__date', 'shift__start_time')
    )
    schedule_changes = AuditLog.objects.filter(
        target_model='Shift',
        action__in=['SHIFT_UPDATED', 'SHIFT_CREATED'],
    ).select_related('user')[:8]

    attendance_pending = Attendance.objects.filter(
        signup__shift__zone__in=zones_qs,
        signup__status=Signup.REGISTERED,
        status=Attendance.PENDING,
    ).count()

    context = {
        'assigned_zones': zones_qs,
        'zone_shifts': zone_shifts[:10],
        'assignments': assignments[:10],
        'schedule_changes': schedule_changes,
        'total_zones': zones_qs.count(),
        'total_zone_shifts': zone_shifts.count(),
        'total_assignments': assignments.count(),
        'attendance_pending': attendance_pending,
    }
    return render(request, 'dashboards/zone_lead_dashboard.html', context)


@admin_required
def admin_dashboard_view(request):
    """Platform-wide dashboard and analytics for Administrators."""
    total_volunteers = User.objects.filter(role__code=UserRole.VOLUNTEER).count()
    total_events = Event.objects.count()
    total_shifts = Shift.objects.count()
    active_assignments = Signup.objects.filter(status=Signup.REGISTERED).count()
    total_hours = Attendance.objects.filter(
        status__in=[Attendance.PRESENT, Attendance.COMPLETED, Attendance.LATE]
    ).aggregate(total=Sum('hours_logged'))['total'] or 0

    attendance_breakdown = (
        Attendance.objects.filter(signup__status=Signup.REGISTERED)
        .values('status')
        .annotate(count=Count('id'))
    )
    attendance_map = {row['status']: row['count'] for row in attendance_breakdown}
    attendance_chart = {
        'labels': ['Present', 'Completed', 'Checked In', 'Late', 'Pending', 'Absent'],
        'values': [
            attendance_map.get(Attendance.PRESENT, 0),
            attendance_map.get(Attendance.COMPLETED, 0),
            attendance_map.get(Attendance.CHECKED_IN, 0),
            attendance_map.get(Attendance.LATE, 0),
            attendance_map.get(Attendance.PENDING, 0),
            attendance_map.get(Attendance.ABSENT, 0),
        ],
    }

    zones_summary = (
        Zone.objects.annotate(
            shift_count=Count('shifts', distinct=True),
            signup_count=Count(
                'shifts__signups',
                filter=Q(shifts__signups__status=Signup.REGISTERED),
                distinct=True,
            ),
        )
        .order_by('name')
    )
    zone_chart = {
        'labels': [z.name for z in zones_summary],
        'shifts': [z.shift_count for z in zones_summary],
        'signups': [z.signup_count for z in zones_summary],
    }

    recent_audit_logs = AuditLog.objects.select_related('user')[:10]
    recent_users = User.objects.select_related('role').order_by('-date_joined')[:6]

    context = {
        'total_volunteers': total_volunteers,
        'total_events': total_events,
        'total_shifts': total_shifts,
        'active_assignments': active_assignments,
        'total_hours': total_hours,
        'attendance_chart': attendance_chart,
        'zone_chart': zone_chart,
        'attendance_map': attendance_map,
        'recent_audit_logs': recent_audit_logs,
        'recent_users': recent_users,
    }
    return render(request, 'dashboards/admin_dashboard.html', context)


@login_required
def profile_view(request):
    """Edit user account and volunteer profile details."""
    volunteer = ensure_volunteer_profile(request.user)
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, instance=request.user, volunteer_profile=volunteer)
        if form.is_valid():
            form.save()
            log_audit(
                user=request.user,
                action='PROFILE_UPDATED',
                target_model='Volunteer',
                target_id=volunteer.id,
                details=f'Updated profile for {request.user.username}',
            )
            messages.success(request, 'Your profile has been updated.')
            return redirect('volunteers:profile')
    else:
        form = ProfileUpdateForm(instance=request.user, volunteer_profile=volunteer)

    return render(request, 'accounts/profile.html', {'form': form, 'volunteer': volunteer})


@admin_required
def user_management_view(request):
    """Admin view for managing users, roles, and active status."""
    search = request.GET.get('q', '').strip()
    role_filter = request.GET.get('role', '').strip()

    if request.method == 'POST':
        target_user = get_object_or_404(User, pk=request.POST.get('user_id'))
        prev_role = target_user.role_code
        prev_active = target_user.is_active
        form = AdminUserRoleForm(request.POST, instance=target_user)
        if form.is_valid():
            updated_user = form.save(commit=False)
            if updated_user.pk == request.user.pk and not updated_user.is_active:
                messages.error(request, 'You cannot deactivate your own administrator account.')
                return redirect('volunteers:user_management')
            updated_user.save()
            log_audit(
                user=request.user,
                action='USER_ROLE_UPDATED',
                target_model='User',
                target_id=updated_user.id,
                previous_state=f'role={prev_role}, active={prev_active}',
                new_state=f'role={updated_user.role_code}, active={updated_user.is_active}',
                details=f'Admin updated role/status for {updated_user.username}',
            )
            messages.success(request, f'Updated permissions for {updated_user.username}.')
            return redirect('volunteers:user_management')

    users_qs = User.objects.select_related('role').order_by('username')
    if search:
        users_qs = users_qs.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
        )
    if role_filter:
        users_qs = users_qs.filter(role__code=role_filter)

    roles = UserRole.objects.all()
    return render(
        request,
        'accounts/user_management.html',
        {
            'users': users_qs,
            'roles': roles,
            'search': search,
            'role_filter': role_filter,
        },
    )


@login_required
def impact_analytics_view(request):
    """Display volunteer impact analytics with interactive Chart.js visualizations."""
    volunteer = ensure_volunteer_profile(request.user)
    sync_volunteer_rewards(volunteer, notify=False)

    all_attendance = Attendance.objects.filter(
        signup__volunteer=volunteer,
        signup__status=Signup.REGISTERED,
    ).select_related('signup__shift', 'signup__shift__event', 'signup__shift__zone')

    verified_statuses = [Attendance.PRESENT, Attendance.COMPLETED, Attendance.LATE]
    verified_records = all_attendance.filter(status__in=verified_statuses)

    total_hours = float(verified_records.aggregate(total=Sum('hours_logged'))['total'] or 0)
    participated_events = Event.objects.filter(
        shifts__signups__volunteer=volunteer,
        shifts__signups__status=Signup.REGISTERED,
        shifts__signups__attendance__status__in=verified_statuses,
    ).distinct()
    total_events_participated = participated_events.count()

    total_records_count = all_attendance.count()
    attended_count = verified_records.count()
    attendance_rate = round((attended_count / total_records_count) * 100) if total_records_count else 0

    people_helped = sum(ev.people_helped_estimate for ev in participated_events)
    if people_helped == 0 and total_hours > 0:
        people_helped = round(total_hours * 5)

    # Chart 1: Hours per event
    event_hours_rows = (
        verified_records.values('signup__shift__event__title')
        .annotate(hours=Sum('hours_logged'))
        .order_by('-hours')[:6]
    )
    hours_by_event_chart = {
        'labels': [r['signup__shift__event__title'] for r in event_hours_rows] or ['No Verified Events Yet'],
        'values': [float(r['hours'] or 0) for r in event_hours_rows] or [0],
    }

    # Chart 2: Attendance status breakdown
    status_counts = {
        row['status']: row['count']
        for row in all_attendance.values('status').annotate(count=Count('id'))
    }
    attendance_stats_chart = {
        'labels': ['Present', 'Completed', 'Checked In', 'Late', 'Pending', 'Absent'],
        'values': [
            status_counts.get(Attendance.PRESENT, 0),
            status_counts.get(Attendance.COMPLETED, 0),
            status_counts.get(Attendance.CHECKED_IN, 0),
            status_counts.get(Attendance.LATE, 0),
            status_counts.get(Attendance.PENDING, 0),
            status_counts.get(Attendance.ABSENT, 0),
        ],
    }

    # Chart 3: Hours by operational zone
    zone_rows = (
        verified_records.values('signup__shift__zone__name')
        .annotate(hours=Sum('hours_logged'))
        .order_by('-hours')[:6]
    )
    zone_hours_chart = {
        'labels': [r['signup__shift__zone__name'] for r in zone_rows] or ['No Zone Data Yet'],
        'values': [float(r['hours'] or 0) for r in zone_rows] or [0],
    }

    certificates_count = Certificate.objects.filter(volunteer=volunteer).count()

    return render(
        request,
        'volunteers/impact_analytics.html',
        {
            'volunteer': volunteer,
            'total_hours': round(total_hours, 2),
            'total_events_participated': total_events_participated,
            'attendance_rate': attendance_rate,
            'attended_count': attended_count,
            'total_records_count': total_records_count,
            'people_helped': people_helped,
            'certificates_count': certificates_count,
            'participated_events': participated_events,
            'hours_by_event_chart': hours_by_event_chart,
            'attendance_stats_chart': attendance_stats_chart,
            'zone_hours_chart': zone_hours_chart,
        },
    )


@login_required
def leaderboard_view(request):
    """Display top volunteers, reward levels, and achievement badges."""
    my_volunteer = ensure_volunteer_profile(request.user)
    for vol in Volunteer.objects.select_related('user').all():
        sync_volunteer_rewards(vol, notify=False)

    all_volunteers = list(
        Volunteer.objects.select_related('user')
        .prefetch_related('earned_badges__badge')
        .filter(user__is_active=True)
        .order_by('-points', 'user__first_name', 'user__username')
    )

    my_rank = None
    for idx, vol in enumerate(all_volunteers, start=1):
        vol.rank_position = idx
        if vol.id == my_volunteer.id:
            my_rank = idx

    all_badges = Badge.objects.all()
    earned_badge_ids = set(
        VolunteerBadge.objects.filter(volunteer=my_volunteer).values_list('badge_id', flat=True)
    )

    return render(
        request,
        'volunteers/leaderboard.html',
        {
            'leaderboard': all_volunteers[:20],
            'my_volunteer': my_volunteer,
            'my_rank': my_rank,
            'all_badges': all_badges,
            'earned_badge_ids': earned_badge_ids,
        },
    )


@login_required
def assistant_page_view(request):
    """Dedicated AI Volunteer Assistant chat page."""
    initial_data = answer_volunteer_query(request.user, '')
    return render(
        request,
        'volunteers/assistant.html',
        {
            'suggestions': initial_data['suggestions'],
        },
    )


@login_required
@require_POST
def assistant_ask_api(request):
    """JSON endpoint powering the AI Volunteer Assistant chat widget."""
    message = ''
    if request.content_type and 'application/json' in request.content_type:
        try:
            body = json.loads(request.body.decode('utf-8'))
            message = body.get('message', '')
        except (ValueError, UnicodeDecodeError):
            message = ''
    else:
        message = request.POST.get('message', '')

    result = answer_volunteer_query(request.user, message)
    return JsonResponse({'ok': True, **result})
