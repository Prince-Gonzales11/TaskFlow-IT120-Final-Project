"""
Observer Pattern implementation for TaskFlow.

    base.py                     – TaskEvent, TaskObserver (interface), TaskEventPublisher (subject)
    activity_log_observer.py    – ActivityLogObserver
    notification_observer.py    – NotificationObserver
    email_observer.py           – EmailObserver
    registry.py                 – builds the publisher from the TASK_OBSERVERS setting
"""
from .activity_log_observer import ActivityLogObserver
from .base import TaskEvent, TaskEventPublisher, TaskObserver, display_name
from .email_observer import EmailObserver
from .notification_observer import NotificationObserver
from .registry import OBSERVER_REGISTRY, build_publisher, get_task_event_publisher

__all__ = [
    "ActivityLogObserver",
    "EmailObserver",
    "NotificationObserver",
    "OBSERVER_REGISTRY",
    "TaskEvent",
    "TaskEventPublisher",
    "TaskObserver",
    "build_publisher",
    "display_name",
    "get_task_event_publisher",
]
