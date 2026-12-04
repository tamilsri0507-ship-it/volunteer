from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.event_list_view, name='event_list'),
    path('map/', views.event_map_view, name='event_map'),
    path('create/', views.event_create_view, name='event_create'),
    path('<int:pk>/', views.event_detail_view, name='event_detail'),
    path('<int:pk>/edit/', views.event_update_view, name='event_update'),
    path('<int:pk>/delete/', views.event_delete_view, name='event_delete'),
    path('<int:pk>/remind/', views.send_event_reminders_view, name='send_event_reminders'),
    path('<int:pk>/feedback/', views.event_feedback_submit_view, name='event_feedback'),
    path('zones/', views.zone_list_view, name='zone_list'),
    path('zones/create/', views.zone_create_view, name='zone_create'),
    path('zones/<int:pk>/edit/', views.zone_update_view, name='zone_update'),
]
