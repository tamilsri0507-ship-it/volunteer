from django.urls import path
from . import views

app_name = 'attendance'

urlpatterns = [
    path('my/', views.my_attendance_view, name='my_attendance'),
    path('manage/', views.manage_attendance_view, name='manage'),
    path('mark/<int:signup_id>/', views.mark_attendance_view, name='mark'),
    path('certificates/', views.certificates_list_view, name='certificates'),
    path('certificates/<int:pk>/download/', views.certificate_download_view, name='certificate_download'),
    path('reports/csv/', views.attendance_report_csv_view, name='report_csv'),
    path('reports/pdf/', views.attendance_report_pdf_view, name='report_pdf'),
]
