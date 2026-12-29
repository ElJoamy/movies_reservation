"""Expected failures. The API exposes only the code and the client message."""

from sqlalchemy.exc import DBAPIError, IntegrityError

_DUPLICATE_KEY = 1062


class ApplicationError(Exception):
    status_code = 500
    error_code = "application_error"
    client_message = "The request could not be completed"
    # Seconds, sent as the Retry-After header.
    retry_after: int | None = None

    def __init__(self, client_message: str | None = None) -> None:
        if client_message:
            self.client_message = client_message
        super().__init__(self.client_message)


class PayloadTooLargeError(ApplicationError):
    status_code = 413
    error_code = "payload_too_large"
    client_message = "The request body is too large"


class RateLimitedError(ApplicationError):
    status_code = 429
    error_code = "rate_limited"
    client_message = "Too many requests; try again later"

    def __init__(self, retry_after: int) -> None:
        super().__init__()
        self.retry_after = retry_after


class InvalidCredentialsError(ApplicationError):
    status_code = 401
    error_code = "invalid_credentials"
    client_message = "Wrong email or password, or the account is temporarily locked"


class NotAuthenticatedError(ApplicationError):
    status_code = 401
    error_code = "not_authenticated"
    client_message = "The session is missing, expired or revoked"


class CsrfError(ApplicationError):
    status_code = 403
    error_code = "csrf_token_invalid"
    client_message = "The X-CSRF-Token header does not match the session"


class AdminRequiredError(ApplicationError):
    status_code = 403
    error_code = "admin_required"
    client_message = "This operation requires the admin role"


class OwnRoleChangeError(ApplicationError):
    status_code = 409
    error_code = "own_role_change"
    client_message = "Administrators cannot change their own role"


class WrongPasswordError(ApplicationError):
    status_code = 403
    error_code = "wrong_password"
    client_message = "The current password is wrong"


class EmailTakenError(ApplicationError):
    status_code = 409
    error_code = "email_taken"
    client_message = "The email is already registered"


class SessionNotFoundError(ApplicationError):
    status_code = 404
    error_code = "session_not_found"
    client_message = "Session not found, or already closed"


class UserNotFoundError(ApplicationError):
    status_code = 404
    error_code = "user_not_found"
    client_message = "User not found"


class PhotoNotFoundError(ApplicationError):
    status_code = 404
    error_code = "photo_not_found"
    client_message = "The user has no profile photo"


class InvalidPhotoError(ApplicationError):
    status_code = 422
    error_code = "invalid_photo"
    client_message = "The file must be a JPEG, PNG or WebP image"


class PhotoTooLargeError(ApplicationError):
    status_code = 413
    error_code = "photo_too_large"
    client_message = "The image is too large"


class GenreNotFoundError(ApplicationError):
    status_code = 404
    error_code = "genre_not_found"
    client_message = "Genre not found"


class GenreExistsError(ApplicationError):
    status_code = 409
    error_code = "genre_exists"
    client_message = "A genre with that name already exists"


class GenreInUseError(ApplicationError):
    status_code = 409
    error_code = "genre_in_use"
    client_message = "The genre is assigned to one or more movies"


class MovieNotFoundError(ApplicationError):
    status_code = 404
    error_code = "movie_not_found"
    client_message = "Movie not found"


class MovieInUseError(ApplicationError):
    status_code = 409
    error_code = "movie_in_use"
    client_message = "The movie has showtimes and cannot be deleted"


class MovieDurationLockedError(ApplicationError):
    status_code = 409
    error_code = "movie_duration_locked"
    client_message = "The duration cannot change while the movie has upcoming showtimes"


class AuditoriumNotFoundError(ApplicationError):
    status_code = 404
    error_code = "auditorium_not_found"
    client_message = "Auditorium not found"


class AuditoriumExistsError(ApplicationError):
    status_code = 409
    error_code = "auditorium_exists"
    client_message = "An auditorium with that name already exists"


class AuditoriumInUseError(ApplicationError):
    status_code = 409
    error_code = "auditorium_in_use"
    client_message = "The auditorium has showtimes and cannot be deleted"


class ShowtimeNotFoundError(ApplicationError):
    status_code = 404
    error_code = "showtime_not_found"
    client_message = "Showtime not found"


class ShowtimeOverlapError(ApplicationError):
    status_code = 409
    error_code = "showtime_overlap"
    client_message = "The auditorium is occupied at that time"


class ShowtimeTooSoonError(ApplicationError):
    status_code = 422
    error_code = "showtime_too_soon"
    client_message = "The showtime does not respect the minimum notice"


class ShowtimeNotEditableError(ApplicationError):
    status_code = 409
    error_code = "showtime_not_editable"
    client_message = "The showtime has started or is cancelled"


class ShowtimeHasReservationsError(ApplicationError):
    status_code = 409
    error_code = "showtime_has_reservations"
    client_message = "The showtime has reservations; cancel it instead"


class ShowtimeNotBookableError(ApplicationError):
    status_code = 409
    error_code = "showtime_not_bookable"
    client_message = "The showtime has started or is cancelled"


class SeatNotFoundError(ApplicationError):
    status_code = 404
    error_code = "seat_not_found"
    client_message = "One or more seats do not belong to the showtime's auditorium"


class SeatsUnavailableError(ApplicationError):
    status_code = 409
    error_code = "seats_unavailable"
    client_message = "One or more seats are already reserved"


class SeatLimitError(ApplicationError):
    status_code = 409
    error_code = "seat_limit_reached"
    client_message = "The user would exceed the seats allowed in one showtime"


class ReservationNotFoundError(ApplicationError):
    status_code = 404
    error_code = "reservation_not_found"
    client_message = "Reservation not found"


class ReservationNotCancellableError(ApplicationError):
    status_code = 409
    error_code = "reservation_not_cancellable"
    client_message = (
        "Only confirmed reservations of upcoming showtimes can be cancelled"
    )


class InvalidDateRangeError(ApplicationError):
    status_code = 422
    error_code = "invalid_date_range"
    client_message = "date_from must not be after date_to, with at most 366 days"


class ConcurrentUpdateError(ApplicationError):
    status_code = 503
    error_code = "concurrent_update"
    client_message = "Another operation was using the same data; try again"


class DatabaseUnavailableError(ApplicationError):
    status_code = 503
    error_code = "database_unavailable"
    client_message = "The database is not reachable"


def driver_code(error: DBAPIError) -> int | None:
    """MySQL error number, which is safe to log, unlike its message."""
    arguments: tuple[object, ...] = getattr(error.orig, "args", ())
    return arguments[0] if arguments and isinstance(arguments[0], int) else None


def duplicate_key(error: IntegrityError) -> str | None:
    """Name of the violated unique key, or None for other integrity errors."""
    arguments: tuple[object, ...] = getattr(error.orig, "args", ())
    if len(arguments) < 2 or driver_code(error) != _DUPLICATE_KEY:
        return None
    # "Duplicate entry 'x' for key 'table.key_name'"
    return str(arguments[1]).rstrip("'").rpartition("'")[2].rpartition(".")[2]
