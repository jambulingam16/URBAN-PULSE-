import pandas as pd
import streamlit as st
from utils.db import run_query

st.set_page_config(page_title="Geography & Bottlenecks", layout="wide")
st.title("🗺️ Geography and Service Bottlenecks")

TABLE = "urban_pulse_db.service_requests"


# ------------------------------------------------------------------
# Query Helper
# ------------------------------------------------------------------
def _build_where(
    year=None, borough=None, agency=None, complaint_type=None, closed_only=False
):
  clauses = []
  params = []
  if closed_only:
    clauses.extend([
        "closed_date IS NOT NULL",
        "created_date IS NOT NULL",
        "closed_date >= created_date",
    ])
  if year and year != "All":
    clauses.append("YEAR(created_date) = %s")
    params.append(int(year))
  if borough and borough != "All":
    clauses.append("borough = %s")
    params.append(borough)
  if agency and agency != "All":
    clauses.append("agency = %s")
    params.append(agency)
  if complaint_type and complaint_type != "All":
    clauses.append("complaint_type = %s")
    params.append(complaint_type)
  where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
  return where_sql, tuple(params)


# ------------------------------------------------------------------
# The 3 Required Analysis Functions
# ------------------------------------------------------------------
@st.cache_data(ttl=300)
def geographic_complaint_concentration(
    year=None, agency=None, complaint_type=None, min_requests=50
):
  where_sql, params = _build_where(
      year=year, agency=agency, complaint_type=complaint_type
  )
  query = f"""
        SELECT
            borough,
            incident_zip,
            COUNT(*) AS request_count
        FROM {TABLE}
        {where_sql}
        GROUP BY borough, incident_zip
        HAVING COUNT(*) >= %s
        ORDER BY request_count DESC
    """
  return run_query(query, params + (int(min_requests),))


@st.cache_data(ttl=300)
def closure_rate_comparison(
    group_by="agency", year=None, borough=None, agency=None, min_requests=10
):
  allowed_groups = {"agency", "borough", "complaint_type"}
  if group_by not in allowed_groups:
    group_by = "agency"

  where_sql, params = _build_where(year=year, borough=borough, agency=agency)
  query = f"""
        SELECT
            {group_by} AS group_label,
            COUNT(*) AS total_requests,
            SUM(CASE WHEN closed_date IS NOT NULL THEN 1 ELSE 0 END) AS closed_requests,
            ROUND(
                (SUM(CASE WHEN closed_date IS NOT NULL THEN 1 ELSE 0 END) * 100.0) / COUNT(*),
                2
            ) AS closure_rate_pct
        FROM {TABLE}
        {where_sql}
        GROUP BY {group_by}
        HAVING COUNT(*) >= %s
        ORDER BY closure_rate_pct ASC
    """
  return run_query(query, params + (int(min_requests),))


@st.cache_data(ttl=300)
def high_volume_long_duration_categories(
    year=None,
    borough=None,
    agency=None,
    min_count=10,
    volume_quantile=0.5,
    duration_quantile=0.5,
):
  where_sql, params = _build_where(
      year=year, borough=borough, agency=agency, closed_only=True
  )
  query = f"""
        SELECT
            complaint_type,
            TIMESTAMPDIFF(SECOND, created_date, closed_date) / 3600.0 AS resolution_hours
        FROM {TABLE}
        {where_sql}
    """
  df = run_query(query, params)
  if df.empty:
    return pd.DataFrame(), None, None

  df["resolution_hours"] = pd.to_numeric(
      df["resolution_hours"], errors="coerce"
  )
  df = df.dropna(subset=["resolution_hours"])

  grouped = (
      df.groupby("complaint_type")["resolution_hours"]
      .agg(request_count="count", median_hours="median", mean_hours="mean")
      .reset_index()
  )
  grouped = grouped[grouped["request_count"] >= int(min_count)]
  if grouped.empty:
    return pd.DataFrame(), None, None

  vol_thresh = grouped["request_count"].quantile(volume_quantile)
  dur_thresh = grouped["median_hours"].quantile(duration_quantile)

  bottlenecks = grouped[
      (grouped["request_count"] >= vol_thresh)
      & (grouped["median_hours"] >= dur_thresh)
  ].copy()
  bottlenecks["median_hours"] = bottlenecks["median_hours"].round(2)
  bottlenecks["mean_hours"] = bottlenecks["mean_hours"].round(2)
  return (
      bottlenecks.sort_values(
          ["request_count", "median_hours"], ascending=[False, False]
      ),
      round(vol_thresh, 1),
      round(dur_thresh, 2),
  )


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
selected_complaint = st.sidebar.text_input("Complaint Type (optional)")

year_arg = None if selected_year == "All" else selected_year
borough_arg = None if selected_borough == "All" else selected_borough
agency_arg = selected_agency.strip() if selected_agency.strip() else None
complaint_arg = (
    selected_complaint.strip() if selected_complaint.strip() else None
)

# ------------------------------------------------------------------
# UI Layout
# ------------------------------------------------------------------
st.subheader("1. Geographic Complaint Concentration")
min_geo = st.slider(
    "Minimum requests per Borough / ZIP",
    min_value=10,
    max_value=500,
    value=50,
    step=10,
)
df_geo = geographic_complaint_concentration(
    year=year_arg,
    agency=agency_arg,
    complaint_type=complaint_arg,
    min_requests=min_geo,
)
if not df_geo.empty:
  borough_totals = (
      df_geo.groupby("borough")["request_count"]
      .sum()
      .sort_values(ascending=False)
  )
  st.bar_chart(borough_totals)
  with st.expander("View Top Borough & ZIP Combinations"):
    st.dataframe(df_geo.head(50), use_container_width=True, hide_index=True)
else:
  st.info("No geographic groups meet the selected filters.")

st.subheader("2. Closure Rate Comparison")
col_g1, col_g2 = st.columns([2, 1])
with col_g1:
  group_choice = st.selectbox(
      "Group closure rate by", ["agency", "borough", "complaint_type"]
  )
with col_g2:
  min_close = st.number_input(
      "Min Requests", min_value=1, value=10, step=5, key="min_close"
  )

df_close = closure_rate_comparison(
    group_by=group_choice,
    year=year_arg,
    borough=borough_arg,
    agency=agency_arg,
    min_requests=min_close,
)
if not df_close.empty:
  st.bar_chart(
      df_close.set_index("group_label")["closure_rate_pct"].head(20)
  )
  st.dataframe(df_close, use_container_width=True, hide_index=True)
else:
  st.info("No records found for closure rate comparison.")

st.subheader("3. High-Volume, Long-Duration Bottlenecks")
c1, c2, c3 = st.columns(3)
with c1:
  min_b_count = st.number_input(
      "Min Count", min_value=1, value=10, step=5, key="min_b_count"
  )
with c2:
  vol_q = st.slider("Volume Quantile Threshold", 0.1, 0.9, 0.5, 0.1)
with c3:
  dur_q = st.slider("Duration Quantile Threshold", 0.1, 0.9, 0.5, 0.1)

df_bottlenecks, vol_thresh, dur_thresh = high_volume_long_duration_categories(
    year=year_arg,
    borough=borough_arg,
    agency=agency_arg,
    min_count=min_b_count,
    volume_quantile=vol_q,
    duration_quantile=dur_q,
)
if not df_bottlenecks.empty:
  st.caption(
      f"Showing complaint types with **≥ {vol_thresh} requests** and "
      f"**≥ {dur_thresh} hrs median resolution**."
  )
  st.scatter_chart(
      df_bottlenecks,
      x="request_count",
      y="median_hours",
      size="request_count",
      color="complaint_type",
  )
  st.dataframe(df_bottlenecks, use_container_width=True, hide_index=True)
else:
  st.info("No complaint categories exceed both thresholds.")
