import structlog
from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.db.dependencies import get_analytics_repository
from app.models import DeviceAnalyticsResponse
from app.repositories.analytics_repository import SQLAlchemyAnalyticsRepository


router = APIRouter()
logger = structlog.get_logger("netpulse.analytics")


@router.get(
    "/analytics/devices",
    response_model=DeviceAnalyticsResponse,
    dependencies=[Depends(get_current_user)],
)
def get_device_analytics(
    repository: SQLAlchemyAnalyticsRepository = Depends(get_analytics_repository),
) -> DeviceAnalyticsResponse:
    logger.info("device_analytics_requested")
    return repository.get_device_analytics()