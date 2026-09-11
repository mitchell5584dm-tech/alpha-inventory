import uuid
from datetime import datetime
from typing import Tuple, List, Dict, Optional
from core.database import Database
from core.models import BurnRecord, BurnStatus, StockItem


class InventoryEngine:
    def __init__(self, database: Database):
        self.db = database
        self.variance_tolerance = 0.04

    def burn_item(self, item_id: int, quantity: float, ticket_id: str,
                  burn_uuid: str = None) -> Tuple[bool, str, Dict]:
        if burn_uuid is None:
            burn_uuid = str(uuid.uuid4())
        burn = BurnRecord(burn_uuid=burn_uuid, item_id=item_id, quantity=quantity,
                          batch_id=0, ticket_id=ticket_id, timestamp=datetime.now())
        success, message = self.db.execute_burn(burn)
        details = {"burn_uuid": burn_uuid, "item_id": item_id, "quantity": quantity,
                   "ticket_id": ticket_id,
                   "status": "completed" if success else "failed"}
        return success, message, details

    def get_stock_report(self) -> List[Dict]:
        items = self.db.get_all_items()
        return [{"id": i["id"], "name": i["name"], "unit": i["unit"],
                 "stock": round(i["stock"], 2), "par_level": i["par_level"],
                 "is_low": i["stock"] <= i["par_level"],
                 "status": "LOW" if i["stock"] <= i["par_level"] else "OK"} for i in items]

    def record_physical_count(self, item_id: int, actual: float, notes: str = None) -> Dict:
        result = self.db.record_count(item_id, actual, notes)
        if not result["within_tolerance"]:
            result["alert"] = f"VARIANCE EXCEEDED: {result['variance_percent']}%"
        return result

    def reconcile_ticket(self, ticket_id: str) -> Dict:
        burns = self.db.get_burns_by_ticket(ticket_id)
        if not burns:
            return {"ticket_id": ticket_id, "found": False, "total_items": 0,
                    "total_quantity": 0.0, "burn_count": 0, "burns": [], "summary": []}
        item_totals: Dict[int, Dict] = {}
        for burn in burns:
            iid = burn["item_id"]
            if iid not in item_totals:
                item_totals[iid] = {"item_id": iid, "item_name": burn["name"],
                                    "total_quantity": 0.0, "batch_count": 0, "burn_uuids": []}
            item_totals[iid]["total_quantity"] += burn["qty_burned"]
            item_totals[iid]["batch_count"] += 1
            item_totals[iid]["burn_uuids"].append(burn["burn_uuid"])
        for entry in item_totals.values():
            entry["total_quantity"] = round(entry["total_quantity"], 2)
        return {"ticket_id": ticket_id, "found": True,
                "total_items": len(item_totals),
                "total_quantity": round(sum(t["total_quantity"] for t in item_totals.values()), 2),
                "burn_count": len(burns), "burns": burns,
                "summary": list(item_totals.values())}

    def add_item(self, name: str, unit: str = "each", par_level: float = 0,
                 shelf_life_days: int = None, category: str = None) -> int:
        return self.db.add_item(name, unit, par_level, shelf_life_days, category)

    def receive_batch(self, item_id: int, quantity: float, expiry_date: str = None) -> int:
        return self.db.receive_batch(item_id, quantity, expiry_date)
