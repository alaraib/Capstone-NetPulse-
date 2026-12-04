# NetPulse Security Assessment

Scope: source-level review of the current Hands-on 8 workspace. This is not a deployment review or penetration test. Confirmed behavior is distinguished from operational items that need environment-specific review.

| Area | Classification | Evidence and limits |
| --- | --- | --- |
| Authentication | Core checks implemented; lifecycle requires review | Login verifies Argon2 hashes, unknown users perform dummy hash verification, and JWTs use HS256 with required `sub`, `iat`, and `exp` claims and a 30-minute lifetime. The current user is reloaded from SQLite and inactive/deleted users are rejected. Demo users can be seeded from locally configured passwords, but the current local values fail the 12-character minimum, so no accounts have been seeded. There is no MFA, refresh-token flow, password-reset flow, or production login rate limiting. |
| Authorization | Already protected | Device and analytics reads require a valid active-user token. Device creation and status updates require the current database role to be `admin`; `viewer` writes return 403. `/health`, docs/OpenAPI, and login remain public by design. |
| Validation | Already protected | Pydantic validates device and login payloads; SQLAlchemy enforces unique usernames and the database checks the allowed roles. Login payloads forbid extra fields and require non-empty typed strings. |
| SQL queries | Already protected | Data access uses SQLAlchemy expression queries and bound parameters. No string-interpolated SQL was found in the inspected paths. |
| XSS | Already protected in inspected UI | React renders API strings as JSX text; no `dangerouslySetInnerHTML` usage was found. This is a source review, not browser penetration testing. |
| Error handling | Already protected | Invalid/missing/expired/tampered credentials return generic 401 with `WWW-Authenticate: Bearer`; insufficient role returns 403; request validation remains 422. Password hashes and credential details are not included in responses. |
| Secrets | Protected locally; deployment requires review | Development generates a random signing secret into ignored `.env`; production requires `JWT_SECRET_KEY` from its environment. `.env.example` contains placeholders only. Demo user passwords are read locally from `.env`, checked for length/difference, hashed, and never printed. Key rotation and production secret storage are deployment responsibilities. |
| Logging | Already protected with limits | Login events do not log passwords or tokens. Structured logs redact exact top-level sensitive keys. This redactor does not cover nested fields or Uvicorn's independent output, so sensitive values must not be logged. |
| CORS | Restricted for configured origins | Wildcard origins are rejected; methods and headers are limited. Defaults allow `localhost:5173` and `127.0.0.1:5173`; the Vite proxy targets backend port 8001. Set `CORS_ORIGINS` to actual production UI origins before deployment. |

## Route Matrix

| Route | Access |
| --- | --- |
| `GET /health`, `/docs`, `/openapi.json` | Public |
| `POST /auth/login` | Public; credentials required in body |
| `GET /auth/me` | Authenticated active user |
| Device list/detail/summary, alerts, analytics, probe | Authenticated active user |
| `POST /devices`, `PATCH /devices/{device_id}/status` | Admin only |

## User Provisioning Gap

`UserRow` supports a unique username, Argon2 hash storage, `admin`/`viewer` role constraint, active flag, and UTC creation time. `scripts/seed_users.py` creates the local `admin` and `viewer` accounts once from ignored `.env` values and skips existing usernames without overwriting them. At this check, the local environment values were shorter than the seed policy and the database still has zero users. The seeder refuses to write until stronger passwords are set locally. Browser checks verified the login screen, generic invalid-login error, and absence of protected requests before authentication. Successful admin/viewer browser sessions, role controls after login, and authenticated logout remain pending until users are seeded. Do not insert plaintext passwords into `hashed_password` or send passwords in chat.