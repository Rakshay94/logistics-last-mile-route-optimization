# Logistics & Last-Mile Route Cost Optimization + AI Dispatch Agent

End-to-end Supply Chain & Last-Mile Logistics analytics portfolio repository built for **Rakshay Singh** ([GitHub](https://github.com/Rakshay94) | [LinkedIn](https://www.linkedin.com/in/rakshay-singh-a25aa5121)).

## Architecture (Kimball Star Schema + AI Dispatch Copilot)

```mermaid
flowchart LR
  Raw[Dirty Synthetic Feed\n5,280 rows w/ Nulls, Dups, Outliers] --> DQ[data/generate_and_validate_data.py\nBefore/After DQ Audit + Assert Gates]
  DQ --> Clean[data/cleaned_dataset_5000.csv\n5,200 Validated Shipments]
  Clean --> SQL[sql/schema_and_20_queries.sql\nStar Schema + 20 Analytical Queries]
  Clean --> Excel[excel/build_excel_kpi_model.py\n4-Tab Formula Workbook]
  Clean --> ML[notebooks/eda_stats_and_ml_pipeline.py\nChi-Square, KNN Imputer, ML Comparison]
  Clean --> App[genai_app/app_streamlit_copilot.py\nRead-Only SQL Copilot + Groq Llama 3]
```

## Repository Layout
- `data/generate_and_validate_data.py` — Generates 5,280 dirty shipment records, audits & repairs nulls, duplicates, mixed date formats, casing typos, and physical outliers, then writes `data/cleaned_dataset_5000.csv`.
- `sql/schema_and_20_queries.sql` — Kimball Star Schema (`dim_hub`, `dim_vehicle`, `dim_lane`, `fact_shipments`, `vw_executive_logistics_kpis`) + 20 advanced analytical SQL queries (`LAG`, `LEAD`, `DENSE_RANK`, `NTILE`, `GROUPING SETS`, Pareto 80/20, Z-scores, Cohort retention).
- `excel/build_excel_kpi_model.py` — Builds a 4-tab formula-driven `.xlsx` workbook (`Executive_KPIs`, `Hub_Performance`, `WhatIf_Route_Simulator`, `Cleaned_Data`).
- `powerbi/dax_and_dashboard_blueprint.md` — Star-schema relationships, 16 DAX measures, Drill-Through, and Bookmark guide.
- `notebooks/eda_stats_and_ml_pipeline.py` — Hypothesis testing (Chi-Square & 95% CI), `SimpleImputer` vs `KNNImputer` benchmark, and Scikit-learn SLA delay prediction comparison.
- `genai_app/app_streamlit_copilot.py` — Deployable Streamlit + LangChain SQL Toolkit + Groq Llama 3 Copilot with read-only SQL guardrails and deterministic offline fallback.

## Quickstart

```bash
pip install -r requirements.txt
python data/generate_and_validate_data.py
python excel/build_excel_kpi_model.py
python notebooks/eda_stats_and_ml_pipeline.py
streamlit run genai_app/app_streamlit_copilot.py
```
