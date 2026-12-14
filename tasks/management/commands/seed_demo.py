"""
Load demo users and tasks so the system can be demonstrated immediately.

Demo data is created THROUGH TaskService, so the Observer pattern runs
and fills the activity log and notifications exactly like real use.
(E-mail is switched off while seeding to keep the startup log readable.)

Runs automatically at container start when SEED_DEMO_DATA=true.
It only seeds once: if the demo user "alice" exists, it does nothing.
"""
import os
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tasks.models import Task
from tasks.observers import build_publisher
from tasks.services import TaskService

DEMO_USERS = [
    ("alice", "Alice", "Reyes"),
    ("ben", "Ben", "Cruz"),
    ("carla", "Carla", "Santos"),
]

# (title, description, creator, assignee, priority, due in days, final status)
DEMO_TASKS = [
    ("Set up Docker Compose environment",
     "Create the Dockerfile and docker-compose.yml with a web service and a PostgreSQL service.",
     "alice", "ben", "high", -3, "done"),
    ("Design the database schema for tasks",
     "Tables for tasks, comments, notifications and the activity log.",
     "alice", "ben", "high", -5, "done"),
    ("Implement Observer-based notifications",
     "Notify the creator and assignee whenever a task is created, assigned, updated or commented on.",
     "alice", "ben", "urgent", 2, "in_progress"),
    ("Write README setup instructions",
     "Prerequisites, .env setup, docker compose up --build, and troubleshooting.",
     "alice", "carla", "medium", 4, "in_progress"),
    ("Test the task assignment workflow",
     "Create a task, assign it to another user and confirm the notification appears.",
     "ben", "carla", "high", 3, "todo"),
    ("Prepare the demonstration video script",
     "Follow the 17 demonstration items in the project guidelines.",
     "carla", "alice", "medium", 6, "todo"),
    ("Fix overdue badge colour on the board",
     "Overdue cards should show a red badge.",
     "carla", "ben", "low", -1, "todo"),
    ("Verify volume persistence after docker compose down",
     "Data must still be there after stopping and starting the containers.",
     "alice", "carla", "high", -2, "todo"),
    ("Collect screenshots for the documentation",
     "docker build, docker ps, port mapping, volumes and the running app.",
     "ben", "alice", "medium", 7, "todo"),
    ("Draft the final project documentation",
     "Include the Software Design Pattern Implementation section with diagram and code snippets.",
     "alice", "alice", "urgent", 5, "in_progress"),
    ("Update the team on sprint progress",
     "Short summary for the group chat.",
     "carla", None, "low", None, "todo"),
]

DEMO_COMMENTS = [
    ("Implement Observer-based notifications", "ben",
     "The publisher and the three observers are done. Testing e-mail output in the container logs next."),
    ("Implement Observer-based notifications", "alice",
     "Nice! Please also add a test that a failing observer does not break the others."),
    ("Write README setup instructions", "carla",
     "I'll test the steps on a clean machine before we submit."),
    ("Verify volume persistence after docker compose down", "alice",
     "Remember: docker compose down -v deletes the volume, so don't use -v during the demo."),
]


class Command(BaseCommand):
    help = "Creates demo users, tasks and comments (only once)."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(username="alice").exists():
            self.stdout.write("Demo data already present - skipping.")
            return

        password = os.environ.get("DEMO_USER_PASSWORD")
        if not password:
            self.stdout.write(self.style.WARNING("DEMO_USER_PASSWORD is not set - demo data not created."))
            return

        users = {}
        for username, first, last in DEMO_USERS:
            user = User.objects.create_user(
                username=username, password=password, first_name=first,
                last_name=last, email=f"{username}@taskflow.local",
            )
            users[username] = user

        # Same service as the real app, but without the e-mail observer.
        service = TaskService(publisher=build_publisher(["activity_log", "notification"]))
        today = timezone.localdate()
        created = {}
        for title, description, creator, assignee, priority, due_in, final_status in DEMO_TASKS:
            task = service.create_task(
                actor=users[creator],
                data={
                    "title": title,
                    "description": description,
                    "priority": priority,
                    "status": Task.Status.TODO,
                    "due_date": today + timedelta(days=due_in) if due_in is not None else None,
                    "assigned_to": users[assignee] if assignee else None,
                },
            )
            worker = users[assignee] if assignee else users[creator]
            if final_status in ("in_progress", "done"):
                service.change_status(actor=worker, task_id=task.pk, new_status="in_progress")
            if final_status == "done":
                service.change_status(actor=worker, task_id=task.pk, new_status="done")
            created[title] = task

        for title, author, body in DEMO_COMMENTS:
            service.add_comment(actor=users[author], task_id=created[title].pk, body=body)

        self.stdout.write(self.style.SUCCESS(
            f"Demo data created: {len(users)} users, {len(DEMO_TASKS)} tasks, {len(DEMO_COMMENTS)} comments."
        ))
