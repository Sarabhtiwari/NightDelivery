"""
Zippto Night Owl — Interactive Analytics Dashboard (M5 + Bonus Ask-the-Data)
Runs completely standalone on Streamlit Community Cloud using compact Parquet/CSV/JSON
files in data/clean/ and outputs/ with an in-memory DuckDB SQL engine.
"""

from pathlib import Path
import json
import re
import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Dashboard",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle executive styling
st.markdown(
    """
    <style>
    .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
    div[data-testid="stMetric"] {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 12px 14px;
    }
    div[data-testid="stMetricLabel"] p {font-size: 0.80rem; color: #475569; font-weight: 600;}
    div[data-testid="stMetricValue"] {font-size: 1.45rem; color: #0F172A;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def load_data():
    orders = pd.read_parquet(CLEAN / "orders_delivered.parquet")
    stores = pd.read_csv(CLEAN / "stores.csv")
    exp = pd.read_csv(CLEAN / "experiment_assignment.csv")
    cost_sheet = json.loads((CLEAN / "cost_sheet.json").read_text(encoding="utf-8"))
    audit = json.loads((OUT / "data_quality_audit.json").read_text(encoding="utf-8"))
    q12 = json.loads((OUT / "q12_answers.json").read_text(encoding="utf-8"))
    analysis = json.loads((OUT / "analysis_results.json").read_text(encoding="utf-8"))
    daily_act = pd.read_csv(OUT / "night_daily_actuals.csv")
    daily_fc = pd.read_csv(OUT / "night_daily_forecast.csv")
    return orders, stores, exp, cost_sheet, audit, q12, analysis, daily_act, daily_fc


@st.cache_resource
def get_duckdb(_orders: pd.DataFrame, _stores: pd.DataFrame, _exp: pd.DataFrame):
    con = duckdb.connect(":memory:")
    con.register("orders_delivered", _orders)
    con.register("stores", _stores)
    con.register("experiment_assignment", _exp)
    return con


def inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    av = abs(val)
    if decimals == 0:
        return f"{sign}₹{av:,.0f}"
    return f"{sign}₹{av:,.{decimals}f}"


def inr_compact(val: float) -> str:
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} L"
    return f"{sign}₹{av:,.0f}"


orders, stores, exp, cost_sheet, audit, q12, analysis, daily_act, daily_fc = load_data()
con = get_duckdb(orders, stores, exp)

ALL_CITIES = sorted(orders["city"].unique().tolist())
BAND_ORDER = ["00-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late Eve"]

# ---------------------------------------------------------------------------
# SIDEBAR FILTERS
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("🌙 Zippto Night Owl")
    st.caption("Midnight–4 AM Delivery Analysis · 4 Cities · 16 Weeks")
    st.divider()

    period_opt = st.radio(
        "Time Period",
        ["Since Launch (W9–W16)", "Pre-Launch (W1–W8)", "All 16 Weeks (W1–W16)"],
        index=0,
    )
    sel_cities = st.multiselect("City", ALL_CITIES, default=ALL_CITIES)
    sel_bands = st.multiselect("Hour Band", BAND_ORDER, default=BAND_ORDER)

    if period_opt.startswith("Since"):
        wk_min, wk_max = 9, 16
    elif period_opt.startswith("Pre"):
        wk_min, wk_max = 1, 8
    else:
        wk_min, wk_max = 1, 16
    sel_weeks = st.slider("Week Range", wk_min, wk_max, (wk_min, wk_max))

    exp_filter = st.selectbox("Experiment Group", ["All", "free_delivery", "control"], index=0)

    st.divider()
    st.markdown(
        "**Key Definitions**\n"
        "- **Night:** 00:00–04:00 IST\n"
        "- **Launch:** 28 Sep 2026 (W9)\n"
        "- **Data:** Cleaned, delivered orders\n"
        "- **Store cost:** ₹2,300/night-enabled store/night"
    )

# Apply filters
mask = (
    orders["city"].isin(sel_cities)
    & orders["hour_band"].isin(sel_bands)
    & orders["week_num"].between(sel_weeks[0], sel_weeks[1])
)
if exp_filter != "All":
    mask &= orders["experiment_group"] == exp_filter

flt = orders[mask].copy()

# Header
st.markdown("## Zippto Night Owl — Midnight Delivery Profitability & Experiment Readout")
st.caption(
    f"Showing **{len(flt):,}** cleaned delivered orders | "
    f"Cities: **{', '.join(sel_cities) if sel_cities else 'None'}** | "
    f"Weeks: **W{sel_weeks[0]}–W{sel_weeks[1]}** | "
    f"Experiment group: **{exp_filter}**"
)

if flt.empty:
    st.warning("No orders match the current filter selection. Please widen your filters.")
    st.stop()

# ---------------------------------------------------------------------------
# TABS
# ---------------------------------------------------------------------------
t_ov, t_econ, t_exp, t_q12, t_dq, t_bonus, t_chat = st.tabs([
    "📊 Overview & Drill-Down",
    "💰 Unit Economics",
    "🧪 A/B Experiment",
    "📋 12 Questions & SQL",
    "🧹 Data Quality",
    "🔮 Forecast & Halo",
    "💬 Ask the Data",
])

# ===========================================================================
# TAB 1: OVERVIEW & DRILL-DOWN
# ===========================================================================
with t_ov:
    total_orders = len(flt)
    gross_gmv = flt["gmv"].sum()
    refund_gmv = flt["refund_gmv"].sum()
    net_gmv = gross_gmv - refund_gmv
    aov = gross_gmv / total_orders
    on_time_pct = 100.0 * flt["is_on_time"].mean()

    # Exact store-night allocation within filtered night orders
    # Note: when filtering experiment_group, use pre-allocated share per order so
    # fixed store cost isn't double-counted across arms.
    cm_total = flt["contribution_margin"].sum()
    cm_per_order = cm_total / total_orders

    # Repeat rate among customers in filtered slice
    cust_cnt = flt.groupby("customer_id").size()
    repeat_pct = 100.0 * (cust_cnt >= 2).mean()

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Delivered Orders", f"{total_orders:,}")
    c2.metric("Net GMV", inr_compact(net_gmv))
    c3.metric("AOV (GMV)", inr(aov, 2))
    c4.metric("Contribution Margin / Order", inr(cm_per_order, 2),
              delta="Profitable" if cm_per_order >= 0 else "Margin negative",
              delta_color="normal" if cm_per_order >= 0 else "inverse")
    c5.metric("Repeat Rate (2+ Orders)", f"{repeat_pct:.2f}%")
    c6.metric("On-Time %", f"{on_time_pct:.2f}%")

    col_l, col_r = st.columns([1.35, 1])
    with col_l:
        wk = flt.groupby(["week_num", "day_or_night"]).agg(
            orders=("order_id", "count"),
            net_gmv=("net_gmv", "sum"),
            cm=("contribution_margin", "sum"),
        ).reset_index()
        wk["cm_per_order"] = wk["cm"] / wk["orders"]
        wk["week_label"] = "W" + wk["week_num"].astype(str)
        fig_wk = px.bar(
            wk, x="week_label", y="orders", color="day_or_night",
            barmode="stack",
            color_discrete_map={"Day": "#2563EB", "Night": "#0F172A"},
            labels={"week_label": "Week", "orders": "Delivered Orders", "day_or_night": "Window"},
            title="Weekly Delivered Orders (Day vs. Night)",
        )
        fig_wk.update_layout(height=340, margin=dict(t=45, b=20, l=10, r=10), legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig_wk, width="stretch")

    with col_r:
        hb = flt.groupby("hour_band").agg(
            orders=("order_id", "count"),
            cm_po=("contribution_margin", "mean"),
        ).reset_index()
        hb["hour_band"] = pd.Categorical(hb["hour_band"], categories=BAND_ORDER, ordered=True)
        hb = hb.sort_values("hour_band")
        hb["color"] = np.where(hb["cm_po"] >= 0, "#0D9488", "#DC2626")
        fig_hb = go.Figure(go.Bar(
            x=hb["hour_band"], y=hb["cm_po"], marker_color=hb["color"],
            text=[f"₹{v:.1f}" for v in hb["cm_po"]], textposition="outside",
        ))
        fig_hb.add_hline(y=0, line_color="#1E293B", line_width=1)
        fig_hb.update_layout(
            title="Contribution Margin per Order by Hour Band",
            yaxis_title="INR / Order", height=340, margin=dict(t=45, b=20, l=10, r=10),
        )
        st.plotly_chart(fig_hb, width="stretch")

    # Interactive Drill-Down
    st.subheader("🔍 Interactive Drill-Down: City → Store → Hour")
    dcol1, dcol2 = st.columns([1, 2])
    with dcol1:
        drill_level = st.selectbox("Drill Level", ["City", "City → Store", "City → Hour of Day"])
        drill_city = st.selectbox("Focus City (optional)", ["All Selected"] + sel_cities)
    d_df = flt if drill_city == "All Selected" else flt[flt["city"] == drill_city]
    if drill_level == "City":
        grp_cols = ["city", "day_or_night"]
    elif drill_level == "City → Store":
        grp_cols = ["city", "store_id", "day_or_night"]
    else:
        grp_cols = ["city", "order_hour_ist"]

    drill_tbl = d_df.groupby(grp_cols).agg(
        orders=("order_id", "count"),
        net_gmv=("net_gmv", "sum"),
        aov=("gmv", "mean"),
        on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
        refund_rate_pct=("refund_gmv", lambda s: 0.0),
        cm_per_order=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
    ).reset_index()
    # Exact refund rate = sum(refund_gmv) / sum(gmv)
    rr = d_df.groupby(grp_cols).apply(lambda g: 100.0 * g["refund_gmv"].sum() / g["gmv"].sum(), include_groups=False).reset_index(name="rr_exact")
    drill_tbl["refund_rate_pct"] = rr["rr_exact"]
    st.dataframe(
        drill_tbl.style.format({
            "orders": "{:,}", "net_gmv": "₹{:,.0f}", "aov": "₹{:.2f}",
            "on_time_pct": "{:.1f}%", "refund_rate_pct": "{:.2f}%",
            "cm_per_order": "₹{:.2f}", "total_cm": "₹{:,.0f}",
        }),
        width="stretch",
        height=320,
    )

# ===========================================================================
# TAB 2: UNIT ECONOMICS (M2)
# ===========================================================================
with t_econ:
    st.markdown("### Contribution Margin Waterfall — Are Night Orders Profitable?")
    st.info(
        "**Verdict:** Overall, night orders lose **₹21.52 per order** (−₹6.32 Lakh over 8 weeks). "
        "However, **before** fixed store costs, every night order earns **+₹48.71 variable margin** "
        "(**+₹61.99** in control paying ₹25 fee vs. **+₹37.26** in free delivery). "
        "Low order density vs. the **₹2,300/store-night** fixed cost in Hyderabad and Gurugram explains **84% of the loss**."
    )

    ne = analysis["m2_unit_economics"]["day_vs_night"]["Night"]
    de = analysis["m2_unit_economics"]["day_vs_night"]["Day"]

    ec1, ec2 = st.columns([1.2, 1])
    with ec1:
        wf = go.Figure(go.Waterfall(
            orientation="v",
            measure=["relative", "relative", "total", "relative", "relative", "relative", "total"],
            x=["22% Goods<br>Margin", "Delivery<br>Fee", "Net<br>Revenue", "Rider<br>Cost", "Packaging", "Night Store<br>Cost", "Contribution<br>Margin"],
            y=[
                ne["gross_margin_goods_per_order"], ne["delivery_fee_per_order"], 0,
                -ne["rider_cost_per_order"], -ne["packaging_per_order"], -ne["store_cost_per_order"], 0,
            ],
            text=[
                f"+₹{ne['gross_margin_goods_per_order']:.1f}", f"+₹{ne['delivery_fee_per_order']:.1f}",
                f"₹{ne['net_rev_per_order']:.1f}", f"-₹{ne['rider_cost_per_order']:.1f}",
                f"-₹{ne['packaging_per_order']:.1f}", f"-₹{ne['store_cost_per_order']:.1f}",
                f"₹{ne['cm_per_order']:.2f}",
            ],
            textposition="outside",
            increasing={"marker": {"color": "#0D9488"}},
            decreasing={"marker": {"color": "#DC2626"}},
            totals={"marker": {"color": "#2563EB"}},
        ))
        wf.update_layout(title="Night Order Waterfall (Since Launch, ₹/Order)", height=390, margin=dict(t=50, b=20))
        st.plotly_chart(wf, width="stretch")

    with ec2:
        cn_df = pd.DataFrame([r for r in analysis["m2_unit_economics"]["by_city_day_night"] if r["day_or_night"] == "Night"])
        fig_be = go.Figure()
        fig_be.add_trace(go.Bar(
            y=cn_df["city"], x=cn_df["orders_per_store_night"], orientation="h",
            marker_color=["#0D9488" if v >= 44 else "#DC2626" for v in cn_df["orders_per_store_night"]],
            text=[f"{v:.1f} orders/night" for v in cn_df["orders_per_store_night"]],
            textposition="inside", name="Actual",
        ))
        avg_be = cn_df["breakeven_orders_per_store_night"].mean()
        fig_be.add_vline(x=avg_be, line_dash="dash", line_color="#0F172A", annotation_text=f"Breakeven ≈ {avg_be:.1f}")
        fig_be.update_layout(title="Night Order Density vs. Breakeven", xaxis_title="Orders per Store-Night", height=390, margin=dict(t=50, b=20))
        st.plotly_chart(fig_be, width="stretch")

    st.markdown("### 🎛️ Interactive Turnaround Simulator: Ending Free Delivery & Consolidating Night Stores")
    sc1, sc2, sc3, sc4 = st.columns(4)
    fee_end = sc1.checkbox("End free delivery (₹25 fee for all)", value=True)
    hyd_s = sc2.slider("Hyderabad night stores", 1, 4, 2)
    gur_s = sc3.slider("Gurugram night stores", 1, 4, 2)
    mum_s = sc4.slider("Mumbai night stores", 2, 4, 4)
    blr_s = 4
    demand_loss = st.slider("Conservative demand loss % per closed store-pair (0%–20%)", 0, 20, 5) / 100.0

    store_map = {"Bengaluru": blr_s, "Mumbai": mum_s, "Gurugram": gur_s, "Hyderabad": hyd_s}
    sim_rows = []
    # Base night orders by city
    night_base = orders[orders["since_launch"] & orders["is_night"]].copy()
    for city in ALL_CITIES:
        sub = night_base[night_base["city"] == city]
        n_o = len(sub)
        closed_frac = (4 - store_map[city]) / 4.0
        eff_o = n_o * (1.0 - demand_loss * (1.0 if closed_frac > 0 else 0.0))
        # Variable margin per order: if fee_end, use control-group ₹25 fee (adds ~₹13.42 avg across half of users)
        base_var_cm = float((sub["net_revenue"] - sub["rider_cost_per_order"] - sub["packaging_cost"]).mean())
        if fee_end:
            ctrl_var_cm = float((sub.loc[sub["experiment_group"] == "control", "net_revenue"]
                                 - sub.loc[sub["experiment_group"] == "control", "rider_cost_per_order"]
                                 - sub.loc[sub["experiment_group"] == "control", "packaging_cost"]).mean())
            var_cm_po = ctrl_var_cm
        else:
            var_cm_po = base_var_cm
        new_store_cost = store_map[city] * 56 * 2300.0
        new_cm = eff_o * var_cm_po - new_store_cost
        cur_cm = float(sub["contribution_margin"].sum())
        sim_rows.append({
            "City": city, "Stores": store_map[city], "Est. Night Orders": int(round(eff_o)),
            "Var CM / Order": var_cm_po, "Store Cost (8w)": new_store_cost,
            "Current CM (8w)": cur_cm, "Simulated CM (8w)": new_cm,
            "Simulated CM / Order": new_cm / eff_o, "Swing vs Current": new_cm - cur_cm,
        })
    sim_df = pd.DataFrame(sim_rows)
    tot_cur = sim_df["Current CM (8w)"].sum()
    tot_sim = sim_df["Simulated CM (8w)"].sum()
    m1, m2, m3 = st.columns(3)
    m1.metric("Current 8-Week Night CM", inr_compact(tot_cur))
    m2.metric("Simulated 8-Week Night CM", inr_compact(tot_sim), delta=inr_compact(tot_sim - tot_cur))
    m3.metric("Simulated CM / Night Order", inr(tot_sim / sim_df["Est. Night Orders"].sum(), 2))
    st.dataframe(sim_df.style.format({
        "Est. Night Orders": "{:,}", "Var CM / Order": "₹{:.2f}", "Store Cost (8w)": "₹{:,.0f}",
        "Current CM (8w)": "₹{:,.0f}", "Simulated CM (8w)": "₹{:,.0f}",
        "Simulated CM / Order": "₹{:.2f}", "Swing vs Current": lambda v: f"+₹{v:,.0f}" if v >= 0 else f"-₹{abs(v):,.0f}",
    }), width="stretch")

# ===========================================================================
# TAB 3: A/B EXPERIMENT (M4)
# ===========================================================================
with t_exp:
    st.markdown("### Free-Delivery Experiment Readout (42,000 Users · W9–W16)")
    srm = analysis["m4_experiment"]["srm"]
    bal = analysis["m4_experiment"]["balance"]
    nt = analysis["m4_experiment"]["novelty_trend"]

    st.success(
        f"**SRM Check Passed:** {srm['free_delivery_users']:,} free_delivery ({srm['treatment_share_pct']:.2f}%) "
        f"vs {srm['control_users']:,} control · χ² = {srm['chi2']}, **p = {srm['p_value']}**. "
        f"Pre-launch orders (p={bal['pre_launch_orders_per_user']['p_value']:.2f}), "
        f"pre-launch GMV (p={bal['pre_launch_gmv_per_user']['p_value']:.2f}), and city split (p={bal['city_p_value']:.2f}) are all balanced."
    )

    st.warning(
        f"**Novelty Effect Alert:** Overall +14.85% lift is **misleading**! Lift decayed by **{nt['slope_pp_per_week']:.2f} pp/week** "
        f"(R² = {nt['r_squared']}, p = {nt['p_value']}) — from **+36.6% in Launch Week 1** to **−0.03% (p = 0.99) in Week 8**. "
        f"Meanwhile, waiving the ₹25 delivery fee destroyed **{inr_compact(analysis['total_incremental_var_cm_inr'] if 'total_incremental_var_cm_inr' in analysis else analysis['m4_experiment']['total_incremental_var_cm_inr'])}** in variable margin."
    )

    wk_exp = pd.DataFrame(analysis["m4_experiment"]["weekly_novelty"])
    fig_nov = go.Figure()
    fig_nov.add_trace(go.Scatter(
        x=wk_exp["launch_week"], y=wk_exp["lift_pct"],
        error_y=dict(
            type="data", symmetric=False,
            array=wk_exp["lift_ci_high_pct"] - wk_exp["lift_pct"],
            arrayminus=wk_exp["lift_pct"] - wk_exp["lift_ci_low_pct"],
        ),
        mode="lines+markers", name="Weekly lift % (95% CI)",
        line=dict(color="#2563EB", width=2.5), marker=dict(size=8),
    ))
    fig_nov.add_hline(y=0, line_dash="dot", line_color="#1E293B")
    fig_nov.add_hline(y=14.85, line_dash="dash", line_color="#0D9488", annotation_text="Pooled 8w lift (+14.85%)")
    fig_nov.update_layout(
        title="Weekly Experiment Lift in Night Orders/User (Launch Weeks 1–8)",
        xaxis_title="Launch Week (1 = W9, 8 = W16)", yaxis_title="Lift vs. Control (%)",
        height=380,
    )
    st.plotly_chart(fig_nov, width="stretch")

    # Metrics table
    m_rows = []
    labels = {
        "night_conversion": "Night Conversion (1+ order)",
        "night_repeat_among_all_assigned": "Night Repeat (2+ orders, all users)",
        "night_repeat_among_night_buyers": "Night Repeat (2+ orders, night buyers)",
        "night_orders_per_user": "Night Orders / Assigned User",
        "night_orders_per_buyer": "Night Orders / Night Buyer",
        "night_aov_per_order": "Night AOV (INR / order)",
        "night_cm_var_per_order": "Night Var Margin / Order (INR)",
        "night_cm_var_per_user": "Night Var Margin / User (INR)",
        "day_orders_per_user": "Day Orders / User (Spillover)",
        "total_cm_per_user": "Total CM / User (Night+Day, INR)",
    }
    for k, label in labels.items():
        v = analysis["m4_experiment"]["metrics"][k]
        if "treatment_rate" in v:
            m_rows.append({
                "Metric": label, "Free Delivery": f"{v['treatment_rate']*100:.2f}%",
                "Control": f"{v['control_rate']*100:.2f}%", "Diff": f"{v['diff_pp']:+.2f} pp",
                "95% CI": f"[{v['ci_low_pp']:+.2f}, {v['ci_high_pp']:+.2f}]",
                "Lift %": f"{v['rel_lift_pct']:+.2f}%", "p-value": f"{v['p_value']:.4g}",
            })
        else:
            m_rows.append({
                "Metric": label, "Free Delivery": f"{v['treatment_mean']:.3f}",
                "Control": f"{v['control_mean']:.3f}", "Diff": f"{v['diff']:+.3f}",
                "95% CI": f"[{v['ci_low']:+.3f}, {v['ci_high']:+.3f}]",
                "Lift %": f"{v['rel_lift_pct']:+.2f}%", "p-value": f"{v['p_value']:.4g}",
            })
    st.dataframe(pd.DataFrame(m_rows), width="stretch", hide_index=True)

# ===========================================================================
# TAB 4: 12 QUESTIONS & SQL (M3)
# ===========================================================================
with t_q12:
    st.markdown("### All 12 Business Questions & DuckDB SQL Queries")
    for item in q12:
        with st.expander(f"**{item['qid']}: {item['question']}**", expanded=(item["qid"] in ("Q1", "Q6", "Q12"))):
            st.dataframe(pd.DataFrame(item["rows"]), width="stretch", hide_index=True)
            st.code(item["sql"] + ";", language="sql")

# ===========================================================================
# TAB 5: DATA QUALITY (M1)
# ===========================================================================
with t_dq:
    st.markdown("### Data Quality Audit — Before vs. After Cleaning")
    fc = audit["final_counts"]
    dc1, dc2, dc3, dc4 = st.columns(4)
    dc1.metric("Raw Order Rows", f"{fc['raw_rows']:,}")
    dc2.metric("Duplicates Removed", f"{audit['issues'][2]['raw_rows_affected']:,}")
    dc3.metric("Raw UTC Rows Fixed", f"{audit['issues'][0]['raw_rows_affected']:,}")
    dc4.metric("Clean Delivered Orders", f"{fc['orders_delivered']:,}")

    iss_df = pd.DataFrame([{
        "Issue": x["name"], "Raw Rows Affected": f"{x['raw_rows_affected']:,}",
        "Before": x["before"], "After": x["after"], "Fix Rule": x["exact_rule"],
    } for x in audit["issues"]])
    st.dataframe(iss_df, width="stretch", hide_index=True)

    ui = audit["utc_night_impact"]
    st.error(
        f"**Why UTC → IST Matters:** Without converting `legacy_pos` timestamps (+05:30), "
        f"**{ui['total_misclassified']:,} delivered orders** since launch get misclassified "
        f"(**{ui['missed_night_orders']:,}** missed night orders + **{ui['false_night_orders']:,}** false night orders), "
        f"under-reporting night orders as **{ui['naive_night_orders_since_launch']:,}** instead of **{ui['fixed_night_orders_since_launch']:,}**!"
    )

# ===========================================================================
# TAB 6: FORECAST & HALO (BONUS)
# ===========================================================================
with t_bonus:
    st.markdown("### Bonus 1: Day Halo Effect (Difference-in-Differences)")
    halo = analysis["bonus_halo"]
    hc1, hc2, hc3 = st.columns(3)
    hc1.metric("Night Users Day Orders (Pre → Post)", f"{halo['night_users_pre_day_mean']:.2f} → {halo['night_users_post_day_mean']:.2f}")
    hc2.metric("Non-Night Users (Pre → Post)", f"{halo['non_night_pre_day_mean']:.2f} → {halo['non_night_post_day_mean']:.2f}")
    hc3.metric("DiD Halo Effect (p=0.089)", f"{halo['did_delta_day_orders']['diff']:+.3f} orders/user")
    st.caption(
        "No positive day halo effect detected — neither via Difference-in-Differences (p = 0.089, slightly negative point estimate) "
        "nor via the exogenous free-delivery A/B test (+0.033 day orders/user, p = 0.275)."
    )

    st.markdown("### Bonus 2: 4-Week Night Demand Forecast (OLS Trend + Day-of-Week)")
    fc_meta = analysis["bonus_forecast"]
    fig_fc = go.Figure()
    fig_fc.add_trace(go.Scatter(x=daily_act["date"], y=daily_act["orders"], name="Actual (W9–W16)", line=dict(color="#0F172A", width=1.8)))
    fig_fc.add_trace(go.Scatter(x=daily_fc["date"], y=daily_fc["forecast_orders"], name="Forecast (W17–W20)", line=dict(color="#2563EB", width=2.2, dash="dash")))
    fig_fc.add_trace(go.Scatter(
        x=pd.concat([daily_fc["date"], daily_fc["date"][::-1]]),
        y=pd.concat([daily_fc["upper_95"], daily_fc["lower_95"][::-1]]),
        fill="toself", fillcolor="rgba(37,99,235,0.14)", line=dict(color="rgba(0,0,0,0)"),
        name="95% Prediction Interval",
    ))
    fig_fc.update_layout(
        title=f"Daily Night Orders Forecast (slope: {fc_meta['weekly_trend_slope']:+.1f} orders/wk, R² = {fc_meta['r_squared']})",
        yaxis_title="Night Orders / Day", height=380,
    )
    st.plotly_chart(fig_fc, width="stretch")
    st.dataframe(pd.DataFrame(fc_meta["weekly_forecast"]), width="stretch", hide_index=True)

# ===========================================================================
# TAB 7: ASK THE DATA CHAT (BONUS)
# ===========================================================================
with t_chat:
    st.markdown("### 💬 Ask the Data (Powered by In-Memory DuckDB SQL)")
    st.caption("Ask a natural-language question — or start your message with `SELECT` to run your own read-only SQL query directly on `orders_delivered`, `stores`, and `experiment_assignment`!")

    if "chat_msgs" not in st.session_state:
        st.session_state["chat_msgs"] = [
            {"role": "assistant", "text": "Hi! Try asking:\n- *Which city has the worst night margin?*\n- *Compare night vs day AOV and on-time %*\n- *What is the refund rate by city?*\n- *Show experiment lift by week*\n- *Top 5 stores by night orders*\n- Or run any `SELECT ... FROM orders_delivered LIMIT 10`!", "sql": None, "df": None}
        ]

    def answer_nl(prompt: str):
        p = prompt.strip()
        pl = p.lower()
        if pl.startswith("select ") or pl.startswith("with "):
            if re.search(r"\b(drop|delete|insert|update|alter|create|attach|copy)\b", pl):
                return "Only read-only `SELECT` / `WITH` queries are allowed.", None, None
            try:
                res_df = con.execute(p).df()
                return f"Executed your SQL query ({len(res_df):,} rows returned).", p, res_df
            except Exception as e:
                return f"SQL Error: `{e}`", p, None

        # Structured NL-to-SQL router
        if "worst" in pl or "most negative" in pl or ("city" in pl and "margin" in pl):
            sql = """
                SELECT city, COUNT(*) AS night_orders,
                       ROUND(AVG(net_revenue - rider_cost_per_order - packaging_cost), 2) AS var_cm_per_order,
                       ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_order,
                       ROUND(AVG(contribution_margin), 2) AS cm_per_order,
                       ROUND(SUM(contribution_margin), 0) AS total_cm_inr
                FROM orders_delivered WHERE since_launch AND is_night
                GROUP BY city ORDER BY cm_per_order ASC
            """
            df_r = con.execute(sql).df()
            return f"**{df_r.iloc[0]['city']}** has the most negative night margin at **₹{df_r.iloc[0]['cm_per_order']:.2f}/order** (total ₹{df_r.iloc[0]['total_cm_inr']:,.0f}).", sql.strip(), df_r

        if "refund" in pl:
            sql = """
                SELECT city, day_or_night, COUNT(*) AS orders,
                       ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct,
                       ROUND(SUM(refund_gmv), 0) AS refunded_gmv_inr
                FROM orders_delivered WHERE since_launch
                GROUP BY city, day_or_night ORDER BY refund_rate_pct DESC
            """
            return "Here is the refund rate by city and Day/Night since launch (refunds linked via `-R` base order ID):", sql.strip(), con.execute(sql).df()

        if "store" in pl and ("top" in pl or "best" in pl or "most" in pl or "night" in pl):
            sql = """
                SELECT store_id, city, COUNT(*) AS night_orders,
                       ROUND(COUNT(*) / 56.0, 2) AS avg_orders_per_night,
                       ROUND(AVG(contribution_margin), 2) AS cm_per_order
                FROM orders_delivered WHERE since_launch AND is_night
                GROUP BY store_id, city ORDER BY night_orders DESC LIMIT 10
            """
            return "Top 10 stores by night order volume since launch:", sql.strip(), con.execute(sql).df()

        if "week" in pl and ("experiment" in pl or "lift" in pl or "novelty" in pl or "free" in pl):
            df_r = pd.DataFrame(analysis["m4_experiment"]["weekly_novelty"])[
                ["launch_week", "t_orders", "c_orders", "t_opu", "c_opu", "lift_pct", "p_value"]
            ]
            return "Weekly experiment lift decayed from **+36.57% in Launch Week 1** to **−0.03% in Week 8** (pure novelty effect):", None, df_r

        if "hour" in pl:
            sql = """
                SELECT order_hour_ist AS hour_ist, COUNT(*) AS orders,
                       ROUND(AVG(gmv), 2) AS aov_inr,
                       ROUND(AVG(rider_cost_per_order), 2) AS rider_cost,
                       ROUND(AVG(contribution_margin), 2) AS cm_per_order
                FROM orders_delivered WHERE since_launch
                GROUP BY order_hour_ist ORDER BY order_hour_ist
            """
            return "Hourly orders, AOV, rider cost, and contribution margin since launch:", sql.strip(), con.execute(sql).df()

        if "aov" in pl or "on-time" in pl or "ontime" in pl or "compare" in pl or "night vs day" in pl:
            sql = """
                SELECT day_or_night, COUNT(*) AS orders,
                       ROUND(AVG(gmv), 2) AS aov_inr,
                       ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
                       ROUND(AVG(delivered_minutes), 2) AS avg_del_min,
                       ROUND(AVG(promised_minutes), 2) AS avg_prom_min,
                       ROUND(AVG(contribution_margin), 2) AS cm_per_order
                FROM orders_delivered WHERE since_launch
                GROUP BY day_or_night ORDER BY day_or_night DESC
            """
            return "Comparison of **Night vs. Day** delivered orders since launch:", sql.strip(), con.execute(sql).df()

        if "repeat" in pl or "habit" in pl:
            sql = """
                WITH c AS (
                    SELECT city, customer_id, COUNT(*) AS n
                    FROM orders_delivered WHERE since_launch AND is_night
                    GROUP BY city, customer_id
                )
                SELECT city, COUNT(*) AS night_buyers,
                       SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_buyers,
                       ROUND(100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_rate_pct
                FROM c GROUP BY city ORDER BY repeat_rate_pct DESC
            """
            return "Night repeat rate (2+ night orders among night buyers) by city since launch:", sql.strip(), con.execute(sql).df()

        if "gmv" in pl or "revenue" in pl or "city" in pl:
            sql = """
                SELECT city, COUNT(*) AS orders,
                       ROUND(SUM(gmv - refund_gmv), 0) AS net_gmv_inr,
                       ROUND(SUM(net_revenue), 0) AS net_rev_inr,
                       ROUND(SUM(contribution_margin), 0) AS total_cm_inr
                FROM orders_delivered WHERE since_launch
                GROUP BY city ORDER BY net_gmv_inr DESC
            """
            return "Net GMV, net revenue, and total contribution margin by city since launch:", sql.strip(), con.execute(sql).df()

        # Fallback: show headline summary
        sql = """
            SELECT day_or_night, COUNT(*) AS orders, ROUND(SUM(gmv - refund_gmv), 0) AS net_gmv_inr,
                   ROUND(AVG(gmv), 2) AS aov_inr, ROUND(AVG(contribution_margin), 2) AS cm_per_order
            FROM orders_delivered WHERE since_launch GROUP BY day_or_night ORDER BY day_or_night DESC
        """
        return "I mapped your question to the headline Day vs. Night summary. Try keywords like *margin by city*, *refund*, *repeat*, *top stores*, *hour*, *novelty*, or write a `SELECT` query!", sql.strip(), con.execute(sql).df()

    for m in st.session_state["chat_msgs"]:
        with st.chat_message(m["role"]):
            st.markdown(m["text"])
            if m.get("sql"):
                with st.expander("SQL Query"):
                    st.code(m["sql"], language="sql")
            if m.get("df") is not None:
                st.dataframe(m["df"], width="stretch", hide_index=True)

    user_q = st.chat_input("Ask a question about Zippto Night Owl (or write a SELECT query)...")
    if user_q:
        st.session_state["chat_msgs"].append({"role": "user", "text": user_q})
        ans_text, ans_sql, ans_df = answer_nl(user_q)
        st.session_state["chat_msgs"].append({"role": "assistant", "text": ans_text, "sql": ans_sql, "df": ans_df})
        st.rerun()
