from .models import Notification


def notification_summary(request):
    """Inject unread notification count and recent items for authenticated users."""
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {
            'unread_notification_count': 0,
            'recent_notifications': [],
        }
    qs = Notification.objects.filter(recipient=request.user)
    return {
        'unread_notification_count': qs.filter(is_read=False).count(),
        'recent_notifications': list(qs[:5]),
    }
