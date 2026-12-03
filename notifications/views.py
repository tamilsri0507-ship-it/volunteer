from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from volunteers.permissions import organizer_or_admin_required, zone_lead_or_above_required
from .forms import AnnouncementForm
from .models import Announcement, AuditLog, Notification
from .services import log_audit, notify_users


@login_required
def notifications_list_view(request):
    """Display the user's notifications with optional unread filter."""
    only_unread = request.GET.get('filter') == 'unread'
    qs = Notification.objects.filter(recipient=request.user)
    if only_unread:
        qs = qs.filter(is_read=False)

    return render(
        request,
        'notifications/notifications_list.html',
        {
            'notifications': qs[:60],
            'only_unread': only_unread,
        },
    )


@login_required
@require_POST
def mark_notification_read_view(request, pk):
    """Mark a single notification as read."""
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return JsonResponse({'ok': True, 'unread_count': unread_count})

    return redirect('notifications:list')


@login_required
@require_POST
def mark_all_read_view(request):
    """Mark all notifications for the current user as read."""
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'unread_count': 0})
    messages.success(request, 'All notifications marked as read.')
    return redirect('notifications:list')


@login_required
def announcements_list_view(request):
    """List active announcements across the platform."""
    announcements = Announcement.objects.filter(is_active=True).select_related(
        'event', 'zone', 'created_by'
    )
    return render(
        request,
        'notifications/announcements_list.html',
        {'announcements': announcements},
    )


@organizer_or_admin_required
def announcement_create_view(request):
    """Publish a new announcement and notify active platform users."""
    if request.method == 'POST':
        form = AnnouncementForm(request.POST, user=request.user)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.created_by = request.user
            announcement.save()

            log_audit(
                user=request.user,
                action='ANNOUNCEMENT_PUBLISHED',
                target_model='Announcement',
                target_id=announcement.id,
                new_state=f'title={announcement.title}, priority={announcement.priority}',
                details=f'Published announcement "{announcement.title}"',
            )

            User = get_user_model()
            recipients = User.objects.filter(is_active=True).exclude(pk=request.user.pk)
            notify_users(
                recipients,
                Notification.ANNOUNCEMENT,
                title=f'Announcement: {announcement.title}',
                message=announcement.message[:200],
                link=reverse('notifications:announcements'),
            )

            messages.success(request, 'Announcement published and users notified.')
            return redirect('notifications:announcements')
    else:
        form = AnnouncementForm(user=request.user)

    return render(request, 'notifications/announcement_form.html', {'form': form})


@zone_lead_or_above_required
def audit_log_view(request):
    """Display audit history with previous and new states."""
    logs = AuditLog.objects.select_related('user')
    target_filter = request.GET.get('model', '').strip()
    if not request.user.is_admin_role:
        logs = logs.filter(target_model__in=['Shift', 'Signup', 'Attendance', 'Event', 'Announcement'])
    if target_filter:
        logs = logs.filter(target_model=target_filter)

    return render(
        request,
        'notifications/audit_log.html',
        {
            'logs': logs[:100],
            'target_filter': target_filter,
        },
    )
