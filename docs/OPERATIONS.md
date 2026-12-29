# Operations

## Settings

Environment variables or the `.env` in the project folder. `ENV_FILE` selects another
file, and variables win over the file. [.env.example](../.env.example) has all of them with
their defaults. Relative paths start at the project folder.

Each area has its class, with a description and limits per field, and a cached getter in
`src/config/settings.py`:

| Class | Prefix | Contents |
|---|---|---|
| `AppSettings` | `APP_` | Name, environment, address, proxies, body size, and size and folder of the photos |
| `LogSettings` | `APP_LOG_` | Level, folder, file name and rotation |
| `DatabaseSettings` | `DB_` | MySQL connection, pool and TLS |
| `JwtSettings` | `JWT_` | Tokens and session cookies |
| `LoginSettings` | `LOGIN_` | Failed passwords per account |
| `RateLimitSettings` | `RATE_LIMIT_` | Requests per client address |
| `GeoIpSettings` | `GEOIP_` | File with the place of each address |
| `CinemaSettings` | `CINEMA_` | Business rules |
| `SwaggerSettings` | `SWAGGER_` | Path, pages and credentials of the documentation |
| `CorsSettings` | `CORS_` | Browser origins |
| `TrustedHostSettings` | `TRUSTED_HOST_` | Host names |
| `SeedSettings` | `SEED_ADMIN_` | First admin |

`DB_USER` and `DB_PASSWORD` are required, and so is `APP_ENVIRONMENT`: `local`, `test`, `dev`, `staging` or `production`. In the
last three the API refuses to start with a default secret or password, an empty `DB_PASSWORD`, the MySQL user `root`,
`JWT_COOKIE_SECURE=false`, CORS origins without `https`, or `*` in the allowed hosts or
trusted proxies. The error lists every problem and never prints the values.

| Variable | In production |
|---|---|
| `APP_ENVIRONMENT` | `production`, which also enables HSTS |
| `DB_USER`, `DB_PASSWORD` | A user with permissions only on this database |
| `DB_SSL_CA` | CA certificate when MySQL is on another server. Create the user with `REQUIRE SSL`, so that MySQL rejects connections without TLS |
| `JWT_SECRET` | At least 32 random characters. Changing it ends every session |
| `JWT_COOKIE_SECURE` | `true`, with HTTPS |
| `JWT_COOKIE_SAMESITE` | `strict`; `none` only when the frontend is on another site |
| `TRUSTED_HOST_ALLOWED_HOSTS` | The public host names |
| `CORS_ALLOWED_ORIGINS` | The exact origins of the frontend |
| `APP_TRUSTED_PROXIES` | The address of your reverse proxy, as the API sees it. **If it is missing, every client shares one limit**, the one of the proxy |
| `RATE_LIMIT_*` | Requests per client address to login, registration and refresh |
| `APP_PHOTO_DIRECTORY` | A private folder that survives deployments and is part of the backup. Never serve it directly |
| `GEOIP_DATABASE_PATH` | Optional. See [Place of the sessions](#place-of-the-sessions) |
| `LOGIN_*` | Failed passwords in `LOGIN_LOCK_MINUTES`: `LOGIN_MAX_ATTEMPTS` per account and address, and `LOGIN_ACCOUNT_MAX_ATTEMPTS` per account from every address |
| `SWAGGER_USERNAME`, `SWAGGER_PASSWORD` | Strong values, or both empty to disable the documentation |
| `SWAGGER_EXTRA_UIS` | `scalar`, `rapidoc` and `workflows`, separated by commas. Without it, production only has Swagger UI and ReDoc |
| `CINEMA_TIMEZONE` | Set it before the first showtime; changing it moves the limits of each day |

Do not keep `SEED_ADMIN_PASSWORD` in the environment after the seed.

### Place of the sessions

`GET /sessions` shows the address and the device of each session. For its country and
city, download `GeoLite2-City.mmdb` with a free MaxMind account, set
`GEOIP_DATABASE_PATH` to the file and restart the API. In Docker, mount the file too.
Addresses are looked up in that file and never leave the server. Without the file, the
country and the city are `null`.

## Migrations

```bash
uv run alembic current
uv run alembic upgrade head
uv run alembic check
```

Run `upgrade` once per deployment, before starting the new version. The API does not
create or change tables on its own.

MySQL cannot undo table changes, so a migration that fails halfway leaves part of them.
**Take a backup before each upgrade with real data.** `0002` has no downgrade: going
back means restoring the backup. `0005`, `0006` and `0007`
rename tables or move photos, so stop the API while they run. After `0006` everybody has
to log in again.

`0007` deletes the nickname, phone and country of the users; only a backup can bring
them back. It writes the photos to `APP_PHOTO_DIRECTORY`, so run it with the same folder
and user as the API. It stops before any change when a full name is longer than 120
characters or a photo is not JPEG, PNG or WebP.

### Adopt an existing database

For a database created by the version without Alembic:

1. Stop the old version and take a backup:

   ```bash
   mysqldump --single-transaction --routines -u <user> -p <database> > backup.sql
   ```

2. Set `CINEMA_TIMEZONE` to the timezone in which the old showtimes were written. The
   migration uses it to convert them to UTC.

3. Declare that the first revision is already applied, and upgrade:

   ```bash
   uv run alembic stamp 0001
   uv run alembic upgrade head
   ```

The migration checks the data before changing anything. If it finds users with empty
required fields, repeated phone numbers, or reserved seats that are repeated or outside
`A1`-`E10`, it stops and says how many there are.

What it converts:

- Every showtime goes to one auditorium, `Main auditorium`, with seats `A1` to `E10`.
- Reservations become confirmed, with one seat and price 0, because the first version
  had no prices.
- Movies without duration get 120 minutes. Review them: the duration defines the end of
  their showtimes.
- Existing showtimes are not checked for overlaps with each other.

Existing users keep their passwords and must log in again.

## First admin

```bash
uv run python -m src.cli seed
```

It does nothing when an admin already exists, so it is safe to repeat. `--demo` adds
sample data only when there are no movies; do not use it in production.

## Deployment

```bash
docker build -t movies-reservation .
docker run --rm --env-file .env -v photos:/app/data/photos \
  movies-reservation alembic upgrade head
docker run -d --env-file .env -v photos:/app/data/photos \
  -p 127.0.0.1:8000:8000 movies-reservation
```

The image runs as a user without privileges and does not contain `.env`. The API speaks
HTTP: put a reverse proxy with HTTPS in front that keeps the original `Host` header and
sets `X-Forwarded-For`, and add its address to `APP_TRUSTED_PROXIES`.

| Probe | Path | Meaning |
|---|---|---|
| Liveness | `/health` | The process answers. It does not use MySQL |
| Readiness | `/health/ready` | MySQL answers; `503` otherwise |

Probes must send a host from `TRUSTED_HOST_ALLOWED_HOSTS`. Each process opens up to
`DB_POOL_SIZE + DB_MAX_OVERFLOW` connections, and 10 more for the request counters; keep the total below `max_connections`.

## Logs

They go to standard error, with colors, and to `logs/app.log`. `APP_LOG_DIRECTORY` and
`APP_LOG_FILENAME` change the file, which rotates at `APP_LOG_MAX_BYTES` and keeps
`APP_LOG_BACKUP_COUNT` old files. The API does not start if it cannot write there. In
Compose the folder is the `logs` volume, and `docker compose logs api` also shows them.

Only the records of the application are included, not those of its libraries.

```text
2030-05-20 20:00:00 | src.middlewares.request_context | INFO | 6f1c... | Request: method=GET path='/api/v1/movies' status=200 ms=12
```

Every request leaves one line, and all its lines share the ID that the client received in
`X-Request-ID`. Passwords, tokens, emails and query strings are not logged.

## Problems

| Symptom | Cause |
|---|---|
| `400 Invalid host header` | The host is not in `TRUSTED_HOST_ALLOWED_HOSTS` |
| `403 csrf_token_invalid` | The header is missing or belongs to an older session |
| Login works but the next request is `401` | `JWT_COOKIE_SECURE=true` without HTTPS |
| `429 rate_limited` for many users at once | The proxy is not in `APP_TRUSTED_PROXIES` |
| `429 rate_limited` on login for one person | Too many failed passwords; `Retry-After` has the seconds to wait |
| `413 payload_too_large` | The body exceeds `APP_MAX_REQUEST_BODY_BYTES` |
| The container cannot reach MySQL | Its `DB_HOST` is `localhost`; use `host.docker.internal` for this computer |
| `503 database_unavailable` | MySQL is down, rejects the credentials or has no free connections; the log has its code |
| `503 concurrent_update` | Deadlock or lock timeout; repeat the request |
| `Unsafe ... settings` | The message lists what to change |
| `environment: Field required` | `APP_ENVIRONMENT` is not set |
| `Table 'user' already exists` | Database without Alembic; see [above](#adopt-an-existing-database) |
| `Fix this data before upgrading` | See [above](#adopt-an-existing-database) |
