"""
OBSERVER PATTERN — core abstractions
====================================

    ┌──────────────────────┐   notify(event)   ┌──────────────────────────┐
    │  TaskEventPublisher  │ ────────────────▶ │  TaskObserver (abstract) │
    │      (Subject)       │                   │      update(event)       │
    │  attach() / detach() │                   └────────────▲─────────────┘
    └──────────────────────┘                                │ implements
                                 ┌──────────────────────────┼──────────────────────┐
                       ActivityLogObserver        NotificationObserver        EmailObserver

* TaskEventPublisher  – the SUBJECT. Keeps a list of observers and tells
                        every one of them when something happens to a task.
* TaskObserver        – the OBSERVER interface. Every concrete observer
                        implements a single method: update(event).
* TaskEvent           – the message passed from the subject to the observers
                        (what happened, to which task, by whom, what changed).

The TaskService (business logic) only calls publisher.notify(event).
It does not know which observers exist or what they do, so new reactions
(e.g. an SMS or Slack observer) can be added without touching the service.
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from tasks.models import Task, TaskEventType

logger = logging.getLogger("tasks.observers")


def display_name(user):
    """Full name if available, otherwise the username."""
    if user is None:
        return "Nobody"
    return user.get_full_name() or user.username


FIELD_LABELS = {
    "title": "title",
    "description": "description",
    "priority": "priority",
    "due_date": "due date",
}


def _format_value(field_name, value):
    if field_name == "status":
        return Task.Status(value).label
    if field_name == "priority":
        return Task.Priority(value).label
    if field_name == "due_date":
        return value.strftime("%b %d, %Y") if value else "no due date"
    if field_name == "title":
        return f"“{value}”"
    return str(value)


# ---------------------------------------------------------------------------
# The EVENT (message sent from Subject to Observers)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TaskEvent:
    event_type: str                      # one of TaskEventType
    task: Task                           # the task the event is about
    actor: object                        # the User who caused the event
    changes: dict = field(default_factory=dict)  # {"field": (old_value, new_value)}
    comment: object = None               # the Comment, for COMMENTED events
    occurred_at: datetime = field(default_factory=timezone.now)

    def describe(self):
        """Human-readable sentence, e.g. 'Ben Cruz moved “Fix login” from To Do to In Progress'."""
        actor = display_name(self.actor)
        title = f"“{self.task.title}”"

        if self.event_type == TaskEventType.CREATED:
            text = f"{actor} created {title}"
            if self.task.assigned_to_id:
                text += f" and assigned it to {display_name(self.task.assigned_to)}"
            return text

        if self.event_type == TaskEventType.ASSIGNED:
            _old, new = self.changes["assigned_to"]
            if new is None:
                return f"{actor} unassigned {title}"
            return f"{actor} assigned {title} to {display_name(new)}"

        if self.event_type == TaskEventType.STATUS_CHANGED:
            old, new = self.changes["status"]
            return (
                f"{actor} moved {title} from "
                f"{_format_value('status', old)} to {_format_value('status', new)}"
            )

        if self.event_type == TaskEventType.UPDATED:
            parts = []
            for name, (_old, new) in self.changes.items():
                if name == "description":
                    parts.append("updated the description")
                else:
                    parts.append(f"changed the {FIELD_LABELS.get(name, name)} to {_format_value(name, new)}")
            return f"{actor} edited {title}: " + ", ".join(parts)

        if self.event_type == TaskEventType.COMMENTED:
            body = self.comment.body if self.comment else ""
            excerpt = body if len(body) <= 80 else body[:77] + "..."
            return f"{actor} commented on {title}: “{excerpt}”"

        if self.event_type == TaskEventType.DELETED:
            return f"{actor} deleted {title}"

        return f"{actor} changed {title}"

    def recipients(self):
        """
        Users who should be told about this event.
        The person who caused the event is never notified about their own action.
        """
        task = self.task
        if self.event_type == TaskEventType.CREATED:
            candidates = [task.assigned_to]
        elif self.event_type == TaskEventType.ASSIGNED:
            old, new = self.changes["assigned_to"]
            candidates = [new, old]          # new assignee + previous assignee
        else:
            candidates = [task.created_by, task.assigned_to]

        result, seen = [], set()
        for user in candidates:
            if user is None or not user.is_active:
                continue
            if user.pk == self.actor.pk or user.pk in seen:
                continue
            seen.add(user.pk)
            result.append(user)
        return result


# ---------------------------------------------------------------------------
# The OBSERVER interface
# ---------------------------------------------------------------------------
class TaskObserver(ABC):
    """Every concrete observer must implement update(event)."""

    @abstractmethod
    def update(self, event: TaskEvent) -> None:
        """React to a task event."""


# ---------------------------------------------------------------------------
# The SUBJECT
# ---------------------------------------------------------------------------
class TaskEventPublisher:
    """
    Subject of the Observer pattern.

    Keeps a list of subscribed observers and notifies all of them whenever
    a task event happens.
    """

    def __init__(self):
        self._observers: list[TaskObserver] = []

    def attach(self, observer: TaskObserver) -> None:
        """Subscribe an observer (ignored if it is already subscribed)."""
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: TaskObserver) -> None:
        """Unsubscribe an observer."""
        if observer in self._observers:
            self._observers.remove(observer)

    @property
    def observers(self):
        return tuple(self._observers)

    def notify(self, event: TaskEvent) -> None:
        """Send the event to every subscribed observer."""
        logger.info(
            "Task event '%s' on task #%s -> notifying %d observer(s): %s",
            event.event_type,
            event.task.pk,
            len(self._observers),
            ", ".join(type(o).__name__ for o in self._observers) or "none",
        )
        for observer in list(self._observers):
            try:
                # Each observer runs in its own savepoint: if one observer
                # fails, its changes are rolled back but the task operation
                # and the other observers still succeed.
                with transaction.atomic():
                    observer.update(event)
            except Exception:  # noqa: BLE001 - one bad observer must not break the request
                logger.exception(
                    "Observer %s failed while handling '%s'",
                    type(observer).__name__,
                    event.event_type,
                )
