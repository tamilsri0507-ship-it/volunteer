from django.contrib import admin
from .models import Attendance, Certificate


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('signup', 'status', 'hours_logged', 'marked_by', 'updated_at')
    list_filter = ('status',)
    search_fields = ('signup__volunteer__user__username', 'signup__shift__title')


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ('certificate_code', 'volunteer', 'event', 'hours_completed', 'organization_name', 'issued_at')
    search_fields = ('certificate_code', 'volunteer__user__username', 'event__title')
