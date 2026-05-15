# app.py
"""
BatteryPool Analytics Bot - Main Streamlit Application
The complete chat interface for data analysis queries.
"""

import streamlit as st
import os
import calendar
import pandas as pd
from dotenv import load_dotenv
import plotly.express as px
from st_aggrid import AgGrid, GridOptionsBuilder
from data_loader import load_all_data, get_data_summary
from ai_engine import ask_claude, execute_pandas_code
from chart_builder import render_chart
from calendar_builder import prepare_driver_payment_calendar, render_payment_calendar_html, render_payments_table, render_calendar

load_dotenv()

# Load credentials
@st.cache_data
def load_credentials():
    return pd.read_csv('credentials.csv')

def login_page():
    st.title("BatteryPool Analytics - Login")
    
    credentials = load_credentials()
    
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    
    if st.button("Login"):
        if not username or not password:
            st.error("Please enter both username and password")
        elif ((credentials['username'] == username) & (credentials['password'] == password)).any():
            st.session_state['logged_in'] = True
            st.success("Login successful!")
            st.rerun()
        else:
            st.error("Invalid username or password")

def logout():
    st.session_state['logged_in'] = False
    st.rerun()

def main():
    # ─── Page Config ───────────────────────────────────────────────
    st.set_page_config(
        page_title="BatteryPool Analytics",
        page_icon="🔋",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    # ─── Custom CSS ────────────────────────────────────────────────
    st.markdown("""
    <style>
      .main { background-color: #0f1117; }
      .stChatMessage { border-radius: 12px; }
      .metric-card {
        background: #1e2130;
        border-radius: 10px;
        padding: 16px;
        text-align: center;
        border: 1px solid #2d3250;
      }
      .metric-label { font-size: 13px; color: #8b9db5; margin-bottom: 4px; }
      .metric-value { font-size: 24px; font-weight: 700; color: #00c49f; }
    </style>
    """, unsafe_allow_html=True)

    if 'logged_in' not in st.session_state:
        st.session_state['logged_in'] = False
    
    if not st.session_state['logged_in']:
        login_page()
        return
    
    # Logout button
    col1, col2 = st.columns([4, 1])
    with col2:
        if st.button("Logout"):
            logout()
            return

    # ─── Sidebar ──────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("## 🔋 BatteryPool Analytics")
        st.markdown("Ask questions about your drivers, payments, and onboarding in plain English.")
        st.divider()
        
        # File upload for old onboarding
        excel_file = st.file_uploader("Upload Old Onboarding Excel", type=["xlsx"])
        if excel_file:
            with open("old_onboarding.xlsx", "wb") as f:
                f.write(excel_file.getbuffer())
            st.success("✓ Excel file uploaded!")
        
        # Refresh button
        if st.button("🔄 Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
        
        st.divider()
        st.markdown("**Quick Questions:**")
        
        quick_questions = [
            "How many active drivers do we have?",
            "What is total revenue this month?",
            "Show drivers by city as a chart",
            "Which drivers haven't paid this week?",
            "How many drivers onboarded this month?",
            "Show monthly revenue trend for last 6 months",
            "How many drivers are on monthly plan vs daily payment?",
            "What is the average daily EMI?",
        ]
        
        for q in quick_questions:
            if st.button(q, use_container_width=True, key=f"quick_{q[:20]}"):
                st.session_state.pending_question = q

    # ─── Load Data ────────────────────────────────────────────────
    st.title("🔋 BatteryPool Analytics Bot")

    with st.spinner("Loading all data from BigQuery..."):
        try:
            data = load_all_data("old_onboarding.xlsx")
            data_summary = get_data_summary(data)
        except Exception as e:
            st.error(f"❌ Error loading data: {e}")
            st.stop()

    # ─── Dashboard & Chat ─────────────────────────────────────────
    drivers_df = data["drivers"]
    payments_df = data["payments"]
    onboarding_df = data["onboarding"]
    sp_plans_df = data["sp_plans"]

    status_column = "Driver_CurrentStatus"
    if status_column in drivers_df.columns:
        status_series = drivers_df[status_column].astype(str).str.strip().str.lower()
        valid_driver_statuses = {"onboarded/active", "on-leave", "blocked"}
        total_drivers = int(status_series.isin(valid_driver_statuses).sum())
        active_drivers = int((status_series == "onboarded/active").sum())
    else:
        total_drivers = len(drivers_df)
        active_drivers = 0

    payments_revenue = payments_df["Amount_Paid"].sum() if "Amount_Paid" in payments_df.columns else 0
    sp_revenue = sp_plans_df["Amount"].sum() if "Amount" in sp_plans_df.columns else 0

    total_revenue = payments_revenue + sp_revenue
    monthly_drivers = len(sp_plans_df[sp_plans_df["Plan_Type"] == "Monthly Plan"]) if "Plan_Type" in sp_plans_df.columns else 0

    dashboard_tab, calendar_tab, chat_tab = st.tabs(["Dashboard", "Driver Calendar", "Chat"])

    with dashboard_tab:
        st.subheader("📊 Live Dashboard")

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.markdown(f'<div class="metric-card"><div class="metric-label">Total Drivers</div><div class="metric-value">{total_drivers:,}</div></div>', unsafe_allow_html=True)
        with col2:
            st.markdown(f'<div class="metric-card"><div class="metric-label">Active Drivers</div><div class="metric-value">{active_drivers:,}</div></div>', unsafe_allow_html=True)
        with col3:
            st.markdown(f'<div class="metric-card"><div class="metric-label">Total Revenue (₹)</div><div class="metric-value">{total_revenue:,.0f}</div></div>', unsafe_allow_html=True)
        with col4:
            st.markdown(f'<div class="metric-card"><div class="metric-label">Monthly Plan Drivers</div><div class="metric-value">{monthly_drivers:,}</div></div>', unsafe_allow_html=True)

        st.markdown("---")
        st.markdown("### Key visualizations")

        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            if "City" in drivers_df.columns:
                city_series = drivers_df["City"].astype(str).str.strip()
                city_counts = (
                    city_series[city_series != ""]
                    .value_counts()
                    .reset_index(name="Count")
                    .rename(columns={"index": "City"})
                    .sort_values("Count", ascending=False)
                )
                if not city_counts.empty:
                    fig = px.bar(
                        city_counts,
                        x="City",
                        y="Count",
                        title="Drivers by City",
                        color="City",
                        color_discrete_sequence=["#0088FE", "#00C49F", "#FFBB28", "#FF8042"]
                    )
                    fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
                    st.plotly_chart(fig, use_container_width=True, key="drivers_by_city_chart")
                else:
                    st.info("No city data available for driver chart.")
            else:
                st.info("City data not available for the driver chart.")

        with chart_col2:
            if "Plan_Type" in sp_plans_df.columns:
                plan_counts = sp_plans_df.groupby("Plan_Type").size().reset_index(name="Count")
                if not plan_counts.empty:
                    fig = px.pie(
                        plan_counts,
                        names="Plan_Type",
                        values="Count",
                        title="Plan Type Distribution",
                        color_discrete_sequence=["#00C49F", "#0088FE", "#FFBB28", "#FF8042"]
                    )
                    fig.update_layout(title_font_size=16)
                    st.plotly_chart(fig, use_container_width=True, key="plan_type_distribution_chart")
                else:
                    st.info("No plan type data available for the dashboard.")
            else:
                st.info("Plan type data not available for the dashboard.")

        st.markdown("### Revenue trend")
        if "Date_of_Payment" in payments_df.columns and "Amount_Paid" in payments_df.columns:
            payments_df["Date_of_Payment"] = pd.to_datetime(payments_df["Date_of_Payment"], errors="coerce")
            revenue_trend_payments = payments_df.dropna(subset=["Date_of_Payment"]).groupby(payments_df["Date_of_Payment"].dt.to_period("M")).Amount_Paid.sum().reset_index()
            revenue_trend_payments["Date_of_Payment"] = revenue_trend_payments["Date_of_Payment"].dt.to_timestamp()
        else:
            revenue_trend_payments = pd.DataFrame(columns=["Date_of_Payment", "Amount_Paid"])

        if "Plan_CreatedAt" in sp_plans_df.columns and "Amount" in sp_plans_df.columns:
            sp_revenue_trend = sp_plans_df.copy()
            sp_revenue_trend["Plan_CreatedAt"] = pd.to_datetime(sp_revenue_trend["Plan_CreatedAt"], errors="coerce")
            sp_revenue_trend = sp_revenue_trend.dropna(subset=["Plan_CreatedAt"])
            sp_revenue_trend = sp_revenue_trend.groupby(sp_revenue_trend["Plan_CreatedAt"].dt.to_period("M")).Amount.sum().reset_index()
            sp_revenue_trend["Date_of_Payment"] = sp_revenue_trend["Plan_CreatedAt"].dt.to_timestamp()
            sp_revenue_trend = sp_revenue_trend.rename(columns={"Amount": "Amount_Paid"})
        else:
            sp_revenue_trend = pd.DataFrame(columns=["Date_of_Payment", "Amount_Paid"])

        revenue_trend = pd.concat([revenue_trend_payments, sp_revenue_trend], ignore_index=True)
        if not revenue_trend.empty:
            revenue_trend = revenue_trend.groupby("Date_of_Payment", as_index=False).Amount_Paid.sum()
            if not revenue_trend.empty:
                fig = px.line(
                    revenue_trend,
                    x="Date_of_Payment",
                    y="Amount_Paid",
                    title="Monthly Revenue Trend",
                    markers=True,
                    color_discrete_sequence=["#A28CFF"]
                )
                fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True, key="monthly_revenue_trend_chart")
            else:
                st.info("No revenue trend data available.")
        else:
            st.info("No revenue trend data available.")

        st.markdown("### Explore data interactively")
        if not drivers_df.empty:
            grid_options = GridOptionsBuilder.from_dataframe(drivers_df)
            grid_options.configure_default_column(sortable=True, filter=True, editable=False)
            grid_options.configure_selection(selection_mode="single")
            grid_options = grid_options.build()
            AgGrid(drivers_df, gridOptions=grid_options, fit_columns_on_grid_load=True, enable_enterprise_modules=False)
        else:
            st.info("Driver data is not available.")

        st.divider()

    with calendar_tab:
        st.subheader("📅 Driver Payment Calendar")

        today = pd.Timestamp.today().date()
        first_of_month = today.replace(day=1)
        last_of_month = (first_of_month + pd.DateOffset(months=1) - pd.DateOffset(days=1)).date()

        col_a, col_b = st.columns([1, 2])
        with col_a:
            selected_month = st.selectbox(
                "Month",
                list(calendar.month_name)[1:],
                index=today.month - 1,
                help="Choose the month to render in the calendar view."
            )
            year_options = list(range(today.year - 2, today.year + 2))
            selected_year = st.selectbox(
                "Year",
                year_options,
                index=year_options.index(today.year),
                help="Choose the year for the driver payment calendar."
            )

            date_range = st.date_input(
                "Date range",
                [first_of_month, last_of_month],
                help="Choose the date range that the calendar should display."
            )

            driver_options = ["All Drivers"]
            driver_labels = []
            driver_ids = []
            driver_label_to_id = {}
            driver_id_to_id = {}
            if "Name" in drivers_df.columns and "Driver_Id" in drivers_df.columns:
                driver_records = drivers_df[["Driver_Id", "Name"]].dropna(subset=["Driver_Id"]).copy()
                driver_records["Name"] = driver_records["Name"].fillna("Unknown").astype(str)
                driver_records["display_label"] = driver_records.apply(
                    lambda row: f"{row['Name']} ({row['Driver_Id']})",
                    axis=1
                )
                driver_records = driver_records.drop_duplicates(subset=["display_label"])
                driver_labels = sorted(driver_records["display_label"].tolist())
                driver_ids = sorted(driver_records["Driver_Id"].astype(str).unique().tolist())
                driver_options += driver_labels + driver_ids
                driver_label_to_id = dict(zip(driver_records["display_label"], driver_records["Driver_Id"].astype(str)))
                driver_id_to_id = dict(zip(driver_records["Driver_Id"].astype(str), driver_records["Driver_Id"].astype(str)))

            selected_driver = st.selectbox("Driver Filter", driver_options)

        with col_b:
            st.markdown("**Calendar Summary**")
            if selected_driver == "All Drivers":
                filtered_payments = payments_df.copy()
                filtered_sp_plans = sp_plans_df.copy()
            else:
                driver_id = driver_label_to_id.get(selected_driver, driver_id_to_id.get(selected_driver, selected_driver))
                filtered_payments = payments_df[payments_df["Driver_ID"].astype(str) == str(driver_id)] if "Driver_ID" in payments_df.columns else pd.DataFrame()
                filtered_sp_plans = sp_plans_df[sp_plans_df["Driver_Id"].astype(str) == str(driver_id)] if "Driver_Id" in sp_plans_df.columns else pd.DataFrame()

            if not filtered_payments.empty or not filtered_sp_plans.empty:
                total_payments = len(filtered_payments) if not filtered_payments.empty else 0
                total_sp_plans = len(filtered_sp_plans) if not filtered_sp_plans.empty else 0
                total_entries = total_payments + total_sp_plans
                
                payment_amount = filtered_payments["Amount_Paid"].sum() if not filtered_payments.empty and "Amount_Paid" in filtered_payments.columns else 0
                sp_amount = filtered_sp_plans["Amount"].sum() if not filtered_sp_plans.empty and "Amount" in filtered_sp_plans.columns else 0
                total_amount = payment_amount + sp_amount
                
                st.markdown(f"**Total Entries:** {total_entries}")
                st.markdown(f"**Payments:** {total_payments}")
                st.markdown(f"**SP Plans:** {total_sp_plans}")
                st.markdown(f"**Total Amount:** ₹{total_amount:,.0f}")
            else:
                st.markdown("No data available for the selected driver.")

        # Calendar rendering
        if selected_driver == "All Drivers":
            payments_data, daily_summary = prepare_driver_payment_calendar(payments_df, drivers_df, date_range[0], date_range[1])
        else:
            driver_id = driver_label_to_id.get(selected_driver, driver_id_to_id.get(selected_driver, selected_driver))
            payments_data, daily_summary = prepare_driver_payment_calendar(filtered_payments, drivers_df, date_range[0], date_range[1])

        if daily_summary is not None and not daily_summary.empty:
            calendar_html = render_calendar(daily_summary, selected_month, selected_year)
            st.markdown(calendar_html, unsafe_allow_html=True)
        else:
            st.info("No payment data available for the selected date range.")

    with chat_tab:
        if "messages" not in st.session_state:
            st.session_state.messages = []

        if "conversation_history" not in st.session_state:
            st.session_state.conversation_history = []

        # Display chat history
        for idx, msg in enumerate(st.session_state.messages):
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                
                if "chart_data" in msg and msg["chart_data"]:
                    cd = msg["chart_data"]
                    render_chart(cd["result"], cd["chart_type"], cd["chart_x"], cd["chart_y"], cd["chart_title"], f"history_{idx}")

        # Handle quick question buttons
        if "pending_question" in st.session_state:
            user_input = st.session_state.pending_question
            del st.session_state.pending_question
        else:
            if hasattr(st, "chat_input"):
                user_input = st.chat_input("Ask anything about your drivers, payments, or onboarding...")
            else:
                user_input = st.text_input("Ask anything about your drivers, payments, or onboarding...")

        if user_input:
            # Display user message
            st.session_state.messages.append({"role": "user", "content": user_input})
            
            with st.chat_message("user"):
                st.markdown(user_input)
            
            # Get AI response
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    try:
                        response, st.session_state.conversation_history = ask_claude(
                            user_input,
                            data_summary,
                            st.session_state.conversation_history
                        )
                        
                        # Display answer text
                        answer = response.get("answer", "I could not generate an answer.")
                        st.markdown(answer)
                        
                        # Execute pandas code and render chart
                        chart_data = None
                        pandas_code = response.get("pandas_code", "")
                        
                        if pandas_code:
                            result = execute_pandas_code(pandas_code, data)
                            
                            if isinstance(result, str) and "error" in result.lower():
                                st.warning(f"⚠ {result}")
                            else:
                                chart_type = response.get("chart_type", "none")
                                chart_x = response.get("chart_x", "")
                                chart_y = response.get("chart_y", "")
                                chart_title = response.get("chart_title", "Result")
                                
                                render_chart(result, chart_type, chart_x, chart_y, chart_title, "current_response")
                                
                                chart_data = {
                                    "result": result,
                                    "chart_type": chart_type,
                                    "chart_x": chart_x,
                                    "chart_y": chart_y,
                                    "chart_title": chart_title
                                }
                        
                        # Save to history
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": answer,
                            "chart_data": chart_data
                        })
                        
                    except Exception as e:
                        error_msg = f"❌ Error: {str(e)}"
                        st.error(error_msg)
                        st.session_state.messages.append({"role": "assistant", "content": error_msg})

if __name__ == "__main__":
    main()
