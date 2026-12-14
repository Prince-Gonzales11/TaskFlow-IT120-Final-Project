# Screenshot Evidence

Evidence for Deliverable 5 (image building, running containers, port mapping, volumes, application accessibility) and for the design pattern working. Every terminal screenshot is a real PowerShell window running the command shown; every browser screenshot is a real Edge window with the address bar visible. They were captured on Dec 11, 2026 from the final code.

## Docker implementation — `docs/screenshots/docker/`

| # | File | Command / what it shows | Requirement covered |
|---|---|---|---|
| 1 | `01_versions.png` | `docker --version`, `docker compose version` | Docker is installed |
| 2 | `02b_docker_build.png` | `docker build -t taskflow-web:1.0 .` | Building the image with the Docker CLI |
| 3 | `02_build.png` | `docker compose up --build -d`: every Dockerfile step, then network created, db **Healthy**, web **Started** | Image build + Compose start |
| 4 | `03_images.png` | `docker images`: `taskflow-web:1.0`, `postgres:16-alpine` | Images |
| 5 | `04_compose_ps.png` | `docker compose ps`: both services **(healthy)**, `0.0.0.0:8000->8000/tcp` | Running services, port mapping |
| 6 | `05_docker_ps.png` | `docker ps`, `docker ps -a` | Running / all containers |
| 7 | `06_browser_localhost.png` | Browser at `http://localhost:8000` (address bar visible) | Port mapping, application accessibility |
| 8 | `07_volume.png` | `docker volume ls`, `docker volume inspect taskflow_postgres_data` | Named volume |
| 9 | `08_persistence.png` | `docker compose down` → `docker ps -a` (empty) → `docker compose up -d` → `psql` still returns the tasks | Data persistence |
| 10 | `08b_persistence_browser.png` | "Persistence test" task still listed in the browser after the restart | Data persistence |
| 11 | `09_logs.png` | `docker compose logs --tail=45 web` after a status change: 3 observers notified + the e-mail | Logs + Observer output |
| 12 | `10_inspect.png` | `docker inspect` of image, health, ports, network, restart policy, volume mount | Inspect (without printing secret environment values) |
| 13 | `11_lifecycle.png` | `docker stop` → `docker ps -a` (Exited) → `docker start` → `docker ps` | Container lifecycle |
| 14 | `12_remove.png` | `docker run -d --name taskflow_standalone -p 8001:8000 …` → `docker ps` → `docker logs` → `docker stop` → `docker rm` | Create, logs, remove |
| 15 | `13_db_query.png` | `docker compose exec db psql … SELECT … FROM tasks_task` | Web ↔ database: the rows match the browser |
| 16 | `14_health.png` | `curl.exe http://localhost:8000/health/` → `"database": "connected"`, `"db_host": "db"` | Web ↔ database communication |
| 17 | `14b_health_browser.png` | `/health/` in the browser | Web ↔ database communication |
| 18 | `18_network.png` | `docker network ls`, `docker network inspect taskflow_net` (both containers), `wait_for_db` | Compose network |
| 19 | `15_system_info.png` | System Info page: container hostname, PostgreSQL @ `db:5432`, 3 active observers | Containers + design pattern configuration |
| 20 | `16_tests.png` | `docker compose exec web python manage.py test -v 2`: 34 tests, `OK` | Testing inside the container |
| 21 | `17_notification.png` | Ben's notification after Alice assigns him a task | Observer pattern: `NotificationObserver` |
| 22 | `17b_board_status_change.png` | Ben moves the task to *In Progress* on the board | Observer pattern: `STATUS_CHANGED` event |
| 23 | `17c_activity_history.png` | The task's activity history shows both events | Observer pattern: `ActivityLogObserver` |

The **#** column matches the "Screenshot N" captions in section 7 of the documentation.

## Application pages — `docs/screenshots/app/`

`01_login.png` … `11_admin.png`: every page of the application, taken from the running Docker containers (footer: `Database: PostgreSQL @ db:5432`).

## Retaking them

Follow `docs/DEMO_SCRIPT.md`; it runs the same commands in the same order. Avoid showing the raw output of `docker inspect taskflow_web` or `docker compose config` on screen: their environment section prints the passwords from `.env`.
