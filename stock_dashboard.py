import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Stock Transaction Dashboard",
    page_icon="📦",
    layout="wide",
)

st.title("📦 Stock Transaction Dashboard")
st.caption("XPRESSMART · Inventory Movement Tracker")

# ── Load data ─────────────────────────────────────────────────────────────────
@st.cache_data
def load_data(source) -> pd.DataFrame:
    df = pd.read_csv(source)
    df["Log Created Date"] = pd.to_datetime(df["Log Created Date"])
    df["Date"] = df["Log Created Date"].dt.date
    df["Hour"] = df["Log Created Date"].dt.hour
    df["Day of Week"] = df["Log Created Date"].dt.day_name()
    df["Order ID"] = df["Notes"].str.extract(r"Order ID: (\d+)")
    df["Signed Qty"] = df.apply(
        lambda r: -r["Action Quantity"] if r["Action"] == "decrease" else r["Action Quantity"],
        axis=1,
    )
    return df

uploaded = st.file_uploader("Upload your stock transactions CSV", type="csv")
if uploaded is None:
    st.info("👆 Please upload your CSV file to get started.")
    st.stop()
df = load_data(uploaded)

# ── Sidebar Filters ───────────────────────────────────────────────────────────
st.sidebar.header("🔎 Filters")

# Date range
min_date = df["Log Created Date"].min().date()
max_date = df["Log Created Date"].max().date()
date_range = st.sidebar.date_input(
    "Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

# SKU
all_skus = sorted(df["SKU"].unique())
selected_skus = st.sidebar.multiselect("SKU", all_skus, default=all_skus)

# Action type
action_filter = st.sidebar.radio("Action Type", ["All", "Decrease only", "Increase only"])

# User
all_users = sorted(df["User"].str.strip().unique())
selected_users = st.sidebar.multiselect("Processed By (User)", all_users, default=all_users)

# Quantity range
q_min = int(df["Action Quantity"].min())
q_max = int(df["Action Quantity"].max())
qty_range = st.sidebar.slider("Action Quantity Range", q_min, q_max, (q_min, q_max))

# ── Apply Filters ─────────────────────────────────────────────────────────────
filtered = df.copy()

if len(date_range) == 2:
    start_date, end_date = date_range
    filtered = filtered[
        (filtered["Log Created Date"].dt.date >= start_date) &
        (filtered["Log Created Date"].dt.date <= end_date)
    ]

if selected_skus:
    filtered = filtered[filtered["SKU"].isin(selected_skus)]

if action_filter == "Decrease only":
    filtered = filtered[filtered["Action"] == "decrease"]
elif action_filter == "Increase only":
    filtered = filtered[filtered["Action"] == "increase"]

if selected_users:
    filtered = filtered[filtered["User"].str.strip().isin(selected_users)]

filtered = filtered[
    (filtered["Action Quantity"] >= qty_range[0]) &
    (filtered["Action Quantity"] <= qty_range[1])
]

# ── KPI Cards ─────────────────────────────────────────────────────────────────
st.subheader("📊 Summary")
k1, k2, k3, k4, k5 = st.columns(5)

total_transactions = len(filtered)
total_units_out = filtered.loc[filtered["Action"] == "decrease", "Action Quantity"].sum()
total_units_in  = filtered.loc[filtered["Action"] == "increase", "Action Quantity"].sum()
unique_orders   = filtered["Order ID"].nunique()
skus_active     = filtered["SKU"].nunique()

k1.metric("Total Transactions", f"{total_transactions:,}")
k2.metric("Units Dispatched", f"{total_units_out:,}")
k3.metric("Units Restocked", f"{total_units_in:,}")
k4.metric("Unique Orders", f"{unique_orders:,}")
k5.metric("Active SKUs", skus_active)

st.divider()

# ── Row 1: Daily volume + Running stock ──────────────────────────────────────
col1, col2 = st.columns(2)

with col1:
    st.subheader("📅 Daily Transaction Volume")
    daily = (
        filtered.groupby(["Date", "Action"])["Action Quantity"]
        .sum()
        .reset_index()
    )
    fig = px.bar(
        daily, x="Date", y="Action Quantity", color="Action",
        color_discrete_map={"decrease": "#EF4444", "increase": "#22C55E"},
        labels={"Action Quantity": "Units", "Date": ""},
        barmode="group",
    )
    fig.update_layout(legend_title_text="", margin=dict(t=10))
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.subheader("📉 Stock Level Over Time (per SKU)")
    sku_pick = st.selectbox("Select SKU to track", filtered["SKU"].unique(), key="stock_sku")
    sku_df = filtered[filtered["SKU"] == sku_pick].sort_values("Log Created Date")
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(
        x=sku_df["Log Created Date"], y=sku_df["New Quantity"],
        mode="lines+markers", name="Stock Level",
        line=dict(color="#6366F1", width=2),
        marker=dict(size=4),
    ))
    fig2.update_layout(
        xaxis_title="", yaxis_title="Qty on Hand",
        margin=dict(t=10), showlegend=False,
    )
    st.plotly_chart(fig2, use_container_width=True)

# ── Row 2: Units per SKU + Hourly heatmap ────────────────────────────────────
col3, col4 = st.columns(2)

with col3:
    st.subheader("🏷️ Units Moved per SKU")
    sku_summary = (
        filtered.groupby(["SKU", "Action"])["Action Quantity"]
        .sum()
        .reset_index()
    )
    fig3 = px.bar(
        sku_summary, x="Action Quantity", y="SKU", color="Action",
        orientation="h", barmode="group",
        color_discrete_map={"decrease": "#EF4444", "increase": "#22C55E"},
        labels={"Action Quantity": "Units", "SKU": ""},
    )
    fig3.update_layout(legend_title_text="", margin=dict(t=10))
    st.plotly_chart(fig3, use_container_width=True)

with col4:
    st.subheader("⏰ Activity by Hour of Day")
    hourly = (
        filtered.groupby("Hour")["Action Quantity"].sum().reset_index()
    )
    fig4 = px.bar(
        hourly, x="Hour", y="Action Quantity",
        labels={"Hour": "Hour of Day (24h)", "Action Quantity": "Units Moved"},
        color_discrete_sequence=["#6366F1"],
    )
    fig4.update_layout(margin=dict(t=10))
    st.plotly_chart(fig4, use_container_width=True)

# ── Row 3: User activity + Velocity ──────────────────────────────────────────
col5, col6 = st.columns(2)

with col5:
    st.subheader("👤 Transactions by User")
    user_df = (
        filtered.groupby("User")
        .agg(Transactions=("Action Quantity", "count"), Units=("Action Quantity", "sum"))
        .reset_index()
        .sort_values("Transactions", ascending=True)
    )
    fig5 = px.bar(
        user_df, x="Transactions", y="User", orientation="h",
        color="Units",
        color_continuous_scale="Blues",
        labels={"Transactions": "# Transactions", "User": ""},
    )
    fig5.update_layout(margin=dict(t=10), coloraxis_showscale=False)
    st.plotly_chart(fig5, use_container_width=True)

with col6:
    st.subheader("📦 Order Quantity Distribution")
    fig6 = px.histogram(
        filtered, x="Action Quantity", nbins=20,
        color_discrete_sequence=["#F59E0B"],
        labels={"Action Quantity": "Units per Transaction", "count": "Frequency"},
    )
    fig6.update_layout(margin=dict(t=10))
    st.plotly_chart(fig6, use_container_width=True)

# ── Low Stock Alert ───────────────────────────────────────────────────────────
st.divider()
st.subheader("🚨 Low Stock Alert")
threshold = st.slider("Alert threshold (current stock below):", 0, 5000, 500, step=50)

latest_stock = (
    filtered.sort_values("Log Created Date")
    .groupby("SKU")
    .last()
    .reset_index()[["SKU", "Inventory Name", "New Quantity"]]
    .rename(columns={"New Quantity": "Current Stock"})
)
low_stock = latest_stock[latest_stock["Current Stock"] < threshold]

if low_stock.empty:
    st.success(f"✅ All SKUs are above {threshold} units.")
else:
    st.warning(f"⚠️ {len(low_stock)} SKU(s) below {threshold} units:")
    st.dataframe(low_stock, use_container_width=True, hide_index=True)

# ── Raw Data Table ────────────────────────────────────────────────────────────
st.divider()
with st.expander("🗃️ Raw Transaction Log", expanded=False):
    show_cols = ["Log Created Date", "SKU", "Inventory Name", "Action", "Action Quantity",
                 "Previous Quantity", "New Quantity", "Order ID", "User"]
    st.dataframe(
        filtered[show_cols].sort_values("Log Created Date", ascending=False),
        use_container_width=True, hide_index=True,
    )
    csv = filtered.to_csv(index=False).encode()
    st.download_button("⬇️ Download Filtered CSV", csv, "filtered_transactions.csv", "text/csv")
