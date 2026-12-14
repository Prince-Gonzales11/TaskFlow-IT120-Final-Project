# TaskFlow — Dockerized Task Management System

**IT 120 – Integrative Programming and Technologies 2 · Final Project (Option 2: New System)**

TaskFlow is a web-based **Task Management System** for small teams. Users create tasks, assign them to teammates, and track progress from *To Do* through *In Progress* to *Done*. Every change automatically notifies the people involved and is recorded in an activity history.

The app runs as **two Docker containers managed by Docker Compose**: a Django web application and a PostgreSQL database. It implements the **Observer design pattern**, with the **Repository pattern** as a supporting pattern.

![Docker architecture](docs/diagrams/docker_architecture.png)

## Deliverables

| Deliverable | Where |
|---|---|
| 1. Source code | This repository (`config/`, `accounts/`, `tasks/`, `templates/`, `static/`) |
| 2. Dockerfile | [`Dockerfile`](Dockerfile) |
| 3. Docker Compose file | [`docker-compose.yml`](docker-compose.yml) (+ optional [`docker-compose.dev.yml`](docker-compose.dev.yml)) |
| 4. Documentation (PDF) | [`docs/TaskFlow_Documentation.pdf`](docs/TaskFlow_Documentation.pdf) — includes the *Software Design Pattern Implementation* section |
| 5. Screenshots | [`docs/screenshots/docker/`](docs/screenshots/docker/) (Docker evidence, indexed in [`docs/SCREENSHOT_CHECKLIST.md`](docs/SCREENSHOT_CHECKLIST.md)) and [`docs/screenshots/app/`](docs/screenshots/app/) |
| 6. GitHub repository | This repository, with this README |
| 7. Demonstration video | *[YouTube link — Public or Unlisted]* |

---

## Features

| Area | What it does |
|---|---|
| Accounts | Sign up, log in, log out (Django authentication); admin panel for staff |
| Task creation | Title, description, status, priority (Low/Medium/High/Urgent), due date, assignee |
| Assignment | Assign or reassign a task to any team member |
| Tracking | Dashboard with statistics and progress bar, a searchable/filterable task list, and a Kanban board |
| Status updates | One-click status changes on the board and the task page; completion time recorded |
| Comments | Team discussion on every task |
| Notifications | In-app notifications with an unread badge (created by `NotificationObserver`) |
| Activity history | Audit trail of every change (written by `ActivityLogObserver`) |
| E-mail | E-mail per event, printed to the container log (sent by `EmailObserver`) |
| Permissions | Only the creator/assignee can edit a task; only the creator can delete it |
| Overdue tracking | Overdue and due-soon tasks are highlighted |
| System Info page | Shows the container hostname, the database connection and the active observers |
| `/health/` | JSON health check used by Docker's `HEALTHCHECK` |

## Technologies

| Layer | Technology |
|---|---|
| Language / framework | Python 3.12, Django 5.2 (LTS) |
| Web server | Gunicorn (WSGI), WhiteNoise for static files |
| Database | PostgreSQL 16 (`postgres:16-alpine` image) |
| Containerization | Docker, Docker Compose |
| Front end | Django templates, hand-written CSS (no external CDN, so it works offline) |

## Software Design Pattern: Observer

The **Observer pattern** lets an object (the *Subject*) notify many other objects (the *Observers*) when something happens, without knowing what those objects are.

In TaskFlow, when a task is created, assigned, updated, commented on, moved to another status, or deleted, `TaskService` publishes **one** `TaskEvent`. The `TaskEventPublisher` (Subject) forwards it to every subscribed observer:

| Observer | Reaction |
|---|---|
| `ActivityLogObserver` | Saves an entry in the activity history |
| `NotificationObserver` | Creates an in-app notification for the creator/assignee |
| `EmailObserver` | Sends an e-mail (printed in `docker compose logs web`) |

The observers are chosen with the environment variable `TASK_OBSERVERS` in `.env`. Removing `email` from it turns e-mails off without changing any code.

```python
# tasks/services.py — the service only publishes; it doesn't know who listens
self.publisher.notify(TaskEvent(event_type=TaskEventType.STATUS_CHANGED, task=task, actor=actor,
                                changes={"status": (old_status, new_status)}))

# tasks/observers/base.py — the Subject
def notify(self, event):
    for observer in list(self._observers):
        with transaction.atomic():
            observer.update(event)
```

Where to find it in the code:

```
tasks/observers/base.py                  TaskEvent, TaskObserver (interface), TaskEventPublisher (Subject)
tasks/observers/activity_log_observer.py ActivityLogObserver
tasks/observers/notification_observer.py NotificationObserver
tasks/observers/email_observer.py        EmailObserver
tasks/observers/registry.py              builds the publisher from TASK_OBSERVERS
tasks/services.py                        TaskService – publishes the events
tasks/repositories.py                    Repository pattern (supporting) – all database queries
tasks/tests/test_observer_pattern.py     automated tests for the pattern
```

See `docs/diagrams/observer_class_diagram.png` and `docs/diagrams/observer_sequence_diagram.png` for the diagrams.

---

## Prerequisites

* **Docker Desktop** (Windows/macOS) or **Docker Engine + Docker Compose plugin** (Linux)
* **Git** (to clone the repository)

Check that they are installed:

```bash
docker --version
docker compose version
```

## Quick start

```bash
# 1. Clone the repository and open the project folder (the one that contains docker-compose.yml)
git clone https://github.com/Prince-Gonzales11/TaskFlow-IT120-Final-Project.git
cd TaskFlow-IT120-Final-Project

# 2. Create your environment file from the template
cp .env.example .env            # Windows (PowerShell/CMD): copy .env.example .env

# 3. (Recommended) open .env and change the passwords and DJANGO_SECRET_KEY

# 4. Build the image and start both containers in the background
docker compose up --build -d

# 5. Check that both containers are running (and become "healthy")
docker compose ps
```

Open **http://localhost:8000** in your browser.

The first start takes a minute: Docker downloads the base images, builds the web image, waits for PostgreSQL, creates the tables, the admin account and the demo data.

### Accounts created on first start

| Username | Password | Role |
|---|---|---|
| `admin` | value of `DJANGO_SUPERUSER_PASSWORD` in `.env` | Administrator (can open `/admin/`) |
| `alice`, `ben`, `carla` | value of `DEMO_USER_PASSWORD` in `.env` | Demo team members with sample tasks |

To start with an empty system, set `SEED_DEMO_DATA=false` in `.env` **before** the first start.

---

## Environment variables

All configuration comes from `.env`. The real `.env` is **not** committed (`.gitignore`); `.env.example` is the template.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Django's secret key (keep it secret) |
| `DJANGO_DEBUG` | `false` for the demonstration |
| `DJANGO_ALLOWED_HOSTS` | Hosts allowed to access the app |
| `WEB_PORT` | Host port mapped to the container's port 8000 (default `8000`) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database credentials, used by **both** containers |
| `DJANGO_SUPERUSER_USERNAME/EMAIL/PASSWORD` | Admin account created on first start |
| `SEED_DEMO_DATA`, `DEMO_USER_PASSWORD` | Load demo users and tasks |
| `TASK_OBSERVERS` | Observers to attach: `activity_log,notification,email` |
| `EMAIL_BACKEND` | Console backend: e-mails are printed in the container log |

No password or secret key is stored in the repository. With `DJANGO_DEBUG=false`, the application refuses to start unless `DJANGO_SECRET_KEY` is set in the environment.

`POSTGRES_HOST=db` is set in `docker-compose.yml`. `db` is the database **service name**, which Docker's internal DNS resolves on the `taskflow_net` network.

## Docker configuration overview

| Item | Where | Value |
|---|---|---|
| Web image | `Dockerfile` | `taskflow-web:1.0` (Python 3.12 slim, non-root user, Gunicorn) |
| Database image | `docker-compose.yml` | `postgres:16-alpine` |
| Containers | `docker-compose.yml` | `taskflow_web`, `taskflow_db` |
| Port mapping | `docker-compose.yml` | `8000:8000` (host:container). The DB port is **not** published |
| Network | `docker-compose.yml` | `taskflow_net` (bridge) |
| Volume | `docker-compose.yml` | `taskflow_postgres_data` → `/var/lib/postgresql/data` |
| Health checks | `Dockerfile` / compose | web: `GET /health/` · db: `pg_isready` |
| Startup script | `entrypoint.sh` | wait for DB → migrate → create admin → seed demo data → start Gunicorn |

---

## Docker command reference

### Images and Compose

```bash
docker --version                    # Docker version
docker compose version              # Docker Compose version
docker compose up --build -d        # build + start all services in the background
docker compose ps                   # list the services of this project
docker images                       # list images (taskflow-web:1.0, postgres:16-alpine)
docker compose logs                 # logs of all services
docker compose logs -f web          # follow the web logs (observer + e-mail output)
docker compose down                 # stop and remove containers (DATA IS KEPT)
```

### Container lifecycle (single containers)

```bash
docker ps                           # running containers
docker ps -a                        # all containers, including stopped ones
docker logs taskflow_web            # logs of one container
docker inspect taskflow_web         # full configuration (ports, env, mounts, network)
docker stop taskflow_web            # stop the container
docker start taskflow_web           # start it again
docker restart taskflow_web         # restart
```

### Building and running the image without Compose

```bash
docker build -t taskflow-web:1.0 .
docker run -d --name taskflow_standalone -p 8001:8000 -e DJANGO_SECRET_KEY=demo-only taskflow-web:1.0
# open http://localhost:8001  (without POSTGRES_HOST the app uses a built-in SQLite file)
docker logs taskflow_standalone
docker stop taskflow_standalone
docker rm taskflow_standalone       # remove the stopped container
```

### Volumes and data persistence

```bash
docker volume ls                                 # shows taskflow_postgres_data
docker volume inspect taskflow_postgres_data     # where Docker stores the data

# Persistence test: create a task in the browser, then
docker compose down
docker compose up -d
# the task is still there, because the data lives in the volume, not in the container

docker compose down -v      # WARNING: -v also deletes the volume (all data is lost)
```

### Checking that the containers talk to each other

```bash
curl http://localhost:8000/health/               # {"status": "ok", "database": "connected", ...}
docker compose exec web python manage.py wait_for_db
docker compose exec db psql -U taskflow_user -d taskflow_db -c "SELECT id, title, status FROM tasks_task;"
docker network inspect taskflow_net              # both containers are attached
```

(Use your own `POSTGRES_USER` / `POSTGRES_DB` values if you changed them.)

### Running the automated tests inside the container

```bash
docker compose exec web python manage.py test          # add -v 2 to list every test by name
```

There are 34 tests covering the Observer pattern, the repository and the web pages.

### Optional: database viewer (Adminer)

```bash
docker compose --profile tools up -d     # http://localhost:8080
# System: PostgreSQL · Server: db · Username/Password/Database: values from .env
```

### Optional: development mode with a bind mount

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Your project folder is mounted into the container, so code changes reload automatically.

---

## Screenshots

Full evidence (23 screenshots) is in [`docs/screenshots/docker/`](docs/screenshots/docker/) and indexed in [`docs/SCREENSHOT_CHECKLIST.md`](docs/SCREENSHOT_CHECKLIST.md).

**Image built and both containers started with Docker Compose**

![docker compose up --build -d](docs/screenshots/docker/02_build.png)

**Both services healthy; port 8000 mapped to the web container**

![docker compose ps](docs/screenshots/docker/04_compose_ps.png)

**Application reached through the mapped port**

![Browser at localhost:8000](docs/screenshots/docker/06_browser_localhost.png)

**Observer pattern at work: one status change, three observers, and the e-mail in the log**

![docker compose logs web](docs/screenshots/docker/09_logs.png)

---

## Project structure

```
taskflow/
├── Dockerfile                 # web image definition
├── docker-compose.yml         # web + db services, network, volume
├── docker-compose.dev.yml     # optional development override (bind mount)
├── entrypoint.sh              # container startup script
├── .env.example               # environment variable template (copy to .env)
├── .dockerignore / .gitignore / .gitattributes
├── requirements.txt
├── manage.py
├── config/                    # Django settings (read from environment variables), URLs, WSGI
├── accounts/                  # sign-up
├── tasks/
│   ├── models.py              # Task, Comment, Notification, ActivityLog
│   ├── repositories.py        # Repository pattern
│   ├── services.py            # TaskService (business logic, publishes events)
│   ├── observers/             # Observer pattern
│   ├── views.py, urls.py, forms.py
│   ├── management/commands/   # wait_for_db, ensure_admin, seed_demo
│   └── tests/                 # automated tests
├── templates/                 # HTML templates
├── static/                    # CSS and icons
└── docs/
    ├── TaskFlow_Documentation.pdf   # project documentation (PDF deliverable)
    ├── diagrams/              # architecture, class and sequence diagrams (PNG + SVG)
    ├── screenshots/docker/    # Docker evidence screenshots (build, containers, ports, volume, lifecycle)
    ├── screenshots/app/       # application screenshots
    ├── DEMO_SCRIPT.md         # script for the demonstration video
    └── SCREENSHOT_CHECKLIST.md
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `Set POSTGRES_PASSWORD in the .env file` | You skipped `cp .env.example .env` |
| `port is already allocated` | Another program uses port 8000. Set `WEB_PORT=8081` in `.env`, then open http://localhost:8081 |
| Web container keeps restarting | Run `docker compose logs web` to see the error |
| Changed DB password but login to DB fails | The volume keeps the old password. Reset with `docker compose down -v` (deletes data), then `docker compose up -d` |
| `exec /app/entrypoint.sh: no such file or directory` (Windows) | Line endings: `.gitattributes` prevents this. Re-clone, or convert `entrypoint.sh` to LF |
| Code changes don't appear | Rebuild: `docker compose up --build -d` |

## Group members

| Member | Role |
|---|---|
| Romeo C. Gucela Jr. | Member 1 – Backend & design pattern |
| Sean Charnel R. Morales | Member 2 – Docker & deployment |
| Prince Johnard Gonzales | Member 3 – Front end, testing & documentation |

**Instructor:** Joshua Tubo

---
Caraga State University · College of Computing and Information Sciences · IT 120 · 1st Semester 2026–2027

Contributor: Romeo Gucela

Contributor: Sean Morales

Contributor: Sean Morales
