# Architecture

## Layers

```mermaid
flowchart LR
    C[Client] --> M[Middlewares] --> R[Routes] --> S[Services] --> P[Repositories] --> D[(MySQL)]
    R -.-> X[Schemas]
    S -.-> U[Utils]
```

| Layer | Does | Does not |
|---|---|---|
| `routes` | HTTP, access and documentation | Apply rules or run queries |
| `schemas` | Validate input and shape output | Use the database |
| `services` | Apply rules, take locks, commit | Know about HTTP |
| `repositories` | Build and run queries | Commit or decide |
| `models` | Define tables and their enums | Contain rules |
| `utils` | Errors, clock, passwords, tokens, cookies, photos, devices | Know the other layers |

`src/dependencies.py` gives each request its database session, its user, the session of
that user and its device.

A request passes through these middlewares, from outside to inside: trusted proxies,
request ID and log, security headers, CORS, allowed hosts, gzip, unexpected errors and
body size. CORS is around every error, so that a browser can read its status. The
innermost one asks for the user and password of the documentation pages.

## No overbooking

```mermaid
sequenceDiagram
    participant A as Request A
    participant B as Request B
    participant DB as MySQL
    A->>DB: SELECT showtime 1 FOR UPDATE
    B->>DB: SELECT showtime 1 FOR UPDATE
    Note over B,DB: B waits
    A->>DB: seat A1 is free, insert, COMMIT
    DB-->>B: lock granted
    B->>DB: read reserved seats
    Note over B: A1 is taken: 409
```

Two independent barriers:

1. **Row lock.** Creating a reservation, cancelling it and changing its showtime lock
   the showtime row. Operations on one showtime run in order; other showtimes do not
   wait.
2. **Unique key** `(showtime_id, seat_id, active)`. `active` is `1` while the seat is
   held and `NULL` when released. MySQL accepts repeated `NULL` values, so there is one
   holder and any number of cancelled reservations.

The connection uses `READ COMMITTED`. With the MySQL default, a request that waited for
the lock could read a snapshot from before the other commit.

Scheduling uses the same idea: it locks the auditorium before looking for overlaps.
Locks always follow the order movie, auditorium, showtime, reservation. If MySQL still
reports a deadlock or a lock timeout, the API answers `503 concurrent_update`, and
repeating the request is safe because nothing was saved.

## Sessions

- Login creates an access token (15 minutes) and a refresh token (30 days), in
  `HttpOnly`, `SameSite=Strict` cookies. The refresh cookie is only sent to
  `/api/v1/auth`.
- **CSRF:** both tokens contain a random value that the client must return in
  `X-CSRF-Token` on every write. It is signed with the token, so a planted cookie
  cannot replace it.
- **Rotation:** each refresh token works once. The session stores the identifier of the
  current one and is locked while it changes, so only one of several parallel requests
  wins. A replay more than 10 seconds later means that somebody copied the token, and
  closes the session.
- **Logout:** tokens name their row of `user_sessions`, which every request checks, so a
  closed session stops at once. Changing the password closes all of them and opens a new
  one. It also increases `credentials_version`, so a login with the old password that was
  still being verified fails.
- **Devices:** login and every renewal store the address, browser, system and, with a
  GeoLite2 file, the place. The user sees them in `GET /sessions` and can close one or all
  the others. This data helps to recognize a session; it is never used to authorize.
- **Inactive accounts** (`is_active = 0`) cannot log in, and every request checks it.
- **Roles** are read from the database on each request, so a change applies at once.
- **Guessing:** an address can fail `LOGIN_MAX_ATTEMPTS` times with one account, so
  somebody else's failures do not lock the owner out. `LOGIN_ACCOUNT_MAX_ATTEMPTS` stops
  guessing from many addresses. Attempts are counted before checking the password, so
  parallel ones add up, and a correct one clears them. Unknown emails are counted too,
  return the same responses and compute a hash, so that the time is similar. Changing the
  password has the same limit, against stolen sessions.
- **Abuse:** each client address has `RATE_LIMIT_IP_MAX_REQUESTS` per window for login and
  registration together, and the same number apart for refresh. An IPv6 client counts as
  its `/64` network. MySQL increments the counters atomically, so they are exact with
  several processes. They are stored as a hash, and commit on their own connections, so
  that failed requests count and requests do not wait for each other.

Passwords use Argon2, in a thread so that hashing does not block other requests.

## Photos

An uploaded photo is decoded and written again as a 512x512 WebP, so that nothing hidden
in the file, nor its location, is stored. Limits of bytes and pixels, and a pool of two
threads, bound the memory. The file gets a random name in `APP_PHOTO_DIRECTORY`, which is
not public: the API checks who asks. A replacement saves the new file, then the row, and
then deletes the old file, so a failure leaves at most an orphan file.

## Errors

Services raise subclasses of `ApplicationError`, which have a status, a stable code
and a message. One handler converts them, and the same classes generate the OpenAPI
responses. Unexpected errors are logged with their request ID, and the client only
receives `internal_server_error`.

Database errors are divided by their MySQL code: deadlocks are `concurrent_update`,
connection failures are `database_unavailable`, and the rest are bugs and answer `500`.
Only the type, the code and the traceback are logged, because MySQL messages quote
values such as emails.

## Decisions

| Decision | Reason | Cost |
|---|---|---|
| Seats belong to the auditorium, not to the showtime | No copy of every seat per showtime | Availability is calculated |
| Lock the showtime instead of each seat | Simple, and no deadlocks between seat lists in different order | Reservations of one showtime run in order |
| Cancel instead of delete | Keeps history and reports | More rows |
| Store the price in the reservation | Old sales do not change | Repeated data |
| Alembic instead of `create_all` | Versioned changes that keep data | One more deployment step |
| Cookies instead of `Authorization` | Scripts cannot read the tokens | Needs CSRF protection |
| MySQL outside Compose, configured only with `DB_*` | One database and one password, the same with and without containers | You need a MySQL server |
| Migrations never run on their own | The database can be shared | One more command |
| Request counters in MySQL | Shared by every process without adding Redis | One more write per login |
| `APP_ENVIRONMENT` without default | A deployment that forgets it does not start with local rules | One required variable |
| Sessions in MySQL instead of a list of revoked tokens | They can be closed one by one or all at once, and copied tokens are detected | One query per request |
| Photos as files, and only their name in MySQL | A small database and fast backups | The folder needs its own backup, and several servers must share it |
| One `full_name`, without nickname, phone or country | Nothing used them, and data that is not stored cannot leak | Existing values were deleted |
| Reading the catalog needs a session | Kept from the first version | Visitors cannot see the billboard |

## Known limits

- Someone with many addresses can still block the login of a known email for some minutes.
- Registration reveals whether an email is in use.
- Expired sessions are deleted when their user logs in.
- Pillow 13 has CVE-2026-137940, a crash in `ImageMath`, without a fixed release. It cannot
  be reached: Ruff forbids that module, and photos only accept JPEG, PNG and WebP. Remove the
  exception of `ci.yml` when there is a fix.
- No endpoint deactivates an account; it is changed in the database.
