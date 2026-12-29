# API

Swagger UI, at `/backend/movies-reservation/docs`, has the full detail of each field. This page is the
summary.

## Conventions

- **Success:** `{"success": true, "data": ..., "message": "...", "error": null}`.
  Deletions and logout return `204` without a body.
- **Errors:** the same envelope with `success: false` and a stable `error` code. Use the
  code in clients, not the message.
- **Session:** cookies. Writes also need `X-CSRF-Token`, with the `csrf_token` of the
  last login, refresh or password change.
- **Identifiers:** UUID for users, sessions and reservations, numbers for the catalog.
- **Lists:** `page` and `page_size`; the response has `items` and `meta`.
- **`PATCH`:** changes only the fields sent.
- **Instants:** UTC in responses; requests need an offset, such as
  `2030-05-20T20:00:00-04:00`.
- **Days:** `YYYY-MM-DD` in the cinema timezone. Days and instants accept the years 1900
  to 2100.
- **Amounts:** strings with two decimals, such as `"45.00"`.
- **`X-Request-ID`:** in every response. Include it when you report a problem.

## Endpoints

Under `/api/v1`, except health. **Session** is any logged-in user.

### Auth

| Endpoint | Access | Purpose |
|---|---|---|
| `POST /auth/login` | Public | Start a session |
| `POST /auth/logout` | Session | End the session |
| `POST /auth/refresh` | Session | Renew the session |
| `POST /auth/register` | Public | Create an account |

### Sessions

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /sessions` | Session | List my open sessions, with their device and place |
| `POST /sessions/revoke-others` | Session | Close my other sessions |
| `DELETE /sessions/{session_id}` | Session | Close one of my sessions |

### Users

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /users` | Admin | List users |
| `GET /users/me` | Session | Get my profile |
| `PATCH /users/me` | Session | Update my profile |
| `PUT /users/me/password` | Session | Change my password |
| `PUT /users/me/photo` | Session | Set my profile photo |
| `DELETE /users/me/photo` | Session | Delete my profile photo |
| `GET /users/{user_id}/photo` | Session | Get a profile photo |
| `PATCH /users/{user_id}/role` | Admin | Change a user's role |

### Genres

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /genres` | Session | List genres |
| `POST /genres` | Admin | Create a genre |
| `PUT /genres/{genre_id}` | Admin | Rename a genre |
| `DELETE /genres/{genre_id}` | Admin | Delete a genre |

### Movies

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /movies` | Session | List movies |
| `POST /movies` | Admin | Create a movie |
| `GET /movies/{movie_id}` | Session | Get a movie |
| `PATCH /movies/{movie_id}` | Admin | Update a movie |
| `DELETE /movies/{movie_id}` | Admin | Delete a movie |

### Auditoriums

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /auditoriums` | Admin | List auditoriums |
| `POST /auditoriums` | Admin | Create an auditorium |
| `PATCH /auditoriums/{auditorium_id}` | Admin | Rename an auditorium |
| `DELETE /auditoriums/{auditorium_id}` | Admin | Delete an auditorium |

### Showtimes

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /billboard` | Session | Get the movies and showtimes of a day |
| `GET /showtimes` | Session | List showtimes |
| `POST /showtimes` | Admin | Schedule a showtime |
| `GET /showtimes/{showtime_id}` | Session | Get a showtime |
| `PATCH /showtimes/{showtime_id}` | Admin | Update a showtime |
| `DELETE /showtimes/{showtime_id}` | Admin | Delete a showtime |
| `POST /showtimes/{showtime_id}/cancel` | Admin | Cancel a showtime |
| `GET /showtimes/{showtime_id}/seats` | Session | Get the seats of a showtime |

### Reservations

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /admin/reservations` | Admin | List every reservation |
| `GET /reservations` | Session | List my reservations |
| `POST /reservations` | Session | Reserve seats |
| `GET /reservations/{reservation_id}` | Session | Get a reservation |
| `POST /reservations/{reservation_id}/cancel` | Session | Cancel my reservation |

### Reports

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /reports/revenue` | Admin | Report revenue by movie |
| `GET /reports/showtimes` | Admin | Report occupancy by showtime |

### Health

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /health` | Public | Check that the process is alive |
| `GET /health/ready` | Public | Check that the API can serve requests |

## Errors

| Status | Codes |
|---|---|
| `401` | `invalid_credentials`, `not_authenticated` |
| `403` | `csrf_token_invalid`, `admin_required`, `wrong_password` |
| `404` | `not_found`, `user_not_found`, `session_not_found`, `photo_not_found`, `genre_not_found`, `movie_not_found`, `auditorium_not_found`, `showtime_not_found`, `seat_not_found`, `reservation_not_found` |
| `405` | `method_not_allowed` |
| `409` | `own_role_change`, `email_taken`, `genre_exists`, `genre_in_use`, `movie_in_use`, `movie_duration_locked`, `auditorium_exists`, `auditorium_in_use`, `showtime_overlap`, `showtime_not_editable`, `showtime_has_reservations`, `showtime_not_bookable`, `seats_unavailable`, `seat_limit_reached`, `reservation_not_cancellable` |
| `413` | `payload_too_large`, `photo_too_large` |
| `422` | `validation_error`, `invalid_photo`, `showtime_too_soon`, `invalid_date_range` |
| `429` | `rate_limited` |
| `500` | `internal_server_error` |
| `503` | `concurrent_update`, `database_unavailable` |

`429` comes from login, registration and refresh, which limit the requests per client
address, and from repeated wrong passwords in login and password change. It has a `Retry-After` header with the seconds to wait. `payload_too_large` can
come from any endpoint with a body. `400` is returned for a `Host` that is not allowed and for a
body that cannot be read (`bad_request`), such as JSON with endless nesting. `422 validation_error` adds
`details`, with the field and the reason, and never repeats the value sent.

## Workflows

`/backend/movies-reservation/workflows` shows them, with diagrams, and
`/backend/movies-reservation/arazzo.json` is the document. Every endpoint except health
takes part in one, and the tests run each one against the API.

| Workflow | Steps |
|---|---|
| `registerAndLogin` | Register, log in, read the profile |
| `keepSession` | Log in, refresh, log out |
| `manageAccount` | Log in, profile, upload, see and delete the photo, password |
| `closeSessions` | Log in, list the sessions, close one, close the others |
| `chooseMovie` | Log in, genres, movies, movie, showtimes, showtime |
| `reserveSeats` | Log in, billboard, seat map, reserve |
| `cancelUpcomingReservation` | Log in, list upcoming reservations, detail, cancel |
| `publishShowtime` | Log in, genre, movie, auditorium, showtime |
| `promoteUser` | Log in, find the user, promote |
| `reviewSales` | Log in, revenue, occupancy |
| `correctCatalog` | Log in, find the movie, rename its genre, update it, find and rename a room |
| `cancelShowtime` | Log in, showtimes of the day, new price, reservations, cancel |
| `undoPublication` | Log in, delete showtime, movie, room and genre |

## Changes from the first version

Existing clients must change. Every JSON response now uses the envelope, and login
returns the user and the CSRF value instead of the `jti`.

| Before | Now |
|---|---|
| `POST /register`, `/login`, `/logout` | Same names under `/auth` |
| `POST /token/refresh` | `POST /auth/refresh` |
| `GET /profile`, `PUT /profile` | `GET /users/me`, `PATCH /users/me` |
| `GET /profile/photo/{user_id}` | `GET /users/{user_id}/photo` |
| `GET /movies/by-genre/{genre_id}` | `GET /movies?genre_id=` |
| `PUT /movies/{movie_id}` | `PATCH /movies/{movie_id}` |
| `GET /genres/{genre_id}` | `GET /genres` |
| `GET /showtimes/`, `/showtimes/search` | `GET /billboard?date=` by day, or `GET /showtimes?date=&movie_id=` |
| `PUT /showtimes/{showtime_id}` | `PATCH /showtimes/{showtime_id}` |

Users have one `full_name` instead of `name` and `lastname`, and no `nickname`,
`country_code`, `phone_number` or `country`. Photos are uploaded as JPEG, PNG or WebP and
downloaded as WebP. Users and reservations are identified by a UUID instead of a number. Paths no longer
end in `/`. Creating a showtime now needs `auditorium_id`, `starts_at`
and `price`, and creating a movie needs
`description`, `duration_minutes` and `poster_url`. Movies of the first version may still
return `null` in the description or the poster.
