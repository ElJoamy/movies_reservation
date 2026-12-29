# Movies Reservation API

Backend of a cinema: user accounts, the movie catalog, the schedule of each room, and seat
reservations that never oversell. FastAPI, MySQL, SQLAlchemy, and Alembic.

It implements the
[roadmap.sh movie reservation system](https://roadmap.sh/projects/movie-reservation-system).

## Features

- Sign-up and login with email and password. The session lives in `HttpOnly` cookies, with
  CSRF protection and a refresh token that changes on every use.
- List of open sessions, each with its device, IP address, and approximate location, to
  close them from anywhere.
- Private profile with name, email, and photo.
- `user` and `admin` roles. A command creates the first admin, and only admins promote
  other users.
- Movies with description, poster, genres, and duration.
- Rooms with their own seats, and priced showtimes that cannot overlap in the same room.
- Billboard by day and seat map of each showtime.
- Reservations of several seats, all or nothing. When two people ask for the same seat at
  the same time, only one receives it.
- A limit of seats per person and showtime, so that nobody takes the whole room.
- Everybody sees their own reservations and can cancel them until the showtime starts.
- Admin reports of capacity, reserved seats, occupancy, and revenue.
- Users only ever reach their own data.

## Quick start

Requires a local MySQL 8.4 and [uv](https://docs.astral.sh/uv/), which installs Python and
the dependencies.

```bash
uv sync
uv run python scripts/setup_local.py     # .env, secrets, database; asks for the MySQL password
uv run alembic upgrade head              # creates the tables
uv run python -m src.cli seed --demo     # first admin, and three movies with a week of showtimes
uv run python -m src.app
```

`scripts/setup_local.py` uses the MySQL user `root` and never overwrites an existing `.env`
or database. To use another user or server, copy `.env.example` to `.env` and set `DB_*` first.

The admin is `SEED_ADMIN_EMAIL` with `SEED_ADMIN_PASSWORD`, both in `.env`.

Open <http://localhost:8000/backend/movies-reservation>, which links to every documentation
page. While developing, `uv run uvicorn src.app:app --reload` restarts the API on every change.

> [!IMPORTANT]
> A database from the version without Alembic needs
> [other steps](docs/OPERATIONS.md#adopt-an-existing-database) instead of `upgrade`.

### Try it

In Swagger UI, Scalar, or RapiDoc, run `login` and then any other endpoint: the page sends the
cookies and the CSRF header. With `curl`:

```bash
API=http://localhost:8000/api/v1
CSRF=$(curl -s -c cookies.txt "$API/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email": "admin@example.com", "password": "<your password>"}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["csrf_token"])')

curl -s -b cookies.txt "$API/showtimes"
curl -s -b cookies.txt "$API/showtimes/1/seats"

curl -s -b cookies.txt "$API/reservations" \
  -H 'Content-Type: application/json' -H "X-CSRF-Token: $CSRF" \
  -d '{"showtime_id": 1, "seat_ids": [1, 2]}'
```

### Remote database

Any MySQL 8.4 works the same way. Its firewall must allow the port only from where the API
runs.

1. Create the database and its two users. Run this as the server administrator, with two
   different passwords:

   ```sql
   CREATE DATABASE IF NOT EXISTS `movies_reservation`
     CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

   CREATE USER IF NOT EXISTS 'movies_app'@'%'
     IDENTIFIED BY '<app-password>' REQUIRE SSL;
   GRANT SELECT, INSERT, UPDATE, DELETE
     ON `movies_reservation`.* TO 'movies_app'@'%';

   CREATE USER IF NOT EXISTS 'movies_migrate'@'%'
     IDENTIFIED BY '<migrate-password>' REQUIRE SSL;
   GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES
     ON `movies_reservation`.* TO 'movies_migrate'@'%';
   ```

   | User | Can | Goes in |
   | --- | --- | --- |
   | `movies_app` | Read and write rows | `.env` |
   | `movies_migrate` | Also create and alter tables | `.env.migrate` |

2. Save the CA certificate of the server in `secrets/`, which Git ignores. It makes the API
   encrypt the connection and verify the server.
3. In `.env`:

   ```env
   DB_HOST=<endpoint>
   DB_PORT=3306
   DB_USER=movies_app
   DB_PASSWORD='<app-password>'
   DB_NAME=movies_reservation
   DB_SSL_CA=secrets/<certificate>.pem
   ```

4. In a new `.env.migrate`, only `DB_USER` and `DB_PASSWORD` of `movies_migrate`.
5. Create the tables, now and before each new version:

   ```bash
   uv run --env-file .env.migrate alembic upgrade head
   ```

Every command, including `python -m src.cli`, acts on the database of `.env`.

### With Docker

Requires Docker with Compose and `.env`. Compose runs the API only; the database is the one in
`.env`.

```bash
docker compose build
docker compose run --rm migrate          # creates or updates the tables; only on demand
docker compose run --rm seed             # first admin and demo data
docker compose up --detach --wait
docker compose logs --follow api
docker compose down                      # photos and logs are kept; --volumes deletes them
```

- Inside a container `localhost` is the container itself. To use the MySQL of this computer,
  run `export DB_HOST=host.docker.internal` first.
- The API uses `APP_PORT`, so stop `python -m src.app` first. It is only reachable from this
  computer.
- Quote values that contain `$` in `.env` with single quotes, or Compose expands them.
- The image does not contain `secrets/`. With `DB_SSL_CA` or `GEOIP_DATABASE_PATH`, mount
  that folder in `/app/secrets`; its files must be readable by UID 10001.

## API documentation

The paths start with `SWAGGER_DOCS_PREFIX` and ask for `SWAGGER_USERNAME` and
`SWAGGER_PASSWORD`: `admin` / `admin123` by default. In `dev`, `staging`, and `production` the
application does not start with the default password.

| Page | Path |
| --- | --- |
| Index | `/backend/movies-reservation` |
| Swagger UI | `/backend/movies-reservation/docs` |
| ReDoc | `/backend/movies-reservation/redoc` |
| Scalar | `/backend/movies-reservation/scalar` |
| RapiDoc | `/backend/movies-reservation/rapidoc` |
| Arazzo workflows | `/backend/movies-reservation/workflows` |
| OpenAPI / Arazzo JSON | `/backend/movies-reservation/openapi.json`, `/backend/movies-reservation/arazzo.json` |

Each workflow is a real situation from beginning to end, not a single function:

| Group | Situations |
| --- | --- |
| My account | Register and log in (`registerAndLogin`); stay logged in and log out (`keepSession`); name, photo, and password (`manageAccount`); close sessions on other devices (`closeSessions`) |
| Going to the cinema | Choose a movie (`chooseMovie`); reserve seats (`reserveSeats`); cancel an upcoming reservation (`cancelUpcomingReservation`) |
| Managing the cinema | Publish a showtime (`publishShowtime`); correct the catalog (`correctCatalog`); cancel a showtime (`cancelShowtime`); undo a publication (`undoPublication`) |
| Administration | Promote a user (`promoteUser`); review the sales (`reviewSales`) |

## Configuration

Settings are read from environment variables and then from `.env`. `ENV_FILE` selects another
file. They are validated at startup, and errors never print the rejected value.

`scripts/setup_local.py` creates `.env` from `.env.example` and generates every secret.
See [Deployment](#deployment) for the values production requires.

### Application

| Variable | Default | Description |
| --- | --- | --- |
| `APP_SERVICE_NAME` | `Movies Reservation API` | Name shown in the API docs |
| `APP_SERVICE_VERSION` | `1.0.0` | Semantic version shown in the API docs |
| `APP_SERVICE_DESCRIPTION` | `Movies, showtimes and seat reservations of one cinema` | One-line summary shown in the API docs |
| `APP_ENVIRONMENT` | **required** | Runtime environment. Required, so that a deployment never falls back to the local rules |
| `APP_HOST` | `127.0.0.1` | Interface used by uvicorn |
| `APP_PORT` | `8000` | TCP port (min 1, max 65535) |
| `APP_TRUSTED_PROXIES` | `127.0.0.1` | Proxy addresses or networks whose X-Forwarded-For is believed |
| `APP_MAX_REQUEST_BODY_BYTES` | `65536` | Largest request body, except the profile photo (min 1024, max 10000000) |
| `APP_MAX_PHOTO_BYTES` | `2097152` | Largest profile photo (min 1024, max 16000000) |
| `APP_PHOTO_DIRECTORY` | `data/photos` | Private folder of the profile photos |
| `APP_GZIP_MINIMUM_SIZE` | `1000` | Smallest response compressed, in bytes (min 0, max 1000000) |

### Logs

| Variable | Default | Description |
| --- | --- | --- |
| `APP_LOG_LEVEL` | `INFO` | Minimum severity logged |
| `APP_LOG_DIRECTORY` | `logs` | Folder of the rotating log files |
| `APP_LOG_FILENAME` | `app.log` | Name of the current log file |
| `APP_LOG_MAX_BYTES` | `10000000` | Size at which the log file rotates (min 1024, max 1000000000) |
| `APP_LOG_BACKUP_COUNT` | `5` | Rotated log files kept (min 1, max 100) |

### Database

| Variable | Default | Description |
| --- | --- | --- |
| `DB_HOST` | `localhost` | MySQL host |
| `DB_PORT` | `3306` | MySQL port (min 1, max 65535) |
| `DB_USER` | **required** | MySQL user; outside local, one limited to this database |
| `DB_PASSWORD` | **required** | MySQL password |
| `DB_NAME` | `movies_reservation` | Database name |
| `DB_POOL_SIZE` | `10` | Persistent connections per process (min 1, max 200) |
| `DB_MAX_OVERFLOW` | `10` | Extra connections during peaks (min 0, max 200) |
| `DB_POOL_TIMEOUT_SECONDS` | `10` | Seconds to wait for a free connection (min 1, max 60) |
| `DB_CONNECT_TIMEOUT_SECONDS` | `10` | Seconds to wait for MySQL to accept (min 1, max 60) |
| `DB_SSL_CA` | empty | CA certificate (PEM) that enables verified TLS; empty disables it |

### Sessions

| Variable | Default | Description |
| --- | --- | --- |
| `JWT_SECRET` | `local-only-secret-do-not-use-in-production` | HMAC signing secret |
| `JWT_ALGORITHM` | `HS256` | HMAC signing algorithm |
| `JWT_EXPIRATION_MINUTES` | `15` | Access token lifetime (min 1, max 60) |
| `JWT_REFRESH_EXPIRATION_MINUTES` | `43200` | Refresh token lifetime (min 1, max 129600) |
| `JWT_COOKIE_SECURE` | `false` | Send cookies over HTTPS only |
| `JWT_COOKIE_SAMESITE` | `strict` | SameSite policy of the session cookies |

### Failed passwords

| Variable | Default | Description |
| --- | --- | --- |
| `LOGIN_MAX_ATTEMPTS` | `5` | Failed passwords per account and client address in the window (min 1, max 1000) |
| `LOGIN_ACCOUNT_MAX_ATTEMPTS` | `50` | Failed logins per account in the window, from every address (min 1, max 10000) |
| `LOGIN_LOCK_MINUTES` | `15` | Window of the failures, in minutes (min 1, max 1440) |

### Rate limits

| Variable | Default | Description |
| --- | --- | --- |
| `RATE_LIMIT_IP_MAX_REQUESTS` | `20` | Requests per IP and window to login and registration together, and separately to refresh (min 1) |
| `RATE_LIMIT_IP_WINDOW_SECONDS` | `60` | Length of the window (min 1, max 86400) |

### Location

| Variable | Default | Description |
| --- | --- | --- |
| `GEOIP_DATABASE_PATH` | empty | GeoLite2-City.mmdb file; empty leaves the sessions without place |

### Cinema rules

| Variable | Default | Description |
| --- | --- | --- |
| `CINEMA_TIMEZONE` | `America/La_Paz` | IANA timezone that defines the cinema's calendar days |
| `CINEMA_CURRENCY` | `BOB` | ISO 4217 currency code |
| `CINEMA_CLEANING_MINUTES` | `15` | Gap required between showtimes in a room (min 0) |
| `CINEMA_MINIMUM_LEAD_MINUTES` | `30` | Notice required to schedule a showtime (min 0) |
| `CINEMA_MAX_SEATS_PER_RESERVATION` | `10` | Seats allowed in one reservation (min 1, max 50) |
| `CINEMA_MAX_SEATS_PER_USER` | `10` | Seats that one user can hold in a showtime, in all their reservations (min 1, max 1300) |

Set `CINEMA_TIMEZONE` before the first showtime: changing it later moves the limits of each day.

### Swagger

| Variable | Default | Description |
| --- | --- | --- |
| `SWAGGER_DOCS_PREFIX` | `/backend/movies-reservation` | Path below which every documentation page lives |
| `SWAGGER_EXTRA_UIS` | `scalar,rapidoc,workflows` | Pages besides Swagger UI and ReDoc (scalar, rapidoc, workflows); in production only when set explicitly |
| `SWAGGER_USERNAME` | `admin` | Basic user of the documentation |
| `SWAGGER_PASSWORD` | `admin123` | Basic password; leaving both empty disables the documentation |

### CORS

| Variable | Default | Description |
| --- | --- | --- |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | Browser origins allowed to call the API with cookies |

### Trusted hosts

| Variable | Default | Description |
| --- | --- | --- |
| `TRUSTED_HOST_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Accepted Host header values |

### First admin

| Variable | Default | Description |
| --- | --- | --- |
| `SEED_ADMIN_EMAIL` | empty | Initial admin email |
| `SEED_ADMIN_PASSWORD` | empty | Initial admin password |
| `SEED_ADMIN_FULL_NAME` | `Initial Admin` | Initial admin name |

Only the `seed` command reads them.

## Endpoints

**Session** is any logged-in user, and **Admin** only administrators. Writes also need the
`X-CSRF-Token` header, with the `csrf_token` of the login.

| Method | Path | Purpose | Access |
| --- | --- | --- | --- |
| GET | `/health` | Check that the process is alive | Public |
| GET | `/health/ready` | Check that the API can serve requests | Public |
| POST | `/api/v1/auth/login` | Start a session | Public |
| POST | `/api/v1/auth/logout` | End the session | Session |
| POST | `/api/v1/auth/refresh` | Renew the session | Session |
| POST | `/api/v1/auth/register` | Create an account | Public |
| GET | `/api/v1/sessions` | List my open sessions | Session |
| POST | `/api/v1/sessions/revoke-others` | Close my other sessions | Session |
| DELETE | `/api/v1/sessions/{session_id}` | Close one of my sessions | Session |
| GET | `/api/v1/users` | List users | Admin |
| GET | `/api/v1/users/me` | Get my profile | Session |
| PATCH | `/api/v1/users/me` | Update my profile | Session |
| PUT | `/api/v1/users/me/photo` | Set my profile photo | Session |
| DELETE | `/api/v1/users/me/photo` | Delete my profile photo | Session |
| PUT | `/api/v1/users/me/password` | Change my password | Session |
| GET | `/api/v1/users/{user_id}/photo` | Get a profile photo | Session |
| PATCH | `/api/v1/users/{user_id}/role` | Change a user's role | Admin |
| GET | `/api/v1/genres` | List genres | Session |
| POST | `/api/v1/genres` | Create a genre | Admin |
| DELETE | `/api/v1/genres/{genre_id}` | Delete a genre | Admin |
| PUT | `/api/v1/genres/{genre_id}` | Rename a genre | Admin |
| POST | `/api/v1/movies` | Create a movie | Admin |
| GET | `/api/v1/movies` | List movies | Session |
| DELETE | `/api/v1/movies/{movie_id}` | Delete a movie | Admin |
| GET | `/api/v1/movies/{movie_id}` | Get a movie | Session |
| PATCH | `/api/v1/movies/{movie_id}` | Update a movie | Admin |
| GET | `/api/v1/auditoriums` | List auditoriums | Admin |
| POST | `/api/v1/auditoriums` | Create an auditorium | Admin |
| DELETE | `/api/v1/auditoriums/{auditorium_id}` | Delete an auditorium | Admin |
| PATCH | `/api/v1/auditoriums/{auditorium_id}` | Rename an auditorium | Admin |
| GET | `/api/v1/billboard` | Get the movies and showtimes of a day | Session |
| POST | `/api/v1/showtimes/{showtime_id}/cancel` | Cancel a showtime | Admin |
| POST | `/api/v1/showtimes` | Schedule a showtime | Admin |
| GET | `/api/v1/showtimes` | List showtimes | Session |
| DELETE | `/api/v1/showtimes/{showtime_id}` | Delete a showtime | Admin |
| GET | `/api/v1/showtimes/{showtime_id}` | Get a showtime | Session |
| PATCH | `/api/v1/showtimes/{showtime_id}` | Update a showtime | Admin |
| GET | `/api/v1/showtimes/{showtime_id}/seats` | Get the seats of a showtime | Session |
| GET | `/api/v1/admin/reservations` | List every reservation | Admin |
| POST | `/api/v1/reservations/{reservation_id}/cancel` | Cancel my reservation | Session |
| POST | `/api/v1/reservations` | Reserve seats | Session |
| GET | `/api/v1/reservations` | List my reservations | Session |
| GET | `/api/v1/reservations/{reservation_id}` | Get a reservation | Session |
| GET | `/api/v1/reports/revenue` | Report revenue by movie | Admin |
| GET | `/api/v1/reports/showtimes` | Report occupancy by showtime | Admin |

The conventions and every error code are in [docs/API.md](docs/API.md).

## Operator commands

These need access to the server.

```bash
uv run python -m src.cli seed            # creates the first admin; does nothing if one exists
uv run python -m src.cli seed --demo     # also demo movies, only when there are no movies
```

### Administrators

1. Set `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD`, and run `seed`.
2. Remove the password from `.env`.
3. Any other person registers normally, and an admin promotes them with
   `PATCH /api/v1/users/{user_id}/role`.

Nobody can change their own role, so there is always an admin.

## Verification

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
```

The tests need a local MySQL and refuse to run against a remote server. They use the server of
`.env` but always a separate database, `<DB_NAME>_test`, which they create and **empty on every
run**. When `.env` points to a remote server, put `DB_HOST`, `DB_USER`, and `DB_PASSWORD` of the
local MySQL in `.env.test` and run:

```bash
uv run --env-file .env.test pytest
```

They include many people reserving at the same time, every endpoint with invalid data, each
workflow, and the migrations in both directions. GitHub Actions runs them on each pull request
and push to `main`, with an audit of the dependencies.

## Optional integrations

- **Location:** download `GeoLite2-City.mmdb` from MaxMind into `secrets/` and set
  `GEOIP_DATABASE_PATH`. Without it, sessions show the IP address and device only.

## Deployment

The application refuses to start in `dev`, `staging`, and `production` when a marked (*) item
is missing.

1. `APP_ENVIRONMENT=production`. It has no default on purpose, and also enables HSTS.
2. The limited MySQL user of [Remote database](#remote-database), not `root` (*).
3. A new `JWT_SECRET` of at least 32 random characters, never the local one (*). Changing it
   later ends every session.
4. `JWT_COOKIE_SECURE=true`, with HTTPS (*).
5. `CORS_ALLOWED_ORIGINS` with the `https` origins of the frontend (*).
6. `TRUSTED_HOST_ALLOWED_HOSTS` with the public host name; `*` is rejected (*).
7. `APP_TRUSTED_PROXIES` with the exact proxy addresses. If it is wrong, every user shares the
   proxy's IP address and its rate limit.
8. `SWAGGER_PASSWORD` different from the default, or `SWAGGER_USERNAME` and `SWAGGER_PASSWORD`
   empty to disable the documentation (*).
9. `SWAGGER_EXTRA_UIS` only if Scalar, RapiDoc, or the workflows page are wanted there.
10. HTTPS at a proxy that keeps the `Host` header and sets `X-Forwarded-For`.
11. `APP_PHOTO_DIRECTORY` on private persistent storage, shared by every instance and included
    in the backup.
12. A backup and then the migrations, with the migration user, before starting each new version.

If frontend and API are on different sites, set `JWT_COOKIE_SAMESITE=none`. Two subdomains of
the same domain are the same site and can keep `strict`.

Health probes, logs, and common problems are in [docs/OPERATIONS.md](docs/OPERATIONS.md).

## Project structure

```text
src/
  routes/        HTTP: one file per endpoint
  schemas/       Requests, responses and examples by module; OpenAPI and Arazzo
  services/      Rules and transactions, by module
  repositories/  Queries
  models/        Tables and their enums
  config/        Settings and database connection
  middlewares/   Request ID and log, headers, body size, errors and documentation access
  utils/         Errors, clock, passwords, tokens, cookies, photos, devices and log
  resources/     List of disposable email domains
  app.py         Application
  cli.py         Operator commands
alembic/         Migrations
scripts/         Local setup
tests/           unit/ and integration/
```

## Documentation

- [Product requirements](docs/PRD.md)
- [Architecture and security model](docs/ARCHITECTURE.md)
- [Data model](docs/DATA_MODEL.md)
- [API reference](docs/API.md)
- [Operations guide](docs/OPERATIONS.md)
- [Engineering rules](docs/RULES.md)
- [Task status](docs/TASKS.md)
<!-- - [Agent guide](AGENTS.md) -->

## Author

<p align="center">
  <a href="https://github.com/ElJoamy">
    <img src="https://avatars.githubusercontent.com/u/68487005?v=4" width="100" alt="ElJoamy" style="border-radius:50%" />
    <br />
    <sub><b>Joseph Meneses (ElJoamy)</b></sub>
  </a>
  <br />
  Backend and AI Developer · Cybersecurity Engineer
  <br />
  <a href="https://linkedin.com/in/joamy5902">
    <img src="https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white" />
  </a>