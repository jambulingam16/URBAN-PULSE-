import pandas as pd
import pymysql
import streamlit as st


@st.cache_resource
def get_connection():
    return pymysql.connect(
        host=st.secrets["TIDB_HOST"],
        port=int(st.secrets.get("TIDB_PORT", 4000)),
        user=st.secrets["TIDB_USER"],
        password=st.secrets["TIDB_PASSWORD"],
        database=st.secrets.get("TIDB_DATABASE", "urban_pulse_db"),
        ssl={"ssl": True},
        connect_timeout=15,
    )


def run_query(sql: str, params=None) -> pd.DataFrame:
    """Execute a parameterized SQL query against TiDB Cloud and return a DataFrame."""
    conn = get_connection()
    try:
        conn.ping()
    except Exception:
        st.cache_resource.clear()
        conn = get_connection()

    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cols = [desc[0] for desc in cursor.description]
    return pd.DataFrame(rows, columns=cols)
