import csv
import json
from datetime import datetime, timedelta
from io import StringIO, BytesIO

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse, HttpResponseNotFound
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from audit.utils import log_action
from audit.models import AuditLog
from .models import (
    PatientProfile, Provider, AppointmentType, Appointment,
    VisitSummary, Prescription, Document, Message,
    ProviderSchedule, Notification, ProviderSchedule,
)
from .forms import (
    PatientRegistrationForm, PatientProfileForm, StaffPatientProfileForm,
    AppointmentForm, AppointmentStaffForm, VisitSummaryForm,
    PrescriptionForm, PrescriptionRefillForm, DocumentForm,
    DocumentVerifyForm, MessageForm, StaffMessageForm,
    ProviderForm, AppointmentTypeForm, ProviderScheduleForm,
    UserManageForm, ImportAppointmentsForm, DateRangeForm,
)

User = get_user_model()


def _patient_or_403(request, patient):
    if request.user.is_patient and getattr(request.user, 'patient_profile', None) != patient:
        return HttpResponseForbidden("You do not have access to this patient's records.")
    if request.user.is_clinician and patient not in request.user.provider_profile.assigned_patients.all():
        if not Appointment.objects.filter(patient=patient, provider=request.user.provider_profile).exists():
            return HttpResponseForbidden("You are not assigned to this patient.")
    return None


def _provider_or_403(request, provider):
    if request.user.is_clinician and request.user.provider_profile != provider:
        return HttpResponseForbidden("You do not have access to this provider's records.")
    return None


def home(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'portal/home.html')


def user_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_active:
            login(request, user)
            log_action(request, 'login', description=f'User {user.username} logged in')
            return redirect('dashboard')
        else:
            messages.error(request, 'Invalid username or password.')
    return render(request, 'portal/login.html')


def user_logout(request):
    if request.user.is_authenticated:
        log_action(request, 'logout', description=f'User {request.user.username} logged out')
    logout(request)
    return redirect('home')


def register(request):
    if request.method == 'POST':
        form = PatientRegistrationForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            user = User.objects.create_user(
                username=cd['username'],
                email=cd['email'],
                password=cd['password'],
                first_name=cd['first_name'],
                last_name=cd['last_name'],
                role='patient',
                phone=cd.get('phone_secondary', ''),
            )
            PatientProfile.objects.create(
                user=user,
                date_of_birth=cd['date_of_birth'],
                phone_secondary=cd['phone_secondary'],
                address=cd['address'],
                emergency_contact_name=cd['emergency_contact_name'],
                emergency_contact_phone=cd['emergency_contact_phone'],
                insurance_provider=cd['insurance_provider'],
                insurance_policy_number=cd['insurance_policy_number'],
                blood_type=cd['blood_type'],
                allergies=cd['allergies'],
                medical_notes=cd['medical_notes'],
            )
            login(request, user)
            log_action(request, 'create', 'PatientProfile', user.patient_profile.id,
                       f'Patient registered: {user.username}')
            messages.success(request, 'Registration successful. Welcome!')
            return redirect('dashboard')
    else:
        form = PatientRegistrationForm()
    return render(request, 'portal/register.html', {'form': form})


@login_required
def dashboard(request):
    if request.user.is_patient:
        return _patient_dashboard(request)
    elif request.user.is_clinician:
        return _clinician_dashboard(request)
    elif request.user.is_front_desk:
        return _front_desk_dashboard(request)
    elif request.user.is_clinic_admin:
        return _admin_dashboard(request)
    return redirect('home')


def _patient_dashboard(request):
    patient = request.user.patient_profile
    upcoming = Appointment.objects.filter(
        patient=patient, scheduled_at__gte=timezone.now()
    ).exclude(status='cancelled').order_by('scheduled_at')[:5]
    unread_msgs = Message.objects.filter(
        patient=patient, is_internal_note=False, read_at__isnull=True
    ).exclude(sender=request.user)[:5]
    recent_docs = Document.objects.filter(patient=patient).order_by('-created_at')[:5]
    active_rx = Prescription.objects.filter(patient=patient, status='active').order_by('-prescribed_date')[:5]
    released_summaries = VisitSummary.objects.filter(
        patient=patient, status='released'
    ).order_by('-released_at')[:5]

    context = {
        'upcoming_appointments': upcoming,
        'unread_messages': unread_msgs,
        'recent_documents': recent_docs,
        'active_prescriptions': active_rx,
        'released_summaries': released_summaries,
    }
    return render(request, 'portal/dashboard_patient.html', context)


def _clinician_dashboard(request):
    provider = request.user.provider_profile
    today = timezone.now().date()
    today_appointments = Appointment.objects.filter(
        provider=provider,
        scheduled_at__date=today,
    ).exclude(status='cancelled').order_by('scheduled_at')
    pending_refills = Prescription.objects.filter(
        provider=provider, refill_status='requested'
    ).order_by('-refill_requested_at')
    unread_msgs = Message.objects.filter(
        is_internal_note=False, read_at__isnull=True
    ).exclude(sender=request.user).order_by('-created_at')[:10]

    context = {
        'today_appointments': today_appointments,
        'pending_refills': pending_refills,
        'unread_messages': unread_msgs,
    }
    return render(request, 'portal/dashboard_clinician.html', context)


def _front_desk_dashboard(request):
    today = timezone.now().date()
    today_appointments = Appointment.objects.filter(
        scheduled_at__date=today,
    ).exclude(status='cancelled').order_by('scheduled_at')
    requested = Appointment.objects.filter(status='requested').order_by('scheduled_at')
    pending_docs = Document.objects.filter(status='submitted').order_by('-created_at')[:10]

    context = {
        'today_appointments': today_appointments,
        'requested_appointments': requested,
        'pending_documents': pending_docs,
    }
    return render(request, 'portal/dashboard_front_desk.html', context)


def _admin_dashboard(request):
    stats = {
        'patient_count': PatientProfile.objects.count(),
        'provider_count': Provider.objects.count(),
        'appointment_count': Appointment.objects.count(),
        'prescription_count': Prescription.objects.count(),
    }
    recent_users = User.objects.order_by('-created_at')[:10]
    context = {
        'stats': stats,
        'recent_users': recent_users,
    }
    return render(request, 'portal/dashboard_admin.html', context)


# Appointments
@login_required
def appointment_list(request):
    if request.user.is_patient:
        qs = Appointment.objects.filter(patient=request.user.patient_profile)
    elif request.user.is_clinician:
        qs = Appointment.objects.filter(provider=request.user.provider_profile)
    else:
        qs = Appointment.objects.all()

    status = request.GET.get('status')
    if status:
        qs = qs.filter(status=status)
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    if date_from:
        qs = qs.filter(scheduled_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(scheduled_at__date__lte=date_to)
    provider_filter = request.GET.get('provider')
    if provider_filter:
        qs = qs.filter(provider_id=provider_filter)

    paginator = Paginator(qs.order_by('-scheduled_at'), 20)
    page = request.GET.get('page')
    appointments = paginator.get_page(page)
    context = {
        'appointments': appointments,
        'statuses': Appointment.STATUS_CHOICES,
        'providers': Provider.objects.filter(is_active=True),
    }
    return render(request, 'portal/appointment_list.html', context)


@login_required
def appointment_detail(request, pk):
    appt = get_object_or_404(Appointment, pk=pk)
    if request.user.is_patient and appt.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.user.is_clinician and appt.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    log_action(request, 'view', 'Appointment', appt.id, f'Viewed appointment {appt.id}')
    return render(request, 'portal/appointment_detail.html', {'appointment': appt})


@login_required
def appointment_create(request):
    is_patient = request.user.is_patient
    if is_patient:
        patient = request.user.patient_profile
        if request.method == 'POST':
            form = AppointmentForm(request.POST, patient=patient)
            if form.is_valid():
                appt = form.save(commit=False)
                appt.patient = patient
                appt.status = 'requested'
                appt.save()
                log_action(request, 'create', 'Appointment', appt.id,
                           f'Patient requested appointment {appt.id}')
                messages.success(request, 'Appointment requested.')
                return redirect('appointment_detail', pk=appt.pk)
        else:
            form = AppointmentForm(patient=patient)
        return render(request, 'portal/appointment_form.html', {'form': form, 'is_patient': True})
    else:
        if request.method == 'POST':
            form = AppointmentStaffForm(request.POST)
            if form.is_valid():
                appt = form.save()
                log_action(request, 'create', 'Appointment', appt.id,
                           f'Staff created appointment {appt.id}')
                messages.success(request, 'Appointment scheduled.')
                return redirect('appointment_detail', pk=appt.pk)
        else:
            form = AppointmentStaffForm()
        return render(request, 'portal/appointment_form.html', {'form': form, 'is_patient': False})


@login_required
def appointment_edit(request, pk):
    appt = get_object_or_404(Appointment, pk=pk)
    if request.user.is_patient and appt.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.user.is_clinician and appt.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    if request.user.is_patient and appt.status not in ('requested', 'scheduled'):
        messages.error(request, 'Cannot modify this appointment.')
        return redirect('appointment_detail', pk=pk)

    if request.method == 'POST':
        if request.user.is_patient:
            form = AppointmentForm(request.POST, instance=appt, patient=appt.patient)
        else:
            form = AppointmentStaffForm(request.POST, instance=appt)
        if form.is_valid():
            appt = form.save()
            log_action(request, 'update', 'Appointment', appt.id,
                       f'Updated appointment {appt.id}')
            messages.success(request, 'Appointment updated.')
            return redirect('appointment_detail', pk=appt.pk)
    else:
        if request.user.is_patient:
            form = AppointmentForm(instance=appt, patient=appt.patient)
        else:
            form = AppointmentStaffForm(instance=appt)
    return render(request, 'portal/appointment_form.html', {'form': form, 'appointment': appt})


@login_required
def appointment_cancel(request, pk):
    appt = get_object_or_404(Appointment, pk=pk)
    if request.user.is_patient and appt.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        appt.status = 'cancelled'
        appt.save()
        log_action(request, 'status_change', 'Appointment', appt.id,
                   f'Cancelled appointment {appt.id}')
        messages.success(request, 'Appointment cancelled.')
    return redirect('appointment_list')


@login_required
def appointment_check_in(request, pk):
    if not request.user.is_staff_role:
        return HttpResponseForbidden()
    appt = get_object_or_404(Appointment, pk=pk)
    if request.method == 'POST':
        appt.status = 'checked_in'
        appt.check_in_at = timezone.now()
        appt.save()
        log_action(request, 'status_change', 'Appointment', appt.id,
                   f'Checked in appointment {appt.id}')
        messages.success(request, 'Patient checked in.')
    return redirect('appointment_detail', pk=pk)


@login_required
def appointment_complete(request, pk):
    if not request.user.is_clinician and not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    appt = get_object_or_404(Appointment, pk=pk)
    if request.user.is_clinician and appt.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        appt.status = 'completed'
        appt.save()
        log_action(request, 'status_change', 'Appointment', appt.id,
                   f'Completed appointment {appt.id}')
        messages.success(request, 'Appointment marked completed.')
    return redirect('appointment_detail', pk=pk)


# Visit Summaries
@login_required
def visit_summary_list(request):
    if request.user.is_patient:
        qs = VisitSummary.objects.filter(patient=request.user.patient_profile, status='released')
    elif request.user.is_clinician:
        qs = VisitSummary.objects.filter(provider=request.user.provider_profile)
    else:
        qs = VisitSummary.objects.all()
    paginator = Paginator(qs.order_by('-created_at'), 20)
    page = request.GET.get('page')
    summaries = paginator.get_page(page)
    return render(request, 'portal/visit_summary_list.html', {'summaries': summaries})


@login_required
def visit_summary_detail(request, pk):
    summary = get_object_or_404(VisitSummary, pk=pk)
    if request.user.is_patient:
        if summary.status != 'released' or summary.patient != request.user.patient_profile:
            return HttpResponseForbidden()
    elif request.user.is_clinician and summary.provider != request.user.provider_profile:
        forbidden = _patient_or_403(request, summary.patient)
        if forbidden:
            return forbidden
    log_action(request, 'view', 'VisitSummary', summary.id,
               f'Viewed visit summary {summary.id}')
    return render(request, 'portal/visit_summary_detail.html', {'summary': summary})


@login_required
def visit_summary_create(request):
    if not request.user.is_clinician and not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = VisitSummaryForm(request.POST)
        appointment_id = request.POST.get('appointment')
        appointment = get_object_or_404(Appointment, pk=appointment_id)
        if request.user.is_clinician and appointment.provider != request.user.provider_profile:
            return HttpResponseForbidden()
        if form.is_valid():
            summary = form.save(commit=False)
            summary.appointment = appointment
            summary.patient = appointment.patient
            summary.provider = appointment.provider
            summary.save()
            log_action(request, 'create', 'VisitSummary', summary.id,
                       f'Created visit summary for appointment {appointment.id}')
            messages.success(request, 'Visit summary created.')
            return redirect('visit_summary_detail', pk=summary.pk)
    else:
        form = VisitSummaryForm()
    if request.user.is_clinician:
        appts = Appointment.objects.filter(
            provider=request.user.provider_profile, status='completed'
        ).exclude(visit_summary__isnull=False)
    else:
        appts = Appointment.objects.filter(status='completed').exclude(visit_summary__isnull=False)
    return render(request, 'portal/visit_summary_form.html', {'form': form, 'appointments': appts})


@login_required
def visit_summary_edit(request, pk):
    if not request.user.is_clinician and not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    summary = get_object_or_404(VisitSummary, pk=pk)
    if request.user.is_clinician and summary.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = VisitSummaryForm(request.POST, instance=summary)
        if form.is_valid():
            summary = form.save()
            log_action(request, 'update', 'VisitSummary', summary.id,
                       f'Updated visit summary {summary.id}')
            messages.success(request, 'Visit summary updated.')
            return redirect('visit_summary_detail', pk=summary.pk)
    else:
        form = VisitSummaryForm(instance=summary)
    return render(request, 'portal/visit_summary_form.html', {'form': form, 'summary': summary})


@login_required
def visit_summary_release(request, pk):
    if not request.user.is_clinician and not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    summary = get_object_or_404(VisitSummary, pk=pk)
    if request.user.is_clinician and summary.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        summary.status = 'released'
        summary.released_at = timezone.now()
        summary.save()
        log_action(request, 'status_change', 'VisitSummary', summary.id,
                   f'Released visit summary {summary.id}')
        Notification.objects.create(
            user=summary.patient.user,
            title='New Visit Summary Available',
            message=f'Your visit summary from {summary.appointment.scheduled_at.date()} has been released.',
            link=reverse('visit_summary_detail', kwargs={'pk': summary.pk}),
        )
        messages.success(request, 'Visit summary released to patient.')
    return redirect('visit_summary_detail', pk=pk)


# Prescriptions
@login_required
def prescription_list(request):
    if request.user.is_patient:
        qs = Prescription.objects.filter(patient=request.user.patient_profile)
    elif request.user.is_clinician:
        qs = Prescription.objects.filter(provider=request.user.provider_profile)
    else:
        qs = Prescription.objects.all()

    status = request.GET.get('status')
    refill_status = request.GET.get('refill_status')
    if status:
        qs = qs.filter(status=status)
    if refill_status:
        qs = qs.filter(refill_status=refill_status)

    paginator = Paginator(qs.order_by('-prescribed_date'), 20)
    page = request.GET.get('page')
    prescriptions = paginator.get_page(page)
    context = {
        'prescriptions': prescriptions,
        'statuses': Prescription.STATUS_CHOICES,
        'refill_statuses': Prescription.REFILL_STATUS_CHOICES,
    }
    return render(request, 'portal/prescription_list.html', context)


@login_required
def prescription_detail(request, pk):
    rx = get_object_or_404(Prescription, pk=pk)
    if request.user.is_patient and rx.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.user.is_clinician and rx.provider != request.user.provider_profile:
        forbidden = _patient_or_403(request, rx.patient)
        if forbidden:
            return forbidden
    log_action(request, 'view', 'Prescription', rx.id, f'Viewed prescription {rx.id}')
    return render(request, 'portal/prescription_detail.html', {'prescription': rx})


@login_required
def prescription_create(request):
    if not request.user.is_clinician and not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = PrescriptionForm(request.POST)
        if form.is_valid():
            rx = form.save(commit=False)
            if request.user.is_clinician:
                rx.provider = request.user.provider_profile
            rx.save()
            log_action(request, 'create', 'Prescription', rx.id,
                       f'Created prescription {rx.id}')
            messages.success(request, 'Prescription created.')
            return redirect('prescription_detail', pk=rx.pk)
    else:
        form = PrescriptionForm()
    return render(request, 'portal/prescription_form.html', {'form': form})


@login_required
def prescription_edit(request, pk):
    rx = get_object_or_404(Prescription, pk=pk)
    if request.user.is_clinician and rx.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = PrescriptionForm(request.POST, instance=rx)
        if form.is_valid():
            rx = form.save()
            log_action(request, 'update', 'Prescription', rx.id,
                       f'Updated prescription {rx.id}')
            messages.success(request, 'Prescription updated.')
            return redirect('prescription_detail', pk=rx.pk)
    else:
        form = PrescriptionForm(instance=rx)
    return render(request, 'portal/prescription_form.html', {'form': rx, 'prescription': rx})


@login_required
def prescription_refill_request(request, pk):
    rx = get_object_or_404(Prescription, pk=pk)
    if not request.user.is_patient or rx.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        if rx.refill_status not in ('none', 'denied', 'cancelled'):
            messages.error(request, 'A refill request is already pending.')
        else:
            rx.refill_status = 'requested'
            rx.refill_requested_at = timezone.now()
            rx.save()
            log_action(request, 'refill_request', 'Prescription', rx.id,
                       f'Refill requested for prescription {rx.id}')
            Notification.objects.create(
                user=rx.provider.user,
                title='Refill Request',
                message=f'{rx.patient} requested a refill for {rx.medication_name}.',
                link=reverse('prescription_detail', kwargs={'pk': rx.pk}),
            )
            messages.success(request, 'Refill request submitted.')
    return redirect('prescription_detail', pk=pk)


@login_required
def prescription_refill_decision(request, pk):
    rx = get_object_or_404(Prescription, pk=pk)
    if not request.user.is_clinician and not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    if request.user.is_clinician and rx.provider != request.user.provider_profile:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = PrescriptionRefillForm(request.POST, instance=rx)
        if form.is_valid():
            rx = form.save()
            log_action(request, 'refill_decision', 'Prescription', rx.id,
                       f'Refill decision: {rx.refill_status} for prescription {rx.id}')
            Notification.objects.create(
                user=rx.patient.user,
                title='Refill Update',
                message=f'Your refill request for {rx.medication_name} is now {rx.get_refill_status_display()}.',
                link=reverse('prescription_detail', kwargs={'pk': rx.pk}),
            )
            messages.success(request, 'Refill decision saved.')
            return redirect('prescription_detail', pk=pk)
    else:
        form = PrescriptionRefillForm(instance=rx)
    return render(request, 'portal/prescription_refill_form.html', {'form': form, 'prescription': rx})


# Documents
@login_required
def document_list(request):
    if request.user.is_patient:
        qs = Document.objects.filter(patient=request.user.patient_profile)
    elif request.user.is_clinician:
        assigned = request.user.provider_profile.assigned_patients.all()
        qs = Document.objects.filter(patient__in=assigned)
    else:
        qs = Document.objects.all()

    category = request.GET.get('category')
    status = request.GET.get('status')
    if category:
        qs = qs.filter(category=category)
    if status:
        qs = qs.filter(status=status)

    paginator = Paginator(qs.order_by('-created_at'), 20)
    page = request.GET.get('page')
    documents = paginator.get_page(page)
    context = {
        'documents': documents,
        'categories': Document.CATEGORY_CHOICES,
        'statuses': Document.STATUS_CHOICES,
    }
    return render(request, 'portal/document_list.html', context)


@login_required
def document_detail(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    if request.user.is_patient and doc.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.user.is_clinician and doc.patient not in request.user.provider_profile.assigned_patients.all():
        if not Appointment.objects.filter(patient=doc.patient, provider=request.user.provider_profile).exists():
            return HttpResponseForbidden()
    log_action(request, 'view', 'Document', doc.id, f'Viewed document {doc.id}')
    return render(request, 'portal/document_detail.html', {'document': doc})


@login_required
def document_upload(request):
    if request.user.is_patient:
        patient = request.user.patient_profile
    elif request.user.is_staff_role:
        patient_id = request.GET.get('patient')
        patient = get_object_or_404(PatientProfile, pk=patient_id) if patient_id else None
    else:
        return HttpResponseForbidden()

    if request.method == 'POST':
        form = DocumentForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            if request.user.is_patient:
                doc.patient = patient
            else:
                doc.patient = get_object_or_404(PatientProfile, pk=request.POST.get('patient_id'))
            doc.uploaded_by = request.user
            doc.save()
            log_action(request, 'create', 'Document', doc.id,
                       f'Uploaded document {doc.id}')
            messages.success(request, 'Document uploaded.')
            return redirect('document_detail', pk=doc.pk)
    else:
        form = DocumentForm()
    return render(request, 'portal/document_form.html', {
        'form': form, 'patient': patient,
        'patients': PatientProfile.objects.select_related('user') if request.user.is_staff_role else None,
    })


@login_required
def document_download(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    if request.user.is_patient and doc.patient != request.user.patient_profile:
        return HttpResponseForbidden()
    if request.user.is_clinician:
        if doc.patient not in request.user.provider_profile.assigned_patients.all():
            if not Appointment.objects.filter(patient=doc.patient, provider=request.user.provider_profile).exists():
                return HttpResponseForbidden()
    log_action(request, 'download', 'Document', doc.id,
               f'Downloaded document {doc.id}')
    response = HttpResponse(doc.file, content_type='application/octet-stream')
    response['Content-Disposition'] = f'attachment; filename="{doc.file.name.split("/")[-1]}"'
    return response


@login_required
def document_verify(request, pk):
    if not request.user.is_staff_role:
        return HttpResponseForbidden()
    doc = get_object_or_404(Document, pk=pk)
    if request.method == 'POST':
        form = DocumentVerifyForm(request.POST, instance=doc)
        if form.is_valid():
            doc = form.save(commit=False)
            if doc.status == 'verified':
                doc.verified_by = request.user
                doc.verified_at = timezone.now()
            doc.save()
            log_action(request, 'status_change', 'Document', doc.id,
                       f'Document {doc.id} status changed to {doc.status}')
            messages.success(request, 'Document status updated.')
            return redirect('document_detail', pk=pk)
    else:
        form = DocumentVerifyForm(instance=doc)
    return render(request, 'portal/document_verify_form.html', {'form': form, 'document': doc})


# Messages
@login_required
def message_list(request):
    if request.user.is_patient:
        qs = Message.objects.filter(
            patient=request.user.patient_profile, is_internal_note=False
        )
    elif request.user.is_staff_role:
        qs = Message.objects.filter(is_internal_note=False)
        patient_id = request.GET.get('patient')
        if patient_id:
            qs = qs.filter(patient_id=patient_id)
    else:
        qs = Message.objects.none()

    paginator = Paginator(qs.order_by('-created_at'), 20)
    page = request.GET.get('page')
    message_list = paginator.get_page(page)
    return render(request, 'portal/message_list.html', {
        'messages_list': message_list,
        'patients': PatientProfile.objects.select_related('user') if request.user.is_staff_role else None,
    })


@login_required
def message_detail(request, pk):
    msg = get_object_or_404(Message, pk=pk)
    if request.user.is_patient:
        if msg.patient != request.user.patient_profile or msg.is_internal_note:
            return HttpResponseForbidden()
    if request.user.is_clinician:
        if msg.patient not in request.user.provider_profile.assigned_patients.all():
            if not Appointment.objects.filter(patient=msg.patient, provider=request.user.provider_profile).exists():
                return HttpResponseForbidden()
    if request.user != msg.sender and not msg.read_at:
        if request.user.is_patient or (request.user.is_staff_role and not msg.is_internal_note):
            msg.read_at = timezone.now()
            msg.save(update_fields=['read_at'])
    log_action(request, 'view', 'Message', msg.id, f'Viewed message {msg.id}')
    return render(request, 'portal/message_detail.html', {'message': msg})


@login_required
def message_create(request):
    patient_id = request.GET.get('patient')
    if request.user.is_patient:
        patient = request.user.patient_profile
    elif request.user.is_staff_role and patient_id:
        patient = get_object_or_404(PatientProfile, pk=patient_id)
    else:
        return HttpResponseForbidden()

    if request.method == 'POST':
        if request.user.is_staff_role:
            form = StaffMessageForm(request.POST)
        else:
            form = MessageForm(request.POST)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.patient = patient
            msg.sender = request.user
            msg.save()
            log_action(request, 'message_sent', 'Message', msg.id,
                       f'Sent message {msg.id}')
            Notification.objects.create(
                user=patient.user if request.user.is_staff_role else (
                    patient.assigned_providers.first().user if patient.assigned_providers.exists() else None
                ),
                title='New Message',
                message=f'New message from {request.user.get_full_name() or request.user.username}: {msg.subject}',
                link=reverse('message_detail', kwargs={'pk': msg.pk}),
            )
            messages.success(request, 'Message sent.')
            return redirect('message_detail', pk=msg.pk)
    else:
        form = StaffMessageForm() if request.user.is_staff_role else MessageForm()
    return render(request, 'portal/message_form.html', {
        'form': form, 'patient': patient,
    })


# Patient Charts
@login_required
def patient_list(request):
    if not request.user.is_staff_role:
        return HttpResponseForbidden()
    qs = PatientProfile.objects.select_related('user').annotate(
        appt_count=Count('appointments')
    )
    search = request.GET.get('search')
    if search:
        qs = qs.filter(
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__email__icontains=search) |
            Q(insurance_policy_number__icontains=search)
        )
    paginator = Paginator(qs.order_by('user__last_name'), 20)
    page = request.GET.get('page')
    patients = paginator.get_page(page)
    return render(request, 'portal/patient_list.html', {'patients': patients})


@login_required
def patient_detail(request, pk):
    if not request.user.is_staff_role:
        return HttpResponseForbidden()
    patient = get_object_or_404(PatientProfile, pk=pk)
    forbidden = _patient_or_403(request, patient)
    if forbidden:
        return forbidden
    log_action(request, 'view', 'PatientProfile', patient.id,
               f'Viewed patient chart {patient.id}')
    context = {
        'patient': patient,
        'appointments': patient.appointments.order_by('-scheduled_at')[:10],
        'summaries': patient.visit_summaries.order_by('-created_at')[:10],
        'prescriptions': patient.prescriptions.order_by('-prescribed_date')[:10],
        'documents': patient.documents.order_by('-created_at')[:10],
        'messages': patient.messages.filter(is_internal_note=False).order_by('-created_at')[:10],
    }
    return render(request, 'portal/patient_detail.html', context)


@login_required
def patient_create(request):
    if not request.user.is_clinic_admin and not request.user.is_front_desk:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = StaffPatientProfileForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            user = User.objects.create_user(
                username=cd['email'],
                email=cd['email'],
                password=User.objects.make_random_password(),
                first_name=cd['first_name'],
                last_name=cd['last_name'],
                role='patient',
                phone=cd.get('phone', ''),
            )
            profile = form.save(commit=False)
            profile.user = user
            profile.save()
            form.save_m2m()
            log_action(request, 'create', 'PatientProfile', profile.id,
                       f'Created patient profile {profile.id}')
            messages.success(request, 'Patient created.')
            return redirect('patient_detail', pk=profile.pk)
    else:
        form = StaffPatientProfileForm()
    return render(request, 'portal/patient_form.html', {'form': form})


@login_required
def patient_edit(request, pk):
    if not request.user.is_clinic_admin and not request.user.is_front_desk:
        return HttpResponseForbidden()
    patient = get_object_or_404(PatientProfile, pk=pk)
    if request.method == 'POST':
        form = StaffPatientProfileForm(request.POST, instance=patient)
        if form.is_valid():
            profile = form.save()
            user = profile.user
            user.first_name = form.cleaned_data['first_name']
            user.last_name = form.cleaned_data['last_name']
            user.email = form.cleaned_data['email']
            user.phone = form.cleaned_data.get('phone', '')
            user.save()
            log_action(request, 'update', 'PatientProfile', profile.id,
                       f'Updated patient profile {profile.id}')
            messages.success(request, 'Patient updated.')
            return redirect('patient_detail', pk=pk)
    else:
        form = StaffPatientProfileForm(instance=patient)
    return render(request, 'portal/patient_form.html', {'form': form, 'patient': patient})


# Admin / Provider Management
@login_required
def provider_list(request):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    providers = Provider.objects.select_related('user').order_by('user__last_name')
    return render(request, 'portal/provider_list.html', {'providers': providers})


@login_required
def provider_detail(request, pk):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    provider = get_object_or_404(Provider, pk=pk)
    return render(request, 'portal/provider_detail.html', {'provider': provider})


@login_required
def provider_create(request):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = ProviderForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            user = User.objects.create_user(
                username=cd['username'],
                email=cd['email'],
                password=User.objects.make_random_password(),
                first_name=cd['first_name'],
                last_name=cd['last_name'],
                role='clinician',
            )
            provider = form.save(commit=False)
            provider.user = user
            provider.save()
            log_action(request, 'create', 'Provider', provider.id,
                       f'Created provider {provider.id}')
            messages.success(request, 'Provider created.')
            return redirect('provider_detail', pk=provider.pk)
    else:
        form = ProviderForm()
    return render(request, 'portal/provider_form.html', {'form': form})


@login_required
def provider_edit(request, pk):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    provider = get_object_or_404(Provider, pk=pk)
    if request.method == 'POST':
        form = ProviderForm(request.POST, instance=provider)
        if form.is_valid():
            provider = form.save()
            user = provider.user
            user.first_name = form.cleaned_data['first_name']
            user.last_name = form.cleaned_data['last_name']
            user.email = form.cleaned_data['email']
            user.save()
            log_action(request, 'update', 'Provider', provider.id,
                       f'Updated provider {provider.id}')
            messages.success(request, 'Provider updated.')
            return redirect('provider_detail', pk=pk)
    else:
        form = ProviderForm(instance=provider)
    return render(request, 'portal/provider_form.html', {'form': form, 'provider': provider})


@login_required
def schedule_board(request):
    if not request.user.is_staff_role:
        return HttpResponseForbidden()
    date_str = request.GET.get('date')
    if date_str:
        date = datetime.strptime(date_str, '%Y-%m-%d').date()
    else:
        date = timezone.now().date()
    appts = Appointment.objects.filter(scheduled_at__date=date).exclude(status='cancelled').order_by('scheduled_at')
    providers = Provider.objects.filter(is_active=True)
    return render(request, 'portal/schedule_board.html', {
        'date': date, 'appointments': appts, 'providers': providers,
        'prev_date': date - timedelta(days=1), 'next_date': date + timedelta(days=1),
    })


@login_required
def user_management(request):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    qs = User.objects.order_by('-created_at')
    search = request.GET.get('search')
    role = request.GET.get('role')
    if search:
        qs = qs.filter(
            Q(username__icontains=search) |
            Q(email__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search)
        )
    if role:
        qs = qs.filter(role=role)
    paginator = Paginator(qs, 20)
    page = request.GET.get('page')
    users = paginator.get_page(page)
    return render(request, 'portal/user_management.html', {
        'users': users, 'roles': User.ROLE_CHOICES,
    })


@login_required
def user_toggle_active(request, pk):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, 'Cannot disable your own account.')
        return redirect('user_management')
    user.is_active = not user.is_active
    user.save()
    log_action(request, 'update', 'User', user.id,
               f'User {user.username} active set to {user.is_active}')
    messages.success(request, f'User {user.username} {"enabled" if user.is_active else "disabled"}.')
    return redirect('user_management')


@login_required
def audit_log_list(request):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    qs = AuditLog.objects.all()
    action = request.GET.get('action')
    user_id = request.GET.get('user')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    if action:
        qs = qs.filter(action=action)
    if user_id:
        qs = qs.filter(user_id=user_id)
    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)

    paginator = Paginator(qs.order_by('-created_at'), 50)
    page = request.GET.get('page')
    logs = paginator.get_page(page)
    return render(request, 'portal/audit_log.html', {
        'logs': logs,
        'actions': AuditLog.ACTION_CHOICES,
        'users': User.objects.filter(is_staff=True).order_by('username'),
    })


# Imports / Exports
@login_required
def import_appointments(request):
    if not request.user.is_clinic_admin and not request.user.is_front_desk:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = ImportAppointmentsForm(request.POST, request.FILES)
        if form.is_valid():
            csv_file = request.FILES['csv_file']
            decoded = csv_file.read().decode('utf-8')
            reader = csv.DictReader(StringIO(decoded))
            count = 0
            for row in reader:
                try:
                    patient = PatientProfile.objects.get(user__email=row['patient_email'])
                    provider = Provider.objects.get(user__email=row['provider_email'])
                    appt_type = None
                    if row.get('appointment_type'):
                        appt_type, _ = AppointmentType.objects.get_or_create(
                            name=row['appointment_type'],
                            defaults={'duration_minutes': int(row.get('duration', 30))}
                        )
                    Appointment.objects.create(
                        patient=patient,
                        provider=provider,
                        appointment_type=appt_type,
                        scheduled_at=datetime.strptime(row['scheduled_at'], '%Y-%m-%d %H:%M'),
                        duration_minutes=int(row.get('duration', 30)),
                        reason=row.get('reason', 'Imported appointment'),
                        status=row.get('status', 'scheduled'),
                    )
                    count += 1
                except Exception as e:
                    messages.error(request, f'Row error: {e}')
            log_action(request, 'import', 'Appointment', '',
                       f'Imported {count} appointments from CSV')
            messages.success(request, f'Imported {count} appointments.')
            return redirect('appointment_list')
    else:
        form = ImportAppointmentsForm()
    return render(request, 'portal/import_appointments.html', {'form': form})


@login_required
def export_appointments(request):
    if not request.user.is_clinic_admin and not request.user.is_front_desk:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = DateRangeForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            qs = Appointment.objects.filter(
                scheduled_at__date__gte=cd['start_date'],
                scheduled_at__date__lte=cd['end_date'],
            )
            if cd.get('provider'):
                qs = qs.filter(provider=cd['provider'])
            output = StringIO()
            writer = csv.writer(output)
            writer.writerow(['ID', 'Patient', 'Provider', 'Type', 'Date', 'Duration', 'Status', 'Reason'])
            for a in qs:
                writer.writerow([
                    a.id, a.patient, a.provider,
                    a.appointment_type.name if a.appointment_type else '',
                    a.scheduled_at.strftime('%Y-%m-%d %H:%M'),
                    a.duration_minutes, a.status, a.reason,
                ])
            log_action(request, 'export', 'Appointment', '',
                       f'Exported appointments CSV ({cd["start_date"]} to {cd["end_date"]})')
            response = HttpResponse(output.getvalue(), content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="appointments.csv"'
            return response
    else:
        form = DateRangeForm()
    return render(request, 'portal/export_appointments.html', {'form': form})


@login_required
def export_visit_summaries(request):
    if not request.user.is_clinic_admin and not request.user.is_clinician:
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = DateRangeForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            qs = VisitSummary.objects.filter(
                created_at__date__gte=cd['start_date'],
                created_at__date__lte=cd['end_date'],
            )
            if request.user.is_clinician:
                qs = qs.filter(provider=request.user.provider_profile)
            data = []
            for s in qs:
                data.append({
                    'id': str(s.id),
                    'patient': str(s.patient),
                    'provider': str(s.provider),
                    'appointment_date': s.appointment.scheduled_at.strftime('%Y-%m-%d'),
                    'diagnosis': s.diagnosis,
                    'care_instructions': s.care_instructions,
                    'status': s.status,
                    'released_at': s.released_at.strftime('%Y-%m-%d') if s.released_at else None,
                })
            log_action(request, 'export', 'VisitSummary', '',
                       f'Exported visit summaries JSON ({cd["start_date"]} to {cd["end_date"]})')
            response = JsonResponse({'summaries': data}, json_dumps_params={'indent': 2})
            response['Content-Disposition'] = 'attachment; filename="visit_summaries.json"'
            return response
    else:
        form = DateRangeForm()
    return render(request, 'portal/export_visit_summaries.html', {'form': form})


# Notifications
@login_required
def notification_list(request):
    qs = request.user.notifications.all()
    paginator = Paginator(qs.order_by('-created_at'), 20)
    page = request.GET.get('page')
    notifications = paginator.get_page(page)
    return render(request, 'portal/notification_list.html', {'notifications': notifications})


@login_required
def notification_mark_read(request, pk):
    notif = get_object_or_404(Notification, pk=pk, user=request.user)
    notif.is_read = True
    notif.save()
    if notif.link:
        return redirect(notif.link)
    return redirect('notification_list')


# API / Integration
@login_required
def api_availability(request):
    provider_id = request.GET.get('provider')
    date_str = request.GET.get('date')
    if not provider_id or not date_str:
        return JsonResponse({'error': 'provider and date required'}, status=400)
    try:
        date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD.'}, status=400)
    provider = get_object_or_404(Provider, pk=provider_id)
    day_of_week = date.weekday()
    schedules = ProviderSchedule.objects.filter(provider=provider, day_of_week=day_of_week, is_available=True)
    existing = Appointment.objects.filter(provider=provider, scheduled_at__date=date).exclude(status='cancelled')
    taken_slots = set()
    for a in existing:
        start = a.scheduled_at.time()
        end = (a.scheduled_at + timedelta(minutes=a.duration_minutes)).time()
        taken_slots.add((start, end))

    slots = []
    for s in schedules:
        current = datetime.combine(date, s.start_time)
        end = datetime.combine(date, s.end_time)
        while current + timedelta(minutes=30) <= end:
            slot_time = current.time()
            is_taken = any(slot_time >= ts[0] and slot_time < ts[1] for ts in taken_slots)
            if not is_taken:
                slots.append(slot_time.strftime('%H:%M'))
            current += timedelta(minutes=30)

    return JsonResponse({
        'provider': str(provider),
        'date': date.strftime('%Y-%m-%d'),
        'available_slots': slots,
    })


@login_required
def webhook_settings(request):
    if not request.user.is_clinic_admin:
        return HttpResponseForbidden()
    return render(request, 'portal/webhook_settings.html')


@login_required
def profile_update(request):
    if request.method == 'POST':
        user = request.user
        user.first_name = request.POST.get('first_name', user.first_name)
        user.last_name = request.POST.get('last_name', user.last_name)
        user.email = request.POST.get('email', user.email)
        user.phone = request.POST.get('phone', user.phone)
        user.save()
        messages.success(request, 'Profile updated.')
        return redirect('dashboard')
    return render(request, 'portal/profile.html')


@login_required
def password_change(request):
    if request.method == 'POST':
        current = request.POST.get('current_password')
        new1 = request.POST.get('new_password')
        new2 = request.POST.get('new_password_confirm')
        if not request.user.check_password(current):
            messages.error(request, 'Current password is incorrect.')
        elif new1 != new2:
            messages.error(request, 'New passwords do not match.')
        elif len(new1) < 8:
            messages.error(request, 'Password must be at least 8 characters.')
        else:
            request.user.set_password(new1)
            request.user.save()
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, request.user)
            log_action(request, 'update', 'User', request.user.id, 'Password changed')
            messages.success(request, 'Password changed successfully.')
            return redirect('dashboard')
    return render(request, 'portal/password_change.html')
