"""Concrete observer #2 — creates in-app notifications for the people involved in a task."""
import logging

from tasks.repositories import NotificationRepository

from .base import TaskEvent, TaskObserver, display_name

logger = logging.getLogger("tasks.observers")


class NotificationObserver(TaskObserver):
    """Creates a Notification (bell icon) for the creator / assignee of the task."""

    def __init__(self, repository=None):
        self.repository = repository or NotificationRepository()

    def update(self, event: TaskEvent) -> None:
        message = event.describe()
        for user in event.recipients():
            self.repository.create(
                recipient=user,
                task=event.task,
                event_type=event.event_type,
                message=message,
            )
            logger.info("NotificationObserver: notified %s", display_name(user))
