from decimal import Decimal
from django.db.models import Sum
from django.urls import reverse

from attendance.models import Attendance, Certificate
from notifications.models import Notification
from notifications.services import log_audit, notify_user
from shifts.models import Signup

from .models import Badge, VolunteerBadge
from .signals import ensure_default_roles


ELIGIBLE_STATUSES = (Attendance.PRESENT, Attendance.COMPLETED, Attendance.LATE)


def sync_volunteer_rewards(volunteer, notify=True):
    """
    Recalculate a volunteer's reward points from verified database records
    and award any newly unlocked achievement badges.
    """
    ensure_default_roles(sender=None)

    attended_qs = Attendance.objects.filter(
        signup__volunteer=volunteer,
        signup__status=Signup.REGISTERED,
        status__in=ELIGIBLE_STATUSES,
    )
    attended_count = attended_qs.count()
    hours = attended_qs.aggregate(total=Sum('hours_logged'))['total'] or Decimal('0.00')
    certs_count = Certificate.objects.filter(volunteer=volunteer).count()

    computed_points = (
        attended_count * 20
        + int(hours * 10)
        + certs_count * 25
    )

    if volunteer.points != computed_points:
        volunteer.points = computed_points
        volunteer.save(update_fields=['points'])

    criteria = {
        'FIRST_SHIFT': attended_count >= 1,
        'MULTI_EVENT': attended_count >= 3,
        'TEN_HOURS': hours >= Decimal('10.00'),
        'CERTIFIED': certs_count >= 1,
        'CHAMPION_150': computed_points >= 150,
    }

    newly_earned = []
    badges_by_code = {b.code: b for b in Badge.objects.all()}
    existing_codes = set(
        VolunteerBadge.objects.filter(volunteer=volunteer).values_list('badge__code', flat=True)
    )

    for code, unlocked in criteria.items():
        if unlocked and code not in existing_codes and code in badges_by_code:
            badge = badges_by_code[code]
            VolunteerBadge.objects.create(volunteer=volunteer, badge=badge)
            newly_earned.append(badge)
            log_audit(
                user=volunteer.user,
                action='BADGE_AWARDED',
                target_model='VolunteerBadge',
                target_id=badge.code,
                new_state=f'badge={badge.name}, points={computed_points}',
                details=f'{volunteer} unlocked achievement badge "{badge.name}"',
            )
            if notify:
                notify_user(
                    recipient=volunteer.user,
                    notification_type=Notification.BADGE_EARNED,
                    title=f'Badge Unlocked: {badge.name}!',
                    message=f'{badge.description} You now have {computed_points} reward points.',
                    link=reverse('volunteers:leaderboard'),
                )

    return computed_points, newly_earned
