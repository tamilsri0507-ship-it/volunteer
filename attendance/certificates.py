from decimal import Decimal
from io import BytesIO

from django.db.models import Q, Sum
from django.urls import reverse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from events.models import Event
from notifications.models import Notification
from notifications.services import log_audit, notify_user
from shifts.models import Shift, Signup

from .models import Attendance, Certificate


ELIGIBLE_ATTENDANCE_STATUSES = (
    Attendance.PRESENT,
    Attendance.COMPLETED,
    Attendance.LATE,
)


def _compute_event_hours(volunteer, event):
    total = (
        Attendance.objects.filter(
            signup__volunteer=volunteer,
            signup__shift__event=event,
            signup__status=Signup.REGISTERED,
            status__in=ELIGIBLE_ATTENDANCE_STATUSES,
        ).aggregate(total=Sum('hours_logged'))['total']
        or Decimal('0.00')
    )
    return total


def issue_certificate_if_eligible(volunteer, event, actor=None):
    """
    Create or update a Certificate if the volunteer has verified attendance on a
    completed event, completed shift, or completed attendance record.
    """
    is_eligible = Attendance.objects.filter(
        signup__volunteer=volunteer,
        signup__shift__event=event,
        signup__status=Signup.REGISTERED,
        status__in=ELIGIBLE_ATTENDANCE_STATUSES,
    ).filter(
        Q(status=Attendance.COMPLETED)
        | Q(signup__shift__status=Shift.COMPLETED)
        | Q(signup__shift__event__status=Event.COMPLETED)
    ).exists()

    if not is_eligible:
        return None, False

    hours = _compute_event_hours(volunteer, event)
    org_name = (
        (event.organizer.organization or '').strip()
        or 'VolunteerConnect Community Network'
    )

    cert, created = Certificate.objects.get_or_create(
        volunteer=volunteer,
        event=event,
        defaults={
            'hours_completed': hours,
            'organization_name': org_name,
        },
    )
    if not created and cert.hours_completed != hours:
        cert.hours_completed = hours
        cert.save(update_fields=['hours_completed'])

    if created:
        log_audit(
            user=actor or volunteer.user,
            action='CERTIFICATE_ISSUED',
            target_model='Certificate',
            target_id=cert.id,
            new_state=f'code={cert.certificate_code}, hours={cert.hours_completed}',
            details=f'Issued certificate {cert.certificate_code} to {volunteer} for "{event.title}"',
        )
        notify_user(
            recipient=volunteer.user,
            notification_type=Notification.ATTENDANCE,
            title=f'Certificate Ready: {event.title}',
            message=(
                f'Your official volunteer certificate ({cert.certificate_code}) for "{event.title}" '
                f'is now ready to download.'
            ),
            link=reverse('attendance:certificates'),
        )
        from volunteers.gamification import sync_volunteer_rewards
        sync_volunteer_rewards(volunteer, notify=True)

    return cert, created


def issue_eligible_certificates_for_volunteer(volunteer):
    """Sync all eligible certificates for a volunteer across attended events."""
    events = Event.objects.filter(
        shifts__signups__volunteer=volunteer,
        shifts__signups__status=Signup.REGISTERED,
        shifts__signups__attendance__status__in=ELIGIBLE_ATTENDANCE_STATUSES,
    ).distinct()
    issued = []
    for event in events:
        cert, _ = issue_certificate_if_eligible(volunteer, event, actor=volunteer.user)
        if cert:
            issued.append(cert)
    return issued


def issue_certificates_for_completed_event(event, actor=None):
    """Issue certificates to all verified volunteers when an event is completed."""
    from volunteers.models import Volunteer

    volunteers = Volunteer.objects.filter(
        signups__shift__event=event,
        signups__status=Signup.REGISTERED,
        signups__attendance__status__in=ELIGIBLE_ATTENDANCE_STATUSES,
    ).distinct()
    count = 0
    for vol in volunteers:
        _, created = issue_certificate_if_eligible(vol, event, actor=actor)
        if created:
            count += 1
    return count


def build_certificate_pdf_bytes(certificate: Certificate) -> bytes:
    """Render a professional purple-and-lavender PDF certificate with ReportLab."""
    buffer = BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(buffer, pagesize=(width, height))
    pdf.setTitle(f'Certificate - {certificate.event.title}')

    deep_purple = colors.HexColor('#21145C')
    vivid_purple = colors.HexColor('#6129D9')
    soft_lavender = colors.HexColor('#F5F1FF')
    light_border = colors.HexColor('#C4B5FD')
    pink_accent = colors.HexColor('#EC4899')
    muted_gray = colors.HexColor('#475569')

    # Soft lavender background sheet
    pdf.setFillColor(soft_lavender)
    pdf.rect(0, 0, width, height, fill=1, stroke=0)

    # White inner certificate card
    margin = 34
    pdf.setFillColor(colors.white)
    pdf.setStrokeColor(deep_purple)
    pdf.setLineWidth(4)
    pdf.roundRect(margin, margin, width - 2 * margin, height - 2 * margin, 16, fill=1, stroke=1)

    # Inner lavender decorative frame
    inner = margin + 12
    pdf.setStrokeColor(light_border)
    pdf.setLineWidth(1.5)
    pdf.roundRect(inner, inner, width - 2 * inner, height - 2 * inner, 12, fill=0, stroke=1)

    # Top header ribbon
    ribbon_h = 68
    pdf.setFillColor(deep_purple)
    pdf.roundRect(inner, height - inner - ribbon_h, width - 2 * inner, ribbon_h, 10, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont('Helvetica-Bold', 16)
    pdf.drawCentredString(width / 2, height - inner - 32, certificate.organization_name.upper())
    pdf.setFillColor(colors.HexColor('#DDD6FE'))
    pdf.setFont('Helvetica', 10)
    pdf.drawCentredString(width / 2, height - inner - 50, 'VolunteerConnect – Live Shift Planner')

    # Certificate Heading
    pdf.setFillColor(vivid_purple)
    pdf.setFont('Helvetica-Bold', 28)
    pdf.drawCentredString(width / 2, height - 165, 'CERTIFICATE OF APPRECIATION')

    # Accent divider
    pdf.setStrokeColor(pink_accent)
    pdf.setLineWidth(2.5)
    pdf.line(width / 2 - 110, height - 180, width / 2 + 110, height - 180)

    # Recipient presentation text
    pdf.setFillColor(muted_gray)
    pdf.setFont('Helvetica', 13)
    pdf.drawCentredString(width / 2, height - 216, 'This certificate is proudly presented to')

    volunteer_name = (
        certificate.volunteer.user.get_full_name().strip()
        or certificate.volunteer.user.username
    )
    pdf.setFillColor(deep_purple)
    pdf.setFont('Helvetica-Bold', 30)
    pdf.drawCentredString(width / 2, height - 256, volunteer_name)

    # Event & Contribution details
    pdf.setFillColor(muted_gray)
    pdf.setFont('Helvetica', 13)
    pdf.drawCentredString(
        width / 2,
        height - 294,
        'in recognition of dedicated volunteer service and active participation in',
    )

    pdf.setFillColor(vivid_purple)
    pdf.setFont('Helvetica-Bold', 20)
    pdf.drawCentredString(width / 2, height - 326, certificate.event.title)

    event = certificate.event
    if event.start_date == event.end_date:
        date_text = event.start_date.strftime('%B %d, %Y')
    else:
        date_text = f"{event.start_date.strftime('%b %d, %Y')} – {event.end_date.strftime('%b %d, %Y')}"

    pdf.setFillColor(muted_gray)
    pdf.setFont('Helvetica', 12)
    pdf.drawCentredString(
        width / 2,
        height - 356,
        f'Event Date: {date_text}   |   Location: {event.location}   |   Verified Hours: {certificate.hours_completed} hrs',
    )

    # Footer Signature & Verification Metadata
    footer_y = inner + 58
    organizer_name = (
        event.organizer.get_full_name().strip() or event.organizer.username
    )

    pdf.setStrokeColor(light_border)
    pdf.setLineWidth(1)
    pdf.line(inner + 55, footer_y + 18, inner + 245, footer_y + 18)
    pdf.line(width - inner - 245, footer_y + 18, width - inner - 55, footer_y + 18)

    pdf.setFillColor(deep_purple)
    pdf.setFont('Helvetica-Bold', 11)
    pdf.drawCentredString(inner + 150, footer_y + 2, organizer_name)
    pdf.drawCentredString(width - inner - 150, footer_y + 2, certificate.issued_at.strftime('%B %d, %Y'))

    pdf.setFillColor(muted_gray)
    pdf.setFont('Helvetica', 9.5)
    pdf.drawCentredString(inner + 150, footer_y - 12, 'Event Organizer')
    pdf.drawCentredString(width - inner - 150, footer_y - 12, 'Date Issued')

    pdf.setFont('Helvetica-Bold', 9.5)
    pdf.setFillColor(vivid_purple)
    pdf.drawCentredString(
        width / 2,
        footer_y - 14,
        f'Verification ID: {certificate.certificate_code}',
    )

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
