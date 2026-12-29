# Data model

The tables are in three files of `src/models/`, one per area:

| File | Tables |
|---|---|
| `user_models.py` | `users`, `user_sessions`, `rate_limit_counters` |
| `cinema_models.py` | `cinema_movies`, `cinema_genres`, `cinema_movie_genres`, `cinema_auditoriums`, `cinema_auditorium_seats`, `cinema_showtimes` |
| `reservation_models.py` | `reservations`, `reservation_seats` |

```mermaid
erDiagram
    users ||--o{ user_sessions : opens
    users ||--o{ reservations : makes
    cinema_movies ||--o{ cinema_movie_genres : has
    cinema_genres ||--o{ cinema_movie_genres : has
    cinema_movies ||--o{ cinema_showtimes : has
    cinema_auditoriums ||--o{ cinema_showtimes : hosts
    cinema_auditoriums ||--|{ cinema_auditorium_seats : contains
    cinema_showtimes ||--o{ reservations : receives
    reservations ||--|{ reservation_seats : includes
    cinema_auditorium_seats ||--o{ reservation_seats : "is held by"

    users {
        bigint id PK
        varchar public_id UK
        varchar email UK
        varchar full_name
        varchar password_hash
        int credentials_version
        varchar role "user, admin"
        varchar photo_filename "NULL without photo"
        bool is_active
    }
    user_sessions {
        bigint id PK
        varchar public_id UK
        bigint user_id FK
        varchar refresh_jti
        varchar previous_refresh_jti
        datetime last_refreshed_at
        datetime expires_at
        datetime revoked_at
        varchar ip_address
        varchar country_code "and country, city"
        varchar user_agent
        varchar device_type "pc, mobile, tablet, bot"
        varchar os_name "and os_version"
        varchar client_name "and client_version"
    }
    cinema_movies {
        int id PK
        varchar title
        text description
        varchar poster_url
        smallint duration_minutes
    }
    cinema_showtimes {
        int id PK
        int movie_id FK
        int auditorium_id FK
        datetime starts_at
        datetime ends_at
        decimal price
        varchar status "scheduled, cancelled"
    }
    reservations {
        bigint id PK
        varchar public_id UK
        bigint user_id FK
        int showtime_id FK
        varchar status "confirmed, cancelled"
        decimal total_amount
        datetime cancelled_at
    }
    reservation_seats {
        bigint id PK
        bigint reservation_id FK
        int showtime_id FK
        int seat_id FK
        decimal price
        bool is_active "1 held, NULL released"
    }
```

## Tables

| Table | Content | Unique |
|---|---|---|
| `users` | Account, name, role, photo file and whether it can be used | Email |
| `user_sessions` | One row per login: its current refresh token, and the device, address and place of its last renewal | Public identifier |
| `rate_limit_counters` | Requests per address and failed passwords per account, in their current window | Hash of what is counted |
| `cinema_genres` | Genre names | Name |
| `cinema_movies` | Catalog. The duration is required | |
| `cinema_movie_genres` | Genres of each movie | Movie and genre |
| `cinema_auditoriums` | Room, with 1-26 rows of 1-50 seats | Name |
| `cinema_auditorium_seats` | Physical seats, `A1` to `Z50` | Auditorium, row and number |
| `cinema_showtimes` | Movie, room, period, price and status | |
| `reservations` | Purchase of a user for one showtime | |
| `reservation_seats` | Each seat of a reservation and its price | Showtime, seat and `is_active` |

## Conventions

- **Tables** are plural and start with their area, the name of their file: `cinema_`,
  `user` or `reservation`. A part takes the name of its owner first: `user_sessions`,
  `cinema_auditorium_seats`. The only exception is `rate_limit_counters`.
- **Identifiers:** `id` is internal, `BIGINT` in the tables that grow with use. Users,
  sessions and reservations also have a `public_id` (UUID), the only one that the API, the tokens and
  the logs show, so that nobody can count or guess them. The catalog shows its `id`.
- **Columns:** `is_` and `has_` for booleans, `_at` for instants, `_hash` for hashes.
  `created_at` and `updated_at` close the table. Defaults are in the model, not in MySQL.
- **States** are `VARCHAR(20)` with a `CHECK` named `ck_<enum>`.
- **Indexes** over several columns are `ix_<table>_<purpose>` or `uq_<table>_<purpose>`, and
  checks are `ck_<table>_<purpose>`.

`tests/unit/test_models.py` checks most of them.

## What happens on delete

| Delete | Result |
|---|---|
| A user | Their sessions and their reservations, with their seats, go too (`CASCADE`). The photo file remains |
| A reservation | Its seats go too (`CASCADE`) |
| A movie | Its genre links go too (`CASCADE`); rejected while it has showtimes |
| An auditorium | Its seats go too (`CASCADE`); rejected while it has showtimes |
| A genre, showtime or seat in use | Rejected |

The API has no endpoint that deletes users or reservations. Deleting a user by hand also
removes their sales from the reports. To close an account and keep them, set
`users.is_active` to `0`: its sessions stop at once and it cannot log in.

## Rules in the database

- `CHECK`: a showtime ends after it starts; prices are not negative; `is_active` is `1`
  or `NULL`; auditorium sizes are within their limits; states have a known value; a reservation
  has `cancelled_at` only when it is cancelled.
- The key of `reservation_seats` to its reservation includes the showtime, so both always
  have the same one.
- The rule against overlapping showtimes is in the service, because MySQL has no
  constraint for time ranges.

## Types

- Datetimes are `DATETIME(6)`, stored in UTC without timezone and read as UTC. The API
  returns them with `Z`.
- Amounts are `DECIMAL(10, 2)` in the currency of `CINEMA_CURRENCY`.
- Text is `utf8mb4_unicode_ci`: comparisons ignore upper case and accents. Emails are
  `utf8mb4_bin` and saved in lower case, so `josé@` and `jose@` are different accounts.
  Hashes and identifiers are `ascii_bin`.

## Migrations

| Revision | Content |
|---|---|
| `0001` | The tables that the application created before Alembic |
| `0002` | Auditoriums, prices, statuses and reservations of several seats; converts existing data |
| `0003` | Request counters |
| `0004` | Failed logins move to the request counters, which also know the address |
| `0005` | The conventions of this page; renames the tables and keeps every row |
| `0006` | Sessions instead of revoked tokens, photos in their own table, and more checks |
| `0007` | The `cinema_` prefix; users with one name, without nickname, phone or country; photos in files; device and place of each session |

How to apply them is in [OPERATIONS.md](OPERATIONS.md#migrations).
