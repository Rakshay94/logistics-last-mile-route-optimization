-- =============================================================================
-- Logistics & Last-Mile Route Cost Optimization — Kimball Star Schema & 20 SQL Queries
-- Compatible with PostgreSQL & SQLite/DuckDB analytical patterns
-- =============================================================================

-- 1. STAR SCHEMA DDL (Dimension & Fact Tables)
CREATE TABLE IF NOT EXISTS dim_hub (
    hub_code        TEXT PRIMARY KEY,
    region          TEXT NOT NULL,
    hub_tier        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_vehicle (
    vehicle_type    TEXT PRIMARY KEY,
    fuel_category   TEXT NOT NULL,
    max_capacity_kg REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_lane (
    lane_id         TEXT PRIMARY KEY,
    lane_band       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_shipments (
    shipment_id     TEXT PRIMARY KEY,
    dispatch_date   TEXT NOT NULL,
    hub_code        TEXT NOT NULL REFERENCES dim_hub(hub_code),
    lane_id         TEXT NOT NULL REFERENCES dim_lane(lane_id),
    vehicle_type    TEXT NOT NULL REFERENCES dim_vehicle(vehicle_type),
    driver_id       TEXT NOT NULL,
    client_id       TEXT NOT NULL,
    distance_km     REAL NOT NULL,
    payload_kg      REAL NOT NULL,
    load_factor_pct REAL NOT NULL,
    planned_mins    INTEGER NOT NULL,
    actual_mins     INTEGER NOT NULL,
    sla_breached    INTEGER NOT NULL,
    fuel_cost_inr   REAL NOT NULL,
    driver_cost_inr REAL NOT NULL,
    sla_penalty_inr REAL NOT NULL,
    revenue_inr     REAL NOT NULL,
    total_cost_inr  REAL NOT NULL,
    net_margin_inr  REAL NOT NULL,
    cost_per_km_inr REAL NOT NULL
);

-- Executive KPI View
CREATE VIEW IF NOT EXISTS vw_executive_logistics_kpis AS
SELECT
    COUNT(*) AS total_shipments,
    ROUND(SUM(revenue_inr), 2) AS total_revenue_inr,
    ROUND(SUM(total_cost_inr), 2) AS total_cost_inr,
    ROUND(SUM(net_margin_inr), 2) AS total_net_margin_inr,
    ROUND(AVG(load_factor_pct), 2) AS avg_load_factor_pct,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_rate_pct,
    ROUND(AVG(cost_per_km_inr), 2) AS avg_cost_per_km_inr
FROM fact_shipments;

-- =============================================================================
-- 20 ADVANCED ANALYTICAL SQL QUERIES
-- =============================================================================

-- Q1: Executive KPI Summary from View
SELECT * FROM vw_executive_logistics_kpis;

-- Q2: Hub-Level Cost, Margin & SLA Performance Ranking (DENSE_RANK)
SELECT
    hub_code,
    COUNT(*) AS shipments,
    ROUND(SUM(revenue_inr), 2) AS revenue_inr,
    ROUND(SUM(total_cost_inr), 2) AS cost_inr,
    ROUND(SUM(net_margin_inr), 2) AS net_margin_inr,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct,
    DENSE_RANK() OVER (ORDER BY SUM(net_margin_inr) DESC) AS margin_rank
FROM fact_shipments
GROUP BY hub_code;

-- Q3: Monthly Revenue & Margin Trend with MoM Growth (LAG)
WITH monthly AS (
    SELECT
        SUBSTR(dispatch_date, 1, 7) AS month_ym,
        ROUND(SUM(revenue_inr), 2) AS revenue_inr,
        ROUND(SUM(net_margin_inr), 2) AS net_margin_inr
    FROM fact_shipments
    GROUP BY SUBSTR(dispatch_date, 1, 7)
)
SELECT
    month_ym,
    revenue_inr,
    net_margin_inr,
    LAG(net_margin_inr) OVER (ORDER BY month_ym) AS prev_month_margin,
    ROUND(net_margin_inr - COALESCE(LAG(net_margin_inr) OVER (ORDER BY month_ym), net_margin_inr), 2) AS mom_delta_inr
FROM monthly
ORDER BY month_ym;

-- Q4: Next-Month SLA Breach Forecast Comparison (LEAD)
WITH monthly_sla AS (
    SELECT
        SUBSTR(dispatch_date, 1, 7) AS month_ym,
        ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct
    FROM fact_shipments
    GROUP BY SUBSTR(dispatch_date, 1, 7)
)
SELECT
    month_ym,
    sla_breach_pct,
    LEAD(sla_breach_pct) OVER (ORDER BY month_ym) AS next_month_sla_pct
FROM monthly_sla
ORDER BY month_ym;

-- Q5: 7-Day Rolling Average Cost per KM (Rolling Window Frame)
WITH daily_cpk AS (
    SELECT
        dispatch_date,
        ROUND(AVG(cost_per_km_inr), 2) AS daily_avg_cpk
    FROM fact_shipments
    GROUP BY dispatch_date
)
SELECT
    dispatch_date,
    daily_avg_cpk,
    ROUND(AVG(daily_avg_cpk) OVER (ORDER BY dispatch_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS rolling_7d_cpk
FROM daily_cpk
ORDER BY dispatch_date;

-- Q6: Pareto 80/20 Lane Cost Concentration (Cumulative Running Total)
WITH lane_costs AS (
    SELECT
        lane_id,
        ROUND(SUM(total_cost_inr), 2) AS lane_cost_inr
    FROM fact_shipments
    GROUP BY lane_id
),
ranked AS (
    SELECT
        lane_id,
        lane_cost_inr,
        SUM(lane_cost_inr) OVER (ORDER BY lane_cost_inr DESC) AS cum_cost_inr,
        SUM(lane_cost_inr) OVER () AS grand_total_cost_inr
    FROM lane_costs
)
SELECT
    lane_id,
    lane_cost_inr,
    ROUND(100.0 * cum_cost_inr / grand_total_cost_inr, 2) AS cum_cost_pct,
    CASE WHEN 100.0 * cum_cost_inr / grand_total_cost_inr <= 80.0 THEN 'TOP_80_PCT' ELSE 'TAIL_20_PCT' END AS pareto_tier
FROM ranked
ORDER BY lane_cost_inr DESC;

-- Q7: Client RFM / Value Quartile Segmentation (NTILE)
WITH client_agg AS (
    SELECT
        client_id,
        COUNT(*) AS frequency,
        ROUND(SUM(revenue_inr), 2) AS monetary_inr,
        ROUND(AVG(sla_breached) * 100.0, 2) AS breach_pct
    FROM fact_shipments
    GROUP BY client_id
)
SELECT
    client_id,
    frequency,
    monetary_inr,
    breach_pct,
    NTILE(4) OVER (ORDER BY monetary_inr DESC) AS value_quartile
FROM client_agg
ORDER BY monetary_inr DESC;

-- Q8: Multi-Dimensional Rollup via GROUPING SETS (PostgreSQL) / UNION ALL Equivalent
-- (Standard SQL GROUPING SETS for Hub x Vehicle cost matrix)
SELECT
    COALESCE(hub_code, 'ALL_HUBS') AS hub_code,
    COALESCE(vehicle_type, 'ALL_VEHICLES') AS vehicle_type,
    COUNT(*) AS shipments,
    ROUND(SUM(total_cost_inr), 2) AS total_cost_inr
FROM fact_shipments
GROUP BY GROUPING SETS ((hub_code, vehicle_type), (hub_code), ());

-- Q9: Underutilized Load-Factor Routes (< 45% Capacity)
SELECT
    lane_id,
    vehicle_type,
    COUNT(*) AS low_load_trips,
    ROUND(AVG(load_factor_pct), 2) AS avg_load_pct,
    ROUND(SUM(total_cost_inr), 2) AS wasted_capacity_cost_inr
FROM fact_shipments
WHERE load_factor_pct < 45.0
GROUP BY lane_id, vehicle_type
HAVING COUNT(*) >= 5
ORDER BY wasted_capacity_cost_inr DESC;

-- Q10: Vehicle Type Unit Economics (EV vs Diesel vs 3W)
SELECT
    vehicle_type,
    COUNT(*) AS trips,
    ROUND(AVG(distance_km), 2) AS avg_dist_km,
    ROUND(AVG(fuel_cost_inr / distance_km), 2) AS fuel_per_km_inr,
    ROUND(AVG(cost_per_km_inr), 2) AS total_per_km_inr,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct
FROM fact_shipments
GROUP BY vehicle_type
ORDER BY total_per_km_inr ASC;

-- Q11: Statistical Z-Score Outlier Detection on Shipment Cost per KM
WITH stats AS (
    SELECT
        AVG(cost_per_km_inr) AS mean_cpk,
        SQRT(AVG(cost_per_km_inr * cost_per_km_inr) - AVG(cost_per_km_inr) * AVG(cost_per_km_inr)) AS std_cpk
    FROM fact_shipments
)
SELECT
    f.shipment_id,
    f.hub_code,
    f.lane_id,
    f.cost_per_km_inr,
    ROUND((f.cost_per_km_inr - s.mean_cpk) / NULLIF(s.std_cpk, 0), 2) AS z_score
FROM fact_shipments f
CROSS JOIN stats s
WHERE ABS((f.cost_per_km_inr - s.mean_cpk) / NULLIF(s.std_cpk, 0)) > 2.5
ORDER BY z_score DESC
LIMIT 25;

-- Q12: Client Cohort Retention by First Dispatch Month
WITH first_seen AS (
    SELECT client_id, MIN(SUBSTR(dispatch_date, 1, 7)) AS cohort_month
    FROM fact_shipments
    GROUP BY client_id
),
activity AS (
    SELECT DISTINCT f.client_id, fs.cohort_month, SUBSTR(f.dispatch_date, 1, 7) AS active_month
    FROM fact_shipments f
    JOIN first_seen fs ON f.client_id = fs.client_id
)
SELECT
    cohort_month,
    active_month,
    COUNT(DISTINCT client_id) AS active_clients
FROM activity
GROUP BY cohort_month, active_month
ORDER BY cohort_month, active_month;

-- Q13: Top 10 Highest-Penalty Drivers (SLA Coaching List)
SELECT
    driver_id,
    COUNT(*) AS total_trips,
    SUM(sla_breached) AS breached_trips,
    ROUND(SUM(sla_penalty_inr), 2) AS total_penalty_inr,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS breach_rate_pct
FROM fact_shipments
GROUP BY driver_id
HAVING SUM(sla_breached) > 0
ORDER BY total_penalty_inr DESC, breach_rate_pct DESC
LIMIT 10;

-- Q14: Distance Band Elasticity (Short vs Medium vs Long Last-Mile)
SELECT
    CASE
        WHEN distance_km < 30 THEN '01_SHORT_<30KM'
        WHEN distance_km < 80 THEN '02_MEDIUM_30_80KM'
        ELSE '03_LONG_>80KM'
    END AS distance_band,
    COUNT(*) AS trips,
    ROUND(AVG(cost_per_km_inr), 2) AS avg_cpk_inr,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct
FROM fact_shipments
GROUP BY 1
ORDER BY 1;

-- Q15: Loss-Making Shipments (Negative Net Margin Audit)
SELECT
    shipment_id,
    hub_code,
    lane_id,
    vehicle_type,
    revenue_inr,
    total_cost_inr,
    net_margin_inr
FROM fact_shipments
WHERE net_margin_inr < 0
ORDER BY net_margin_inr ASC
LIMIT 25;

-- Q16: Hub-to-Lane SLA Breach Heatmap Matrix
SELECT
    hub_code,
    lane_id,
    COUNT(*) AS trips,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS breach_pct
FROM fact_shipments
GROUP BY hub_code, lane_id
HAVING COUNT(*) >= 10
ORDER BY breach_pct DESC
LIMIT 20;

-- Q17: EV Fleet Adoption & Savings Potential by Hub
SELECT
    hub_code,
    SUM(CASE WHEN vehicle_type = 'EV-Van' THEN 1 ELSE 0 END) AS ev_trips,
    COUNT(*) AS total_trips,
    ROUND(100.0 * SUM(CASE WHEN vehicle_type = 'EV-Van' THEN 1 ELSE 0 END) / COUNT(*), 2) AS ev_share_pct
FROM fact_shipments
GROUP BY hub_code
ORDER BY ev_share_pct DESC;

-- Q18: Percentile Distribution (Median & P90 Cost per KM Approximation)
WITH ordered AS (
    SELECT
        cost_per_km_inr,
        ROW_NUMBER() OVER (ORDER BY cost_per_km_inr) AS rn,
        COUNT(*) OVER () AS total_n
    FROM fact_shipments
)
SELECT
    ROUND(MAX(CASE WHEN rn = CAST(total_n * 0.50 AS INTEGER) THEN cost_per_km_inr END), 2) AS p50_cpk_inr,
    ROUND(MAX(CASE WHEN rn = CAST(total_n * 0.90 AS INTEGER) THEN cost_per_km_inr END), 2) AS p90_cpk_inr
FROM ordered;

-- Q19: Weekend vs Weekday Dispatch SLA Comparison
SELECT
    CASE
        WHEN CAST(STRFTIME('%w', dispatch_date) AS INTEGER) IN (0, 6) THEN 'WEEKEND'
        ELSE 'WEEKDAY'
    END AS day_type,
    COUNT(*) AS trips,
    ROUND(AVG(actual_mins - planned_mins), 2) AS avg_delay_mins,
    ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct
FROM fact_shipments
GROUP BY 1;

-- Q20: What-If 15% Consolidation Savings Estimate on Low-Load Diesel Trips
SELECT
    hub_code,
    COUNT(*) AS eligible_trips,
    ROUND(SUM(total_cost_inr), 2) AS current_cost_inr,
    ROUND(SUM(total_cost_inr) * 0.15, 2) AS projected_15pct_savings_inr
FROM fact_shipments
WHERE vehicle_type = 'Diesel-LCV' AND load_factor_pct < 60.0
GROUP BY hub_code
ORDER BY projected_15pct_savings_inr DESC;
