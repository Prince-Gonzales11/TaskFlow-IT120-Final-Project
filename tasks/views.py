"""
Views (controllers). They stay thin: read the request, call the service
or a repository, and render a template. Business rules live in
services.py, data access lives in repositories.py, and side effects
(notifications, e-mail, activity log) are handled by the observers.
"""
import platform
import socket

import django
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import connection
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import CommentForm, TaskFilterForm, TaskForm
from .models import Task
from .observers import get_task_event_publisher
from .repositories import (
    ActivityLogRepository,
    CommentRepository,
    NotificationRepository,
    TaskRepository,
)
from .services import TaskService

task_repository = TaskRepository()
comment_repository = CommentRepository()
notification_repository = NotificationRepository()
activity_repository = ActivityLogRepository()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _get_task_or_404(task_id):
    task = task_repository.get_by_id(task_id)
    if task is None:
        raise Http404("Task not found")
    return task


def _redirect_back(request, fallback):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(target)
    return redirect(fallback)


# ---------------------------------------------------------------------------
# Dashboard, list and board
# ---------------------------------------------------------------------------
@login_required
def dashboard(request):
    context = {
        "stats": task_repository.stats(request.user),
        "my_tasks": task_repository.open_tasks_for(request.user),
        "overdue_tasks": task_repository.overdue(limit=5),
        "recent_activity": activity_repository.recent(limit=8),
    }
    return render(request, "tasks/dashboard.html", context)


@login_required
def task_list(request):
    form = TaskFilterForm(request.GET or None)
    filters = form.cleaned_data if form.is_valid() else {}
    tasks = task_repository.search(
        user=request.user,
        query=filters.get("q", ""),
        status=filters.get("status", ""),
        priority=filters.get("priority", ""),
        scope=filters.get("scope") or "all",
        sort=filters.get("sort") or "newest",
    )
    page = Paginator(tasks, 10).get_page(request.GET.get("page"))
    return render(request, "tasks/task_list.html", {"form": form, "page": page})


@login_required
def board(request):
    only_mine = request.GET.get("mine") == "1"
    grouped = task_repository.grouped_by_status(user=request.user, only_mine=only_mine)
    columns = []
    for value, label in Task.Status.choices:
        tasks = grouped[value]
        for task in tasks:
            task.user_can_edit = task.can_edit(request.user)
        columns.append({"value": value, "label": label, "tasks": tasks})
    return render(
        request,
        "tasks/board.html",
        {"columns": columns, "only_mine": only_mine, "statuses": Task.Status.choices},
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET", "POST"])
def task_create(request):
    initial = {}
    if request.GET.get("assign") == "me":
        initial["assigned_to"] = request.user
    form = TaskForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        task = TaskService().create_task(actor=request.user, data=form.cleaned_data)
        messages.success(request, f"Task “{task.title}” was created.")
        return redirect(task)
    return render(request, "tasks/task_form.html", {"form": form, "is_new": True})


@login_required
def task_detail(request, pk):
    task = _get_task_or_404(pk)
    context = {
        "task": task,
        "comments": comment_repository.for_task(task),
        "activity": activity_repository.for_task(task),
        "comment_form": CommentForm(),
        "can_edit": task.can_edit(request.user),
        "can_delete": task.can_delete(request.user),
        "statuses": Task.Status.choices,
    }
    return render(request, "tasks/task_detail.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def task_edit(request, pk):
    task = _get_task_or_404(pk)
    if not task.can_edit(request.user):
        messages.error(request, "Only the creator or the assignee can edit this task.")
        return redirect(task)
    form = TaskForm(request.POST or None, instance=task)
    if request.method == "POST" and form.is_valid():
        updated = TaskService().update_task(actor=request.user, task_id=pk, data=form.cleaned_data)
        messages.success(request, f"Task “{updated.title}” was updated.")
        return redirect(updated)
    return render(request, "tasks/task_form.html", {"form": form, "task": task, "is_new": False})


@login_required
@require_http_methods(["GET", "POST"])
def task_delete(request, pk):
    task = _get_task_or_404(pk)
    if not task.can_delete(request.user):
        messages.error(request, "Only the creator of this task can delete it.")
        return redirect(task)
    if request.method == "POST":
        title = TaskService().delete_task(actor=request.user, task_id=pk)
        messages.success(request, f"Task “{title}” was deleted.")
        return redirect("tasks:list")
    return render(request, "tasks/task_confirm_delete.html", {"task": task})


@login_required
@require_POST
def task_change_status(request, pk):
    task = _get_task_or_404(pk)
    if not task.can_edit(request.user):
        messages.error(request, "Only the creator or the assignee can change the status.")
        return _redirect_back(request, task)
    try:
        updated = TaskService().change_status(
            actor=request.user, task_id=pk, new_status=request.POST.get("status", "")
        )
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, f"“{updated.title}” is now {updated.get_status_display()}.")
    return _redirect_back(request, task)


@login_required
@require_POST
def comment_add(request, pk):
    task = _get_task_or_404(pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        TaskService().add_comment(actor=request.user, task_id=pk, body=form.cleaned_data["body"])
        messages.success(request, "Comment added.")
    else:
        messages.error(request, "Please write something before posting a comment.")
    return redirect(f"{task.get_absolute_url()}#comments")


# ---------------------------------------------------------------------------
# Notifications (produced by NotificationObserver)
# ---------------------------------------------------------------------------
@login_required
def notification_list(request):
    page = Paginator(notification_repository.for_user(request.user), 15).get_page(request.GET.get("page"))
    return render(request, "tasks/notifications.html", {"page": page})


@login_required
@require_POST
def notification_open(request, pk):
    notification = notification_repository.get_for_user(request.user, pk)
    if notification is None:
        raise Http404("Notification not found")
    notification_repository.mark_read(notification)
    if notification.task_id:
        return redirect("tasks:detail", pk=notification.task_id)
    messages.info(request, f"“{notification.task_title}” no longer exists.")
    return redirect("tasks:notifications")


@login_required
@require_POST
def notification_mark_all_read(request):
    count = notification_repository.mark_all_read(request.user)
    messages.success(request, f"Marked {count} notification(s) as read.")
    return redirect("tasks:notifications")


# ---------------------------------------------------------------------------
# System information & health check (useful for the Docker demonstration)
# ---------------------------------------------------------------------------
def _database_info():
    db = settings.DATABASES["default"]
    info = {
        "vendor": connection.vendor,
        "engine": "PostgreSQL" if connection.vendor == "postgresql" else connection.vendor.title(),
        "host": db.get("HOST") or "local file",
        "port": db.get("PORT") or "—",
        "name": str(db.get("NAME")),
        "connected": False,
        "server_version": "",
        "error": "",
    }
    try:
        with connection.cursor() as cursor:
            if connection.vendor == "postgresql":
                cursor.execute("SELECT version()")
            elif connection.vendor == "sqlite":
                cursor.execute("SELECT 'SQLite ' || sqlite_version()")
            else:
                cursor.execute("SELECT 1")
            info["server_version"] = str(cursor.fetchone()[0])
        info["connected"] = True
    except Exception as error:  # noqa: BLE001
        info["error"] = str(error)
    return info


@login_required
def system_info(request):
    publisher = get_task_event_publisher()
    observers = [
        {"name": type(o).__name__, "doc": (type(o).__doc__ or "").strip().splitlines()[0]}
        for o in publisher.observers
    ]
    context = {
        "db": _database_info(),
        "container_hostname": socket.gethostname(),
        "observers": observers,
        "observer_setting": ",".join(settings.TASK_OBSERVERS),
        "email_backend": settings.EMAIL_BACKEND.rsplit(".", 2)[-2],
        "debug": settings.DEBUG,
        "python_version": platform.python_version(),
        "django_version": django.get_version(),
        "counts": {
            "Tasks": task_repository.count(),
            "Comments": comment_repository.count(),
            "Notifications": notification_repository.count(),
            "Activity log entries": activity_repository.count(),
        },
        "now": timezone.localtime(),
        "time_zone": settings.TIME_ZONE,
    }
    return render(request, "tasks/system_info.html", context)


@require_GET
def health_check(request):
    """JSON health check used by the Docker HEALTHCHECK and the demo."""
    db = _database_info()
    payload = {
        "status": "ok" if db["connected"] else "error",
        "database": "connected" if db["connected"] else "unreachable",
        "db_engine": db["vendor"],
        "db_host": db["host"],
        "container": socket.gethostname(),
        "time": timezone.now().isoformat(),
    }
    if db["error"]:
        payload["error"] = db["error"]
    return JsonResponse(payload, status=200 if db["connected"] else 503)
