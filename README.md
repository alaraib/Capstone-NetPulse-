# NetPulse

A small FastAPI modular monolith for registering devices and recording offline-transition alerts. Devices and alerts are stored in the local SQLite file `netpulse.db` and survive server restarts. The probe is simulated and does not contact devices.

## Setup and run

From this directory, using Python 3.11 or later:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python -m uvicorn app.main:app --reload --port 8001
```

In VS Code, open the `NetPulse` folder and use **Python: Select Interpreter** to select `.venv/bin/python`. Set distinct 12-128 character `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` values in your ignored `.env` file before running the user seed script. Do not send passwords in chat or commit `.env`. Open <http://127.0.0.1:8001/docs> for Swagger UI, <http://127.0.0.1:8001/openapi.json> for the contract, or <http://127.0.0.1:8001/health> for the health check.

## Swagger walkthrough

For exact counts, start with an empty lab database; otherwise use new device IDs and account for existing records. In `POST /devices`, select **Try it out**, enter the following and execute. Expect HTTP 201.

```json
{
  "device_id": "RTR101",
  "name": "Branch Router",
  "device_type": "router",
  "ip_address": "192.168.10.1",
  "status": "online"
}
```

Register a second device using `POST /devices`:

```json
{
  "device_id": "SW102",
  "name": "Floor Switch",
  "device_type": "switch",
  "ip_address": "192.168.10.2",
  "status": "online"
}
```

`GET /devices/summary` now reports two online devices and the types `router` and `switch`. In `PATCH /devices/{device_id}/status`, enter `RTR101` and submit `{"status": "offline"}`. The summary now reports one online and one offline device. Run `GET /alerts` to see one alert, then repeat the same PATCH and GET: the alert count remains one. `GET /devices/RTR-101/probe` returns a simulated reachable result without changing the saved status or alerts. Registering `RTR-101` again returns HTTP 409. An initially offline device does not generate an alert; a later online-to-offline transition does. Restarting preserves devices and alerts as long as the same database file is used. Do not delete that file unless its data is disposable.

## Async demo

From the project root, run `python -m examples.async_probe_demo` to compare sequential and concurrent simulated checks. The demo does not contact devices or access the API's data.

## CRUD demo

Run `python -m examples.sqlite_crud_demo` to see create, read, update and delete operations on a temporary database. The API itself has no delete endpoint, and the demo never touches `netpulse.db`.

## Inventory and demo data

`GET /devices` returns all matching devices sorted by ID. Optional query parameters are `status`, `device_type`, `search` (case-insensitive name, ID, type or IP), `limit` (1-100) and `offset` (0 or more). If only `offset` is provided, the default page size is 10.

Run `python scripts/seed_devices.py` from the project root to add the 15 demo devices. Repeating the command skips devices whose names or IP addresses already exist; it does not overwrite existing records. Devices created offline do not generate alerts.

## SQLite analytics

`GET /analytics/devices` returns device totals, online/offline counts grouped by device type, alert totals, alert counts per device, devices with repeated alerts, and the latest alert per device. It uses the actual `devices` and `alerts` tables and matches them on `device_id`; the current schema has no declared foreign key or ORM relationship. Devices with no alerts remain in the response with `alert_count: 0` and `latest_alert: null`.

The analytics repository demonstrates conditional `COUNT`, `GROUP BY`, an inner join with `HAVING COUNT(...) > 1` for repeated alerts, a left outer join for all devices, and a `ROW_NUMBER()` latest-alert subquery ordered by timestamp and alert ID. Query plans were inspected with `EXPLAIN QUERY PLAN`; with 24 devices and 6 alerts, SQLite uses the device primary-key index and a temporary automatic alert index. No persistent index was added for this small local dataset.

To create four clearly marked, repeatable demo alerts after backing up `netpulse.db`, run `python scripts/seed_h7_demo_alerts.py`. Repeating it skips existing `[H7-DEMO-...]` messages. Remove only those demo rows with `python scripts/seed_h7_demo_alerts.py --cleanup`; ordinary alerts and device rows are not removed.

Verified local result: 24 devices (18 online, 6 offline), 6 total alerts, and one repeated-alert device (`RTR-401`, 3 alerts). The pre-seed database backup is `/tmp/NetPulse_H7_before_demo_alerts_20261204-051355.db`.

## Dashboard

With the backend running, use a second terminal:

```bash
cd frontend
npm install
npm run build
npm run dev
```

Open the Vite URL shown in the terminal. The development server proxies `/auth`, `/devices`, and `/analytics` to the backend on port 8001. Use **Add Device** to register a device with an ID, name, type, and IPv4 address; new devices start online. Device IDs must be 2-32 ASCII letters and numbers and include at least one of each. Names are trimmed, internal whitespace is normalized, control characters are rejected, and names are limited to 100 characters. Only string-form IPv4 addresses are accepted, and unexpected request fields are rejected. The backend remains authoritative even if client-side validation is bypassed. Search and combine status and type filters in the inventory, or clear them to show all devices. Summary cards always reflect the full inventory.

## Frontend authentication

The React app starts at the login page and keeps its bearer token and user profile in React memory only; refresh or logout clears the session. It calls `POST /auth/login`, then `GET /auth/me`, before mounting the protected dashboard. Admins see device registration and status controls; viewers see read-only inventory. The API remains the authorization boundary. Set distinct `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` values of 12-128 characters in ignored `.env`, then run `python -m scripts.seed_users`. The script stores Argon2 hashes only, prints no secrets, and skips existing usernames without overwriting them. Do not send passwords in chat or commit `.env`.

```bash
python -m scripts.seed_users
python -m scripts.seed_users
```

## Tests

```bash
python -m pytest -q
```

Tests use fresh in-memory repositories or temporary SQLite files, never the live database. API tests cover the contract, validation and HTTP responses; database tests cover persistence and rollback.

## Request tracing

NetPulse writes one JSON object per application event. Fields include `event`, `level`, `timestamp`, `request_id`, and, for device events, `device_id`. A request ID identifies one HTTP request; a device ID identifies a device across many requests. Send an `X-Request-ID` containing 1-64 ASCII letters, digits, underscores or hyphens, or let the server generate one. The response returns the accepted or generated ID.

```bash
curl -i -X PATCH http://127.0.0.1:8001/devices/RTR401/status \
  -H 'Content-Type: application/json' -H 'X-Request-ID: lab-trace-401' \
  -d '{"status":"offline"}'
```

Create the device first and use a fresh ID if it already exists. Search application logs for `lab-trace-401` to correlate `device_status_changed`, `offline_alert_created`, and `request_completed`. The completion event includes the method, route template, status code, and duration in milliseconds. Business events indicate work staged in the request; the completion status shows whether the transaction succeeded. INFO records normal work, WARNING records handled 404/409 errors, and ERROR records unexpected failures with a sanitized stack trace.

Never log request bodies, passwords, tokens, personal data, connection strings or untrusted exception messages. The case-insensitive redactor masks top-level `password`, `token`, `api_key`, `authorization`, and `secret` fields only; it is a last-resort safety net, not protection for nested structures or secrets embedded in other values. Use safe device identifiers and keep credentials out of URLs. Uvicorn's separate access and error logs are not processed by this redactor: use `--no-access-log` to disable access lines, and avoid putting secrets in exception messages that the server might report.

## User data model

The `users` table stores a unique indexed username, an Argon2 password hash, an `admin` or `viewer` role, an active flag, and a UTC creation timestamp. `POST /auth/login` verifies credentials and returns a 30-minute HS256 bearer token; `GET /auth/me` returns the active user's safe profile without a password hash. Device and analytics reads require authentication; device creation and status updates require the `admin` role. Health, docs/OpenAPI, and login stay public. `scripts/seed_users.py` reads local demo passwords from ignored `.env`, hashes them, and skips existing usernames. Development generates a random signing key in `.env`; production must provide `JWT_SECRET_KEY` and set `CORS_ORIGINS` to its actual frontend origins. See [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md) for route access and review limits.

## Architecture

- **Routes** validate requests through models and call the service; application-level handlers translate business errors into HTTP responses.
- **Service** enforces uniqueness, finds devices and detects online-to-offline transitions without HTTP or storage details.
- **Repository** implements a typed protocol with SQLite-backed and in-memory implementations.
- **Events** create UTC-stamped offline alerts and save them through the repository.
- **Database** creates the schema on startup and commits or rolls back each request as one transaction, including a status change and its alert.

All layers run together as one deployable application, making this a modular monolith. This exercise is not a production monitoring system.

## Python runtime

Uvicorn is the ASGI server that runs the FastAPI ASGI application. ASGI supports asynchronous endpoints such as the simulated probe; its database lookup runs in a synchronous dependency on a worker thread. The older WSGI interface is synchronous and does not directly support asynchronous request handling.