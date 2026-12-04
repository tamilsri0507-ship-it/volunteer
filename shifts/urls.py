from django.urls import path
from . import views

app_name = 'shifts'

urlpatterns = [
    path('', views.shift_list_view, name='shift_list'),
    path('my/', views.my_shifts_view, name='my_shifts'),
    path('create/', views.shift_create_view, name='shift_create'),
    path('registrations/', views.registrations_manage_view, name='registrations_manage'),
    path('registrations/<int:signup_id>/decision/', views.registration_decision_view, name='registration_decision'),
    path('api/live/', views.live_shifts_api, name='live_shifts_api'),
    path('api/dashboard-live/', views.live_dashboard_api, name='live_dashboard_api'),
    path('<int:pk>/', views.shift_detail_view, name='shift_detail'),
    path('<int:pk>/edit/', views.shift_update_view, name='shift_update'),
    path('<int:pk>/register/', views.shift_register_view, name='shift_register'),
    path('<int:pk>/withdraw/', views.shift_withdraw_view, name='shift_withdraw'),
]
