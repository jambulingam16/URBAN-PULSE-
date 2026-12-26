import streamlit as st
import pandas as pd
import altair as alt
from utils.db import run_query

st.set_page_config(page_title="Geography & Bottlenecks", page_icon="🗺️", layout="wide")

TABLE_NAME = "urban_pulse_db.service_requests"


# ---------------------------------------------------------------------------
# Helper to build dynamic WHERE clauses matching your TiDB schema
# ---------------------------------------------------------------------------
def build_filters(year=None, borough=None, agency=None, complaint_type=None):
    clauses = ["1=1"]
    params = []

    if year and year != "All":
        clauses.append("created_year = %s")
        params.append(int(year))
    if borough and borough != "All":
        clauses.append("borough = %s")
        params.append(borough)
    if agency:
        clauses.append("UPPER(agency) LIKE %s")
        params.append(f"%{agency.strip().upper()}%")
    if complaint_type:
        clauses.append("UPPER(complaint_type) LIKE %s")
        params.append(f"%{complaint_type.strip().upper()}%")

    return " AND ".join(clauses), tuple(params)


# ---------------------------------------------------------------------------
# Cached Database Queries
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300)
def get_filter_options():
    years_df = run_query(
        f"SELECT DISTINCT created_year FROM {TABLE_NAME} WHERE created_year IS NOT NULL ORDER BY created_year DESC"
    )
    boroughs_df = run_query(
        f"SELECT DISTINCT borough FROM {TABLE_NAME} WHERE borough IS NOT NULL AND borough != '' ORDER BY borough"
    )
    return (
        ["All"] + years_df["created_year"].astype(int).astype(str).tolist(),
        ["All"] + boroughs_df["borough"].tolist(),
    )


@st.cache_data(ttl=300)
def geographic_complaint_concentration(
    year=None,
    borough=None,
    agency=None,
    complaint_type=None,
    min_requests=50,
    group_by_coords=False,
):
    where_sql, params = build_filters(year, borough, agency, complaint_type)

    if group_by_coords:
        query = f"""
            SELECT
                borough,
                ROUND(latitude, 2) AS latitude,
                ROUND(longitude, 2) AS longitude,
                COUNT(*) AS request_count,
                SUM(CASE WHEN LOWER(status) NOT IN ('closed', 'resolved') THEN 1 ELSE 0 END) AS open_requests,
                ROUND(AVG(CAST(NULLIF(resolution_duration_hours, '') AS DECIMAL(12, 2))), 2) AS avg_resolution_hours
            FROM {TABLE_NAME}
            WHERE {where_sql}
              AND borough IS NOT NULL AND borough != ''
              AND latitude IS NOT NULL AND longitude IS NOT NULL
            GROUP BY borough, ROUND(latitude, 2), ROUND(longitude, 2)
            HAVING COUNT(*) >= %s
            ORDER BY request_count DESC
            LIMIT 500
        """
    else:
        query = f"""
            SELECT
                borough,
                COUNT(*) AS request_count,
                SUM(CASE WHEN LOWER(status) NOT IN ('closed', 'resolved') THEN 1 ELSE 0 END) AS open_requests,
                ROUND(AVG(CAST(NULLIF(resolution_duration_hours, '') AS DECIMAL(12, 2))), 2) AS avg_resolution_hours
            FROM {TABLE_NAME}
            WHERE {where_sql}
              AND borough IS NOT NULL AND borough != ''
            GROUP BY borough
            HAVING COUNT(*) >= %s
            ORDER BY request_count DESC
        """

    return run_query(query, params + (int(min_requests),))


@st.cache_data(ttl=300)
def map_sample_points(year=None, borough=None, agency=None, complaint_type=None, limit=3000):
    where_sql, params = build_filters(year, borough, agency, complaint_type)
    query = f"""
        SELECT latitude, longitude, borough, complaint_type
        FROM {TABLE_NAME}
        WHERE {where_sql}
          AND latitude IS NOT NULL
          AND longitude IS NOT NULL
        LIMIT %s
    """
    return run_query(query, params + (int(limit),))


@st.cache_data(ttl=300)
def resolution_bottlenecks(year=None, borough=None, agency=None, complaint_type=None):
    where_sql, params = build_filters(year, borough, agency, complaint_type)
    query = f"""
        SELECT
            CASE
                WHEN CAST(NULLIF(resolution_duration_hours, '') AS DECIMAL(12, 2)) < 24 THEN '< 1 day'
                WHEN CAST(NULLIF(resolution_duration_hours, '') AS DECIMAL(12, 2)) < 72 THEN '1–3 days'
                WHEN CAST(NULLIF(resolution_duration_hours, '') AS DECIMAL(12, 2)) < 168 THEN '3–7 days'
                ELSE '> 7 days'
            END AS resolution_bucket,
            COUNT(*) AS request_count
        FROM {TABLE_NAME}
        WHERE {where_sql}
          AND resolution_duration_hours IS NOT NULL
          AND resolution_duration_hours != ''
        GROUP BY resolution_bucket
        ORDER BY request_count DESC
    """
    return run_query(query, params)


# ---------------------------------------------------------------------------
# Sidebar Filters
# ---------------------------------------------------------------------------
st.sidebar.header("Filters")
year_options, borough_options = get_filter_options()

selected_year = st.sidebar.selectbox("Year", year_options, index=0)
selected_borough = st.sidebar.selectbox("Borough", borough_options, index=0)
agency_input = st.sidebar.text_input("Agency (optional, e.g. NYPD, HPD)", value="")
complaint_input = st.sidebar.text_input("Complaint Type (optional)", value="")

year_arg = None if selected_year == "All" else int(selected_year)
borough_arg = None if selected_borough == "All" else selected_borough
agency_arg = agency_input.strip() or None
complaint_arg = complaint_input.strip() or None


# ---------------------------------------------------------------------------
# Page Header & Controls
# ---------------------------------------------------------------------------
st.title("🗺️ Geography and Service Bottlenecks")

st.subheader("1. Geographic Complaint Concentration")

col_ctrl1, col_ctrl2 = st.columns([1, 2])
with col_ctrl1:
    granularity = st.radio(
        "Group by",
        ["Borough", "Borough + Lat/Lon Grid (~1 km)"],
        horizontal=True,
    )
with col_ctrl2:
    min_requests = st.number_input(
        "Minimum requests per area",
        min_value=1,
        max_value=50000,
        value=50,
        step=10,
    )

use_coords = granularity != "Borough"

df_geo = geographic_complaint_concentration(
    year=year_arg,
    borough=borough_arg,
    agency=agency_arg,
    complaint_type=complaint_arg,
    min_requests=min_requests,
    group_by_coords=use_coords,
)

if df_geo.empty:
    st.info("No records match the current filters and minimum request threshold.")
else:
    if use_coords:
        st.map(df_geo.dropna(subset=["latitude", "longitude"]), latitude="latitude", longitude="longitude")
    else:
        chart = (
            alt.Chart(df_geo)
            .mark_bar()
            .encode(
                x=alt.X("request_count:Q", title="Request Count"),
                y=alt.Y("borough:N", sort="-x", title="Borough"),
                tooltip=["borough", "request_count", "open_requests", "avg_resolution_hours"],
            )
            .properties(height=320)
        )
        st.altair_chart(chart, use_container_width=True)

    st.dataframe(df_geo, use_container_width=True)

# ---------------------------------------------------------------------------
# Section 2: Resolution Bottlenecks
# ---------------------------------------------------------------------------
st.subheader("2. Resolution Time Buckets")
df_buckets = resolution_bottlenecks(
    year=year_arg,
    borough=borough_arg,
    agency=agency_arg,
    complaint_type=complaint_arg,
)

if df_buckets.empty:
    st.info("No resolution duration data available for the current filters.")
else:
    st.dataframe(df_buckets, use_container_width=True)
