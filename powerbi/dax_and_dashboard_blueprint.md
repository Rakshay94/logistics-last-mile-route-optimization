# Power BI Star Schema, DAX Measures & Dashboard Blueprint

## 1. Star-Schema Data Model
Import `data/cleaned_dataset_5000.csv` as `fact_shipments` and connect to dimension tables:
- `dim_hub[hub_code]` (1) -> `fact_shipments[hub_code]` (*) — Single-direction cross-filter
- `dim_vehicle[vehicle_type]` (1) -> `fact_shipments[vehicle_type]` (*) — Single-direction cross-filter
- `dim_lane[lane_id]` (1) -> `fact_shipments[lane_id]` (*) — Single-direction cross-filter
- `dim_calendar[Date]` (1) -> `fact_shipments[dispatch_date]` (*) — Marked as Date Table

---

## 2. Core & Advanced DAX Measures (15+ Measures)

```dax
// 1. Total Shipments
Total Shipments = COUNTROWS(fact_shipments)

// 2. Total Revenue
Total Revenue INR = SUM(fact_shipments[revenue_inr])

// 3. Total Operating Cost
Total Cost INR = SUM(fact_shipments[total_cost_inr])

// 4. Net Margin INR
Net Margin INR = [Total Revenue INR] - [Total Cost INR]

// 5. Net Margin %
Net Margin % = DIVIDE([Net Margin INR], [Total Revenue INR], 0)

// 6. SLA Breached Trips
SLA Breached Trips = CALCULATE(COUNTROWS(fact_shipments), fact_shipments[sla_breached] = 1)

// 7. SLA Breach Rate %
SLA Breach Rate % = DIVIDE([SLA Breached Trips], [Total Shipments], 0)

// 8. Average Load Factor %
Avg Load Factor % = AVERAGE(fact_shipments[load_factor_pct])

// 9. Blended Cost per KM
Cost per KM INR = DIVIDE([Total Cost INR], SUM(fact_shipments[distance_km]), 0)

// 10. Hub Share of Total Cost % (ALL removes hub filter)
Hub Cost Share % =
DIVIDE(
    [Total Cost INR],
    CALCULATE([Total Cost INR], ALL(dim_hub[hub_code])),
    0
)

// 11. Dynamic SLA Health Tier (SWITCH)
SLA Health Tier =
SWITCH(
    TRUE(),
    [SLA Breach Rate %] <= 0.10, "Green - On Target",
    [SLA Breach Rate %] <= 0.18, "Amber - Watch",
    "Red - Escalate"
)

// 12. YTD Revenue (Time Intelligence)
Revenue YTD = TOTALYTD([Total Revenue INR], dim_calendar[Date])

// 13. Prior Month Margin (Time Intelligence)
Prior Month Margin = CALCULATE([Net Margin INR], DATEADD(dim_calendar[Date], -1, MONTH))

// 14. MoM Margin Delta
MoM Margin Delta = [Net Margin INR] - [Prior Month Margin]

// 15. Lane Cost Rank (Iterator + RANKX)
Lane Cost Rank = RANKX(ALL(dim_lane[lane_id]), [Total Cost INR], , DESC, DENSE)

// 16. Weighted Average Delay Minutes (SUMX Iterator)
Avg Delay Mins =
AVERAGEX(
    FILTER(fact_shipments, fact_shipments[sla_breached] = 1),
    fact_shipments[actual_mins] - fact_shipments[planned_mins]
)
```

---

## 3. Report Pages, Drill-Through & Bookmarks
1. **Page 1 — Executive Control Tower:** 5 KPI cards (`Total Revenue`, `Net Margin %`, `SLA Breach Rate %`, `Avg Load Factor %`, `Cost per KM`), monthly MoM margin waterfall, and Hub Cost Share bar chart.
2. **Page 2 — Route & Fleet Unit Economics:** EV vs Diesel vs 3W scatter plot (`Avg Load Factor %` vs `Cost per KM INR`), Pareto 80/20 lane cost table, and What-If Parameter slider (`EV Shift %`: `0%` to `50%`).
3. **Page 3 — Lane Drill-Through & SLA Diagnostics:** Right-click any `lane_id` to drill through to driver-level SLA penalties and loss-making shipment IDs.
4. **Bookmarks:** Toggle between `"Cost View"` and `"SLA Risk View"` using two top-right pill buttons with `Selected Visuals` bookmark scope.
