from django.contrib import admin
from .models import Announcement, AuditLog, Notification


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'priority', 'event', 'zone', 'created_by', 'is_active', 'created_at')
    list_filter = ('priority', 'is_active')
    search_fields = ('title', 'message')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'notification_type', 'title', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read')
    search_fields = ('recipient__username', 'title', 'message')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'target_model', 'target_id')
    list_filter = ('target_model', 'action')
    search_fields = ('action', 'details', 'user__username')
