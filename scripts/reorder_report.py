import os
import requests
from datetime import datetime

BASE = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")


def api(method, path, **kwargs):
    r = getattr(requests, method)(f"{BASE}{path}", **kwargs)
    if r.status_code >= 400:
        print(f"API ERROR {r.status_code}: {r.text[:200]}")
        return None
    return r.json()


def print_report():
    print("=" * 80)
    print(f"  RECEIVING & REORDER REPORT — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 80)

    data = api("get", "/reorder/full")
    if not data:
        return

    print(f"\n{'='*80}")
    print("  SECTION 1: TRUCK RECEIVING LOG (Last 30 Days)")
    print(f"{'='*80}\n")
    print(f"{'Item':<20} {'Qty In':<10} {'Qty Left':<10} {'Received':<12} {'Expires':<12} {'Status'}")
    print("-" * 80)
    for b in data["receiving_log"]:
        print(f"{b['name']:<20} {b['qty_received']:<10.1f} {b['qty_remaining']:<10.1f} "
              f"{b['received_date'][:10]:<12} {(b['expiry_date'] or 'N/A')[:10]:<12} {b['freshness']}")

    print(f"\n{'='*80}")
    print("  SECTION 2: BURN LOG (Last 30 Days)")
    print(f"{'='*80}\n")
    print(f"{'Item':<20} {'Qty Burned':<12} {'Ticket':<12} {'Batch':<8} {'Timestamp'}")
    print("-" * 80)
    for b in data["burn_history"][:20]:
        print(f"{b['name']:<20} {b['qty_burned']:<12.1f} {b['ticket_id']:<12} #{b['batch_id']:<6} {b['timestamp'][:16]}")
    if len(data["burn_history"]) > 20:
        print(f"  ... and {len(data['burn_history']) - 20} more burns")

    print(f"\n{'='*80}")
    print("  SECTION 3: REORDER SHEET — ACTION NEEDED")
    print(f"{'='*80}\n")

    needs_reorder = [i for i in data["reorder_items"] if i["needs_reorder"]]
    no_reorder = [i for i in data["reorder_items"] if not i["needs_reorder"]]

    if needs_reorder:
        print(f"{'Item':<20} {'Stock':<10} {'Par':<8} {'Order Qty':<12} {'Velocity/day':<14} {'Days Stock'}")
        print("-" * 80)
        for i in needs_reorder:
            days = f"{i['days_of_stock']}d" if i['days_of_stock'] else "N/A"
            print(f"  *** {i['name']:<16} {i['current_stock']:<10.1f} {i['par_level']:<8.1f} "
                  f"{i['reorder_qty']:<12.1f} {i['daily_velocity']:<14.2f} {days}")
    else:
        print("  No items need reordering.")

    print(f"\n{'='*80}")
    print("  SECTION 4: FULL INVENTORY STATUS")
    print(f"{'='*80}\n")
    print(f"{'Item':<20} {'Stock':<10} {'Par':<8} {'Target':<8} {'7d Burns':<10} {'Vel/day':<10} {'Days Left':<10} {'Batches'}")
    print("-" * 90)
    for i in data["reorder_items"]:
        days = f"{i['days_of_stock']}d" if i['days_of_stock'] else "N/A"
        flag = " *** REORDER ***" if i["needs_reorder"] else ""
        print(f"{i['name']:<20} {i['current_stock']:<10.1f} {i['par_level']:<8.1f} "
              f"{i['target_stock']:<8.1f} {i['burned_7d']:<10.1f} {i['daily_velocity']:<10.2f} "
              f"{days:<10} {len(i['active_batches'])}{flag}")

    print(f"\n{'='*80}")
    print("  SECTION 5: BATCH BREAKDOWN (Active Stock)")
    print(f"{'='*80}\n")
    for i in data["reorder_items"]:
        if i["active_batches"]:
            print(f"  {i['name']} ({i['current_stock']:.1f} {i['unit']} total):")
            for b in i["active_batches"]:
                print(f"    Batch #{b['id']}: {b['qty_remaining']:.1f}/{b['qty_received']:.1f} {i['unit']} "
                      f"| received {b['received_date'][:10]} | expires {(b['expiry_date'] or 'N/A')[:10]} [{b['freshness']}]")
            print()

    print("=" * 80)
    print("  END OF REPORT")
    print("=" * 80)


if __name__ == "__main__":
    print_report()
