"""Tests that prove the Observer pattern works as designed."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from tasks.models import ActivityLog, Notification, Task, TaskEventType
from tasks.observers import (
    ActivityLogObserver,
    EmailObserver,
    NotificationObserver,
    TaskEvent,
    TaskEventPublisher,
    TaskObserver,
    build_publisher,
)
from tasks.services import TaskService

User = get_user_model()


class SpyObserver(TaskObserver):
    """Test double that remembers every event it receives."""

    def __init__(self):
        self.events = []

    def update(self, event):
        self.events.append(event)


class BrokenObserver(TaskObserver):
    def update(self, event):
        raise RuntimeError("this observer is broken")


def make_user(username, **extra):
    return User.objects.create_user(username=username, password="x-test-pass-123", email=f"{username}@example.com", **extra)


class PublisherTests(TestCase):
    """The Subject: attach / detach / notify."""

    def setUp(self):
        self.alice = make_user("alice", first_name="Alice", last_name="Reyes")
        self.task = Task.objects.create(title="Write tests", created_by=self.alice)
        self.event = TaskEvent(TaskEventType.CREATED, self.task, self.alice)

    def test_notify_reaches_every_attached_observer(self):
        publisher, spy1, spy2 = TaskEventPublisher(), SpyObserver(), SpyObserver()
        publisher.attach(spy1)
        publisher.attach(spy2)
        publisher.notify(self.event)
        self.assertEqual(spy1.events, [self.event])
        self.assertEqual(spy2.events, [self.event])

    def test_detached_observer_is_not_notified(self):
        publisher, spy = TaskEventPublisher(), SpyObserver()
        publisher.attach(spy)
        publisher.detach(spy)
        publisher.notify(self.event)
        self.assertEqual(spy.events, [])

    def test_attaching_twice_does_not_duplicate(self):
        publisher, spy = TaskEventPublisher(), SpyObserver()
        publisher.attach(spy)
        publisher.attach(spy)
        self.assertEqual(len(publisher.observers), 1)

    def test_failing_observer_does_not_stop_the_others(self):
        publisher, spy = TaskEventPublisher(), SpyObserver()
        publisher.attach(BrokenObserver())
        publisher.attach(spy)
        with self.assertLogs("tasks.observers", level="ERROR"):
            publisher.notify(self.event)
        self.assertEqual(len(spy.events), 1)

    def test_build_publisher_reads_observer_names(self):
        publisher = build_publisher(["activity_log", "email"])
        self.assertEqual(
            [type(o) for o in publisher.observers], [ActivityLogObserver, EmailObserver]
        )

    @override_settings(TASK_OBSERVERS=["notification", "does_not_exist"])
    def test_unknown_observer_names_are_ignored(self):
        with self.assertLogs("tasks.observers", level="WARNING"):
            publisher = build_publisher()
        self.assertEqual([type(o) for o in publisher.observers], [NotificationObserver])


class ServicePublishesEventsTests(TestCase):
    """The TaskService publishes events; the concrete observers react."""

    def setUp(self):
        self.alice = make_user("alice", first_name="Alice", last_name="Reyes")
        self.ben = make_user("ben", first_name="Ben", last_name="Cruz")
        self.carla = make_user("carla", first_name="Carla", last_name="Santos")
        self.spy = SpyObserver()
        publisher = build_publisher(["activity_log", "notification", "email"])
        publisher.attach(self.spy)
        self.service = TaskService(publisher=publisher)

    def create_task(self, **data):
        defaults = {"title": "Prepare report", "priority": "high", "status": "todo", "assigned_to": self.ben}
        defaults.update(data)
        return self.service.create_task(actor=self.alice, data=defaults)

    def test_create_publishes_created_event(self):
        self.create_task()
        self.assertEqual([e.event_type for e in self.spy.events], [TaskEventType.CREATED])

    def test_assignee_is_notified_but_not_the_creator(self):
        task = self.create_task()
        self.assertTrue(Notification.objects.filter(recipient=self.ben, task=task).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.alice).exists())

    def test_activity_log_records_creation(self):
        task = self.create_task()
        log = ActivityLog.objects.get(task=task)
        self.assertEqual(log.event_type, TaskEventType.CREATED)
        self.assertIn("Alice Reyes created “Prepare report”", log.description)
        self.assertIn("Ben Cruz", log.description)

    def test_email_observer_sends_email_to_assignee(self):
        self.create_task()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ben@example.com"])
        self.assertIn("[TaskFlow]", mail.outbox[0].subject)

    def test_status_change_notifies_creator(self):
        task = self.create_task()
        self.service.change_status(actor=self.ben, task_id=task.pk, new_status="in_progress")
        note = Notification.objects.filter(recipient=self.alice).latest("created_at")
        self.assertEqual(note.event_type, TaskEventType.STATUS_CHANGED)
        self.assertIn("from To Do to In Progress", note.message)

    def test_done_sets_completed_at(self):
        task = self.create_task()
        self.service.change_status(actor=self.ben, task_id=task.pk, new_status="done")
        task.refresh_from_db()
        self.assertIsNotNone(task.completed_at)

    def test_reassignment_notifies_new_and_previous_assignee(self):
        task = self.create_task()
        self.service.update_task(actor=self.alice, task_id=task.pk, data={"assigned_to": self.carla})
        self.assertTrue(Notification.objects.filter(recipient=self.carla, event_type=TaskEventType.ASSIGNED).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.ben, event_type=TaskEventType.ASSIGNED).exists())

    def test_update_publishes_one_event_per_kind_of_change(self):
        task = self.create_task()
        self.spy.events.clear()
        self.service.update_task(
            actor=self.alice,
            task_id=task.pk,
            data={"status": "in_progress", "priority": "urgent", "due_date": timezone.localdate() + timedelta(days=3)},
        )
        self.assertEqual(
            [e.event_type for e in self.spy.events],
            [TaskEventType.STATUS_CHANGED, TaskEventType.UPDATED],
        )

    def test_update_without_changes_publishes_nothing(self):
        task = self.create_task()
        self.spy.events.clear()
        self.service.update_task(actor=self.alice, task_id=task.pk, data={"title": "Prepare report"})
        self.assertEqual(self.spy.events, [])

    def test_comment_notifies_creator_and_assignee_but_not_author(self):
        task = self.create_task()
        self.service.add_comment(actor=self.carla, task_id=task.pk, body="I can help with this.")
        recipients = set(
            Notification.objects.filter(event_type=TaskEventType.COMMENTED).values_list("recipient__username", flat=True)
        )
        self.assertEqual(recipients, {"alice", "ben"})

    def test_deleted_task_keeps_history(self):
        task = self.create_task()
        self.service.delete_task(actor=self.alice, task_id=task.pk)
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())
        log = ActivityLog.objects.get(event_type=TaskEventType.DELETED)
        self.assertIsNone(log.task)
        self.assertEqual(log.task_title, "Prepare report")
        self.assertTrue(Notification.objects.filter(recipient=self.ben, event_type=TaskEventType.DELETED).exists())
