from .models import AuditLog


def log_action(request, action, model_name='', object_id='', description=''):
    ip = getattr(request, 'ip_address', None)
    ua = getattr(request, 'user_agent', '')
    AuditLog.objects.create(
        user=request.user if request.user.is_authenticated else None,
        action=action,
        model_name=model_name,
        object_id=str(object_id) if object_id else '',
        description=description,
        ip_address=ip,
        user_agent=ua,
    )
