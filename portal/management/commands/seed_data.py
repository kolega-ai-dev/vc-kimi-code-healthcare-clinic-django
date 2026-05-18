import random
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from faker import Faker

from portal.models import (
    PatientProfile, Provider, AppointmentType, Appointment,
    VisitSummary, Prescription, Document, Message,
    ProviderSchedule, Notification,
)

User = get_user_model()
fake = Faker()


class Command(BaseCommand):
    help = 'Seed the database with demo data for the clinic portal'

    def handle(self, *args, **options):
        self.stdout.write('Seeding data...')
        self.create_demo_users()
        self.create_providers()
        self.create_patients()
        self.create_appointment_types()
        self.create_schedules()
        self.create_appointments()
        self.create_visit_summaries()
        self.create_prescriptions()
        self.create_documents()
        self.create_messages()
        self.create_notifications()
        self.stdout.write(self.style.SUCCESS('Done!'))
        self.stdout.write('Demo accounts:')
        self.stdout.write('  admin / adminpass (clinic_admin)')
        self.stdout.write('  clinician1 / clinicianpass (clinician)')
        self.stdout.write('  frontdesk1 / frontdeskpass (front_desk)')
        self.stdout.write('  patient1 / patientpass (patient)')

    def create_demo_users(self):
        roles = [
            ('admin', 'Clinic', 'Admin', 'admin@clinic.local', 'clinic_admin', 'adminpass'),
            ('clinician1', 'Jane', 'Smith', 'clinician1@clinic.local', 'clinician', 'clinicianpass'),
            ('frontdesk1', 'Bob', 'Jones', 'frontdesk1@clinic.local', 'front_desk', 'frontdeskpass'),
            ('patient1', 'Alice', 'Brown', 'patient1@clinic.local', 'patient', 'patientpass'),
        ]
        for username, first, last, email, role, password in roles:
            if not User.objects.filter(username=username).exists():
                User.objects.create_user(
                    username=username, first_name=first, last_name=last,
                    email=email, role=role, password=password,
                )
                self.stdout.write(f'Created demo user: {username} ({role})')

    def create_providers(self):
        existing = User.objects.filter(role='clinician')
        specialties = ['Family Medicine', 'Cardiology', 'Dermatology', 'Pediatrics', 'Internal Medicine']
        for i, user in enumerate(existing):
            if not hasattr(user, 'provider_profile'):
                Provider.objects.create(
                    user=user,
                    specialty=specialties[i % len(specialties)],
                    license_number=fake.bothify(text='??######'),
                    bio=fake.paragraph(),
                )
        # Create additional providers to reach 5
        for i in range(5 - Provider.objects.count()):
            u = User.objects.create_user(
                username=f'clinician{i+2}',
                email=f'clinician{i+2}@clinic.local',
                first_name=fake.first_name(),
                last_name=fake.last_name(),
                role='clinician',
                password='clinicianpass',
            )
            Provider.objects.create(
                user=u,
                specialty=random.choice(specialties),
                license_number=fake.bothify(text='??######'),
                bio=fake.paragraph(),
            )

    def create_patients(self):
        demo_patient = User.objects.get(username='patient1')
        if not hasattr(demo_patient, 'patient_profile'):
            PatientProfile.objects.create(
                user=demo_patient,
                date_of_birth=fake.date_of_birth(minimum_age=18, maximum_age=80),
                address=fake.address(),
                emergency_contact_name=fake.name(),
                emergency_contact_phone=fake.phone_number(),
                insurance_provider=fake.company(),
                insurance_policy_number=fake.bothify(text='POL-########'),
                blood_type=random.choice(['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']),
                allergies=fake.sentence(),
                medical_notes=fake.paragraph(),
            )
        # Create additional patients to reach 12
        for i in range(12 - PatientProfile.objects.count()):
            u = User.objects.create_user(
                username=f'patient{i+2}',
                email=f'patient{i+2}@clinic.local',
                first_name=fake.first_name(),
                last_name=fake.last_name(),
                role='patient',
                password='patientpass',
            )
            PatientProfile.objects.create(
                user=u,
                date_of_birth=fake.date_of_birth(minimum_age=18, maximum_age=80),
                address=fake.address(),
                emergency_contact_name=fake.name(),
                emergency_contact_phone=fake.phone_number(),
                insurance_provider=random.choice([fake.company(), '']),
                insurance_policy_number=fake.bothify(text='POL-########'),
                blood_type=random.choice(['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']),
                allergies=random.choice([fake.sentence(), '']),
                medical_notes=random.choice([fake.paragraph(), '']),
            )
        # Assign some patients to providers
        providers = list(Provider.objects.all())
        for patient in PatientProfile.objects.all():
            if random.random() > 0.3:
                patient.assigned_providers.add(random.choice(providers))

    def create_appointment_types(self):
        types = [
            ('Annual Physical', 60, '#3b82f6'),
            ('Follow-up', 30, '#10b981'),
            ('Sick Visit', 30, '#f59e0b'),
            ('Consultation', 45, '#8b5cf6'),
            ('Vaccination', 15, '#ef4444'),
        ]
        for name, duration, color in types:
            AppointmentType.objects.get_or_create(name=name, defaults={'duration_minutes': duration, 'color': color})

    def create_schedules(self):
        providers = list(Provider.objects.all())
        for provider in providers:
            for day in range(5):  # Mon-Fri
                if not ProviderSchedule.objects.filter(provider=provider, day_of_week=day).exists():
                    ProviderSchedule.objects.create(
                        provider=provider, day_of_week=day,
                        start_time=datetime.strptime('08:00', '%H:%M').time(),
                        end_time=datetime.strptime('17:00', '%H:%M').time(),
                    )

    def create_appointments(self):
        patients = list(PatientProfile.objects.all())
        providers = list(Provider.objects.all())
        appt_types = list(AppointmentType.objects.all())
        statuses = ['requested', 'scheduled', 'checked_in', 'completed', 'cancelled', 'no_show']
        weights = [5, 40, 10, 30, 10, 5]

        for i in range(30):
            patient = random.choice(patients)
            provider = random.choice(providers)
            days_offset = random.randint(-7, 14)
            hour = random.choice([8, 9, 10, 11, 13, 14, 15, 16])
            minute = random.choice([0, 30])
            scheduled = timezone.now().replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(days=days_offset)
            status = random.choices(statuses, weights=weights)[0]
            appt = Appointment.objects.create(
                patient=patient,
                provider=provider,
                appointment_type=random.choice(appt_types),
                scheduled_at=scheduled,
                duration_minutes=random.choice([15, 30, 45, 60]),
                reason=fake.sentence(),
                status=status,
                notes=fake.paragraph() if random.random() > 0.7 else '',
            )
            if status == 'checked_in':
                appt.check_in_at = scheduled + timedelta(minutes=random.randint(0, 15))
                appt.save()

    def create_visit_summaries(self):
        completed = list(Appointment.objects.filter(status='completed').exclude(visit_summary__isnull=False))
        random.shuffle(completed)
        for appt in completed[:10]:
            status = random.choice(['draft', 'released'])
            summary = VisitSummary.objects.create(
                appointment=appt,
                patient=appt.patient,
                provider=appt.provider,
                diagnosis=fake.sentence(),
                care_instructions=fake.paragraph(),
                clinician_notes=fake.paragraph(),
                status=status,
            )
            if status == 'released':
                summary.released_at = appt.scheduled_at + timedelta(days=random.randint(0, 2))
                summary.save()

    def create_prescriptions(self):
        patients = list(PatientProfile.objects.all())
        providers = list(Provider.objects.all())
        medications = ['Lisinopril', 'Metformin', 'Atorvastatin', 'Amoxicillin', 'Albuterol', 'Omeprazole', 'Levothyroxine', 'Amlodipine']
        refill_statuses = ['none', 'requested', 'needs_info', 'approved', 'denied', 'cancelled']
        weights = [50, 10, 5, 20, 10, 5]

        for i in range(12):
            rx = Prescription.objects.create(
                patient=random.choice(patients),
                provider=random.choice(providers),
                medication_name=random.choice(medications),
                dosage=fake.bothify(text='## mg'),
                instructions=fake.sentence(),
                quantity=fake.bothify(text='##'),
                refills_allowed=random.randint(0, 3),
                status=random.choice(['active', 'discontinued', 'completed']),
                refill_status=random.choices(refill_statuses, weights=weights)[0],
            )
            if rx.refill_status == 'requested':
                rx.refill_requested_at = timezone.now() - timedelta(days=random.randint(0, 5))
                rx.save()

    def create_documents(self):
        patients = list(PatientProfile.objects.all())
        categories = ['intake_form', 'insurance_card', 'lab_result', 'clinical_document', 'consent_form', 'other']
        statuses = ['submitted', 'verified', 'rejected', 'archived']
        weights = [30, 40, 15, 15]
        staff = list(User.objects.filter(role__in=['clinic_admin', 'front_desk', 'clinician']))

        for i in range(20):
            doc = Document.objects.create(
                patient=random.choice(patients),
                category=random.choice(categories),
                title=fake.sentence(nb_words=4),
                description=fake.paragraph(),
                status=random.choices(statuses, weights=weights)[0],
                uploaded_by=random.choice(staff) if staff else None,
            )
            if doc.status == 'verified':
                doc.verified_by = random.choice(staff) if staff else None
                doc.verified_at = timezone.now() - timedelta(days=random.randint(0, 5))
                doc.save()
            elif doc.status == 'rejected':
                doc.rejection_reason = fake.sentence()
                doc.save()

    def create_messages(self):
        patients = list(PatientProfile.objects.all())
        staff = list(User.objects.filter(role__in=['clinic_admin', 'clinician', 'front_desk']))
        for i in range(25):
            patient = random.choice(patients)
            is_internal = random.random() < 0.2
            sender = random.choice(staff) if is_internal else patient.user
            msg = Message.objects.create(
                patient=patient,
                sender=sender,
                subject=fake.sentence(nb_words=5),
                body=fake.paragraph(),
                is_internal_note=is_internal,
            )
            if random.random() < 0.5:
                msg.read_at = timezone.now() - timedelta(days=random.randint(0, 3))
                msg.save()

    def create_notifications(self):
        users = list(User.objects.all())
        for i in range(15):
            Notification.objects.create(
                user=random.choice(users),
                title=fake.sentence(nb_words=4),
                message=fake.paragraph(),
                is_read=random.random() < 0.4,
            )
