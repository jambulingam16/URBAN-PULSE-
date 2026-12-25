Python
import pandas as pd
import streamlit as st
from utils.db import run_query

st.set_page_config(
    page_title="URBAN PULSE — NYC 311 Dashboard",
    page_icon="🏙️",
    layout="wide",
)

st.title("🏙️ URBAN PULSE — NYC 311 Service Request Dashboard")
st.caption("Backed by TiDB Cloud (`urban_pulse_db.service_requests`)")

# --- Load Filter Options Safely ---
try:
    bounds_df = run_query(
        """
        SELECT
            MIN(DATE(created_date)) AS min_date,
            MAX(DATE(created_date)) AS max_date
        FROM urban_pulse_db.service_requests
        WHERE created_date IS NOT NULL
        """
    )
    boroughs_df = run_query(
        """
        SELECT DISTINCT borough
        FROM urban_pulse_db.service_requests
        WHERE borough IS NOT NULL AND TRIM(borough) != ''
        ORDER BY borough
        """
    )
    complaints_df = run_query(
        """
        SELECT complaint_type, COUNT(*) AS cnt
        FROM urban_pulse_db.service_requests
        WHERE complaint_type IS NOT NULL AND TRIM(complaint_type) != ''
        GROUP BY complaint_type
        ORDER BY cnt DESC
        LIMIT 50
        """
    )
except Exception as e:
    st.error(
        f"Unable to connect to TiDB Cloud. Please verify your Streamlit secrets "
        f"(`TIDB_HOST`, `TIDB_USER`, `TIDB_PASSWORD`, `TIDB_DATABASE`).\n\nDetails: `{e}`"
    )
    st.stop()

if bounds_df.empty or pd.isna(bounds_df.loc[0, "min_date"]):
    st.warning("No records found in `urban_pulse_db.service_requests`.")
    st.stop()

min_dt = pd.to_datetime(bounds_df.loc[0, "min_date"]).date()
max_dt = pd.to_datetime(bounds_df.loc[0, "max_date"]).date()
borough_options = ["All"] + boroughs_df["borough"].tolist()
complaint_options = ["All"] + complaints_df["complaint_type"].tolist()

# --- Sidebar Filters ---
st.sidebar.header("Dashboard Filters")
date_range = st.sidebar.date_input(
    "Created Date Range",
    value=(min_dt, max_dt),
    min_value=min_dt,
    max_value=max_dt,
)
selected_borough = st.sidebar.selectbox("Borough", borough_options)
selected_complaint = st.sidebar.selectbox("Complaint Type (Top 50)", complaint_options)

if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date = end_date = date_range

borough_param = None if selected_borough == "All" else selected_borough
complaint_param = None if selected_complaint == "All" else selected_complaint

# --- Filtered Query ---
filter_sql = """
    WHERE DATE(created_date) BETWEEN %s AND %s
      AND (%s IS NULL OR borough = %s)
      AND (%s IS NULL OR complaint_type = %s)
"""
params = (
    str(start_date),
    str(end_date),
    borough_param,
    borough_param,
    complaint_param,
    complaint_param,
)

df = run_query(
    f"""
    SELECT
        unique_key,
        created_date,
        closed_date,
        agency,
        complaint_type,
        descriptor,
        borough,
        status,
        resolution_duration_hours
    FROM urban_pulse_db.service_requests
    {filter_sql}
    LIMIT 100000
    """,
    params,
)

if df.empty:
    st.info("No service requests match your current filter selection. Try widening the date range or resetting filters.")
    st.stop()

# Ensure numeric durations
df["resolution_duration_hours"] = pd.to_numeric(df["resolution_duration_hours"], errors="coerce")

# --- Exact 5 KPIs ---
total_requests = len(df)
closed_mask = df["status"].str.lower() == "closed"
recorded_closure_pct = (closed_mask.sum() / total_requests) * 100 if total_requests else 0.0
open_requests = (~closed_mask).sum()

valid_durations = df["resolution_duration_hours"].dropna()
valid_durations = valid_durations[valid_durations >= 0]
median_res_hrs = valid_durations.median() if not valid_durations.empty else 0.0
over_72_hrs = (valid_durations > 72).sum()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total requests", f"{total_requests:,}")
k2.metric("Recorded closure", f"{recorded_closure_pct:.1f}%")
k3.metric("Open requests", f"{open_requests:,}")
k4.metric("Median resolution", f"{median_res_hrs:.1f} hrs")
k5.metric("Over 72 hours", f"{over_72_hrs:,}")

st.divider()

# --- Interactive Charts ---
c1, c2 = st.columns(2)

with c1:
    st.subheader("Top 10 Complaint Types")
    top10 = (
        df["complaint_type"]
        .value_counts()
        .head(10)
        .sort_values(ascending=True)
    )
    st.bar_chart(top10, horizontal=True)

with c2:
    st.subheader("Volume by Borough")
    by_borough = df["borough"].value_counts()
    st.bar_chart(by_borough)

st.divider()

# --- Filtered Record Preview Table ---
st.subheader("Filtered Record Preview (First 200 rows)")
st.dataframe(df.head(200), use_container_width=True)
