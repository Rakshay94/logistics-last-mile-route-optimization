"""Build a 4-tab formula-driven Excel KPI Reconciliation & What-If Model using openpyxl."""

from __future__ import annotations

import csv
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

ROOT_DIR = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT_DIR / "data" / "cleaned_dataset_5000.csv"
XLSX_PATH = Path(__file__).resolve().parent / "logistics_kpi_reconciliation_model.xlsx"

INT_COLS = {"planned_mins", "actual_mins", "sla_breached"}
FLOAT_COLS = {
    "distance_km",
    "payload_kg",
    "load_factor_pct",
    "fuel_cost_inr",
    "driver_cost_inr",
    "sla_penalty_inr",
    "revenue_inr",
    "total_cost_inr",
    "net_margin_inr",
    "cost_per_km_inr",
}


def build_workbook() -> Path:
    """Create 4-tab Excel workbook with SUMIFS, COUNTIFS, and What-If sensitivity formulas."""
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Run data/generate_and_validate_data.py first: {CSV_PATH} not found.")

    with CSV_PATH.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = list(reader.fieldnames or [])
        rows = list(reader)

    wb = openpyxl.Workbook()

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)

    # Tab 4: Cleaned_Data (populate first so we know exact row count)
    ws_data = wb.active
    ws_data.title = "Cleaned_Data"
    ws_data.append(cols)
    for cell in ws_data[1]:
        cell.fill = header_fill
        cell.font = header_font

    for row in rows:
        typed_row: list[object] = []
        for col in cols:
            val = row[col]
            if col in INT_COLS:
                typed_row.append(int(val))
            elif col in FLOAT_COLS:
                typed_row.append(float(val))
            else:
                typed_row.append(val)
        ws_data.append(typed_row)

    max_row = len(rows) + 1
    # Column letters in Cleaned_Data:
    # A: shipment_id, C: hub_code, E: vehicle_type, J: load_factor_pct, M: sla_breached,
    # N: fuel_cost_inr, Q: revenue_inr, R: total_cost_inr, S: net_margin_inr, T: cost_per_km_inr

    # Tab 1: Executive_KPIs
    ws_exec = wb.create_sheet(title="Executive_KPIs", index=0)
    ws_exec.append(["Metric", "Formula Value", "Notes"])
    for cell in ws_exec[1]:
        cell.fill = header_fill
        cell.font = header_font

    exec_rows = [
        ("Total Validated Shipments", f"=COUNTA(Cleaned_Data!A2:A{max_row})", "0 duplicates"),
        ("Total Revenue (INR)", f"=SUM(Cleaned_Data!Q2:Q{max_row})", "Gross billed freight"),
        ("Total Operating Cost (INR)", f"=SUM(Cleaned_Data!R2:R{max_row})", "Fuel + Driver + SLA Penalty"),
        ("Total Net Margin (INR)", f"=SUM(Cleaned_Data!S2:S{max_row})", "Revenue minus Total Cost"),
        ("Avg Load Factor (%)", f"=AVERAGE(Cleaned_Data!J2:J{max_row})", "Target >= 75%"),
        ("SLA Breach Count", f"=COUNTIF(Cleaned_Data!M2:M{max_row}, 1)", "Actual mins > Planned mins"),
        ("SLA Breach Rate (%)", "=B7/B2*100", "Target <= 12%"),
        ("Avg Cost per KM (INR)", f"=AVERAGE(Cleaned_Data!T2:T{max_row})", "Blended fleet CPK"),
    ]
    for metric, formula, note in exec_rows:
        ws_exec.append([metric, formula, note])

    # Tab 2: Hub_Performance
    ws_hub = wb.create_sheet(title="Hub_Performance", index=1)
    ws_hub.append(
        ["Hub Code", "Shipments", "Revenue (INR)", "Total Cost (INR)", "Net Margin (INR)", "SLA Breaches", "Breach Rate (%)"]
    )
    for cell in ws_hub[1]:
        cell.fill = header_fill
        cell.font = header_font

    hubs = ["BLR-Hub", "MUM-Hub", "DEL-Hub", "HYD-Hub", "PUN-Hub"]
    for idx, hub in enumerate(hubs, start=2):
        ws_hub.append(
            [
                hub,
                f"=COUNTIF(Cleaned_Data!C2:C{max_row}, A{idx})",
                f"=SUMIFS(Cleaned_Data!Q2:Q{max_row}, Cleaned_Data!C2:C{max_row}, A{idx})",
                f"=SUMIFS(Cleaned_Data!R2:R{max_row}, Cleaned_Data!C2:C{max_row}, A{idx})",
                f"=SUMIFS(Cleaned_Data!S2:S{max_row}, Cleaned_Data!C2:C{max_row}, A{idx})",
                f"=COUNTIFS(Cleaned_Data!C2:C{max_row}, A{idx}, Cleaned_Data!M2:M{max_row}, 1)",
                f"=F{idx}/B{idx}*100",
            ]
        )

    # Tab 3: WhatIf_Route_Simulator
    ws_sim = wb.create_sheet(title="WhatIf_Route_Simulator", index=2)
    ws_sim.append(["Parameter / Output", "Value", "Description"])
    for cell in ws_sim[1]:
        cell.fill = header_fill
        cell.font = header_font

    sim_rows = [
        ("EV Fleet Shift (%)", 0.25, "Share of Diesel-LCV trips shifted to EV-Van"),
        ("EV Fuel Cost Reduction Factor", 0.55, "55% lower fuel cost per km on EV vs Diesel"),
        ("Low-Load Consolidation Rate (%)", 0.15, "Trips <60% load consolidated"),
        (
            "Current Diesel-LCV Fuel Spend (INR)",
            f'=SUMIFS(Cleaned_Data!N2:N{max_row}, Cleaned_Data!E2:E{max_row}, "Diesel-LCV")',
            "Baseline Diesel fuel",
        ),
        (
            "Current Low-Load Total Cost (INR)",
            f'=SUMIFS(Cleaned_Data!R2:R{max_row}, Cleaned_Data!J2:J{max_row}, "<60")',
            "Trips below 60% load factor",
        ),
        ("Projected EV Fuel Savings (INR)", "=B5*B2*B3", "What-If EV shift savings"),
        ("Projected Consolidation Savings (INR)", "=B6*B4", "What-If route consolidation savings"),
        ("Total Projected Annualized Savings (INR)", "=(B7+B8)*2", "2x 6-month dataset annualized"),
    ]
    for label, val, desc in sim_rows:
        ws_sim.append([label, val, desc])
    ws_sim["A9"].font = bold_font
    ws_sim["B9"].font = bold_font

    for ws in (ws_exec, ws_hub, ws_sim):
        ws.column_dimensions["A"].width = 36
        ws.column_dimensions["B"].width = 22
        ws.column_dimensions["C"].width = 34

    wb.save(XLSX_PATH)
    print(f"Saved 4-tab Excel KPI model -> {XLSX_PATH}")
    return XLSX_PATH


if __name__ == "__main__":
    build_workbook()
