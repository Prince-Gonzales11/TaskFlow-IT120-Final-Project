"""
Concrete observer #3 — sends an e-mail to the people involved in a task.

By default Django's console e-mail backend is used, so the e-mails are
printed to the container's standard output. Watch them live with:

    docker compose logs -f web
"""
import logging

from django.conf import settings
from django.core.mail import send_mail

from tasks.models import TaskEventType

from .base import TaskEvent, TaskObserver, display_name

logger = logging.getLogger("tasks.observers")


class EmailObserver(TaskObserver):
    """Sends an e-mail notification to each recipient that has an e-mail address."""

    def update(self, event: TaskEvent) -> None:
        task = event.task
        summary = event.describe()
        for user in event.recipients():
            if not user.email:
                continue
            lines = [
                f"Hi {display_name(user)},",
                "",
                summary + ".",
                "",
                f"Task:      {task.title}",
                f"Status:    {task.get_status_display()}",
                f"Priority:  {task.get_priority_display()}",
                f"Due date:  {task.due_date.strftime('%b %d, %Y') if task.due_date else 'None'}",
            ]
            if event.event_type != TaskEventType.DELETED:
                lines += ["", f"Open the task: {settings.SITE_URL}{task.get_absolute_url()}"]
            lines += ["", "— TaskFlow Notifications"]
            send_mail(
                subject=f"[TaskFlow] {summary}"[:150],
                message="\n".join(lines),
                from_email=None,  # uses DEFAULT_FROM_EMAIL
                recipient_list=[user.email],
            )
            logger.info("EmailObserver: e-mailed %s", user.email)
