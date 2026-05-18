from .models import Message, Notification


def unread_counts(request):
    if not request.user.is_authenticated:
        return {}

    ctx = {}
    if hasattr(request.user, 'patient_profile'):
        patient = request.user.patient_profile
        ctx['unread_message_count'] = Message.objects.filter(
            patient=patient, is_internal_note=False, read_at__isnull=True
        ).exclude(sender=request.user).count()
    elif request.user.is_staff_role:
        ctx['unread_message_count'] = Message.objects.filter(
            is_internal_note=False, read_at__isnull=True
        ).exclude(sender=request.user).count()
    else:
        ctx['unread_message_count'] = 0

    ctx['unread_notification_count'] = Notification.objects.filter(
        user=request.user, is_read=False
    ).count()
    return ctx
