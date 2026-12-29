"""Errors shared by the routes, according to the access they require."""

from src.utils.errors import AdminRequiredError, CsrfError, NotAuthenticatedError

READ = (NotAuthenticatedError,)
WRITE = (*READ, CsrfError)
ADMIN_READ = (*READ, AdminRequiredError)
ADMIN_WRITE = (*WRITE, AdminRequiredError)
