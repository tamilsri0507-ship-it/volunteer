import csv
from io import BytesIO, StringIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from attendance.models import Attendance
from shifts.models import Signup


def generate_attendance_csv() -> str:
    """Export attendance and hours summary across all registered signups as CSV."""
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Volunteer',
        'Username',
        'Event',
        'Zone',
        'Shift',
        'Date',
        'Approval Status',
        'Attendance Status',
        'Hours Logged',
        'Marked By',
        'Remarks',
    ])

    signups = (
        Signup.objects.filter(status=Signup.REGISTERED)
        .select_related(
            'volunteer__user',
            'shift',
            'shift__event',
            'shift__zone',
            'attendance',
            'attendance__marked_by',
        )
        .order_by('-shift__date', 'shift__title')
    )

    for signup in signups:
        att = getattr(signup, 'attendance', None)
        writer.writerow([
            str(signup.volunteer),
            signup.volunteer.user.username,
            signup.shift.event.title,
            signup.shift.zone.name,
            signup.shift.title,
            signup.shift.date.strftime('%Y-%m-%d'),
            signup.get_approval_status_display(),
            att.get_status_display() if att else 'Pending',
            str(att.hours_logged) if att else '0.00',
            att.marked_by.username if att and att.marked_by else '—',
            att.remarks if att else '',
        ])

    return output.getvalue()


def generate_summary_pdf_bytes(summary: dict) -> bytes:
    """Generate an executive platform summary PDF report for administrators."""
    buffer = BytesIO()
    width, height = A4
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle('VolunteerConnect Platform Report')

    deep_purple = colors.HexColor('#21145C')
    vivid_purple = colors.HexColor('#6129D9')
    muted = colors.HexColor('#475569')

    pdf.setFillColor(deep_purple)
    pdf.rect(0, height - 90, width, 90, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont('Helvetica-Bold', 20)
    pdf.drawString(40, height - 46, 'VolunteerConnect – Impact & Attendance Report')
    pdf.setFont('Helvetica', 10)
    pdf.drawString(40, height - 66, f"Generated: {summary['generated_at']}")

    y = height - 130
    pdf.setFillColor(vivid_purple)
    pdf.setFont('Helvetica-Bold', 14)
    pdf.drawString(40, y, 'Platform Summary Metrics')
    y -= 24

    metrics = [
        ('Total Volunteers', summary['total_volunteers']),
        ('Total Events', summary['total_events']),
        ('Total Shifts', summary['total_shifts']),
        ('Active Registrations', summary['active_registrations']),
        ('Total Verified Hours', f"{summary['total_hours']} hrs"),
        ('Certificates Issued', summary['certificates_count']),
    ]
    pdf.setFont('Helvetica', 11)
    for label, val in metrics:
        pdf.setFillColor(muted)
        pdf.drawString(50, y, f'{label}:')
        pdf.setFillColor(deep_purple)
        pdf.setFont('Helvetica-Bold', 11)
        pdf.drawString(230, y, str(val))
        pdf.setFont('Helvetica', 11)
        y -= 20

    y -= 16
    pdf.setFillColor(vivid_purple)
    pdf.setFont('Helvetica-Bold', 14)
    pdf.drawString(40, y, 'Recent Attendance Records')
    y -= 22

    records = (
        Attendance.objects.select_related('signup__volunteer__user', 'signup__shift', 'signup__shift__event')
        .order_by('-updated_at')[:15]
    )
    pdf.setFont('Helvetica', 9.5)
    for rec in records:
        if y < 60:
            pdf.showPage()
            y = height - 60
        line = (
            f"{rec.signup.shift.date:%Y-%m-%d} | {rec.signup.volunteer} | "
            f"{rec.signup.shift.title} ({rec.signup.shift.event.title}) | "
            f"{rec.get_status_display()} | {rec.hours_logged}h"
        )
        pdf.setFillColor(deep_purple)
        pdf.drawString(45, y, line[:95])
        y -= 16

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
