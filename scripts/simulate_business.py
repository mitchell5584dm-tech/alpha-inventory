import os
import requests
import random
import time
import sys
from datetime import datetime, timedelta

BASE = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

ITEMS = [
    ("Chicken Breast", "lbs", 20, 7, "protein"),
    ("Romaine Lettuce", "heads", 10, 5, "produce"),
    ("Mozzarella Cheese", "lbs", 8, 14, "dairy"),
    ("Tomato Sauce", "oz", 40, 180, "dry"),
    ("Burger Buns", "each", 50, 5, "bakery"),
    ("Ground Beef", "lbs", 25, 3, "protein"),
    ("Olive Oil", "oz", 60, 365, "dry"),
    ("Fresh Basil", "oz", 6, 4, "produce"),
]

TICKETS = [f"POS-{i:04d}" for i in range(1, 501)]
item_ids = {}


def api(method, path, **kwargs):
    r = getattr(requests, method)(f"{BASE}{path}", **kwargs)
    if r.status_code >= 400:
        print(f"  API ERROR {r.status_code}: {r.text[:200]}")
        return None
    return r.json()


def create_items():
    print("=== Creating items ===")
    existing = api("get", "/items") or []
    existing_names = {i["name"]: i["id"] for i in existing}
    for name, unit, par, shelf, cat in ITEMS:
        if name in existing_names:
            item_ids[name] = existing_names[name]
            print(f"  {name} exists -> id={existing_names[name]}")
            continue
        result = api("post", "/items", json={
            "name": name, "unit": unit, "par_level": par,
            "shelf_life_days": shelf, "category": cat})
        if result:
            item_ids[name] = result["id"]
            print(f"  {name} created -> id={result['id']}")


def receive_stock():
    print("\n=== Receiving stock ===")
    for name, unit, par, shelf, cat in ITEMS:
        qty = random.uniform(par * 2, par * 4)
        expiry = (datetime.now() + timedelta(days=random.randint(2, max(shelf - 1, 2)))).isoformat()
        result = api("post", "/batches", json={
            "item_id": item_ids[name], "quantity": round(qty, 2), "expiry_date": expiry})
        if result:
            print(f"  {name}: received {qty:.1f} {unit}, batch #{result['id']}, expires {expiry[:10]}")


def simulate_day(day_num):
    print(f"\n=== Day {day_num} operations ===")
    burns_today = random.randint(3, 8)
    for _ in range(burns_today):
        name = random.choice(list(item_ids.keys()))
        qty = random.uniform(1, 10)
        ticket = random.choice(TICKETS)
        result = api("post", "/burn", json={
            "item_id": item_ids[name], "quantity": round(qty, 2), "ticket_id": ticket})
        if result:
            print(f"  Burn: {name} -{qty:.1f} (ticket {ticket})")


def do_count_cycle(day_num):
    print(f"\n=== Day {day_num} physical counts ===")
    items_to_count = random.sample(list(item_ids.keys()), min(3, len(item_ids)))
    stock_data = api("get", "/stock")
    if not stock_data:
        return
    stock_map = {i["name"]: i["stock"] for i in stock_data}
    for name in items_to_count:
        theoretical = stock_map.get(name, 0)
        variance = random.uniform(-0.05, 0.08)
        actual = max(0, theoretical * (1 + variance))
        notes = random.choice([
            "routine check", "possible spillage", "portion control issue",
            "theft suspected", "accurate", "calibration check"])
        result = api("post", "/count", json={
            "item_id": item_ids[name], "actual_qty": round(actual, 2), "notes": notes})
        if result:
            status = "OK" if result.get("within_tolerance") else "ALERT"
            print(f"  {name}: theo={theoretical:.1f} actual={actual:.1f} var={result['variance_percent']}% [{status}]")


def check_alerts(day_num):
    result = api("post", "/alerts/generate")
    if not result:
        print(f"\n=== Day {day_num} alerts (generation failed) ===")
        return
    count = result.get("active_count", result.get("detail", "?"))
    print(f"\n=== Day {day_num} alerts ({count} active) ===")
    alerts = api("get", "/alerts")
    if alerts:
        for alert in alerts[:5]:
            print(f"  [{alert['severity'].upper()}] {alert['message']}")
        if len(alerts) > 5:
            print(f"  ... and {len(alerts) - 5} more")


def run_dashboard(day_num):
    d = api("get", "/dashboard")
    if not d:
        return
    s = d["summary"]
    print(f"\n=== Day {day_num} dashboard ===")
    print(f"  Items: {s['total_items']} | Low stock: {s['low_stock_count']}")
    print(f"  Expiring soon: {s['expiring_soon_count']} | Expired: {s['expired_batch_count']}")
    print(f"  Active alerts: {s['active_alerts_count']}")
    print(f"  Avg variance (30d): {s['avg_variance_30d']}% | Burns (30d): {s['total_burns_30d']}")
    print(f"  Burn velocity:")
    for item in d["burn_velocity"][:3]:
        print(f"    {item['name']}: {item['total_burned']:.1f} {item['unit']} ({item['burn_count']} burns)")


def main():
    print("========================================")
    print("  alpha-inventory SIMULATION STARTING")
    print("========================================")
    create_items()
    receive_stock()
    check_alerts(0)

    for day in range(1, 8):
        simulate_day(day)
        if day % 2 == 0:
            do_count_cycle(day)
        if day % 3 == 0:
            check_alerts(day)
        run_dashboard(day)
        print("\n" + "-" * 50)

    print("\n=== Final export ===")
    data = api("get", "/export")
    if data:
        print(f"  Items: {len(data['items'])}")
        print(f"  Batches: {len(data['batches'])}")
        print(f"  Burns: {len(data['burns'])}")
        print(f"  Counts: {len(data['counts'])}")
    print("\nSimulation complete.")


if __name__ == "__main__":
    main()
