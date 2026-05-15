# chart_builder.py
"""
BatteryPool Analytics Bot - Chart Rendering
Uses Plotly to create beautiful, interactive visualizations.
"""

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import streamlit as st
from st_aggrid import AgGrid, GridOptionsBuilder

BRAND_COLORS = ["#00C49F", "#0088FE", "#FFBB28", "#FF8042", "#A28CFF", "#FF6B6B"]


def render_chart(result, chart_type: str, chart_x: str, chart_y: str, chart_title: str, unique_id: str = ""):
    """
    Render a Plotly chart or table based on Claude's instructions.
    """
    if result is None or isinstance(result, str):
        return
    
    # If result is a scalar number, just display it big
    if isinstance(result, (int, float)):
        st.metric(label=chart_title, value=f"{result:,.2f}")
        return
    
    # If result is a DataFrame
    if isinstance(result, pd.DataFrame) and not result.empty:
        if chart_type == "table":
            gb = GridOptionsBuilder.from_dataframe(result)
            gb.configure_default_column(sortable=True, filter=True, editable=False)
            gb.configure_grid_options(domLayout="normal")
            grid_options = gb.build()
            AgGrid(result, gridOptions=grid_options, fit_columns_on_grid_load=True, enable_enterprise_modules=False, key=f"aggrid_{chart_title}_{unique_id}".replace(' ', '_'))
        
        elif chart_type == "bar" and chart_x and chart_y:
            fig = px.bar(
                result,
                x=chart_x,
                y=chart_y,
                title=chart_title,
                color_discrete_sequence=BRAND_COLORS,
                text_auto=True
            )
            fig.update_layout(
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                title_font_size=16
            )
            st.plotly_chart(fig, use_container_width=True)
        
        elif chart_type == "line" and chart_x and chart_y:
            fig = px.line(
                result,
                x=chart_x,
                y=chart_y,
                title=chart_title,
                color_discrete_sequence=BRAND_COLORS,
                markers=True
            )
            fig.update_layout(
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                title_font_size=16
            )
            st.plotly_chart(fig, use_container_width=True)
        
        elif chart_type == "pie" and chart_x and chart_y:
            fig = px.pie(
                result,
                names=chart_x,
                values=chart_y,
                title=chart_title,
                color_discrete_sequence=BRAND_COLORS
            )
            fig.update_layout(title_font_size=16)
            st.plotly_chart(fig, use_container_width=True)
        
        else:
            # Fallback: show as table
            st.dataframe(result, use_container_width=True)
        
        # Download button for DataFrames
        if isinstance(result, pd.DataFrame) and not result.empty:
            csv = result.to_csv(index=False)
            st.download_button(
                label="⬇ Download as CSV",
                data=csv,
                file_name=f"{chart_title.replace(' ', '_')}.csv",
                mime="text/csv",
                key=f"download_{chart_title}_{chart_type}_{unique_id}".replace(' ', '_')
            )
