"""
Data models (the "M" in Django's Model-View-Template architecture).

    Task          – a unit of work that can be created, assigned and tracked
    Comment       – discussion attached to a task
    Notification  – an in-app message for a user   (written by NotificationObserver)
    ActivityLog   – the audit trail of every change (written by ActivityLogObserver)
"""
from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class TaskEventType(models.TextChoices):
    """The kinds of events a task publishes to its observers."""

    CREATED = "created", "Created"
    UPDATED = "updated", "Updated"
    ASSIGNED = "assigned", "Assigned"
    STATUS_CHANGED = "status_changed", "Status changed"
    COMMENTED = "commented", "Commented"
    DELETED = "deleted", "Deleted"


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "To Do"
        IN_PROGRESS = "in_progress", "In Progress"
        DONE = "done", "Done"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    # Used to sort by importance (lower number = more important)
    PRIORITY_RANK = {
        Priority.URGENT: 0,
        Priority.HIGH: 1,
        Priority.MEDIUM: 2,
        Priority.LOW: 3,
    }

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.TODO, db_index=True
    )
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    due_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="created_tasks"
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "due_date"])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("tasks:detail", args=[self.pk])

    @property
    def is_overdue(self):
        return bool(
            self.due_date
            and self.status != self.Status.DONE
            and self.due_date < timezone.localdate()
        )

    @property
    def is_due_soon(self):
        if not self.due_date or self.status == self.Status.DONE or self.is_overdue:
            return False
        return (self.due_date - timezone.localdate()).days <= 2

    def can_edit(self, user):
        """Creator, assignee or staff may edit a task and change its status."""
        return bool(
            user.is_authenticated
            and (user.is_staff or user.pk in (self.created_by_id, self.assigned_to_id))
        )

    def can_delete(self, user):
        """Only the creator (or staff) may delete a task."""
        return bool(user.is_authenticated and (user.is_staff or user.pk == self.created_by_id))


class Comment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_comments"
    )
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.author} on {self.task}"


class Notification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    # SET_NULL keeps the notification even after its task is deleted
    task = models.ForeignKey(
        Task, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )
    task_title = models.CharField(max_length=200)
    event_type = models.CharField(max_length=20, choices=TaskEventType.choices)
    message = models.CharField(max_length=300)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"To {self.recipient}: {self.message}"


class ActivityLog(models.Model):
    task = models.ForeignKey(
        Task, on_delete=models.SET_NULL, null=True, blank=True, related_name="activity_logs"
    )
    task_title = models.CharField(max_length=200)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    event_type = models.CharField(max_length=20, choices=TaskEventType.choices)
    description = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.description
