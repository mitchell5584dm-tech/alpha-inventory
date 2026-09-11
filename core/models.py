from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from enum import Enum
import uuid


class BurnStatus(Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    DUPLICATE = "duplicate"


@dataclass
class BurnRecord:
    burn_uuid: str
    item_id: int
    quantity: float
    batch_id: int
    ticket_id: str
    timestamp: datetime
    status: BurnStatus = BurnStatus.COMPLETED

    def __post_init__(self):
        if not self.burn_uuid:
            self.burn_uuid = str(uuid.uuid4())


@dataclass
class Batch:
    id: int
    item_id: int
    quantity_received: float
    quantity_remaining: float
    received_date: datetime
    expiry_date: Optional[datetime] = None

    @property
    def is_expired(self) -> bool:
        return self.expiry_date is not None and datetime.now() > self.expiry_date

    @property
    def is_depleted(self) -> bool:
        return self.quantity_remaining <= 0


@dataclass
class StockItem:
    id: int
    name: str
    unit: str
    stock: float
    par_level: float
    shelf_life_days: Optional[int] = None
    category: Optional[str] = None

    @property
    def is_low_stock(self) -> bool:
        return self.stock <= self.par_level
