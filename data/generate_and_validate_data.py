"""Synthetic 5,000+ row Logistics & Last-Mile Delivery generator with DQ audit & cleaning."""

from __future__ import annotations

import csv
import random
import statistics
from datetime import datetime, timedelta
from pathlib import Path

OUTPUT_CSV = Path(__file__).resolve().parent / "cleaned_dataset_5000.csv"

HUB_CANONICAL = {
    "blr-hub": "BLR-Hub",
    "blr hub": "BLR-Hub",
    "bengaluru": "BLR-Hub",
    "mum-hub": "MUM-Hub",
    "mumbai": "MUM-Hub",
    "del-hub": "DEL-Hub",
    "delhi": "DEL-Hub",
    "hyd-hub": "HYD-Hub",
    "hyderabad": "HYD-Hub",
    "pun-hub": "PUN-Hub",
    "pune": "PUN-Hub",
}

VEHICLE_CANONICAL = {
    "ev-van": "EV-Van",
    "ev van": "EV-Van",
    "diesel-lcv": "Diesel-LCV",
    "lcv": "Diesel-LCV",
    "3w-cargo": "3W-Cargo",
    "3w": "3W-Cargo",
    "linehaul-truck": "Linehaul-Truck",
    "truck": "Linehaul-Truck",
}

FIELDNAMES = [
    "shipment_id",
    "dispatch_date",
    "hub_code",
    "lane_id",
    "vehicle_type",
    "driver_id",
    "client_id",
    "distance_km",
    "payload_kg",
    "load_factor_pct",
    "planned_mins",
    "actual_mins",
    "sla_breached",
    "fuel_cost_inr",
    "driver_cost_inr",
    "sla_penalty_inr",
    "revenue_inr",
    "total_cost_inr",
    "net_margin_inr",
    "cost_per_km_inr",
]


def _parse_mixed_date(raw_date: str) -> str:
    """Normalize YYYY-MM-DD, DD/MM/YYYY, and YYYY.MM.DD into ISO YYYY-MM-DD."""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y.%m.%d"):
        try:
            return datetime.strptime(raw_date.strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return "2025-01-01"


def generate_dirty_logistics_data(n_rows: int = 5200, seed: int = 42) -> list[dict[str, object]]:
    """Generate realistic dirty last-mile shipment records for DQ auditing."""
    rng = random.Random(seed)
    hubs_dirty = ["BLR-Hub", "blr-hub", "BLR hub", "MUM-Hub", "mumbai", "DEL-Hub", "delhi", "HYD-Hub", "PUN-Hub", "pune"]
    vehicles_dirty = ["EV-Van", "ev-van", "Diesel-LCV", "lcv", "3W-Cargo", "3w", "Linehaul-Truck", "truck"]
    lanes = [f"LANE-{i:02d}" for i in range(1, 21)]
    drivers = [f"DRV-{i:03d}" for i in range(1, 121)]
    clients = [f"CLN-{i:03d}" for i in range(1, 61)]

    base_dt = datetime(2025, 1, 1)
    records: list[dict[str, object]] = []

    for i in range(1, n_rows + 1):
        sid = f"SHP-{i:05d}"
        dispatch_dt = base_dt + timedelta(days=i % 180)
        if i % 15 == 0:
            date_str = dispatch_dt.strftime("%d/%m/%Y")
        elif i % 23 == 0:
            date_str = dispatch_dt.strftime("%Y.%m.%d")
        else:
            date_str = dispatch_dt.strftime("%Y-%m-%d")

        hub = hubs_dirty[i % len(hubs_dirty)]
        veh = vehicles_dirty[i % len(vehicles_dirty)]
        lane = lanes[i % len(lanes)]
        driver = drivers[i % len(drivers)]
        client = clients[i % len(clients)]

        distance_km = round(rng.uniform(8.0, 145.0), 2)
        payload_kg = round(rng.uniform(40.0, 950.0), 2)
        capacity_kg = 1000.0 if "Truck" in veh or "LCV" in veh else 600.0
        load_factor_pct = round(min(100.0, (payload_kg / capacity_kg) * 100.0), 2)

        planned_mins = int(25 + distance_km * 1.45)
        is_delayed = int(rng.random() < (0.28 if load_factor_pct > 82 or distance_km > 95 else 0.11))
        actual_mins = int(planned_mins + (rng.randint(18, 75) if is_delayed else rng.randint(-10, 14)))
        actual_mins = max(15, actual_mins)

        fuel_cost: float | None = round(distance_km * (7.2 if "EV" not in veh else 2.8) + rng.uniform(40, 160), 2)
        driver_cost = round(220.0 + (actual_mins / 60.0) * 115.0, 2)
        sla_penalty = round(350.0 if is_delayed else 0.0, 2)
        revenue_inr = round(420.0 + distance_km * 16.5 + payload_kg * 0.65, 2)

        if i % 40 == 0:
            fuel_cost = None
        if i % 55 == 0:
            distance_km = -25.0
        if i % 70 == 0:
            payload_kg = 25000.0
        actual_mins_val: int | None = None if i % 85 == 0 else actual_mins

        records.append(
            {
                "shipment_id": sid,
                "dispatch_date": date_str,
                "hub_code": hub,
                "lane_id": lane,
                "vehicle_type": veh,
                "driver_id": driver,
                "client_id": client,
                "distance_km": distance_km,
                "payload_kg": payload_kg,
                "load_factor_pct": load_factor_pct,
                "planned_mins": planned_mins,
                "actual_mins": actual_mins_val,
                "sla_breached": is_delayed,
                "fuel_cost_inr": fuel_cost,
                "driver_cost_inr": driver_cost,
                "sla_penalty_inr": sla_penalty,
                "revenue_inr": revenue_inr,
            }
        )

    # Inject 80 duplicate shipment_id rows
    dups = [dict(row) for row in rng.sample(records, 80)]
    return records + dups


def clean_and_audit_data(raw_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Audit raw dirty data, clean all anomalies, print Before-vs-After table, and assert invariants."""
    before_rows = len(raw_rows)
    seen_ids: set[str] = set()
    before_dups = 0
    before_nulls = 0
    before_neg_dist = 0
    before_outliers = 0

    for row in raw_rows:
        sid = str(row["shipment_id"])
        if sid in seen_ids:
            before_dups += 1
        seen_ids.add(sid)
        for val in row.values():
            if val is None:
                before_nulls += 1
        if float(row["distance_km"]) <= 0:  # type: ignore[arg-type]
            before_neg_dist += 1
        if float(row["payload_kg"]) > 5000:  # type: ignore[arg-type]
            before_outliers += 1

    # 1. Deduplicate primary key
    deduped: list[dict[str, object]] = []
    kept_ids: set[str] = set()
    for row in raw_rows:
        sid = str(row["shipment_id"])
        if sid not in kept_ids:
            kept_ids.add(sid)
            deduped.append(dict(row))

    # Compute valid medians for outlier & null repair
    valid_dists = [float(r["distance_km"]) for r in deduped if float(r["distance_km"]) > 0]  # type: ignore[arg-type]
    valid_pays = [float(r["payload_kg"]) for r in deduped if float(r["payload_kg"]) <= 5000]  # type: ignore[arg-type]
    med_dist = round(statistics.median(valid_dists), 2)
    med_pay = round(statistics.median(valid_pays), 2)

    fuel_by_veh: dict[str, list[float]] = {}
    mins_by_veh: dict[str, list[int]] = {}
    for r in deduped:
        veh = VEHICLE_CANONICAL.get(str(r["vehicle_type"]).strip().lower(), "Diesel-LCV")
        r["vehicle_type"] = veh
        if r["fuel_cost_inr"] is not None:
            fuel_by_veh.setdefault(veh, []).append(float(r["fuel_cost_inr"]))  # type: ignore[arg-type]
        if r["actual_mins"] is not None:
            mins_by_veh.setdefault(veh, []).append(int(r["actual_mins"]))  # type: ignore[arg-type]

    med_fuel = {k: round(statistics.median(v), 2) for k, v in fuel_by_veh.items()}
    med_mins = {k: int(round(statistics.median(v))) for k, v in mins_by_veh.items()}

    cleaned: list[dict[str, object]] = []
    for r in deduped:
        veh = str(r["vehicle_type"])
        hub = HUB_CANONICAL.get(str(r["hub_code"]).strip().lower(), "BLR-Hub")
        dist = float(r["distance_km"])  # type: ignore[arg-type]
        if dist <= 0:
            dist = med_dist
        pay = float(r["payload_kg"])  # type: ignore[arg-type]
        if pay > 5000:
            pay = med_pay

        fuel = float(r["fuel_cost_inr"]) if r["fuel_cost_inr"] is not None else med_fuel[veh]  # type: ignore[arg-type]
        actual = int(r["actual_mins"]) if r["actual_mins"] is not None else med_mins[veh]  # type: ignore[arg-type]
        planned = int(r["planned_mins"])  # type: ignore[arg-type]
        breached = 1 if actual > planned else 0
        penalty = 350.0 if breached == 1 else 0.0
        driver_cost = float(r["driver_cost_inr"])  # type: ignore[arg-type]
        revenue = float(r["revenue_inr"])  # type: ignore[arg-type]
        total_cost = round(fuel + driver_cost + penalty, 2)
        net_margin = round(revenue - total_cost, 2)
        cpk = round(total_cost / dist, 2)

        cleaned.append(
            {
                "shipment_id": r["shipment_id"],
                "dispatch_date": _parse_mixed_date(str(r["dispatch_date"])),
                "hub_code": hub,
                "lane_id": r["lane_id"],
                "vehicle_type": veh,
                "driver_id": r["driver_id"],
                "client_id": r["client_id"],
                "distance_km": dist,
                "payload_kg": pay,
                "load_factor_pct": r["load_factor_pct"],
                "planned_mins": planned,
                "actual_mins": actual,
                "sla_breached": breached,
                "fuel_cost_inr": round(fuel, 2),
                "driver_cost_inr": round(driver_cost, 2),
                "sla_penalty_inr": penalty,
                "revenue_inr": round(revenue, 2),
                "total_cost_inr": total_cost,
                "net_margin_inr": net_margin,
                "cost_per_km_inr": cpk,
            }
        )

    cleaned.sort(key=lambda x: str(x["shipment_id"]))

    after_rows = len(cleaned)
    after_dups = after_rows - len({str(r["shipment_id"]) for r in cleaned})
    after_nulls = sum(1 for r in cleaned for v in r.values() if v is None)
    after_neg_dist = sum(1 for r in cleaned if float(r["distance_km"]) <= 0)  # type: ignore[arg-type]
    after_outliers = sum(1 for r in cleaned if float(r["payload_kg"]) > 5000)  # type: ignore[arg-type]

    print("=== BEFORE vs AFTER DATA QUALITY AUDIT ===")
    print(f"{'Metric':<28} | {'Before':>10} | {'After':>10}")
    print("-" * 55)
    print(f"{'Total Rows':<28} | {before_rows:>10} | {after_rows:>10}")
    print(f"{'Duplicate shipment_id':<28} | {before_dups:>10} | {after_dups:>10}")
    print(f"{'Total Null Cells':<28} | {before_nulls:>10} | {after_nulls:>10}")
    print(f"{'Non-Positive Distance':<28} | {before_neg_dist:>10} | {after_neg_dist:>10}")
    print(f"{'Payload Outliers (>5000kg)':<28} | {before_outliers:>10} | {after_outliers:>10}")
    print("-" * 55)

    assert after_rows >= 5000, f"Expected >= 5000 rows, got {after_rows}"
    assert after_dups == 0, f"Found {after_dups} duplicate shipment_ids"
    assert after_nulls == 0, f"Found {after_nulls} null cells"
    assert after_neg_dist == 0, "Found non-positive distances"
    assert after_outliers == 0, "Found payload outliers"
    assert {str(r["hub_code"]) for r in cleaned} == {"BLR-Hub", "MUM-Hub", "DEL-Hub", "HYD-Hub", "PUN-Hub"}

    return cleaned


if __name__ == "__main__":
    raw = generate_dirty_logistics_data(n_rows=5200, seed=42)
    cleaned_rows = clean_and_audit_data(raw)
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(cleaned_rows)
    print(f"Saved {len(cleaned_rows)} validated rows -> {OUTPUT_CSV}")
