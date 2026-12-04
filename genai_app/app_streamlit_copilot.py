"""Streamlit + LangChain SQL Toolkit + Groq Llama 3 Logistics Dispatch & SQL Copilot."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "cleaned_dataset_5000.csv"
DB_PATH = Path(__file__).resolve().parent / "logistics_readonly.db"

FORBIDDEN_SQL_RE = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|CREATE|REPLACE|ATTACH|PRAGMA)\b",
    re.IGNORECASE,
)

SAMPLE_QUESTIONS = [
    "Which hub has the highest net margin and lowest SLA breach rate?",
    "Compare EV-Van vs Diesel-LCV cost per km and SLA breach rate.",
    "Which lanes have average load factor below 45%?",
    "Top 5 drivers with the highest SLA penalty INR.",
    "What-if: calculate savings if 25% of low-load Diesel-LCV trips consolidate by 15%.",
]


def is_safe_readonly_sql(query: str) -> bool:
    """Enforce read-only SELECT/WITH SQL guardrail."""
    stripped = query.strip()
    if not stripped.upper().startswith(("SELECT", "WITH")):
        return False
    return FORBIDDEN_SQL_RE.search(stripped) is None


@st.cache_resource
def init_sqlite_db() -> Path:
    """Load cleaned CSV into a local SQLite database for SQL Copilot queries."""
    df = pd.read_csv(CSV_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        df.to_sql("fact_shipments", conn, if_exists="replace", index=False)
    finally:
        conn.close()
    return DB_PATH


def run_readonly_query(sql: str) -> pd.DataFrame:
    """Execute validated read-only SQL against SQLite."""
    if not is_safe_readonly_sql(sql):
        raise ValueError("Blocked unsafe SQL: only read-only SELECT/WITH queries are permitted.")
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(sql, conn)
    finally:
        conn.close()


def deterministic_fallback_answer(prompt: str) -> tuple[str, str, pd.DataFrame]:
    """Deterministic SQL + Text-to-Math fallback when GROQ_API_KEY is not set."""
    q = prompt.lower()
    if "ev" in q or "diesel" in q or "vehicle" in q:
        sql = (
            "SELECT vehicle_type, COUNT(*) AS trips, ROUND(AVG(cost_per_km_inr), 2) AS avg_cpk_inr, "
            "ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct "
            "FROM fact_shipments GROUP BY vehicle_type ORDER BY avg_cpk_inr ASC"
        )
        df = run_readonly_query(sql)
        return "Vehicle unit-economics comparison from `fact_shipments`:", sql, df
    if "load factor" in q or "45%" in q or "lane" in q:
        sql = (
            "SELECT lane_id, COUNT(*) AS trips, ROUND(AVG(load_factor_pct), 2) AS avg_load_pct, "
            "ROUND(SUM(total_cost_inr), 2) AS total_cost_inr "
            "FROM fact_shipments GROUP BY lane_id ORDER BY avg_load_pct ASC LIMIT 10"
        )
        df = run_readonly_query(sql)
        return "Lowest load-factor lanes requiring consolidation:", sql, df
    if "driver" in q or "penalty" in q:
        sql = (
            "SELECT driver_id, COUNT(*) AS trips, SUM(sla_breached) AS breaches, "
            "ROUND(SUM(sla_penalty_inr), 2) AS total_penalty_inr "
            "FROM fact_shipments GROUP BY driver_id ORDER BY total_penalty_inr DESC LIMIT 5"
        )
        df = run_readonly_query(sql)
        return "Top 5 drivers by cumulative SLA penalty:", sql, df
    if "what-if" in q or "savings" in q or "consolidate" in q:
        sql = (
            "SELECT hub_code, COUNT(*) AS eligible_trips, "
            "ROUND(SUM(total_cost_inr), 2) AS current_cost_inr, "
            "ROUND(SUM(total_cost_inr) * 0.25 * 0.15, 2) AS projected_savings_inr "
            "FROM fact_shipments WHERE vehicle_type = 'Diesel-LCV' AND load_factor_pct < 60.0 "
            "GROUP BY hub_code ORDER BY projected_savings_inr DESC"
        )
        df = run_readonly_query(sql)
        total_sav = round(float(df["projected_savings_inr"].sum()), 2)
        return f"Text-to-Math What-If Consolidation Savings = **₹{total_sav:,.2f}** across hubs:", sql, df

    sql = (
        "SELECT hub_code, COUNT(*) AS shipments, ROUND(SUM(net_margin_inr), 2) AS net_margin_inr, "
        "ROUND(100.0 * SUM(sla_breached) / COUNT(*), 2) AS sla_breach_pct "
        "FROM fact_shipments GROUP BY hub_code ORDER BY net_margin_inr DESC"
    )
    df = run_readonly_query(sql)
    return "Hub-level net margin and SLA breach performance:", sql, df


def ask_copilot(prompt: str) -> tuple[str, str | None, pd.DataFrame | None]:
    """Use LangChain + Groq Llama 3 when GROQ_API_KEY is set, otherwise deterministic SQL fallback."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if api_key:
        try:
            from langchain_community.agent_toolkits import create_sql_agent
            from langchain_community.utilities import SQLDatabase
            from langchain_groq import ChatGroq

            db = SQLDatabase.from_uri(f"sqlite:///{DB_PATH}")
            llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0, api_key=api_key)
            agent = create_sql_agent(llm=llm, db=db, verbose=False)
            response = agent.invoke({"input": f"Read-only SELECT only. {prompt}"})
            return str(response.get("output", "")), None, None
        except Exception as exc:
            msg, sql, df = deterministic_fallback_answer(prompt)
            return f"(Groq fallback due to `{exc}`)\n\n{msg}", sql, df
    return deterministic_fallback_answer(prompt)


def main() -> None:
    st.set_page_config(page_title="Logistics AI Dispatch & SQL Copilot", layout="wide")
    init_sqlite_db()

    st.title("Logistics & Last-Mile Route Cost Optimization — AI Dispatch Copilot")
    kpi_df = run_readonly_query(
        "SELECT COUNT(*) AS shipments, ROUND(SUM(revenue_inr), 2) AS revenue, "
        "ROUND(SUM(net_margin_inr), 2) AS margin, "
        "ROUND(100.0 * SUM(sla_breached)/COUNT(*), 2) AS sla_pct, "
        "ROUND(AVG(load_factor_pct), 2) AS load_pct FROM fact_shipments"
    )
    row = kpi_df.iloc[0]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Validated Shipments", f"{int(row['shipments']):,}")
    c2.metric("Total Revenue", f"₹{row['revenue']:,.0f}")
    c3.metric("Net Margin", f"₹{row['margin']:,.0f}")
    c4.metric("SLA Breach Rate", f"{row['sla_pct']:.2f}%")
    c5.metric("Avg Load Factor", f"{row['load_pct']:.2f}%")

    st.markdown("#### Quick Business Questions")
    cols = st.columns(len(SAMPLE_QUESTIONS))
    selected_q = None
    for idx, q_text in enumerate(SAMPLE_QUESTIONS):
        if cols[idx].button(f"Q{idx + 1}", help=q_text, use_container_width=True):
            selected_q = q_text

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    user_q = st.chat_input("Ask a route cost, SLA, or What-If savings question...") or selected_q
    if user_q:
        st.session_state.messages.append({"role": "user", "content": user_q})
        with st.chat_message("user"):
            st.markdown(user_q)

        answer, sql_used, result_df = ask_copilot(user_q)
        with st.chat_message("assistant"):
            st.markdown(answer)
            if sql_used:
                st.code(sql_used, language="sql")
            if result_df is not None:
                st.dataframe(result_df, use_container_width=True)
        st.session_state.messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
