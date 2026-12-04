from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from volunteers.permissions import organizer_or_admin_required, zone_lead_or_above_required
from .forms import AnnouncementForm
from .messaging_forms import DirectMessageForm
from .models import Announcement, AuditLog, DirectMessage, Notification
from .services import log_audit, notify_user, notify_users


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


@login_required
def messages_inbox_view(request):
    """Volunteer-Organizer direct messaging inbox, sent log, and compose form."""
    if request.method == 'POST':
        form = DirectMessageForm(request.POST, sender=request.user)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.sender = request.user
            msg.save()

            log_audit(
                user=request.user,
                action='DIRECT_MESSAGE_SENT',
                target_model='DirectMessage',
                target_id=msg.id,
                new_state=f'to={msg.recipient.username}',
                details=f'{request.user.username} sent message "{msg.subject}" to {msg.recipient.username}',
            )
            notify_user(
                recipient=msg.recipient,
                notification_type=Notification.DIRECT_MESSAGE,
                title=f'New Message: {msg.subject}',
                message=f'From {request.user.get_full_name() or request.user.username}: {msg.body[:140]}',
                link=reverse('notifications:messages'),
            )
            messages.success(request, f'Message sent to {msg.recipient.get_full_name() or msg.recipient.username}.')
            return redirect('notifications:messages')
    else:
        initial = {}
        if request.GET.get('to'):
            initial['recipient'] = request.GET.get('to')
        if request.GET.get('event'):
            initial['event'] = request.GET.get('event')
        form = DirectMessageForm(sender=request.user, initial=initial)

    inbox = (
        DirectMessage.objects.filter(recipient=request.user)
        .select_related('sender', 'event')
        .order_by('-created_at')
    )
    sent_messages = (
        DirectMessage.objects.filter(sender=request.user)
        .select_related('recipient', 'event')
        .order_by('-created_at')
    )
    unread_msg_count = inbox.filter(is_read=False).count()

    return render(
        request,
        'notifications/messages_inbox.html',
        {
            'form': form,
            'inbox': inbox[:40],
            'sent_messages': sent_messages[:40],
            'unread_msg_count': unread_msg_count,
        },
    )


@login_required
@require_POST
def message_mark_read_view(request, pk):
    """Mark a received direct message as read."""
    msg = get_object_or_404(DirectMessage, pk=pk, recipient=request.user)
    if not msg.is_read:
        msg.is_read = True
        msg.save(update_fields=['is_read'])
    return redirect('notifications:messages')
