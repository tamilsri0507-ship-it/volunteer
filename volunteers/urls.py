from django.urls import path
from . import views

app_name = 'volunteers'

urlpatterns = [
    path('register/', views.register_view, name='register'),
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', views.CustomLogoutView.as_view(), name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('profile/', views.profile_view, name='profile'),
    path('users/', views.user_management_view, name='user_management'),
    path('impact/', views.impact_analytics_view, name='impact_analytics'),
    path('leaderboard/', views.leaderboard_view, name='leaderboard'),
    path('assistant/', views.assistant_page_view, name='assistant_page'),
    path('assistant/ask/', views.assistant_ask_api, name='assistant_ask'),
]
