from django.contrib import admin
from .models import Event, Zone


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'lead', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'code', 'location_description')


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'location', 'start_date', 'end_date', 'organizer', 'status')
    list_filter = ('status', 'start_date')
    search_fields = ('title', 'location', 'description')
