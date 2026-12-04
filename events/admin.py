from django.contrib import admin
from .models import Event, EventFeedback, Zone


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'lead', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'code', 'location_description')


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'city', 'location', 'start_date', 'end_date', 'organizer', 'status')
    list_filter = ('status', 'city', 'start_date')
    search_fields = ('title', 'location', 'city', 'description')


@admin.register(EventFeedback)
class EventFeedbackAdmin(admin.ModelAdmin):
    list_display = ('event', 'volunteer', 'rating', 'created_at')
    list_filter = ('rating',)
    search_fields = ('event__title', 'volunteer__user__username', 'comment')
