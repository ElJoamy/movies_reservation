from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.config.settings import get_log_settings
from src.dependencies import DbSession
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.health.responses import HealthResponse
from src.schemas.health.responses_examples import HEALTH_EXAMPLES
from src.utils.errors import DatabaseUnavailableError
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())
router = APIRouter(prefix="/health", tags=["health"])


@router.get(
    "",
    operation_id="getHealth",
    summary="Check that the process is alive",
    description="Does not use the database. Meant for liveness probes.",
    responses=success_response(200, HEALTH_EXAMPLES),
)
async def get_health() -> HealthResponse:
    return HealthResponse(status="healthy")


@router.get(
    "/ready",
    operation_id="getReadiness",
    summary="Check that the API can serve requests",
    description="Runs a query in the database. Meant for readiness probes.",
    responses={
        **success_response(200, HEALTH_EXAMPLES),
        **error_responses(DatabaseUnavailableError),
    },
)
async def get_readiness(db: DbSession) -> HealthResponse:
    try:
        await db.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as error:
        logger.error("Database not reachable: %s", type(error).__name__)
        raise DatabaseUnavailableError from error
    return HealthResponse(status="healthy")
