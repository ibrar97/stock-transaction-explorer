import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(
    page_title="Stock Transaction Dashboard",
    page_icon="📦",
    layout="wide",
)

# ── Data loader ───────────────────────────────────────────────────────────────
@st.cache_data
def load_data(source) -> pd.DataFrame:
    df = pd.read_csv(source)
    df["Log Created Date"] = pd.to_datetime(df["Log Created Date"])
    df["Date"] = df["Log Created Date"].dt.date
    df["Hour"] = df["Log Created Date"].dt.hour
    df["User"] = df["User"].str.strip()

    # Extract order & channel IDs from Notes
    df["Order ID"] = df["Notes"].str.extract(r"Order ID:\s*(\d+)")
    df["Channel ID"] = df["Notes"].str.extract(r"Order Channel ID:\s*([\w-]+)")

    # Classify notes into categories
    def classify_note(note):
        n = str(note).lower()
        if "purchase order" in n or "po-" in n or "delivery reference" in n:
            return "Purchase Order"
        if "borrow" in n:
            return "Borrowed Stock"
        if "taken by" in n or "taken back" in n:
            return "Stock Taken"
        if "manual" in n and "order" not in n:
            return "Manual Adjustment"
        if "stock deduction for order" in n:
            return "Order Deduction"
        return "Other"

    df["Note Category"] = df["Notes"].apply(classify_note)

    # Anomaly detection
    median_by_sku = (
        df[df["Action"] == "decrease"]
        .groupby("SKU")["Action Quantity"]
        .median()
    )
    df["SKU Median Decrease"] = df["SKU"].map(median_by_sku)

    def flag_anomaly(row):
        flags = []
        qty = row["Action Quantity"]
        med = row["SKU Median Decrease"] if pd.notna(row["SKU Median Decrease"]) else 6
        if row["Action"] == "decrease" and qty > 5 * med:
            flags.append(f"Large deduction ({qty} vs median {int(med)})")
        if row["Note Category"] == "Borrowed Stock":
            flags.append("Borrowed Stock")
        if row["Note Category"] == "Stock Taken":
            flags.append("Stock Taken")
        if row["Note Category"] == "Manual Adjustment":
            flags.append("Manual Adjustment")
        if row["Note Category"] == "Purchase Order":
            flags.append("PO Receipt")
        return "; ".join(flags) if flags else ""

    df["Anomaly Flags"] = df.apply(flag_anomaly, axis=1)
    df["Is Flagged"] = df["Anomaly Flags"] != ""
    return df


# ── File upload ───────────────────────────────────────────────────────────────
st.title("📦 Stock Transaction Dashboard")

uploaded = st.file_uploader("Upload stock transactions CSV", type="csv", label_visibility="collapsed")
if uploaded is None:
    st.markdown("## 👆 Upload your stock transactions CSV to get started")
    st.info(
        "Export your transactions CSV and drag it here. "
        "The app will analyse stock movements, detect anomalies, "
        "and surface investigation insights."
    )
    st.stop()

df = load_data(uploaded)
st.caption(
    f"Loaded **{len(df):,} transactions** · {df['SKU'].nunique()} SKUs · "
    f"{df['Date'].min()} → {df['Date'].max()}"
)

# ── Global sidebar filters ────────────────────────────────────────────────────
with st.sidebar:
    st.header("🔎 Global Filters")
    min_d = df["Log Created Date"].min().date()
    max_d = df["Log Created Date"].max().date()
    date_range = st.date_input("Date Range", value=(min_d, max_d), min_value=min_d, max_value=max_d)
    skus   = st.multiselect("SKU",     sorted(df["SKU"].unique()),    default=sorted(df["SKU"].unique()))
    users  = st.multiselect("User",    sorted(df["User"].unique()),   default=sorted(df["User"].unique()))
    acts   = st.multiselect("Action",  ["decrease", "increase"],      default=["decrease", "increase"])
    st.divider()
    st.caption("Filters apply to all tabs.")

# Apply filters
fdf = df.copy()
if len(date_range) == 2:
    fdf = fdf[
        (fdf["Log Created Date"].dt.date >= date_range[0]) &
        (fdf["Log Created Date"].dt.date <= date_range[1])
    ]
fdf = fdf[fdf["SKU"].isin(skus) & fdf["User"].isin(users) & fdf["Action"].isin(acts)]

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Overview",
    "🔍 Transaction Explorer",
    "📈 SKU Deep Dive",
    "🚨 Anomalies",
    "📝 Notes Intelligence",
    "👤 User Activity",
])

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — OVERVIEW
# ═══════════════════════════════════════════════════════════════════════════════
with tab1:
    st.subheader("Summary")

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Total Transactions", f"{len(fdf):,}")
    k2.metric("Unique SKUs", fdf["SKU"].nunique())
    k3.metric("Units Out",   f"{fdf[fdf['Action']=='decrease']['Action Quantity'].sum():,}")
    k4.metric("Units In",    f"{fdf[fdf['Action']=='increase']['Action Quantity'].sum():,}")
    k5.metric("Non-order Entries",
              int(fdf["Note Category"].isin(["Borrowed Stock","Stock Taken","Manual Adjustment","Purchase Order"]).sum()))
    k6.metric("🚨 Flagged Anomalies", int(fdf["Is Flagged"].sum()))

    st.divider()
    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Daily Transaction Volume**")
        daily = fdf.groupby(["Date","Action"])["Action Quantity"].sum().reset_index()
        fig = px.bar(daily, x="Date", y="Action Quantity", color="Action",
                     color_discrete_map={"decrease":"#EF4444","increase":"#22C55E"},
                     barmode="group", labels={"Action Quantity":"Units","Date":""})
        fig.update_layout(margin=dict(t=10), legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.markdown("**Manual vs Automated Transactions**")
        auto_manual = fdf["User"].apply(
            lambda u: "Automated (Cron)" if u.lower()=="cron" else "Manual (Human)"
        ).value_counts().reset_index()
        auto_manual.columns = ["Type","Count"]
        fig2 = px.pie(auto_manual, names="Type", values="Count",
                      color="Type",
                      color_discrete_map={"Automated (Cron)":"#6366F1","Manual (Human)":"#F59E0B"})
        fig2.update_layout(margin=dict(t=10))
        st.plotly_chart(fig2, use_container_width=True)

    col3, col4 = st.columns(2)

    with col3:
        st.markdown("**Units Moved by Note Category**")
        cat_counts = (fdf.groupby("Note Category")["Action Quantity"]
                      .sum().reset_index().sort_values("Action Quantity"))
        fig3 = px.bar(cat_counts, x="Action Quantity", y="Note Category", orientation="h",
                      color_discrete_sequence=["#6366F1"],
                      labels={"Action Quantity":"Total Units","Note Category":""})
        fig3.update_layout(margin=dict(t=10))
        st.plotly_chart(fig3, use_container_width=True)

    with col4:
        st.markdown("**Order Quantity Distribution**")
        fig4 = px.histogram(fdf, x="Action Quantity", nbins=30,
                            color_discrete_sequence=["#F59E0B"],
                            labels={"Action Quantity":"Units per Transaction","count":"Frequency"})
        fig4.update_layout(margin=dict(t=10))
        st.plotly_chart(fig4, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — TRANSACTION EXPLORER
# ═══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.subheader("Transaction Explorer")

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        notes_q = st.text_input("🔎 Search Notes", placeholder="borrow, PO-52441, manual, instamart …")
    with c2:
        qmin, qmax = int(fdf["Action Quantity"].min()), int(fdf["Action Quantity"].max())
        qty_rng = st.slider("Quantity Range", qmin, qmax, (qmin, qmax))
    with c3:
        cat_f = st.multiselect("Note Category", sorted(fdf["Note Category"].unique()),
                               default=sorted(fdf["Note Category"].unique()))

    tdf = fdf.copy()
    if notes_q:
        tdf = tdf[tdf["Notes"].str.contains(notes_q, case=False, na=False)]
    tdf = tdf[(tdf["Action Quantity"] >= qty_rng[0]) & (tdf["Action Quantity"] <= qty_rng[1])]
    tdf = tdf[tdf["Note Category"].isin(cat_f)]

    st.caption(f"Showing **{len(tdf):,}** transactions  ·  🔴 red = flagged row  ·  🟢 green = stock increase")

    def highlight_rows(row):
        if row["Anomaly Flags"]:
            return ["background-color:#FEF2F2"] * len(row)
        if row["Action"] == "increase":
            return ["background-color:#F0FDF4"] * len(row)
        return [""] * len(row)

    show = ["Log Created Date","SKU","Action","Action Quantity",
            "Previous Quantity","New Quantity","Note Category","Order ID","User","Anomaly Flags"]
    st.dataframe(
        tdf[show].sort_values("Log Created Date", ascending=False).style.apply(highlight_rows, axis=1),
        use_container_width=True, hide_index=True, height=500
    )
    st.download_button("⬇️ Download Filtered CSV",
                       tdf.to_csv(index=False).encode(), "filtered_transactions.csv", "text/csv")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — SKU DEEP DIVE
# ═══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.subheader("SKU Deep Dive")

    sku_pick = st.selectbox("Select SKU", sorted(fdf["SKU"].unique()))
    sku_df = fdf[fdf["SKU"] == sku_pick].sort_values("Log Created Date")

    opening = int(sku_df.iloc[0]["Previous Quantity"]) if len(sku_df) else 0
    closing = int(sku_df.iloc[-1]["New Quantity"])     if len(sku_df) else 0
    total_out = int(sku_df[sku_df["Action"]=="decrease"]["Action Quantity"].sum())
    total_in  = int(sku_df[sku_df["Action"]=="increase"]["Action Quantity"].sum())

    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("Opening Stock", f"{opening:,}")
    s2.metric("Total Out",     f"{total_out:,}", delta=f"-{total_out}", delta_color="inverse")
    s3.metric("Total In",      f"{total_in:,}",  delta=f"+{total_in}")
    s4.metric("Closing Stock", f"{closing:,}")
    s5.metric("Flagged Rows",  int(sku_df["Is Flagged"].sum()))

    st.divider()
    st.markdown("**Stock Level Over Time**")

    fig_s = go.Figure()
    fig_s.add_trace(go.Scatter(
        x=sku_df["Log Created Date"], y=sku_df["New Quantity"],
        mode="lines", name="Stock Level", line=dict(color="#6366F1", width=2)
    ))
    inc_df = sku_df[sku_df["Action"]=="increase"]
    if not inc_df.empty:
        fig_s.add_trace(go.Scatter(
            x=inc_df["Log Created Date"], y=inc_df["New Quantity"],
            mode="markers", name="Restock",
            marker=dict(color="#22C55E", size=14, symbol="triangle-up")
        ))
    anom_df = sku_df[sku_df["Is Flagged"]]
    if not anom_df.empty:
        fig_s.add_trace(go.Scatter(
            x=anom_df["Log Created Date"], y=anom_df["New Quantity"],
            mode="markers", name="Flagged",
            marker=dict(color="#EF4444", size=10, symbol="x")
        ))
    fig_s.update_layout(xaxis_title="", yaxis_title="Qty on Hand",
                        legend=dict(orientation="h"), margin=dict(t=10))
    st.plotly_chart(fig_s, use_container_width=True)

    ca, cb = st.columns(2)
    with ca:
        st.markdown("**Daily Net Movement**")
        sku_df2 = sku_df.copy()
        sku_df2["Signed"] = sku_df2.apply(
            lambda r: -r["Action Quantity"] if r["Action"]=="decrease" else r["Action Quantity"], axis=1)
        net = sku_df2.groupby("Date")["Signed"].sum().reset_index()
        net["Direction"] = net["Signed"].apply(lambda x: "Out" if x < 0 else "In")
        fig_net = px.bar(net, x="Date", y="Signed", color="Direction",
                         color_discrete_map={"Out":"#EF4444","In":"#22C55E"},
                         labels={"Signed":"Net Units","Date":""})
        fig_net.update_layout(margin=dict(t=10), showlegend=False)
        st.plotly_chart(fig_net, use_container_width=True)

    with cb:
        st.markdown("**Transaction Log**")
        show2 = ["Log Created Date","Action","Action Quantity","Note Category","User","Anomaly Flags"]
        st.dataframe(sku_df[show2].sort_values("Log Created Date", ascending=False),
                     use_container_width=True, hide_index=True, height=300)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 4 — ANOMALIES
# ═══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.subheader("🚨 Anomaly & Exception Report")

    flagged = fdf[fdf["Is Flagged"]].sort_values("Action Quantity", ascending=False)

    if flagged.empty:
        st.success("No anomalies detected with current filters.")
    else:
        f1, f2, f3 = st.columns(3)
        f1.metric("Flagged Rows", len(flagged))
        f2.metric("Units Involved", f"{flagged['Action Quantity'].sum():,}")
        f3.metric("SKUs Affected", flagged["SKU"].nunique())

        st.divider()
        pa, pb = st.columns([1, 2])

        with pa:
            st.markdown("**Flag Type Breakdown**")
            flag_exp = flagged["Anomaly Flags"].str.split("; ").explode().value_counts().reset_index()
            flag_exp.columns = ["Flag","Count"]
            fig_f = px.bar(flag_exp, x="Count", y="Flag", orientation="h",
                           color_discrete_sequence=["#EF4444"], labels={"Flag":"","Count":"Rows"})
            fig_f.update_layout(margin=dict(t=10))
            st.plotly_chart(fig_f, use_container_width=True)

        with pb:
            st.markdown("**Flagged Transactions**")
            fcols = ["Log Created Date","SKU","Action","Action Quantity",
                     "Previous Quantity","New Quantity","Note Category","User","Anomaly Flags","Notes"]
            st.dataframe(flagged[fcols], use_container_width=True, hide_index=True, height=380)

        st.download_button("⬇️ Download Flagged Rows",
                           flagged.to_csv(index=False).encode(), "anomalies.csv", "text/csv")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 5 — NOTES INTELLIGENCE
# ═══════════════════════════════════════════════════════════════════════════════
with tab5:
    st.subheader("📝 Notes Intelligence")

    na, nb = st.columns(2)

    with na:
        st.markdown("**Category Summary**")
        cat_sum = (fdf.groupby("Note Category")
                   .agg(Rows=("Action Quantity","count"), Units=("Action Quantity","sum"))
                   .reset_index().sort_values("Units", ascending=False))
        st.dataframe(cat_sum, use_container_width=True, hide_index=True)

        fig_pie = px.pie(cat_sum, names="Note Category", values="Units",
                         color_discrete_sequence=px.colors.qualitative.Set2)
        fig_pie.update_layout(margin=dict(t=10))
        st.plotly_chart(fig_pie, use_container_width=True)

    with nb:
        st.markdown("**Borrow / Manual / PO Transactions**")
        special = fdf[fdf["Note Category"].isin(
            ["Borrowed Stock","Stock Taken","Manual Adjustment","Purchase Order"]
        )]
        if special.empty:
            st.info("None in current filter.")
        else:
            scols = ["Log Created Date","SKU","Action","Action Quantity","Note Category","User","Notes"]
            st.dataframe(special[scols].sort_values("Log Created Date", ascending=False),
                         use_container_width=True, hide_index=True, height=420)

    st.divider()
    st.markdown("**Free-text Notes Search**")
    q2 = st.text_input("Search notes", placeholder="instamart, PO-52441, borrow …", key="notes_search2")
    if q2:
        res = fdf[fdf["Notes"].str.contains(q2, case=False, na=False)]
        st.caption(f"{len(res)} matching rows")
        st.dataframe(
            res[["Log Created Date","SKU","Action","Action Quantity","Note Category","User","Notes"]],
            use_container_width=True, hide_index=True
        )


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 6 — USER ACTIVITY
# ═══════════════════════════════════════════════════════════════════════════════
with tab6:
    st.subheader("👤 User Activity")

    user_sum = (
        fdf.groupby("User")
        .agg(
            Transactions=("Action Quantity","count"),
            Total_Units=("Action Quantity","sum"),
            Non_order=("Note Category", lambda x: x.isin(
                ["Borrowed Stock","Manual Adjustment","Stock Taken","Purchase Order"]).sum()),
            Flagged=("Is Flagged","sum"),
        )
        .reset_index()
        .rename(columns={"Total_Units":"Total Units","Non_order":"Non-order Entries"})
        .sort_values("Transactions", ascending=False)
    )

    ua, ub = st.columns(2)

    with ua:
        st.markdown("**Transactions per User**")
        fig_u = px.bar(user_sum.sort_values("Transactions"),
                       x="Transactions", y="User", orientation="h",
                       color="Flagged", color_continuous_scale="Reds",
                       labels={"Flagged":"Flagged rows","User":""})
        fig_u.update_layout(margin=dict(t=10))
        st.plotly_chart(fig_u, use_container_width=True)

    with ub:
        st.markdown("**User Summary**")
        st.dataframe(user_sum, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("**Drill into a specific user**")
    user_pick = st.selectbox("Select User", sorted(fdf["User"].unique()))
    udf = fdf[fdf["User"] == user_pick].sort_values("Log Created Date", ascending=False)
    ucols = ["Log Created Date","SKU","Action","Action Quantity","Note Category","Anomaly Flags","Notes"]
    st.dataframe(udf[ucols], use_container_width=True, hide_index=True, height=380)
