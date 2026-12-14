"""Values available in every template (unread badge, container name, database label)."""
import socket

from django.conf import settings

from .repositories import NotificationRepository

_HOSTNAME = socket.gethostname()


def app_context(request):
    db = settings.DATABASES["default"]
    if "postgresql" in db["ENGINE"]:
        db_label = f"PostgreSQL @ {db.get('HOST')}:{db.get('PORT')}"
    else:
        db_label = "SQLite (local file)"
    unread = 0
    if getattr(request, "user", None) is not None and request.user.is_authenticated:
        unread = NotificationRepository().unread_count(request.user)
    return {
        "unread_notifications": unread,
        "container_hostname": _HOSTNAME,
        "db_label": db_label,
    }
