from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.event_list_view, name='event_list'),
    path('create/', views.event_create_view, name='event_create'),
    path('<int:pk>/', views.event_detail_view, name='event_detail'),
    path('<int:pk>/edit/', views.event_update_view, name='event_update'),
    path('zones/', views.zone_list_view, name='zone_list'),
    path('zones/create/', views.zone_create_view, name='zone_create'),
    path('zones/<int:pk>/edit/', views.zone_update_view, name='zone_update'),
]
