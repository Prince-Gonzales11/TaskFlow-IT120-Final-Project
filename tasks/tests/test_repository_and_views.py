"""Tests for the repository (data access) and the web pages."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tasks.models import Notification, Task
from tasks.repositories import TaskRepository

User = get_user_model()
PASSWORD = "x-test-pass-123"


def make_user(username, **extra):
    return User.objects.create_user(username=username, password=PASSWORD, email=f"{username}@example.com", **extra)


class TaskRepositoryTests(TestCase):
    def setUp(self):
        self.repo = TaskRepository()
        self.alice = make_user("alice")
        self.ben = make_user("ben")
        today = timezone.localdate()
        Task.objects.create(title="Low thing", priority="low", created_by=self.alice, assigned_to=self.ben)
        Task.objects.create(title="Urgent fix", priority="urgent", created_by=self.ben, assigned_to=self.alice)
        Task.objects.create(title="Late report", priority="medium", created_by=self.alice, due_date=today - timedelta(days=2))
        Task.objects.create(title="Finished", priority="high", status="done", created_by=self.alice, due_date=today - timedelta(days=5))

    def test_search_by_text(self):
        titles = [t.title for t in self.repo.search(user=self.alice, query="report")]
        self.assertEqual(titles, ["Late report"])

    def test_scope_assigned_to_me(self):
        titles = [t.title for t in self.repo.search(user=self.alice, scope="assigned")]
        self.assertEqual(titles, ["Urgent fix"])

    def test_overdue_ignores_done_tasks(self):
        titles = [t.title for t in self.repo.search(user=self.alice, scope="overdue")]
        self.assertEqual(titles, ["Late report"])

    def test_sort_by_priority_puts_urgent_first(self):
        tasks = list(self.repo.search(user=self.alice, sort="priority"))
        self.assertEqual(tasks[0].title, "Urgent fix")
        self.assertEqual(tasks[-1].title, "Low thing")

    def test_stats(self):
        stats = self.repo.stats(self.alice)
        self.assertEqual(stats["total"], 4)
        self.assertEqual(stats["done"], 1)
        self.assertEqual(stats["overdue"], 1)
        self.assertEqual(stats["mine_open"], 1)
        self.assertEqual(stats["completion_rate"], 25)

    def test_grouped_by_status_has_every_column(self):
        board = self.repo.grouped_by_status(user=self.alice)
        self.assertEqual(set(board), {"todo", "in_progress", "done"})
        self.assertEqual(len(board["done"]), 1)


class ViewTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice", first_name="Alice")
        self.ben = make_user("ben", first_name="Ben")
        self.carla = make_user("carla", first_name="Carla")
        self.client.login(username="alice", password=PASSWORD)

    def create_task_via_form(self, **overrides):
        data = {"title": "Plan sprint", "description": "", "status": "todo", "priority": "medium", "due_date": "", "assigned_to": self.ben.pk}
        data.update(overrides)
        return self.client.post(reverse("tasks:create"), data)

    def test_pages_require_login(self):
        self.client.logout()
        response = self.client.get(reverse("tasks:dashboard"))
        self.assertRedirects(response, f"{reverse('login')}?next=/")

    def test_main_pages_load(self):
        Task.objects.create(title="Something", created_by=self.alice)
        for name in ["tasks:dashboard", "tasks:list", "tasks:board", "tasks:create", "tasks:notifications", "tasks:system"]:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_signup_creates_and_logs_in_user(self):
        self.client.logout()
        response = self.client.post(reverse("signup"), {
            "username": "dina", "first_name": "Dina", "last_name": "Lopez", "email": "dina@example.com",
            "password1": "Str0ng-pass-word!", "password2": "Str0ng-pass-word!",
        })
        self.assertRedirects(response, reverse("tasks:dashboard"))
        self.assertTrue(User.objects.filter(username="dina").exists())

    def test_create_task_through_the_form(self):
        response = self.create_task_via_form()
        task = Task.objects.get(title="Plan sprint")
        self.assertRedirects(response, task.get_absolute_url())
        self.assertEqual(task.created_by, self.alice)
        self.assertTrue(Notification.objects.filter(recipient=self.ben, task=task).exists())

    def test_due_date_in_the_past_is_rejected(self):
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        response = self.create_task_via_form(due_date=yesterday)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cannot be in the past")
        self.assertFalse(Task.objects.exists())

    def test_assignee_can_change_status(self):
        task = Task.objects.create(title="Fix bug", created_by=self.carla, assigned_to=self.alice)
        self.client.post(reverse("tasks:change_status", args=[task.pk]), {"status": "done"})
        task.refresh_from_db()
        self.assertEqual(task.status, "done")

    def test_outsider_cannot_edit_or_delete(self):
        task = Task.objects.create(title="Private", created_by=self.ben, assigned_to=self.carla)
        self.client.post(reverse("tasks:edit", args=[task.pk]), {"title": "Hacked", "status": "todo", "priority": "low"})
        self.client.post(reverse("tasks:delete", args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.title, "Private")

    def test_creator_can_delete(self):
        task = Task.objects.create(title="Temporary", created_by=self.alice)
        response = self.client.post(reverse("tasks:delete", args=[task.pk]))
        self.assertRedirects(response, reverse("tasks:list"))
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())

    def test_comment_is_saved(self):
        task = Task.objects.create(title="Discuss", created_by=self.ben)
        self.client.post(reverse("tasks:comment_add", args=[task.pk]), {"body": "Looks good"})
        self.assertEqual(task.comments.get().body, "Looks good")

    def test_mark_all_notifications_read(self):
        self.client.logout()
        self.client.login(username="ben", password=PASSWORD)
        Notification.objects.create(recipient=self.ben, task_title="x", event_type="created", message="hello")
        self.client.post(reverse("tasks:notifications_read_all"))
        self.assertFalse(Notification.objects.filter(recipient=self.ben, is_read=False).exists())

    def test_health_check_reports_database(self):
        self.client.logout()
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["database"], "connected")
