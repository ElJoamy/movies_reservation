# Product requirements

## Purpose

Let people reserve cinema seats online, and let the cinema manage its catalog,
schedule and sales. The base is the
[roadmap.sh project](https://roadmap.sh/projects/movie-reservation-system).

## Users

| Role | Can |
|---|---|
| Visitor | Register and log in |
| User | See the catalog and seats, reserve, see and cancel own reservations, manage own profile and sessions |
| Admin | All of the above, manage the catalog and schedule, see every reservation and report, change roles |

## Requirements

| ID | Requirement | Where |
|---|---|---|
| A1 | Sign up and log in | `/auth/register`, `/auth/login` |
| A2 | The first admin comes from seed data | `python -m src.cli seed` |
| A3 | Only admins promote users | `PATCH /users/{id}/role` |
| A4 | Only admins manage movies and see reports | Admin endpoints |
| M1 | Add, update and delete movies | `/movies` |
| M2 | Title, description and poster image | Required fields of a movie; the poster is a URL |
| M3 | Movies have genres | `/genres`, `genre_ids` |
| M4 | Movies have showtimes | `/showtimes` |
| R1 | Movies and showtimes of a date | `GET /billboard?date=` |
| R2 | See the available seats and reserve some | `/showtimes/{id}/seats`, `POST /reservations` |
| R3 | See own reservations; cancel upcoming ones | `/reservations`, `/reservations/{id}/cancel` |
| R4 | Admins see reservations, capacity and revenue | `/admin/reservations`, `/reports` |

## Business rules

**Schedule**

- The end of a showtime is its start plus the movie duration.
- Two showtimes of an auditorium need `CINEMA_CLEANING_MINUTES` between them.
- Dates are ISO 8601. A customer chooses a showtime, never a date: only the showtimes that
  admins scheduled can be reserved.
- After the start, a showtime stays on the billboard of its day with `bookable: false`.
- A showtime is scheduled at least `CINEMA_MINIMUM_LEAD_MINUTES` ahead.
- With reservations, even cancelled ones, the start cannot change and the showtime
  cannot be deleted. It can be cancelled, which also cancels its reservations.
- The duration of a movie cannot change while it has showtimes that have not finished.

**Reservations**

- One reservation has 1 to `CINEMA_MAX_SEATS_PER_RESERVATION` seats of one showtime.
  It gets all of them or none.
- A user holds at most `CINEMA_MAX_SEATS_PER_USER` seats of a showtime, adding all their
  reservations. Cancelling gives them back.
- A seat has at most one active reservation per showtime.
- The price is stored with the reservation. Later price changes do not affect it.
- The owner can cancel until the start. The seats become free and the reservation
  stays in the history.

**Reports**

- Only confirmed reservations of scheduled showtimes count.
- Dates are days of the cinema timezone, both included, 366 at most.

**Accounts**

- Names and titles cannot have hidden characters, which would let two look the same.
- The email is unique. Known disposable email domains are rejected.
- Users see where their account is open and can close those sessions.
- An inactive account cannot log in or use its open sessions.
- Nobody changes their own role, so there is always an admin.

## Out of scope

Payments and refunds, temporary seat holds, email messages, password recovery,
discounts, seat categories, several cinemas and poster uploads.

"Revenue" is therefore the value of confirmed reservations, not collected money.
