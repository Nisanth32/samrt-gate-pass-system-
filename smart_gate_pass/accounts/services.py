from accounts.models import AuditLog


def get_client_ip(request) -> str | None:
    if request is None:
        return None
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def log_audit_event(
    *,
    user=None,
    action: str,
    description: str,
    related_object_type: str = '',
    related_object_id: str | int = '',
    request=None,
) -> AuditLog:
    """Create an AuditLog entry safely."""
    return AuditLog.objects.create(
        user=user if (user and getattr(user, 'is_authenticated', False)) else None,
        action=action,
        description=description,
        related_object_type=related_object_type,
        related_object_id=str(related_object_id) if related_object_id != '' else '',
        ip_address=get_client_ip(request),
    )
