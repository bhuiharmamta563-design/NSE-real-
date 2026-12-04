import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Page Config
st.set_page_config(page_title="Veer Zone Pro", layout="wide")

# Custom CSS for clean light UI & colored zone badges
st.markdown("""
    <style>
    .main { background-color: #f8fafc; }
    .stApp { color: #0f172a; }
    .zone-header { font-size: 20px; font-weight: 700; margin-bottom: 10px; }
    </style>
""", unsafe_allow_html=True)

st.title("📊 Veer Zone Pro | Option Chain & HV Supply/Demand Dashboard")

# --- Sidebar Controls ---
with st.sidebar:
    st.header("⚙️ Settings")
    symbol = st.selectbox("Select Symbol", ["NIFTY 50", "BANKNIFTY", "FINNIFTY", "SENSEX"])
    timeframe = st.selectbox("Timeframe", ["5M", "15M", "1H"])
    spot_price = st.number_input("Current Spot Price", value=24150.0, step=10.0)

# --- Sample Candlestick Data (Replace with Live Upstox/Delta API Data) ---
np.random.seed(42)
dates = pd.date_range(end=pd.Timestamp.now(), periods=50, freq="5min")
prices = spot_price + np.cumsum(np.random.randn(50) * 15)
df_chart = pd.DataFrame({
    "Time": dates,
    "Open": prices + np.random.randn(50) * 5,
    "High": prices + np.abs(np.random.randn(50) * 12),
    "Low": prices - np.abs(np.random.randn(50) * 12),
    "Close": prices,
    "Volume": np.random.randint(50000, 250000, size=50)
})
df_chart["EMA20"] = df_chart["Close"].ewm(span=20).mean()
df_chart["EMA50"] = df_chart["Close"].ewm(span=50).mean()

# --- Sample Highest Volume Supply / Demand Zones Data ---
zones_data = [
    {"Strike": 24300, "Type": "Supply", "Volume": "1,455K", "OI": "89K", "LTP": 85.40,
     "Zone Box": "HV SUPPLY 1", "Zone_Low": spot_price + 110, "Zone_High": spot_price + 150,
     "Full Breakeven": f"{spot_price+115:.2f} / {spot_price+145:.2f}"},
    {"Strike": 24250, "Type": "Supply", "Volume": "988K", "OI": "54K", "LTP": 112.10,
     "Zone Box": "HV SUPPLY 2", "Zone_Low": spot_price + 55, "Zone_High": spot_price + 95,
     "Full Breakeven": f"{spot_price+60:.2f} / {spot_price+90:.2f}"},
    {"Strike": 24050, "Type": "Demand", "Volume": "1,612K", "OI": "112K", "LTP": 94.25,
     "Zone Box": "HV DEMAND 1", "Zone_Low": spot_price - 95, "Zone_High": spot_price - 55,
     "Full Breakeven": f"{spot_price-90:.2f} / {spot_price-60:.2f}"},
    {"Strike": 24000, "Type": "Demand", "Volume": "1,150K", "OI": "75K", "LTP": 71.80,
     "Zone Box": "HV DEMAND 2", "Zone_Low": spot_price - 150, "Zone_High": spot_price - 110,
     "Full Breakeven": f"{spot_price-145:.2f} / {spot_price-115:.2f}"},
]
df_zones = pd.DataFrame(zones_data)

# --- Main Layout: Left Chart + Right Table ---
col1, col2 = st.columns([1.4, 1])

with col1:
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.75, 0.25])

    # Candlesticks
    fig.add_trace(go.Candlestick(
        x=df_chart["Time"], open=df_chart["Open"], high=df_chart["High"],
        low=df_chart["Low"], close=df_chart["Close"], name="Price"
    ), row=1, col=1)

    # EMAs
    fig.add_trace(go.Scatter(x=df_chart["Time"], y=df_chart["EMA20"], line=dict(color="#ef4444", width=1.2), name="EMA 20"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_chart["Time"], y=df_chart["EMA50"], line=dict(color="#3b82f6", width=1.2), name="EMA 50"), row=1, col=1)

    # Plot Supply & Demand Boxes on Chart
    x_start = df_chart["Time"].iloc[-15]
    x_end = df_chart["Time"].iloc[-1] + pd.Timedelta(minutes=25)

    for _, row in df_zones.iterrows():
        is_supply = row["Type"] == "Supply"
        fill_color = "rgba(239, 68, 68, 0.25)" if is_supply else "rgba(16, 185, 129, 0.25)"
        border_color = "#dc2626" if is_supply else "#059669"

        fig.add_shape(
            type="rect", x0=x_start, x1=x_end, y0=row["Zone_Low"], y1=row["Zone_High"],
            fillcolor=fill_color, line=dict(color=border_color, width=1), row=1, col=1
        )
        fig.add_annotation(
            x=x_end, y=(row["Zone_Low"] + row["Zone_High"]) / 2,
            text=f"<b>{row['Zone Box']}</b><br>{row['Zone_Low']:.0f} - {row['Zone_High']:.0f}",
            showarrow=False, font=dict(color="white", size=10),
            bgcolor=border_color, borderpad=4, xanchor="right", row=1, col=1
        )

    # Volume Bars
    fig.add_trace(go.Bar(x=df_chart["Time"], y=df_chart["Volume"], marker_color="#94a3b8", name="Volume"), row=2, col=1)

    fig.update_layout(
        title=f"{symbol} • {timeframe} | Spot: {spot_price}",
        xaxis_rangeslider_visible=False, template="plotly_white",
        height=560, margin=dict(l=10, r=10, t=40, b=10)
    )
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.markdown('<div class="zone-header">Highest Volume Supply / Demand Zones (Breakeven)</div>', unsafe_allow_html=True)

    display_df = df_zones[["Strike", "Volume", "OI", "LTP", "Zone Box", "Full Breakeven"]]

    def highlight_zone(val):
        if "SUPPLY" in str(val):
            return "background-color: #f87171; color: white; font-weight: bold;"
        elif "DEMAND" in str(val):
            return "background-color: #34d399; color: white; font-weight: bold;"
        return ""

    styled_df = display_df.style.map(highlight_zone, subset=["Zone Box"])
    st.dataframe(styled_df, use_container_width=True, hide_index=True, height=280)

    # Download CSV Button
    csv_data = display_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="📥 Download Zones CSV",
        data=csv_data,
        file_name=f"{symbol}_HV_Zones.csv",
        mime="text/csv"
  )
  
