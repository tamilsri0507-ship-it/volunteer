from django.contrib import admin
from django.urls import include, path
from volunteers.views import home_view

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('', home_view, name='home'),
    path('accounts/', include('volunteers.urls')),
    path('events/', include('events.urls')),
    path('shifts/', include('shifts.urls')),
    path('attendance/', include('attendance.urls')),
    path('notifications/', include('notifications.urls')),
]
