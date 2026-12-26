from fastapi import APIRouter, Depends
from backend.app.core.database import database
from backend.app.core.security import owner
from backend.app.services.sync import sync

router = APIRouter()


@router.post("/integrations/shopify/sync")
def queue_sync(u=Depends(owner), c=Depends(database)):
    return sync(u, c)
