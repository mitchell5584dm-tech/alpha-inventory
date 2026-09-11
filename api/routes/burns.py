from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from core.engine import InventoryEngine
from api.deps import get_engine

router = APIRouter()


class BurnRequest(BaseModel):
    item_id: int = Field(..., description="Item ID to burn")
    quantity: float = Field(..., gt=0, description="Quantity to deduct")
    ticket_id: str = Field(..., description="POS ticket reference")
    burn_uuid: Optional[str] = Field(None, description="Idempotency key")


class BurnResponse(BaseModel):
    success: bool
    message: str
    burn_uuid: str
    details: dict


@router.post("/burn", response_model=BurnResponse)
async def burn_item(request: BurnRequest, engine: InventoryEngine = Depends(get_engine)):
    success, message, details = engine.burn_item(
        item_id=request.item_id, quantity=request.quantity,
        ticket_id=request.ticket_id, burn_uuid=request.burn_uuid)
    if not success:
        raise HTTPException(400, detail=message)
    return BurnResponse(success=success, message=message,
                        burn_uuid=details["burn_uuid"], details=details)
