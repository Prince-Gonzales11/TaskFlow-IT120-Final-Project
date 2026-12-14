"""
Repository Pattern (supporting pattern).

Each repository is the ONLY place that knows how a model is queried and
saved. Views and services ask a repository for data ("give me overdue
tasks", "mark this notification read") instead of writing ORM queries
themselves. If the storage changes (another database, an external API,
caching), only this file has to change.
"""
from django.db.models import Case, Count, F, IntegerField, Q, Value, When
from django.utils import timezone

from .models import ActivityLog, Comment, Notification, Task


class TaskRepository:
    """Data-access operations for Task objects."""

    SCOPES = ("all", "assigned", "created", "overdue")

    SORT_OPTIONS = {
        "newest": ("-created_at",),
        "oldest": ("created_at",),
        "due_date": (F("due_date").asc(nulls_last=True), "-created_at"),
        "priority": ("priority_rank", "-created_at"),
        "title": ("title",),
    }

    # -- internal helpers -------------------------------------------------
    def _queryset(self):
        return Task.objects.select_related("created_by", "assigned_to")

    @staticmethod
    def _priority_rank():
        return Case(
            *[When(priority=value, then=Value(rank)) for value, rank in Task.PRIORITY_RANK.items()],
            output_field=IntegerField(),
        )

    @staticmethod
    def _overdue_q():
        return Q(due_date__lt=timezone.localdate()) & ~Q(status=Task.Status.DONE)

    # -- queries ------------------------------------------------------------
    def get_by_id(self, task_id):
        return self._queryset().filter(pk=task_id).first()

    def search(self, *, user, query="", status="", priority="", scope="all", sort="newest"):
        qs = self._queryset()
        if scope == "assigned":
            qs = qs.filter(assigned_to=user)
        elif scope == "created":
            qs = qs.filter(created_by=user)
        elif scope == "overdue":
            qs = qs.filter(self._overdue_q())
        if query:
            qs = qs.filter(Q(title__icontains=query) | Q(description__icontains=query))
        if status in Task.Status.values:
            qs = qs.filter(status=status)
        if priority in Task.Priority.values:
            qs = qs.filter(priority=priority)
        qs = qs.annotate(priority_rank=self._priority_rank())
        return qs.order_by(*self.SORT_OPTIONS.get(sort, self.SORT_OPTIONS["newest"]))

    def grouped_by_status(self, *, user, only_mine=False):
        """Tasks grouped into board columns: {"todo": [...], "in_progress": [...], "done": [...]}"""
        qs = self._queryset().annotate(priority_rank=self._priority_rank())
        if only_mine:
            qs = qs.filter(Q(assigned_to=user) | Q(created_by=user))
        qs = qs.order_by("priority_rank", F("due_date").asc(nulls_last=True))
        board = {value: [] for value in Task.Status.values}
        for task in qs:
            board[task.status].append(task)
        return board

    def open_tasks_for(self, user, limit=6):
        return (
            self._queryset()
            .filter(assigned_to=user)
            .exclude(status=Task.Status.DONE)
            .order_by(F("due_date").asc(nulls_last=True), "-created_at")[:limit]
        )

    def overdue(self, limit=None):
        qs = self._queryset().filter(self._overdue_q()).order_by("due_date")
        return qs[:limit] if limit else qs

    def stats(self, user):
        today = timezone.localdate()
        data = Task.objects.aggregate(
            total=Count("id"),
            todo=Count("id", filter=Q(status=Task.Status.TODO)),
            in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
            done=Count("id", filter=Q(status=Task.Status.DONE)),
            overdue=Count("id", filter=Q(due_date__lt=today) & ~Q(status=Task.Status.DONE)),
            mine_open=Count("id", filter=Q(assigned_to=user) & ~Q(status=Task.Status.DONE)),
        )
        data["completion_rate"] = round(data["done"] * 100 / data["total"]) if data["total"] else 0
        return data

    def count(self):
        return Task.objects.count()

    # -- commands -----------------------------------------------------------
    def create(self, **fields):
        return Task.objects.create(**fields)

    def save(self, task):
        task.save()
        return task

    def delete(self, task):
        task.delete()


class CommentRepository:
    def for_task(self, task):
        return Comment.objects.filter(task=task).select_related("author")

    def create(self, *, task, author, body):
        return Comment.objects.create(task=task, author=author, body=body)

    def count(self):
        return Comment.objects.count()


class NotificationRepository:
    def create(self, *, recipient, task, event_type, message):
        return Notification.objects.create(
            recipient=recipient,
            task=task,
            task_title=task.title,
            event_type=event_type,
            message=message[:300],
        )

    def for_user(self, user):
        return Notification.objects.filter(recipient=user).select_related("task")

    def get_for_user(self, user, notification_id):
        return Notification.objects.filter(recipient=user, pk=notification_id).first()

    def unread_count(self, user):
        return Notification.objects.filter(recipient=user, is_read=False).count()

    def mark_read(self, notification):
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])

    def mark_all_read(self, user):
        return Notification.objects.filter(recipient=user, is_read=False).update(is_read=True)

    def count(self):
        return Notification.objects.count()


class ActivityLogRepository:
    def record(self, *, task, actor, event_type, description):
        return ActivityLog.objects.create(
            task=task,
            task_title=task.title,
            actor=actor,
            event_type=event_type,
            description=description[:300],
        )

    def for_task(self, task):
        return ActivityLog.objects.filter(task=task).select_related("actor")

    def recent(self, limit=10):
        return ActivityLog.objects.select_related("actor", "task")[:limit]

    def count(self):
        return ActivityLog.objects.count()
