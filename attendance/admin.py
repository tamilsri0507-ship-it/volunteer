from django.contrib import admin
from .models import Attendance


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('signup', 'status', 'hours_logged', 'marked_by', 'updated_at')
    list_filter = ('status',)
    search_fields = ('signup__volunteer__user__username', 'signup__shift__title')
