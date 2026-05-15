# data_loader.py
"""
BatteryPool Analytics Bot - Data Loading Layer
Fetches data from BigQuery and Excel, merges and deduplicates.
"""

import pandas as pd
import streamlit as st
from google.cloud import bigquery
from google.oauth2 import service_account
import os
from dotenv import load_dotenv
from config import (
    QUERY_DRIVER_DETAILS,
    QUERY_SP_PLANS,
    QUERY_PAYMENTS,
    QUERY_NEW_ONBOARDING,
)

load_dotenv(override=True)


@st.cache_resource
def get_bq_client():
    """Create BigQuery client (cached — only runs once)."""
    try:
        # Streamlit Cloud mode (secrets.toml)
        creds = service_account.Credentials.from_service_account_info(
            st.secrets.get("gcp_service_account", {}),
            scopes=["https://www.googleapis.com/auth/bigquery"]
        )
    except (KeyError, FileNotFoundError, AttributeError):
        # Local mode (analytics_bot_dt_sa_keys.json file)
        creds = service_account.Credentials.from_service_account_file(
            os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "analytics_bot_dt_sa_keys.json"),
            scopes=["https://www.googleapis.com/auth/bigquery"]
        )
    
    return bigquery.Client(
        credentials=creds,
        project=os.getenv("BIGQUERY_PROJECT", "batterypoolapp")
    )


def run_query(query: str) -> pd.DataFrame:
    """Run a BigQuery SQL query and return as DataFrame."""
    client = get_bq_client()
    return client.query(query).to_dataframe()


def load_old_onboarding(excel_path: str = "old_onboarding.xlsx") -> pd.DataFrame:
    """Load old Excel onboarding data and standardize columns."""
    if not os.path.exists(excel_path):
        return pd.DataFrame()
    
    df = pd.read_excel(excel_path)
    
    # Rename Excel columns to match our standard schema
    rename_map = {
        'Date': 'Date_Time',
        'Email Address': 'Email',
        'City': 'City',
        'Driver Name': 'Driver_Name',
        "Driver's Mobile Number": 'Mobile_Number',
        'Permanent Driver ID Assigned (Eg: V-3W-IND-0001)': 'Driver_ID',
        'Referral Given By': 'Referral_By',
        'CP Code': 'CP_Code',
        'Referral Given By (Name)': 'Referral_PersonName',
        'Battery Type': 'Battery_Type',
        'Charger ID': 'Charger_ID',
        'Battery ID': 'Battery_ID',
        'Down Payment Collected': 'Down_Payment',
        'Tenure Period': 'Tenure_Period',
        '100AH Short Harness': 'Short_Harness',
        '100AH Long Harness': 'Long_Harness',
        '100AH SOC Meter': 'SOC_Meter_Installed',
        'Amount Given During Onboarding to CP': 'Amount_provided_during_onb',
        'PRN Number (Pre-Onboarding Number)': 'PRN_Number',
        'Monthly EMI': 'Monthly_EMI',
        'Daily EMI': 'Daily_EMI',
        'Invoice Value': 'Invoice_Value',
    }
    
    df = df.rename(columns=rename_map)
    df['Source'] = 'old_form'
    
    # Keep only relevant columns that exist
    keep_cols = list(rename_map.values()) + ['Source']
    df = df[[c for c in keep_cols if c in df.columns]]
    
    # Filter out test entries
    if 'Driver_Name' in df.columns:
        df = df[~df['Driver_Name'].str.lower().str.contains('test', na=False)]
    if 'Driver_ID' in df.columns:
        df = df[~df['Driver_ID'].str.lower().str.contains('test', na=False)]
    
    return df


def merge_onboarding(new_df: pd.DataFrame, old_df: pd.DataFrame) -> pd.DataFrame:
    """
    Merge new (BigQuery) and old (Excel) onboarding data.
    Rule: If same Driver_ID exists in both, prefer the new_form entry.
    """
    if old_df.empty:
        return new_df
    
    new_driver_ids = set(new_df['Driver_ID'].dropna().unique())
    
    # Only keep old entries whose Driver_ID is NOT in the new data
    old_df_filtered = old_df[~old_df['Driver_ID'].isin(new_driver_ids)]
    
    combined = pd.concat([new_df, old_df_filtered], ignore_index=True)
    return combined


def remove_payment_duplicates(payments_df: pd.DataFrame, sp_plans_df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove duplicate payments from the payments table when the same Driver_Id,
    payment date, and amount appear in SP Plans. In that case, the SP Plans row
    is preferred and the duplicate payment row is removed from payments.
    """
    if sp_plans_df.empty:
        return payments_df

    payments = payments_df.copy()
    sp_plans = sp_plans_df.copy()

    payments['Driver_ID'] = payments['Driver_ID'].astype(str).str.strip()
    payments['Amount_Paid'] = pd.to_numeric(payments['Amount_Paid'], errors='coerce').fillna(0.0)
    payments['pay_date'] = pd.to_datetime(payments['Date_of_Payment'], errors='coerce').dt.date

    sp_plans['Driver_Id'] = sp_plans['Driver_Id'].astype(str).str.strip()
    sp_plans['Amount'] = pd.to_numeric(sp_plans['Amount'], errors='coerce').fillna(0.0)
    sp_plans['sp_date'] = pd.to_datetime(sp_plans['Plan_CreatedAt'], errors='coerce').dt.date

    sp_plans['dedup_key'] = (
        sp_plans['Driver_Id'] + '_' +
        sp_plans['Amount'].astype(str) + '_' +
        sp_plans['sp_date'].astype(str)
    )
    sp_key_set = set(sp_plans['dedup_key'].dropna())

    payments['dedup_key'] = (
        payments['Driver_ID'] + '_' +
        payments['Amount_Paid'].astype(str) + '_' +
        payments['pay_date'].astype(str)
    )

    payments_clean = payments[~payments['dedup_key'].isin(sp_key_set)].copy()
    payments_clean = payments_clean.drop(columns=['dedup_key', 'pay_date'])

    return payments_clean


@st.cache_data(ttl=1800)  # Cache for 30 minutes
def load_all_data(excel_path: str = "old_onboarding.xlsx") -> dict:
    """
    Load ALL tables, merge, deduplicate, and return as a dict of DataFrames.
    Results are cached for 30 minutes.
    """
    with st.spinner("Loading Driver Details..."):
        drivers = run_query(QUERY_DRIVER_DETAILS)
    
    with st.spinner("Loading SP Plans..."):
        sp_plans = run_query(QUERY_SP_PLANS)
    
    with st.spinner("Loading Payments..."):
        payments_raw = run_query(QUERY_PAYMENTS)
    
    with st.spinner("Loading New Onboarding Data..."):
        new_onboarding = run_query(QUERY_NEW_ONBOARDING)
    
    with st.spinner("Loading Old Onboarding (Excel)..."):
        old_onboarding = load_old_onboarding(excel_path)
    
    # Merge and clean
    with st.spinner("Merging and deduplicating..."):
        onboarding = merge_onboarding(new_onboarding, old_onboarding)
        payments = remove_payment_duplicates(payments_raw, sp_plans)
    
    return {
        "drivers": drivers,
        "sp_plans": sp_plans,
        "payments": payments,
        "onboarding": onboarding,
    }


def get_data_summary(data: dict) -> str:
    """Return a text summary of data shape for the AI prompt."""
    d = data
    lines = [
        f"drivers:    {len(d['drivers'])} rows, columns: {list(d['drivers'].columns)}",
        f"sp_plans:   {len(d['sp_plans'])} rows, columns: {list(d['sp_plans'].columns)}",
        f"payments:   {len(d['payments'])} rows, columns: {list(d['payments'].columns)}",
        f"onboarding: {len(d['onboarding'])} rows, columns: {list(d['onboarding'].columns)}",
    ]
    return "\n".join(lines)
