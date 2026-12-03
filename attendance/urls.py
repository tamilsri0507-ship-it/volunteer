from django.urls import path
from . import views

app_name = 'attendance'

urlpatterns = [
    path('my/', views.my_attendance_view, name='my_attendance'),
    path('manage/', views.manage_attendance_view, name='manage'),
    path('mark/<int:signup_id>/', views.mark_attendance_view, name='mark'),
]
