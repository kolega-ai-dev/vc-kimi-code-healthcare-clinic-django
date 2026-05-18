from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from portal.models import (
    PatientProfile, Provider, AppointmentType, Appointment,
    VisitSummary, Prescription, Document, Message,
)

User = get_user_model()


class AuthTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.patient_user = User.objects.create_user(
            username='ptest', password='ptest123', role='patient', first_name='Pat', last_name='Test')
        self.patient = PatientProfile.objects.create(
            user=self.patient_user, date_of_birth='1990-01-01', address='123 Main',
            emergency_contact_name='Eve', emergency_contact_phone='555-0000')
        self.clinician_user = User.objects.create_user(
            username='ctest', password='ctest123', role='clinician', first_name='Doc', last_name='Test')
        self.provider = Provider.objects.create(
            user=self.clinician_user, specialty='Family Medicine', license_number='LIC001')
        self.front_user = User.objects.create_user(
            username='ftest', password='ftest123', role='front_desk')
        self.admin_user = User.objects.create_user(
            username='atest', password='atest123', role='clinic_admin')

    def test_patient_cannot_access_admin_dashboard(self):
        self.client.login(username='ptest', password='ptest123')
        resp = self.client.get(reverse('user_management'))
        self.assertEqual(resp.status_code, 403)

    def test_front_desk_cannot_edit_visit_summary(self):
        appt = Appointment.objects.create(
            patient=self.patient, provider=self.provider,
            scheduled_at=timezone.now() + timedelta(days=1),
            reason='Test', status='completed')
        summary = VisitSummary.objects.create(
            appointment=appt, patient=self.patient, provider=self.provider,
            diagnosis='Test', care_instructions='Rest')
        self.client.login(username='ftest', password='ftest123')
        resp = self.client.get(reverse('visit_summary_edit', kwargs={'pk': summary.pk}))
        self.assertEqual(resp.status_code, 403)

    def test_patient_cannot_view_unreleased_summary(self):
        appt = Appointment.objects.create(
            patient=self.patient, provider=self.provider,
            scheduled_at=timezone.now() + timedelta(days=1),
            reason='Test', status='completed')
        summary = VisitSummary.objects.create(
            appointment=appt, patient=self.patient, provider=self.provider,
            diagnosis='Test', care_instructions='Rest', status='draft')
        self.client.login(username='ptest', password='ptest123')
        resp = self.client.get(reverse('visit_summary_detail', kwargs={'pk': summary.pk}))
        self.assertEqual(resp.status_code, 403)

    def test_patient_cannot_access_other_patient_records(self):
        other_user = User.objects.create_user(
            username='pother', password='pother123', role='patient')
        other_patient = PatientProfile.objects.create(
            user=other_user, date_of_birth='1985-01-01', address='456 Oak',
            emergency_contact_name='Sam', emergency_contact_phone='555-1111')
        appt = Appointment.objects.create(
            patient=other_patient, provider=self.provider,
            scheduled_at=timezone.now() + timedelta(days=1),
            reason='Test')
        self.client.login(username='ptest', password='ptest123')
        resp = self.client.get(reverse('appointment_detail', kwargs={'pk': appt.pk}))
        self.assertEqual(resp.status_code, 403)


class WorkflowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.patient_user = User.objects.create_user(
            username='pwftest', password='pwftest123', role='patient')
        self.patient = PatientProfile.objects.create(
            user=self.patient_user, date_of_birth='1990-01-01', address='123 Main',
            emergency_contact_name='Eve', emergency_contact_phone='555-0000')
        self.clinician_user = User.objects.create_user(
            username='cwftest', password='cwftest123', role='clinician')
        self.provider = Provider.objects.create(
            user=self.clinician_user, specialty='Internal Medicine', license_number='LIC002')
        self.type = AppointmentType.objects.create(name='Sick Visit', duration_minutes=30)

    def test_appointment_booking_and_checkin(self):
        self.client.login(username='pwftest', password='pwftest123')
        resp = self.client.post(reverse('appointment_create'), {
            'provider': self.provider.pk,
            'appointment_type': self.type.pk,
            'scheduled_at': (timezone.now() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
            'duration_minutes': 30,
            'reason': 'Headache',
        })
        self.assertEqual(resp.status_code, 302)
        appt = Appointment.objects.get(patient=self.patient)
        self.assertEqual(appt.status, 'requested')

        self.client.logout()
        self.client.login(username='cwftest', password='cwftest123')
        resp = self.client.post(reverse('appointment_check_in', kwargs={'pk': appt.pk}))
        appt.refresh_from_db()
        self.assertEqual(appt.status, 'checked_in')

    def test_visit_summary_release_workflow(self):
        appt = Appointment.objects.create(
            patient=self.patient, provider=self.provider,
            scheduled_at=timezone.now() - timedelta(days=1),
            reason='Checkup', status='completed')
        self.client.login(username='cwftest', password='cwftest123')
        resp = self.client.post(reverse('visit_summary_create'), {
            'appointment': appt.pk,
            'diagnosis': 'Healthy',
            'care_instructions': 'Continue exercise',
            'clinician_notes': 'Looks good',
        })
        self.assertEqual(resp.status_code, 302)
        summary = VisitSummary.objects.get(appointment=appt)
        self.assertEqual(summary.status, 'draft')

        resp = self.client.post(reverse('visit_summary_release', kwargs={'pk': summary.pk}))
        summary.refresh_from_db()
        self.assertEqual(summary.status, 'released')

    def test_prescription_refill_workflow(self):
        rx = Prescription.objects.create(
            patient=self.patient, provider=self.provider,
            medication_name='Ibuprofen', dosage='200mg',
            instructions='As needed', refills_allowed=2, status='active')
        self.client.login(username='pwftest', password='pwftest123')
        resp = self.client.post(reverse('prescription_refill_request', kwargs={'pk': rx.pk}))
        rx.refresh_from_db()
        self.assertEqual(rx.refill_status, 'requested')

        self.client.logout()
        self.client.login(username='cwftest', password='cwftest123')
        resp = self.client.post(reverse('prescription_refill_decision', kwargs={'pk': rx.pk}), {
            'refill_status': 'approved',
            'refill_notes': 'Approved for 30 days',
        })
        rx.refresh_from_db()
        self.assertEqual(rx.refill_status, 'approved')

    def test_document_upload_and_verify(self):
        self.client.login(username='pwftest', password='pwftest123')
        from io import BytesIO
        resp = self.client.post(reverse('document_upload'), {
            'category': 'intake_form',
            'title': 'New Patient Form',
            'description': 'Intake',
            'file': BytesIO(b'test content'),
        })
        self.assertEqual(resp.status_code, 302)
        doc = Document.objects.get(patient=self.patient)
        self.assertEqual(doc.status, 'submitted')

        self.client.logout()
        front_user = User.objects.create_user(username='fwftest', password='fwftest123', role='front_desk')
        self.client.login(username='fwftest', password='fwftest123')
        resp = self.client.post(reverse('document_verify', kwargs={'pk': doc.pk}), {
            'status': 'verified',
            'rejection_reason': '',
        })
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'verified')
