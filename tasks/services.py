"""
Service layer — the business rules for tasks.

TaskService sits between the views (controllers) and the data:

    View  ──▶  TaskService  ──▶  TaskRepository        (Repository pattern: data access)
                    │
                    └────────▶  TaskEventPublisher     (Observer pattern: Subject)
                                    ├─▶ ActivityLogObserver
                                    ├─▶ NotificationObserver
                                    └─▶ EmailObserver

After every successful change the service publishes ONE TaskEvent. It does
not know (or care) which observers are listening — that is the point of
the Observer pattern.
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Task, TaskEventType
from .observers import TaskEvent, get_task_event_publisher
from .repositories import CommentRepository, TaskRepository


class TaskService:
    TRACKED_FIELDS = ("title", "description", "status", "priority", "due_date", "assigned_to")

    def __init__(self, repository=None, comments=None, publisher=None):
        self.tasks = repository or TaskRepository()
        self.comments = comments or CommentRepository()
        self.publisher = publisher or get_task_event_publisher()

    # -- helpers ------------------------------------------------------------
    def _get(self, task_id):
        task = self.tasks.get_by_id(task_id)
        if task is None:
            raise Task.DoesNotExist(f"Task #{task_id} does not exist")
        return task

    @staticmethod
    def _ensure_can_edit(actor, task):
        if not task.can_edit(actor):
            raise PermissionDenied("Only the creator or the assignee can change this task.")

    @staticmethod
    def _sync_completed_at(task, old_status):
        if task.status == Task.Status.DONE and old_status != Task.Status.DONE:
            task.completed_at = timezone.now()
        elif task.status != Task.Status.DONE:
            task.completed_at = None

    def _publish(self, event_type, task, actor, changes=None, comment=None):
        self.publisher.notify(
            TaskEvent(event_type=event_type, task=task, actor=actor, changes=changes or {}, comment=comment)
        )

    # -- use cases ----------------------------------------------------------
    @transaction.atomic
    def create_task(self, *, actor, data):
        """Create a task. Publishes: CREATED."""
        task = self.tasks.create(created_by=actor, **data)
        if task.status == Task.Status.DONE:
            task.completed_at = timezone.now()
            self.tasks.save(task)
        self._publish(TaskEventType.CREATED, task, actor)
        return task

    @transaction.atomic
    def update_task(self, *, actor, task_id, data):
        """
        Update the fields of a task and publish one event per kind of change:
        ASSIGNED (assignee changed), STATUS_CHANGED, and/or UPDATED (other fields).
        """
        task = self._get(task_id)
        self._ensure_can_edit(actor, task)

        old_status = task.status
        changes = {}
        for name in self.TRACKED_FIELDS:
            if name not in data:
                continue
            old_value, new_value = getattr(task, name), data[name]
            if old_value != new_value:
                changes[name] = (old_value, new_value)
                setattr(task, name, new_value)

        if not changes:
            return task

        self._sync_completed_at(task, old_status)
        self.tasks.save(task)

        if "assigned_to" in changes:
            self._publish(TaskEventType.ASSIGNED, task, actor, {"assigned_to": changes["assigned_to"]})
        if "status" in changes:
            self._publish(TaskEventType.STATUS_CHANGED, task, actor, {"status": changes["status"]})
        other_changes = {k: v for k, v in changes.items() if k not in ("assigned_to", "status")}
        if other_changes:
            self._publish(TaskEventType.UPDATED, task, actor, other_changes)
        return task

    @transaction.atomic
    def change_status(self, *, actor, task_id, new_status):
        """Move a task to another status (e.g. from the board). Publishes: STATUS_CHANGED."""
        if new_status not in Task.Status.values:
            raise ValidationError(f"'{new_status}' is not a valid status.")
        task = self._get(task_id)
        self._ensure_can_edit(actor, task)
        old_status = task.status
        if old_status == new_status:
            return task
        task.status = new_status
        self._sync_completed_at(task, old_status)
        self.tasks.save(task)
        self._publish(TaskEventType.STATUS_CHANGED, task, actor, {"status": (old_status, new_status)})
        return task

    @transaction.atomic
    def add_comment(self, *, actor, task_id, body):
        """Add a comment. Any team member may comment. Publishes: COMMENTED."""
        body = (body or "").strip()
        if not body:
            raise ValidationError("A comment cannot be empty.")
        task = self._get(task_id)
        comment = self.comments.create(task=task, author=actor, body=body)
        self._publish(TaskEventType.COMMENTED, task, actor, comment=comment)
        return comment

    @transaction.atomic
    def delete_task(self, *, actor, task_id):
        """
        Delete a task. Publishes: DELETED.
        The event is published BEFORE deleting so observers can still read the task;
        notifications and activity logs keep the task title after deletion.
        """
        task = self._get(task_id)
        if not task.can_delete(actor):
            raise PermissionDenied("Only the creator of this task can delete it.")
        title = task.title
        self._publish(TaskEventType.DELETED, task, actor)
        self.tasks.delete(task)
        return title
