import pandas as pd
import streamlit as st
from utils.db import run_query

st.set_page_config(page_title="Volume & Trends", layout="wide")
st.title("📊 Volume and Trends Analysis")

TABLE = "urban_pulse_db.service_requests"


# ------------------------------------------------------------------
# Query Helper Functions
# ------------------------------------------------------------------
def _build_where(year=None, borough=None, agency=None):
  clauses = []
  params = []
  if year and year != "All":
    clauses.append("YEAR(created_date) = %s")
    params.append(int(year))
  if borough and borough != "All":
    clauses.append("borough = %s")
    params.append(borough)
  if agency and agency != "All":
    clauses.append("agency = %s")
    params.append(agency)
  where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
  return where_sql, tuple(params)


@st.cache_data(ttl=300)
def top_10_complaints(year=None, borough=None, limit=10):
  where_sql, params = _build_where(year=year, borough=borough)
  query = f"""
        SELECT complaint_type, COUNT(*) AS request_count
        FROM {TABLE}
        {where_sql}
        GROUP BY complaint_type
        ORDER BY request_count DESC
        LIMIT %s
    """
  return run_query(query, params + (limit,))


@st.cache_data(ttl=300)
def agency_workload_distribution(year=None, borough=None):
  where_sql, params = _build_where(year=year, borough=borough)
  query = f"""
        SELECT agency, COUNT(*) AS request_count
        FROM {TABLE}
        {where_sql}
        GROUP BY agency
        ORDER BY request_count DESC
    """
  return run_query(query, params)


@st.cache_data(ttl=300)
def monthly_request_trend(year=None, borough=None, agency=None):
  where_sql, params = _build_where(year=year, borough=borough, agency=agency)
  query = f"""
        SELECT DATE_FORMAT(created_date, '%%Y-%%m') AS month, COUNT(*) AS request_count
        FROM {TABLE}
        {where_sql}
        GROUP BY month
        ORDER BY month ASC
    """
  return run_query(query, params)


@st.cache_data(ttl=300)
def demand_by_weekday_and_hour(year=None, borough=None, agency=None):
  where_sql, params = _build_where(year=year, borough=borough, agency=agency)
  query = f"""
        SELECT DAYNAME(created_date) AS weekday,
               HOUR(created_date) AS hour_of_day,
               COUNT(*) AS request_count
        FROM {TABLE}
        {where_sql}
        GROUP BY weekday, hour_of_day
        ORDER BY FIELD(weekday, 'Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'),
                 hour_of_day
    """
  return run_query(query, params)


@st.cache_data(ttl=300)
def request_status_distribution(year=None, borough=None, agency=None):
  where_sql, params = _build_where(year=year, borough=borough, agency=agency)
  query = f"""
        SELECT status, COUNT(*) AS request_count
        FROM {TABLE}
        {where_sql}
        GROUP BY status
        ORDER BY request_count DESC
    """
  return run_query(query, params)


# ------------------------------------------------------------------
# Sidebar Filters
# ------------------------------------------------------------------
st.sidebar.header("Filters")
selected_year = st.sidebar.selectbox("Year", ["All", 2024, 2025, 2026])
selected_borough = st.sidebar.selectbox(
    "Borough",
    ["All", "BROOKLYN", "QUEENS", "MANHATTAN", "BRONX", "STATEN ISLAND"],
)
selected_agency = st.sidebar.text_input("Agency (optional, e.g. NYPD, HPD)")
agency_filter = selected_agency.strip() if selected_agency.strip() else None

year_arg = None if selected_year == "All" else selected_year
borough_arg = None if selected_borough == "All" else selected_borough

# ------------------------------------------------------------------
# Visualizations
# ------------------------------------------------------------------
col1, col2 = st.columns(2)

with col1:
  st.subheader("Top 10 Complaints")
  df_top = top_10_complaints(year=year_arg, borough=borough_arg, limit=10)
  if not df_top.empty:
    st.bar_chart(df_top.set_index("complaint_type")["request_count"])
  else:
    st.info("No data found for the selected filters.")

with col2:
  st.subheader("Agency Workload Distribution")
  df_agency = agency_workload_distribution(year=year_arg, borough=borough_arg)
  if not df_agency.empty:
    st.bar_chart(df_agency.set_index("agency")["request_count"])
  else:
    st.info("No data found for the selected filters.")

st.subheader("Monthly Request Trend")
df_monthly = monthly_request_trend(
    year=year_arg, borough=borough_arg, agency=agency_filter
)
if not df_monthly.empty:
  st.line_chart(df_monthly.set_index("month")["request_count"])
else:
  st.info("No data found for the selected filters.")

col3, col4 = st.columns(2)

with col3:
  st.subheader("Demand by Weekday & Hour")
  df_demand = demand_by_weekday_and_hour(
      year=year_arg, borough=borough_arg, agency=agency_filter
  )
  if not df_demand.empty:
    pivot = df_demand.pivot(
        index="weekday", columns="hour_of_day", values="request_count"
    ).fillna(0)
    st.dataframe(pivot, use_container_width=True)
  else:
    st.info("No data found for the selected filters.")

with col4:
  st.subheader("Request Status Distribution")
  df_status = request_status_distribution(
      year=year_arg, borough=borough_arg, agency=agency_filter
  )
  if not df_status.empty:
    st.bar_chart(df_status.set_index("status")["request_count"])
  else:
    st.info("No data found for the selected filters.")
