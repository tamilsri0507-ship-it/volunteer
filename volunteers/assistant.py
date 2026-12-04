import re
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from attendance.models import Certificate
from shifts.models import Shift, Signup
from volunteers.permissions import ensure_volunteer_profile


def _tokenize_skills(text: str):
    if not text:
        return set()
    return {
        tok
        for tok in re.split(r'[^a-z0-9]+', text.lower())
        if len(tok) >= 3 and tok not in {'and', 'the', 'for', 'with', 'shift', 'event'}
    }


def _recommend_shifts_for_volunteer(volunteer, query_tokens=None, limit=4):
    """Recommend open non-overlapping shifts scored by skill & query keyword match."""
    today = timezone.localdate()
    active_signups = list(
        Signup.objects.filter(
            volunteer=volunteer,
            status=Signup.REGISTERED,
            shift__date__gte=today,
        )
        .select_related('shift')
    )
    registered_ids = {s.shift_id for s in active_signups}

    open_shifts = (
        Shift.objects.filter(status=Shift.OPEN, date__gte=today)
        .select_related('event', 'zone')
        .annotate(active_signup_count=Count('signups', filter=Q(signups__status=Signup.REGISTERED)))
        .order_by('date', 'start_time')
    )

    skill_tokens = _tokenize_skills(volunteer.skills)
    query_tokens = query_tokens or set()

    scored = []
    for shift in open_shifts:
        if shift.id in registered_ids or shift.available_slots <= 0:
            continue

        # Skip shifts that overlap with existing active registrations
        has_conflict = any(
            s.shift.date == shift.date
            and s.shift.start_time < shift.end_time
            and s.shift.end_time > shift.start_time
            for s in active_signups
        )
        if has_conflict:
            continue

        haystack = _tokenize_skills(
            f'{shift.title} {shift.description} {shift.event.title} {shift.event.description} {shift.zone.name}'
        )
        skill_matches = sorted(skill_tokens & haystack)
        query_matches = sorted(query_tokens & haystack)
        score = len(skill_matches) * 3 + len(query_matches) * 4

        reason_parts = []
        if skill_matches:
            reason_parts.append(f"Matches your skills ({', '.join(skill_matches[:2])})")
        elif query_matches:
            reason_parts.append(f"Matches your query ({', '.join(query_matches[:2])})")
        else:
            reason_parts.append(f"{shift.available_slots} open slots • Conflict-free")

        scored.append(
            (
                score,
                shift.date,
                {
                    'id': shift.id,
                    'title': shift.title,
                    'event': shift.event.title,
                    'zone': shift.zone.name,
                    'date': shift.date.strftime('%b %d, %Y'),
                    'time': f"{shift.start_time.strftime('%H:%M')} - {shift.end_time.strftime('%H:%M')}",
                    'slots': shift.available_slots,
                    'reason': ' • '.join(reason_parts),
                    'url': reverse('shifts:shift_detail', args=[shift.id]),
                },
            )
        )

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:limit]]


def answer_volunteer_query(user, raw_message: str):
    """
    Generate a helpful, data-backed assistant response and live recommendations
    based on the volunteer's profile, schedule, attendance, and open shifts.
    """
    message = (raw_message or '').strip()
    lower = message.lower()
    volunteer = ensure_volunteer_profile(user)
    today = timezone.localdate()

    suggestions = [
        'Recommend shifts for my skills',
        'How many hours and points do I have?',
        'Show my upcoming shifts',
        'How do I earn certificates?',
    ]

    if not message:
        return {
            'reply': 'Hi! Ask me about open shifts, skill-based event recommendations, your hours/points, or certificates.',
            'recommendations': [],
            'suggestions': suggestions,
        }

    # 1. Recommendation / Skill Matching intent
    if any(kw in lower for kw in ('recommend', 'suggest', 'match', 'skill', 'interest', 'find shift', 'open shift', 'available', 'event')):
        query_tokens = _tokenize_skills(lower) - {'recommend', 'suggest', 'match', 'skills', 'interests', 'events', 'shifts', 'open', 'available', 'find'}
        recs = _recommend_shifts_for_volunteer(volunteer, query_tokens=query_tokens, limit=4)
        if recs:
            skill_note = f' based on your skills ({volunteer.skills})' if volunteer.skills else ''
            reply = (
                f'I found {len(recs)} conflict-free open shift(s){skill_note} you can join right now:'
            )
        else:
            reply = 'There are no non-overlapping open shifts matching that right now. Check the Live Shift Planner for updates!'
        return {'reply': reply, 'recommendations': recs, 'suggestions': suggestions}

    # 2. Hours / Points / Badges / Impact intent
    if any(kw in lower for kw in ('hour', 'point', 'badge', 'level', 'impact', 'score', 'rank', 'progress', 'stat')):
        certs_count = Certificate.objects.filter(volunteer=volunteer).count()
        badges_count = volunteer.earned_badges.count()
        reply = (
            f"Here is your live summary, {user.first_name or user.username}: "
            f"you have logged {volunteer.total_hours} volunteer hour(s), earned {volunteer.points} reward point(s) "
            f"(Level: {volunteer.reward_level}), unlocked {badges_count} badge(s), and earned {certs_count} certificate(s)."
        )
        return {'reply': reply, 'recommendations': [], 'suggestions': suggestions}

    # 3. My Upcoming Shifts intent
    if any(kw in lower for kw in ('my shift', 'upcoming', 'registered', 'schedule')):
        upcoming = (
            Signup.objects.filter(volunteer=volunteer, status=Signup.REGISTERED, shift__date__gte=today)
            .select_related('shift', 'shift__event', 'shift__zone')
            .order_by('shift__date', 'shift__start_time')[:4]
        )
        if not upcoming:
            recs = _recommend_shifts_for_volunteer(volunteer, limit=3)
            return {
                'reply': "You don't have any upcoming registered shifts yet. Here are open shifts you can join:",
                'recommendations': recs,
                'suggestions': suggestions,
            }
        recs = [
            {
                'id': s.shift.id,
                'title': s.shift.title,
                'event': s.shift.event.title,
                'zone': s.shift.zone.name,
                'date': s.shift.date.strftime('%b %d, %Y'),
                'time': f"{s.shift.start_time.strftime('%H:%M')} - {s.shift.end_time.strftime('%H:%M')}",
                'slots': s.shift.available_slots,
                'reason': 'Your registered shift',
                'url': reverse('shifts:shift_detail', args=[s.shift.id]),
            }
            for s in upcoming
        ]
        return {
            'reply': f'You have {len(recs)} upcoming registered shift(s):',
            'recommendations': recs,
            'suggestions': suggestions,
        }

    # 4. Attendance intent
    if any(kw in lower for kw in ('check in', 'check-in', 'attendance')):
        return {
            'reply': (
                'Your Zone Lead or Event Organizer marks your attendance and verified hours for each shift. '
                'You can view all your recorded hours under "Attendance" in the sidebar (/attendance/my/).'
            ),
            'recommendations': [],
            'suggestions': suggestions,
        }

    # 5. Certificate intent
    if any(kw in lower for kw in ('certificate', 'pdf', 'download')):
        certs_count = Certificate.objects.filter(volunteer=volunteer).count()
        return {
            'reply': (
                f'PDF certificates are automatically generated once an event or shift is completed with verified attendance. '
                f'You currently have {certs_count} certificate(s) ready under "Certificates" in the sidebar (/attendance/certificates/).'
            ),
            'recommendations': [],
            'suggestions': suggestions,
        }

    # 6. Greeting / General fallback
    recs = _recommend_shifts_for_volunteer(volunteer, limit=2)
    return {
        'reply': (
            f"Hello {user.first_name or user.username}! I'm your VolunteerConnect Assistant. "
            f"I can recommend shifts matching your skills ({volunteer.skills or 'any'}), check your hours & reward points, "
            f"or guide you through attendance and certificates."
        ),
        'recommendations': recs,
        'suggestions': suggestions,
    }
