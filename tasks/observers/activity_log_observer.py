"""Concrete observer #1 — writes every task event to the activity log (audit trail)."""
import logging

from tasks.repositories import ActivityLogRepository

from .base import TaskEvent, TaskObserver

logger = logging.getLogger("tasks.observers")


class ActivityLogObserver(TaskObserver):
    """Records a history entry for every task event (shown on the task page and dashboard)."""

    def __init__(self, repository=None):
        self.repository = repository or ActivityLogRepository()

    def update(self, event: TaskEvent) -> None:
        self.repository.record(
            task=event.task,
            actor=event.actor,
            event_type=event.event_type,
            description=event.describe(),
        )
        logger.info("ActivityLogObserver: logged '%s'", event.describe())
