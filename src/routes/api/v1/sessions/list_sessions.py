from fastapi import APIRouter

from src.dependencies import CurrentAuth, DbSession
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.sessions.responses import ActiveSessionResponse
from src.schemas.sessions.responses_examples import LIST_SESSIONS_EXAMPLES
from src.services.auth import session_service

router = APIRouter()

_DESCRIPTION = """
Device, address and approximate place of each open session, the most recently used
first. The place is null when the server has no location database.
"""


@router.get(
    "",
    operation_id="listSessions",
    summary="List my open sessions",
    description=_DESCRIPTION,
    response_model=BaseResponse[list[ActiveSessionResponse]],
    responses={
        **success_response(200, LIST_SESSIONS_EXAMPLES),
        **error_responses(*READ),
    },
)
async def list_sessions(
    auth: CurrentAuth, db: DbSession
) -> BaseResponse[list[ActiveSessionResponse]]:
    sessions = await session_service.list_sessions(db, auth.user)
    items = [
        ActiveSessionResponse.of(session, auth.session.public_id)
        for session in sessions
    ]
    return BaseResponse.ok(items, "Sessions retrieved")
