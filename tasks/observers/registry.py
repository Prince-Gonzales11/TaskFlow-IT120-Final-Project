"""
Wiring for the Observer pattern.

Builds the TaskEventPublisher (Subject) and attaches the observers listed
in the TASK_OBSERVERS environment variable. Changing the .env file is
enough to turn an observer on or off — no code change, just restart the
container:

    TASK_OBSERVERS=activity_log,notification,email
"""
import logging

from django.conf import settings

from .activity_log_observer import ActivityLogObserver
from .base import TaskEventPublisher
from .email_observer import EmailObserver
from .notification_observer import NotificationObserver

logger = logging.getLogger("tasks.observers")

# Name used in TASK_OBSERVERS  ->  observer class
OBSERVER_REGISTRY = {
    "activity_log": ActivityLogObserver,
    "notification": NotificationObserver,
    "email": EmailObserver,
}

_publisher = None


def build_publisher(names=None):
    """Create a new publisher with the given observers attached."""
    publisher = TaskEventPublisher()
    for name in names if names is not None else settings.TASK_OBSERVERS:
        observer_class = OBSERVER_REGISTRY.get(name)
        if observer_class is None:
            logger.warning("Unknown observer '%s' in TASK_OBSERVERS was ignored", name)
            continue
        publisher.attach(observer_class())
    return publisher


def get_task_event_publisher():
    """Return the application-wide publisher (created once per process)."""
    global _publisher
    if _publisher is None:
        _publisher = build_publisher()
        logger.info(
            "Observer pattern ready: %s",
            ", ".join(type(o).__name__ for o in _publisher.observers) or "no observers",
        )
    return _publisher
