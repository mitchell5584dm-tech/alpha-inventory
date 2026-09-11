import pytest
import os
import tempfile
from core.database import Database
from core.engine import InventoryEngine

@pytest.fixture
def engine():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    db = Database(path)
    eng = InventoryEngine(db)
    yield eng
    os.unlink(path)

def test_burn_decreases_stock(engine):
    item_id = engine.add_item("Test Flour", unit="lbs", par_level=5.0)
    engine.receive_batch(item_id, 50.0)
    success, msg, details = engine.burn_item(item_id, 10.0, "TICK-001")
    assert success, msg
    report = engine.get_stock_report()
    assert report[0]["stock"] == 40.0

def test_burn_insufficient_stock(engine):
    item_id = engine.add_item("Test Oil", unit="oz")
    engine.receive_batch(item_id, 5.0)
    success, msg, details = engine.burn_item(item_id, 10.0, "TICK-002")
    assert not success
    assert "Insufficient" in msg

def test_variance_flag(engine):
    item_id = engine.add_item("Test Salt", unit="g")
    engine.receive_batch(item_id, 100.0)
    engine.burn_item(item_id, 20.0, "TICK-003")
    result = engine.record_physical_count(item_id, 70.0)
    assert result["variance_percent"] == pytest.approx(12.5, abs=0.1)
    assert not result["within_tolerance"]

def test_reconcile_ticket(engine):
    item_id = engine.add_item("Test Sugar", unit="g")
    engine.receive_batch(item_id, 200.0)
    engine.burn_item(item_id, 50.0, "TICK-004")
    result = engine.reconcile_ticket("TICK-004")
    assert result["found"]
    assert result["total_quantity"] == 50.0
