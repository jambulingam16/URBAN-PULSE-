import pandas as pd
import streamlit as st
from utils.db import run_query

st.set_page_config(page_title="Resolution & SLA", layout="wide")
st.title("⏱️ Resolution Time and SLA Analysis")

TABLE = "urban_pulse_db.service_requests"


# ------------------------------------------------------------------
# Query Helper
# ------------------------------------------------------------------
def _build_where(year=None, borough=None, agency=None):
  # Only include closed requests with a valid closed_date >= created_date
  clauses = [
      "closed_date IS NOT NULL",
      "created_date IS NOT NULL",
      "closed_date >= created_date",
  ]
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
  where_sql = f"WHERE {' AND '.join(clauses)}"
  return where_sql, tuple(params)


@st.cache_data(ttl=300)
def _fetch_durations(year=None, borough=None, agency=None):
  where_sql, params = _build_where(year=year, borough=borough, agency=agency)
  query = f"""
        SELECT
            complaint_type,
            agency,
            TIMESTAMPDIFF(SECOND, created_date, closed_date) / 3600.0 AS resolution_hours
        FROM {TABLE}
        {where_sql}
    """
  df = run_query(query, params)
  if not df.empty:
    df["resolution_hours"] = pd.to_numeric(
        df["resolution_hours"], errors="coerce"
    )
    df = df.dropna(subset=["resolution_hours"])
  return df


# ------------------------------------------------------------------
# The 5 Required Analysis Functions
# ------------------------------------------------------------------
def resolution_duration_stats(year=None, borough=None, agency=None):
  df = _fetch_durations(year=year, borough=borough, agency=agency)
  if df.empty:
    return pd.DataFrame()
  s = df["resolution_hours"]
  return pd.DataFrame([{
      "Total Closed Requests": len(s),
      "Mean (hrs)": round(s.mean(), 2),
      "Median (hrs)": round(s.median(), 2),
      "Std Dev (hrs)": round(s.std(), 2),
      "Min (hrs)": round(s.min(), 2),
      "P90 (hrs)": round(s.quantile(0.90), 2),
      "Max (hrs)": round(s.max(), 2),
  }])


def median_resolution_by_complaint(year=None, borough=None, min_count=10):
  df = _fetch_durations(year=year, borough=borough)
  if df.empty:
    return pd.DataFrame()
  grouped = (
      df.groupby("complaint_type")["resolution_hours"]
      .agg(count="count", median_hours="median", mean_hours="mean")
      .reset_index()
  )
  grouped = grouped[grouped["count"] >= min_count]
  return grouped.sort_values("median_hours", ascending=False).head(15)


def median_resolution_by_agency(year=None, borough=None, min_count=10):
  df = _fetch_durations(year=year, borough=borough)
  if df.empty:
    return pd.DataFrame()
  grouped = (
      df.groupby("agency")["resolution_hours"]
      .agg(count="count", median_hours="median", mean_hours="mean")
      .reset_index()
  )
  grouped = grouped[grouped["count"] >= min_count]
  return grouped.sort_values("median_hours", ascending=False)


def iqr_outlier_investigation(year=None, borough=None, agency=None):
  df = _fetch_durations(year=year, borough=borough, agency=agency)
  if df.empty:
    return pd.DataFrame(), pd.DataFrame()
  s = df["resolution_hours"]
  q1 = s.quantile(0.25)
  q3 = s.quantile(0.75)
  iqr = q3 - q1
  upper_bound = q3 + 1.5 * iqr
  lower_bound = max(0, q1 - 1.5 * iqr)

  outliers = df[df["resolution_hours"] > upper_bound]
  summary = pd.DataFrame([{
      "Q1 (hrs)": round(q1, 2),
      "Q3 (hrs)": round(q3, 2),
      "IQR (hrs)": round(iqr, 2),
      "Lower Bound (hrs)": round(lower_bound, 2),
      "Upper Bound (hrs)": round(upper_bound, 2),
      "Outlier Count": len(outliers),
      "Outlier %": round((len(outliers) / len(df)) * 100, 2),
  }])
  top_outliers = outliers.sort_values("resolution_hours", ascending=False).head(
      20
  )
  return summary, top_outliers


def resolution_time_skewness_and_dist(year=None, borough=None, agency=None):
  df = _fetch_durations(year=year, borough=borough, agency=agency)
  if df.empty:
    return None, pd.DataFrame()
  skew_val = round(df["resolution_hours"].skew(), 3)
  bins = [0, 1, 6, 24, 72, 168, float("inf")]
  labels = ["<1 hr", "1–6 hrs", "6–24 hrs", "1–3 days", "3–7 days", ">7 days"]
  df["bucket"] = pd.cut(
      df["resolution_hours"], bins=bins, labels=labels, right=False
  )
  dist = (
      df["bucket"].value_counts().reindex(labels, fill_value=0).reset_index()
  )
  dist.columns = ["Resolution Bucket", "Request Count"]
  return skew_val, dist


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
min_count = st.sidebar.number_input(
    "Min Request Count (for medians)", min_value=1, value=10, step=1
)

year_arg = None if selected_year == "All" else selected_year
borough_arg = None if selected_borough == "All" else selected_borough
agency_arg = selected_agency.strip() if selected_agency.strip() else None

# ------------------------------------------------------------------
# UI Layout
# ------------------------------------------------------------------
st.subheader("1. Resolution Duration Summary")
df_stats = resolution_duration_stats(
    year=year_arg, borough=borough_arg, agency=agency_arg
)
if not df_stats.empty:
  row = df_stats.iloc[0]
  c1, c2, c3, c4 = st.columns(4)
  c1.metric("Closed Requests", f"{int(row['Total Closed Requests']):,}")
  c2.metric("Median (hrs)", f"{row['Median (hrs)']:.2f}")
  c3.metric("Mean (hrs)", f"{row['Mean (hrs)']:.2f}")
  c4.metric("P90 (hrs)", f"{row['P90 (hrs)']:.2f}")
  st.dataframe(df_stats, use_container_width=True, hide_index=True)
else:
  st.info("No closed requests found for the selected filters.")

col1, col2 = st.columns(2)
with col1:
  st.subheader("2. Median Resolution by Complaint (Top 15 Slowest)")
  df_comp = median_resolution_by_complaint(
      year=year_arg, borough=borough_arg, min_count=int(min_count)
  )
  if not df_comp.empty:
    st.bar_chart(df_comp.set_index("complaint_type")["median_hours"])
    st.dataframe(
        df_comp, use_container_width=True, hide_index=True
    )
  else:
    st.info("No complaints meet the minimum count filter.")

with col2:
  st.subheader("3. Median Resolution by Agency")
  df_ag = median_resolution_by_agency(
      year=year_arg, borough=borough_arg, min_count=int(min_count)
  )
  if not df_ag.empty:
    st.bar_chart(df_ag.set_index("agency")["median_hours"])
    st.dataframe(df_ag, use_container_width=True, hide_index=True)
  else:
    st.info("No agencies meet the minimum count filter.")

st.subheader("4. IQR Outlier Investigation")
iqr_summary, top_outliers = iqr_outlier_investigation(
    year=year_arg, borough=borough_arg, agency=agency_arg
)
if not iqr_summary.empty:
  st.dataframe(iqr_summary, use_container_width=True, hide_index=True)
  if not top_outliers.empty:
    with st.expander("View Top 20 Longest Outlier Requests"):
      st.dataframe(top_outliers, use_container_width=True, hide_index=True)
else:
  st.info("No data available for IQR analysis.")

st.subheader("5. Resolution Time Skewness & SLA Distribution")
skew_val, df_dist = resolution_time_skewness_and_dist(
    year=year_arg, borough=borough_arg, agency=agency_arg
)
if skew_val is not None:
  st.metric("Skewness (resolution_hours)", f"{skew_val}")
  st.caption(
      "A positive skewness (> 1) means most requests close quickly while a"
      " long tail of slow requests pulls the mean above the median."
  )
  st.bar_chart(df_dist.set_index("Resolution Bucket")["Request Count"])
else:
  st.info("No data available for distribution analysis.")
