from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('register/', views.register, name='register'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profile/', views.profile_update, name='profile_update'),
    path('password-change/', views.password_change, name='password_change'),

    # Appointments
    path('appointments/', views.appointment_list, name='appointment_list'),
    path('appointments/create/', views.appointment_create, name='appointment_create'),
    path('appointments/<uuid:pk>/', views.appointment_detail, name='appointment_detail'),
    path('appointments/<uuid:pk>/edit/', views.appointment_edit, name='appointment_edit'),
    path('appointments/<uuid:pk>/cancel/', views.appointment_cancel, name='appointment_cancel'),
    path('appointments/<uuid:pk>/check-in/', views.appointment_check_in, name='appointment_check_in'),
    path('appointments/<uuid:pk>/complete/', views.appointment_complete, name='appointment_complete'),

    # Visit Summaries
    path('visit-summaries/', views.visit_summary_list, name='visit_summary_list'),
    path('visit-summaries/create/', views.visit_summary_create, name='visit_summary_create'),
    path('visit-summaries/<uuid:pk>/', views.visit_summary_detail, name='visit_summary_detail'),
    path('visit-summaries/<uuid:pk>/edit/', views.visit_summary_edit, name='visit_summary_edit'),
    path('visit-summaries/<uuid:pk>/release/', views.visit_summary_release, name='visit_summary_release'),

    # Prescriptions
    path('prescriptions/', views.prescription_list, name='prescription_list'),
    path('prescriptions/create/', views.prescription_create, name='prescription_create'),
    path('prescriptions/<uuid:pk>/', views.prescription_detail, name='prescription_detail'),
    path('prescriptions/<uuid:pk>/edit/', views.prescription_edit, name='prescription_edit'),
    path('prescriptions/<uuid:pk>/refill-request/', views.prescription_refill_request, name='prescription_refill_request'),
    path('prescriptions/<uuid:pk>/refill-decision/', views.prescription_refill_decision, name='prescription_refill_decision'),

    # Documents
    path('documents/', views.document_list, name='document_list'),
    path('documents/upload/', views.document_upload, name='document_upload'),
    path('documents/<uuid:pk>/', views.document_detail, name='document_detail'),
    path('documents/<uuid:pk>/download/', views.document_download, name='document_download'),
    path('documents/<uuid:pk>/verify/', views.document_verify, name='document_verify'),

    # Messages
    path('messages/', views.message_list, name='message_list'),
    path('messages/create/', views.message_create, name='message_create'),
    path('messages/<uuid:pk>/', views.message_detail, name='message_detail'),

    # Patients
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/create/', views.patient_create, name='patient_create'),
    path('patients/<uuid:pk>/', views.patient_detail, name='patient_detail'),
    path('patients/<uuid:pk>/edit/', views.patient_edit, name='patient_edit'),

    # Schedule Board
    path('schedule-board/', views.schedule_board, name='schedule_board'),

    # Provider Management (admin)
    path('providers/', views.provider_list, name='provider_list'),
    path('providers/create/', views.provider_create, name='provider_create'),
    path('providers/<uuid:pk>/', views.provider_detail, name='provider_detail'),
    path('providers/<uuid:pk>/edit/', views.provider_edit, name='provider_edit'),

    # User Management
    path('users/', views.user_management, name='user_management'),
    path('users/<uuid:pk>/toggle-active/', views.user_toggle_active, name='user_toggle_active'),

    # Audit Log
    path('audit-log/', views.audit_log_list, name='audit_log'),

    # Import / Export
    path('import/appointments/', views.import_appointments, name='import_appointments'),
    path('export/appointments/', views.export_appointments, name='export_appointments'),
    path('export/visit-summaries/', views.export_visit_summaries, name='export_visit_summaries'),

    # Notifications
    path('notifications/', views.notification_list, name='notification_list'),
    path('notifications/<uuid:pk>/mark-read/', views.notification_mark_read, name='notification_mark_read'),

    # API / Integration
    path('api/availability/', views.api_availability, name='api_availability'),
    path('webhooks/', views.webhook_settings, name='webhook_settings'),
]
