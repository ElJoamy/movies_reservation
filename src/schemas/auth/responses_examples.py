from src.schemas.common.examples import Examples, example
from src.schemas.users.responses_examples import ADMIN, USER, session

REGISTER_USER_EXAMPLES: Examples = {
    "created": example("New user", "Account created", USER)
}
LOGIN_EXAMPLES: Examples = {
    "user": example("Regular user", "Session started", session(USER)),
    "admin": example("Admin", "Session started", session(ADMIN)),
}
REFRESH_SESSION_EXAMPLES: Examples = {
    "renewed": example("New cookies and CSRF value", "Session renewed", session(USER))
}
