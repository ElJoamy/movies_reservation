from fastapi import APIRouter

from src.dependencies import CurrentAuth, DbSession
from src.routes.access import WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.sessions.responses import RevokedSessionsResponse
from src.schemas.sessions.responses_examples import REVOKE_OTHERS_EXAMPLES
from src.services.auth import session_service

router = APIRouter()

_DESCRIPTION = """
Keeps only the session of this request. The others stop working at once.
"""


@router.post(
    "/revoke-others",
    operation_id="revokeOtherSessions",
    summary="Close my other sessions",
    description=_DESCRIPTION,
    response_model=BaseResponse[RevokedSessionsResponse],
    responses={
        **success_response(200, REVOKE_OTHERS_EXAMPLES),
        **error_responses(*WRITE),
    },
)
async def revoke_other_sessions(
    auth: CurrentAuth, db: DbSession
) -> BaseResponse[RevokedSessionsResponse]:
    revoked = await session_service.revoke_other_sessions(
        db, auth.user, auth.session.public_id
    )
    return BaseResponse.ok(RevokedSessionsResponse(revoked=revoked), "Sessions closed")
