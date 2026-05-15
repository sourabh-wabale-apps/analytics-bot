# calendar_builder.py
"""
Driver Payment Calendar helpers for BatteryPool Analytics.
Provides reusable functions to prepare date-wise payment summaries and render a styled calendar view.
"""

import calendar
import datetime
import pandas as pd
import streamlit as st
from st_aggrid import AgGrid, GridOptionsBuilder


def _find_column(df: pd.DataFrame, patterns):
    for pattern in patterns:
        for col in df.columns:
            if pattern.lower() in col.lower():
                return col
    return None


def find_amount_column(df: pd.DataFrame) -> str | None:
    return _find_column(df, ['amount', 'paid', 'payment'])


def find_date_column(df: pd.DataFrame) -> str | None:
    return _find_column(df, ['date_of_payment', 'payment_date', 'plan_createdat', 'created_at', 'createdat', 'date'])


def find_driver_id_column(df: pd.DataFrame) -> str | None:
    return _find_column(df, ['driver_id', 'driverid', 'Driver_Id', 'Driver_ID'])


def find_driver_name_column(df: pd.DataFrame) -> str | None:
    return _find_column(df, ['driver_name', 'name'])


def normalize_payments(payments_df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize combined payments + sp_plans DataFrame.
    Preserves original dates from each source:
    - payments: Date_of_Payment
    - sp_plans: Plan_CreatedAt
    """
    payments = payments_df.copy()

    # Handle dates: prefer Date_of_Payment (payments), fallback to Plan_CreatedAt (sp_plans)
    if 'Date_of_Payment' in payments.columns:
        # payments table has Date_of_Payment
        payments['Date_of_Payment'] = pd.to_datetime(payments['Date_of_Payment'], errors='coerce')
        # If Plan_CreatedAt exists but Date_of_Payment is NaT, use Plan_CreatedAt
        if 'Plan_CreatedAt' in payments.columns:
            plan_created = pd.to_datetime(payments['Plan_CreatedAt'], errors='coerce')
            payments['Date_of_Payment'] = payments['Date_of_Payment'].fillna(plan_created)
    elif 'Plan_CreatedAt' in payments.columns:
        # sp_plans table has Plan_CreatedAt
        payments['Date_of_Payment'] = pd.to_datetime(payments['Plan_CreatedAt'], errors='coerce')
    else:
        # Neither date column found
        date_col = find_date_column(payments)
        if date_col:
            payments['Date_of_Payment'] = pd.to_datetime(payments[date_col], errors='coerce')
        else:
            payments['Date_of_Payment'] = pd.NaT

    # Handle amounts: combine Amount_Paid (payments) + Amount (sp_plans) when both exist
    if 'Amount_Paid' in payments.columns and 'Amount' in payments.columns:
        # Both columns exist; combine them
        payments['Amount_Paid'] = pd.to_numeric(payments['Amount_Paid'], errors='coerce').fillna(0.0)
        payments['Amount'] = pd.to_numeric(payments['Amount'], errors='coerce').fillna(0.0)
        payments['Amount_Paid'] = payments['Amount_Paid'] + payments['Amount']
    elif 'Amount' in payments.columns:
        # Only Amount column (from sp_plans)
        payments['Amount_Paid'] = pd.to_numeric(payments['Amount'], errors='coerce').fillna(0.0)
    elif 'Amount_Paid' in payments.columns:
        # Only Amount_Paid column (from payments)
        payments['Amount_Paid'] = pd.to_numeric(payments['Amount_Paid'], errors='coerce').fillna(0.0)
    else:
        # Neither column found; try find_amount_column
        amount_col = find_amount_column(payments)
        if amount_col is None:
            payments['Amount_Paid'] = 0.0
        else:
            payments['Amount_Paid'] = pd.to_numeric(payments[amount_col], errors='coerce').fillna(0.0)

    # Handle Driver_ID normalization for both payments and sp_plans
    if 'Driver_ID' in payments.columns:
        payments['Driver_ID'] = payments['Driver_ID'].fillna('').astype(str).str.strip()
    if 'Driver_Id' in payments.columns and payments['Driver_ID'].str.len().eq(0).any():
        payments['Driver_ID'] = payments['Driver_ID'].where(
            payments['Driver_ID'].str.len() > 0,
            payments['Driver_Id'].astype(str).str.strip()
        )
    if not 'Driver_ID' in payments.columns and 'Driver_Id' in payments.columns:
        payments['Driver_ID'] = payments['Driver_Id'].astype(str).str.strip()

    return payments


def prepare_driver_payment_calendar(
    payments_df: pd.DataFrame,
    drivers_df: pd.DataFrame,
    start_date: datetime.date,
    end_date: datetime.date,
    driver_filter: list[str] | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    payments = normalize_payments(payments_df)
    payments = payments.dropna(subset=['Date_of_Payment']).copy()

    if start_date is not None:
        payments = payments[payments['Date_of_Payment'].dt.date >= start_date]
    if end_date is not None:
        payments = payments[payments['Date_of_Payment'].dt.date <= end_date]

    if driver_filter:
        payments = payments[payments['Driver_ID'].isin([str(x) for x in driver_filter])]

    driver_id_col = find_driver_id_column(drivers_df)
    driver_name_col = find_driver_name_column(drivers_df)

    if driver_id_col and driver_name_col:
        driver_names = drivers_df[[driver_id_col, driver_name_col]].copy()
        driver_names[driver_id_col] = driver_names[driver_id_col].astype(str)
        driver_names = driver_names.drop_duplicates(subset=[driver_id_col])
        payments = payments.merge(
            driver_names,
            how='left',
            left_on='Driver_ID',
            right_on=driver_id_col,
            suffixes=('', '_driver')
        )
        payments['Driver_Name'] = payments[driver_name_col].fillna(payments.get('Driver_Name', 'Unknown'))
    else:
        payments['Driver_Name'] = payments.get('Driver_Name', 'Unknown')

    payments['Date'] = payments['Date_of_Payment'].dt.date
    payments = payments.sort_values(['Date', 'Driver_Name'])

    daily_summary = (
        payments.groupby('Date', as_index=False)
        .agg(
            total_amount=pd.NamedAgg(column='Amount_Paid', aggfunc='sum'),
            payments_count=pd.NamedAgg(column='Amount_Paid', aggfunc='count')
        )
        .sort_values('Date')
    )

    payments['Amount_Paid'] = payments['Amount_Paid'].round(2)
    daily_summary['total_amount'] = daily_summary['total_amount'].round(2)

    return payments, daily_summary


def render_payment_calendar_html(daily_summary: pd.DataFrame, month: int, year: int):
    month_name = calendar.month_name[month]
    summary_map = {row['Date']: row for row in daily_summary.to_dict('records')}
    cal = calendar.Calendar(firstweekday=6)
    weeks = cal.monthdayscalendar(year, month)

    css = """
    <style>
    .payment-calendar { display: grid; grid-template-columns: repeat(7, 1fr); gap: 10px; margin-top: 16px; }
    .payment-calendar .weekday { font-weight: 700; padding: 10px 8px; background: #1e2430; color: #c5d4eb; text-align: center; border-radius: 10px; }
    .payment-calendar .day-cell { min-height: 120px; border-radius: 14px; padding: 10px; background: #141822; color: #e8eef7; border: 1px solid #2f374d; }
    .payment-calendar .day-cell.empty { background: transparent; border: none; }
    .payment-calendar .day-cell strong { display: block; margin-bottom: 8px; font-size: 0.95rem; }
    .payment-calendar .day-value { margin-top: 8px; font-size: 0.85rem; line-height: 1.4; }
    .payment-calendar .day-value span { display: block; }
    .payment-calendar .summary-label { color: #8cbfff; font-size: 0.78rem; }
    .payment-calendar .summary-value { color: #7eedb2; font-size: 0.96rem; font-weight: 700; }
    </style>
    """

    html = f"<div><h4 style='margin-bottom: 12px; color: #ffffff;'>{month_name} {year} payment calendar</h4></div>"
    html += "<div class='payment-calendar'>"
    for weekday in ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']:
        html += f"<div class='weekday'>{weekday}</div>"

    for week in weeks:
        for day in week:
            if day == 0:
                html += "<div class='day-cell empty'></div>"
                continue
            current_date = datetime.date(year, month, day)
            pay_summary = summary_map.get(current_date)
            if pay_summary is None:
                html += f"<div class='day-cell'><strong>{day}</strong><div class='day-value'><span class='summary-label'>No payments</span></div></div>"
            else:
                html += (
                    f"<div class='day-cell'>"
                    f"<strong>{day}</strong>"
                    f"<div class='day-value'>"
                    f"<span class='summary-label'>Total paid</span>"
                    f"<span class='summary-value'>₹{pay_summary['total_amount']:,.2f}</span>"
                    f"<span class='summary-label'>{pay_summary['payments_count']} payment(s)</span>"
                    f"</div></div>"
                )
    html += "</div>"
    st.markdown(css + html, unsafe_allow_html=True)


def render_calendar(daily_summary: pd.DataFrame, month: int | str, year: int) -> str:
    """
    Render payment calendar and return HTML string.
    """
    # Convert month name to integer if needed
    if isinstance(month, str):
        try:
            month = list(calendar.month_name).index(month)
        except ValueError:
            month = datetime.datetime.now().month  # fallback to current month

    if not isinstance(month, int) or month < 1 or month > 12:
        month = datetime.datetime.now().month

    month_name = calendar.month_name[month]
    summary_map = {}

    # Ensure daily_summary has the expected structure
    if daily_summary is not None and not daily_summary.empty:
        for row in daily_summary.to_dict('records'):
            date_key = row.get('Date')
            if date_key is not None:
                # Convert to date object if it's a string
                if isinstance(date_key, str):
                    try:
                        date_key = datetime.datetime.fromisoformat(date_key).date()
                    except (ValueError, TypeError):
                        continue
                summary_map[date_key] = row

    cal = calendar.Calendar(firstweekday=6)
    weeks = cal.monthdayscalendar(year, month)

    css = """
    <style>
    .payment-calendar { display: grid; grid-template-columns: repeat(7, 1fr); gap: 10px; margin-top: 16px; }
    .payment-calendar .weekday { font-weight: 700; padding: 10px 8px; background: #1e2430; color: #c5d4eb; text-align: center; border-radius: 10px; }
    .payment-calendar .day-cell { min-height: 120px; border-radius: 14px; padding: 10px; background: #141822; color: #e8eef7; border: 1px solid #2f374d; }
    .payment-calendar .day-cell.empty { background: transparent; border: none; }
    .payment-calendar .day-cell strong { display: block; margin-bottom: 8px; font-size: 0.95rem; }
    .payment-calendar .day-value { margin-top: 8px; font-size: 0.85rem; line-height: 1.4; }
    .payment-calendar .day-value span { display: block; }
    .payment-calendar .summary-label { color: #8cbfff; font-size: 0.78rem; }
    .payment-calendar .summary-value { color: #7eedb2; font-size: 0.96rem; font-weight: 700; }
    </style>
    """

    html = f"<div><h4 style='margin-bottom: 12px; color: #ffffff;'>{month_name} {year} payment calendar</h4></div>"
    html += "<div class='payment-calendar'>"
    for weekday in ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']:
        html += f"<div class='weekday'>{weekday}</div>"

    for week in weeks:
        for day in week:
            if day == 0:
                html += "<div class='day-cell empty'></div>"
                continue
            current_date = datetime.date(year, month, day)
            pay_summary = summary_map.get(current_date)
            if pay_summary is None:
                html += f"<div class='day-cell'><strong>{day}</strong><div class='day-value'><span class='summary-label'>No payments</span></div></div>"
            else:
                html += (
                    f"<div class='day-cell'>"
                    f"<strong>{day}</strong>"
                    f"<div class='day-value'>"
                    f"<span class='summary-label'>Total paid</span>"
                    f"<span class='summary-value'>₹{pay_summary['total_amount']:,.2f}</span>"
                    f"<span class='summary-label'>{pay_summary['payments_count']} payment(s)</span>"
                    f"</div></div>"
                )
    html += "</div>"
    return css + html


def render_payments_table(payments: pd.DataFrame):
    if payments.empty:
        st.info("No payment records found for the selected date range and filters.")
        return

    display_columns = [col for col in ['Date', 'Driver_ID', 'Driver_Name', 'Amount_Paid', 'Date_of_Payment'] if col in payments.columns]
    display_df = payments[display_columns].copy()
    display_df = display_df.rename(columns={
        'Date_of_Payment': 'Payment Timestamp'
    })
    display_df['Date'] = display_df['Date'].astype(str)

    gb = GridOptionsBuilder.from_dataframe(display_df)
    gb.configure_default_column(sortable=True, filter=True, editable=False)
    gb.configure_grid_options(domLayout='normal')
    grid_options = gb.build()
    AgGrid(display_df, gridOptions=grid_options, fit_columns_on_grid_load=True, enable_enterprise_modules=False)

    csv = display_df.to_csv(index=False)
    st.download_button(
        label='⬇ Download calendar payments',
        data=csv,
        file_name='driver_payment_calendar.csv',
        mime='text/csv',
        key='download_calendar_payments'
    )
