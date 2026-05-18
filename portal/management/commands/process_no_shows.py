from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from portal.models import Appointment, Notification
from audit.models import AuditLog


class Command(BaseCommand):
    help = 'Mark past scheduled appointments as no-show and notify patients (simulated background job)'

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(hours=1)
        past = Appointment.objects.filter(status='scheduled', scheduled_at__lt=cutoff)
        count = 0
        for appt in past:
            appt.status = 'no_show'
            appt.save()
            Notification.objects.create(
                user=appt.patient.user,
                title='Missed Appointment',
                message=f'You missed your appointment on {appt.scheduled_at.strftime("%B %d, %Y at %H:%M")}. Please reschedule.',
            )
            AuditLog.objects.create(
                action='status_change',
                model_name='Appointment',
                object_id=str(appt.id),
                description=f'Auto-marked appointment {appt.id} as no-show',
            )
            count += 1
        self.stdout.write(self.style.SUCCESS(f'Processed {count} no-show appointments'))
