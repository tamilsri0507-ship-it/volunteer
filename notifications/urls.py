from django.urls import path
from . import views

app_name = 'notifications'

urlpatterns = [
    path('', views.notifications_list_view, name='list'),
    path('<int:pk>/read/', views.mark_notification_read_view, name='mark_read'),
    path('read-all/', views.mark_all_read_view, name='mark_all_read'),
    path('announcements/', views.announcements_list_view, name='announcements'),
    path('announcements/create/', views.announcement_create_view, name='announcement_create'),
    path('audit-log/', views.audit_log_view, name='audit_log'),
    path('messages/', views.messages_inbox_view, name='messages'),
    path('messages/<int:pk>/read/', views.message_mark_read_view, name='message_read'),
]
