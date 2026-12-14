# TaskFlow — Demonstration Video Script

Target length: **12–15 minutes**. Follows the 17 demonstration items in Section VI of the project guidelines, in order.
Split the parts among the group (M1, M2, M3) so **every member speaks** (guideline IX-13).

**Before recording**

* Docker Desktop is running. Close other apps that use port 8000.
* Start from a clean state so the build is shown live: `docker compose down -v` (only before recording!).
* Use a terminal with a large font, and a browser window side by side.
* Have the code editor open on `tasks/observers/base.py` and `tasks/services.py`.

---

## Part A — System and Design Pattern (M1, ~6 min)

**1. Introduce the system**
> "Our system is TaskFlow, a Task Management System. Team members create tasks, assign them to each other and track them from To Do to In Progress to Done. Everyone involved is notified automatically, and every change is recorded."

Show (after Part B starts the containers, or reorder): login page → dashboard → task list with filters → board → create a task → task details with comments and activity history.

**2. Identify the design pattern**
> "We implemented the Observer design pattern. We also used the Repository pattern to separate database access."

**3. Purpose and why it fits**
> "The Observer pattern lets one object, the Subject, notify many Observers when something changes, without knowing what they are. A task system is all about reacting to changes: when a task is assigned, the assignee must be told; when the status changes, the creator must be told; and every change must be logged. Without the pattern, TaskService would have to call the log, the notification and the e-mail code directly. With it, the service only says 'this happened'."

**4. Show the diagram**
Open `docs/diagrams/observer_class_diagram.png`. Point to: TaskService → TaskEventPublisher (Subject) → TaskObserver interface → the 3 concrete observers; TaskEvent is the message.
Then `docs/diagrams/observer_sequence_diagram.png`: one `notify()` call reaches all three observers.

**5. Show the source code**
* `tasks/observers/base.py`: `TaskObserver.update()` (abstract), `TaskEventPublisher.attach/detach/notify`
* `tasks/observers/notification_observer.py`: a concrete observer
* `tasks/services.py`: `change_status()` ends with `self._publish(TaskEventType.STATUS_CHANGED, ...)`. The service never mentions notifications or e-mail.
* `tasks/observers/registry.py`: observers are attached from `TASK_OBSERVERS`

**6. Demonstrate it working**
1. Log in as **alice**, create a task assigned to **Ben**.
2. In a second (private/incognito) window, log in as **ben**. The bell shows a new notification, created by `NotificationObserver`.
3. As Ben, move the task to *In Progress* on the board.
4. Back as Alice: a new notification ("Ben Cruz moved … from To Do to In Progress"), and the task's **Activity history** shows the change (`ActivityLogObserver`).
5. In the terminal: `docker compose logs --tail=40 web` shows the e-mail printed by `EmailObserver` and the log line `notifying 3 observer(s)`.
6. Open **System Info**: it lists the 3 active observers.

*Optional flexibility demo* (without opening `.env`, which would show the passwords on camera):
```powershell
$env:TASK_OBSERVERS="activity_log,notification"; docker compose up -d
```
Change a task status: the log says `notifying 2 observer(s)` and no e-mail appears, but notifications still work. No code was changed. Switch it back with `Remove-Item Env:TASK_OBSERVERS; docker compose up -d`.

**7. How it improves the system**
> "Adding a new reaction, like an SMS or Slack message, only needs a new observer class and one entry in the registry. TaskService doesn't change. Each observer has one job, so it's easy to test: we have automated tests that check every observer gets the event and that a broken observer doesn't stop the others."

---

## Part B — Docker Implementation (M2 and M3, ~7 min)

**8. Containerization and why Docker** (M2)
> "Containerization packages an application with everything it needs: runtime, libraries and configuration. A virtual machine virtualizes hardware and runs a full guest OS. Containers share the host's kernel, so they are much lighter, start in seconds and run the same on every machine. The Docker client sends commands to the Docker daemon, which builds images and runs containers. Images come from registries such as Docker Hub."

**9. Explain the Dockerfile** (M2)
Open `Dockerfile` and walk through it: base image `python:3.12-slim` → `WORKDIR` → copy `requirements.txt` and install first (layer caching) → copy source → collectstatic + non-root user → `EXPOSE 8000` → `HEALTHCHECK` → `ENTRYPOINT` (`entrypoint.sh`) + `CMD` (Gunicorn).

**10. Build the image** (M2)
```bash
docker --version
docker compose version
docker build -t taskflow-web:1.0 .
docker images
```

**11. Run with Docker Compose** (M2)
Open `docker-compose.yml`: services `db` and `web`, `env_file`, `ports`, `volumes`, `networks`, `depends_on: service_healthy`.
```bash
cp .env.example .env        # already done
docker compose up --build -d
docker compose ps
```

**12. Running containers with the Docker CLI** (M3)
```bash
docker ps
docker ps -a
```

**13. Port mapping** (M3)
Point at `0.0.0.0:8000->8000/tcp` in `docker ps`. Open http://localhost:8000. Note that the database has **no** published port: it can only be reached from inside the Compose network.

**14. Volumes and persistence** (M3)
```bash
docker volume ls
docker volume inspect taskflow_postgres_data
```
Create a task named "Persistence test", then:
```bash
docker compose down
docker ps -a            # containers are gone
docker compose up -d
```
Refresh the browser: **the task is still there.** Explain: the database files live in the named volume, not inside the container.

**15. Container lifecycle** (M3)
```bash
docker logs taskflow_web
docker inspect -f '{{json .NetworkSettings.Ports}}' taskflow_web     # port mapping
docker inspect -f '{{.State.Status}} / {{.State.Health.Status}}' taskflow_web
docker inspect -f '{{range .Mounts}}{{.Name}} -> {{.Destination}}{{end}}' taskflow_db
# Do NOT scroll the full `docker inspect taskflow_web` output on camera: its "Env" section
# prints the passwords and secret key from .env. Explain instead that they are injected at
# run time from .env and are not inside the image or the repository.
docker stop taskflow_web             # browser: site can't be reached
docker ps -a                         # status: Exited
docker start taskflow_web            # site works again
docker run -d --name taskflow_standalone -p 8001:8000 -e DJANGO_SECRET_KEY=demo-only taskflow-web:1.0
docker stop taskflow_standalone
docker rm taskflow_standalone        # remove a container
```

**16. App and database communicate** (M3)
```bash
curl http://localhost:8000/health/
docker compose exec db psql -U taskflow_user -d taskflow_db -c "SELECT id, title, status FROM tasks_task ORDER BY id DESC LIMIT 5;"
docker network inspect taskflow_net
```
Also open **System Info**: "Database container ● Connected", host `db`, PostgreSQL version. The rows from `psql` match the tasks in the browser.
Optional: `docker compose exec web python manage.py test -v 2` (lists all 34 tests; ends with `OK`).

**17. Advantages and limitations** (M1 or all)
* **Advantages:** same environment on every member's laptop ("works on my machine" solved), one command to start everything, the database is isolated and private, data persists in volumes, easy to scale or move to a server or CI/CD pipeline, and each service can be updated separately.
* **Limitations:** images take disk space and the first build needs the internet; Docker Desktop uses a lot of RAM on Windows/macOS; there's a learning curve; containers share the host kernel, so isolation is weaker than a VM; `docker compose down -v` deletes data, so backups are still needed; e-mail uses the console backend and observers run synchronously (a real deployment would use an SMTP server and a task queue).

Close: "Thank you. All source code, the Dockerfile, the Compose file and the documentation are in our GitHub repository."

---

## Cleanup after recording
```bash
docker compose down          # keeps data
# docker compose down -v     # also deletes the database volume
```
