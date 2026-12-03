from pydantic import BaseModel, Field
from typing import Literal

StockStatus = Literal["in_stock", "low", "out"]

class InventoryUpdate(BaseModel):
    status: StockStatus
    price: int = Field(ge=0)

class InventoryRow(BaseModel):
    id: str
    pharmacy_id: str
    medicine_id: str
    name: str
    strength: str
    status: StockStatus
    price: int
    updated_at: str

class InventoryList(BaseModel):
    items: list[InventoryRow]

class ImportRowError(BaseModel):
    row: int
    reason: str

class ImportResult(BaseModel):
    imported: int
    failed: list[ImportRowError]