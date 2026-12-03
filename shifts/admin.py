from django.contrib import admin
from .models import Shift, Signup


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'event',
        'zone',
        'date',
        'start_time',
        'end_time',
        'max_capacity',
        'status',
    )
    list_filter = ('status', 'date', 'zone', 'event')
    search_fields = ('title', 'event__title', 'zone__name')


@admin.register(Signup)
class SignupAdmin(admin.ModelAdmin):
    list_display = ('volunteer', 'shift', 'status', 'registered_at')
    list_filter = ('status', 'shift__date')
    search_fields = ('volunteer__user__username', 'shift__title')
