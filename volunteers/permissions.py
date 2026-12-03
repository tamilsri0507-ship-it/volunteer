from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import redirect
from volunteers.models import UserRole


def role_required(*allowed_roles, api=False):
    """Ensure the authenticated user holds one of the allowed role codes."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            user_role = request.user.role_code
            if request.user.is_superuser or user_role in allowed_roles:
                return view_func(request, *args, **kwargs)
            if api:
                return JsonResponse(
                    {'error': 'You do not have permission to perform this action.'},
                    status=403,
                )
            messages.error(request, 'You do not have permission to access that page.')
            return redirect('volunteers:dashboard')

        return _wrapped_view

    return decorator


def admin_required(view_func):
    return role_required(UserRole.ADMIN)(view_func)


def organizer_or_admin_required(view_func):
    return role_required(UserRole.ORGANIZER, UserRole.ADMIN)(view_func)


def zone_lead_or_above_required(view_func):
    return role_required(UserRole.ZONE_LEAD, UserRole.ORGANIZER, UserRole.ADMIN)(view_func)


def ensure_volunteer_profile(user):
    """Return or create a Volunteer profile for the given user."""
    from volunteers.models import Volunteer

    profile, _ = Volunteer.objects.get_or_create(user=user)
    return profile


def can_manage_event(user, event):
    return user.is_admin_role or (user.is_organizer and event.organizer_id == user.id)


def can_manage_shift(user, shift):
    return user.is_admin_role or (user.is_organizer and shift.event.organizer_id == user.id)


def can_manage_zone_attendance(user, zone):
    if user.is_admin_role or user.is_organizer:
        return True
    if user.is_zone_lead and zone.lead_id == user.id:
        return True
    return False
