from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import WRITE
from src.routes.parameters import SessionId
from src.schemas.common.api_responses import error_responses
from src.services.auth import session_service
from src.utils.errors import SessionNotFoundError

router = APIRouter()

_DESCRIPTION = """
Its tokens stop working at once. A session of another user answers `404`, as if it did
not exist.
"""


@router.delete(
    "/{session_id}",
    operation_id="revokeSession",
    summary="Close one of my sessions",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(*WRITE, SessionNotFoundError),
)
async def revoke_session(
    session_id: SessionId, user: CurrentUser, db: DbSession
) -> None:
    await session_service.revoke_session(db, user, str(session_id))
