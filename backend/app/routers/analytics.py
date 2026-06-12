from fastapi import APIRouter, Depends

from ..core.deps import get_current_user
from ..database import get_db
from ..models.schemas import AnalyticsOut
from ..services.analytics import get_user_analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/me", response_model=AnalyticsOut)
async def my_analytics(user: dict = Depends(get_current_user)):
    return await get_user_analytics(get_db(), user["_id"])
