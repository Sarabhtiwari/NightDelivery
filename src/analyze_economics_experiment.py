"""
Phase 4, 5, 6: Deep-Dive Unit Economics (M2), Experiment Readout (M4),
and Bonus Analyses (Day Halo Effect + 4-Week Night Demand Forecast).
Outputs structured JSON/CSV tables + publication-quality matplotlib PNGs
saved under outputs/ for the PDF report and README.
"""

from pathlib import Path
import json
import duckdb
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

DB = Path("outputs/zippto.duckdb")
OUT = Path("outputs")
CHARTS = OUT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

# Clean palette
NAVY = "#1E293B"
BLUE = "#2563EB"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#64748B"
LIGHT = "#E2E8F0"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "grid.color": "#E2E8F0",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def welch_ci(x: np.ndarray, y: np.ndarray, alpha=0.05):
    """Welch two-sample t-test and 95% CI for mean(x) - mean(y)."""
    mx, my = float(np.mean(x)), float(np.mean(y))
    vx, vy = float(np.var(x, ddof=1)), float(np.var(y, ddof=1))
    nx, ny = len(x), len(y)
    se = np.sqrt(vx / nx + vy / ny)
    diff = mx - my
    df = (vx / nx + vy / ny) ** 2 / ((vx / nx) ** 2 / (nx - 1) + (vy / ny) ** 2 / (ny - 1))
    tcrit = stats.t.ppf(1 - alpha / 2, df)
    tstat = diff / se if se > 0 else 0.0
    pval = 2 * stats.t.sf(abs(tstat), df)
    return {
        "treatment_mean": mx,
        "control_mean": my,
        "diff": diff,
        "rel_lift_pct": (mx / my - 1.0) * 100.0 if my != 0 else None,
        "se": float(se),
        "ci_low": float(diff - tcrit * se),
        "ci_high": float(diff + tcrit * se),
        "t_stat": float(tstat),
        "p_value": float(pval),
        "df": float(df),
    }


def prop_ci(k1, n1, k0, n0, alpha=0.05):
    """Two-proportion z-test and Wald 95% CI for p1 - p0."""
    p1, p0 = k1 / n1, k0 / n0
    p_pool = (k1 + k0) / (n1 + n0)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n0))
    se_wald = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    z = (p1 - p0) / se_pool
    pval = 2 * stats.norm.sf(abs(z))
    zcrit = stats.norm.ppf(1 - alpha / 2)
    return {
        "treatment_rate": float(p1),
        "control_rate": float(p0),
        "diff_pp": float((p1 - p0) * 100.0),
        "rel_lift_pct": float((p1 / p0 - 1.0) * 100.0) if p0 > 0 else None,
        "ci_low_pp": float((p1 - p0 - zcrit * se_wald) * 100.0),
        "ci_high_pp": float((p1 - p0 + zcrit * se_wald) * 100.0),
        "z_stat": float(z),
        "p_value": float(pval),
    }


def main():
    con = duckdb.connect(str(DB), read_only=True)
    orders = con.execute("SELECT * FROM orders_delivered").df()
    exp = con.execute("SELECT * FROM experiment_assignment").df()
    customers = con.execute("SELECT * FROM customers").df()
    stores = con.execute("SELECT * FROM stores").df()
    con.close()

    post = orders[orders["since_launch"]].copy()
    pre = orders[~orders["since_launch"]].copy()
    night_post = post[post["is_night"]].copy()
    day_post = post[~post["is_night"]].copy()

    # =========================================================================
    # M2: UNIT ECONOMICS DEEP DIVE
    # =========================================================================
    print("=== M2: UNIT ECONOMICS WATERFALL ===")
    def summarize_econ(df: pd.DataFrame) -> dict:
        n = len(df)
        gmv = df["gmv"].sum()
        disc = df["discount"].sum()
        net_goods_rev = 0.22 * (gmv - disc)
        fee = df["delivery_fee"].sum()
        net_rev = net_goods_rev + fee
        rider = df["rider_cost_per_order"].sum()
        pkg = df["packaging_cost"].sum()
        store = df["night_store_cost_alloc"].sum()
        cm = net_rev - rider - pkg - store
        cm_before_store = net_rev - rider - pkg
        return {
            "orders": int(n),
            "gmv_per_order": round(gmv / n, 2),
            "discount_per_order": round(disc / n, 2),
            "gross_margin_goods_per_order": round(net_goods_rev / n, 2),
            "delivery_fee_per_order": round(fee / n, 2),
            "net_rev_per_order": round(net_rev / n, 2),
            "rider_cost_per_order": round(rider / n, 2),
            "packaging_per_order": round(pkg / n, 2),
            "cm_before_store_per_order": round(cm_before_store / n, 2),
            "store_cost_per_order": round(store / n, 2),
            "cm_per_order": round(cm / n, 2),
            "total_cm_inr": round(cm, 2),
            "refund_gmv_per_order": round(df["refund_gmv"].sum() / n, 2),
            # Sensitivity: if refunds wipe out 22% goods margin on refunded GMV
            "cm_after_refund_margin_hit": round((cm - 0.22 * df["refund_gmv"].sum()) / n, 2),
            # Sensitivity: if refunds charged at 100% of refunded GMV (worst-case write-off)
            "cm_after_full_refund_hit": round((cm - df["refund_gmv"].sum()) / n, 2),
        }

    econ_day_night = {
        "Night": summarize_econ(night_post),
        "Day": summarize_econ(day_post),
        "All": summarize_econ(post),
    }

    # By hour band
    band_order = ["00-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late Eve"]
    econ_hour_band = []
    for hb in band_order:
        row = summarize_econ(post[post["hour_band"] == hb])
        row["hour_band"] = hb
        econ_hour_band.append(row)

    # By single hour (0..23 present)
    econ_by_hour = []
    for h in sorted(post["order_hour_ist"].unique()):
        sub = post[post["order_hour_ist"] == h]
        row = summarize_econ(sub)
        row["hour"] = int(h)
        econ_by_hour.append(row)

    # By city x Day/Night (include store-night density & breakeven!)
    econ_city = []
    for city in sorted(post["city"].unique()):
        for label, sub in [("Night", night_post[night_post["city"] == city]), ("Day", day_post[day_post["city"] == city])]:
            row = summarize_econ(sub)
            row["city"] = city
            row["day_or_night"] = label
            if label == "Night":
                n_stores = int(stores[(stores["city"] == city) & (stores["night_enabled"])].shape[0])
                orders_per_sn = len(sub) / (n_stores * 56)
                be_orders_per_sn = 2300.0 / row["cm_before_store_per_order"]
                row["night_stores"] = n_stores
                row["orders_per_store_night"] = round(orders_per_sn, 2)
                row["breakeven_orders_per_store_night"] = round(be_orders_per_sn, 2)
                row["gap_to_breakeven_orders"] = round(be_orders_per_sn - orders_per_sn, 2)
            econ_city.append(row)

    # Night by city x hour_of_night (0,1,2,3)
    night_city_hour = []
    for city in sorted(night_post["city"].unique()):
        for h in [0, 1, 2, 3]:
            sub = night_post[(night_post["city"] == city) & (night_post["order_hour_ist"] == h)]
            night_city_hour.append({
                "city": city,
                "hour": h,
                "orders": int(len(sub)),
                "orders_per_store_night": round(len(sub) / (4 * 56), 2),
                "cm_before_store_per_order": round(
                    (sub["net_revenue"] - sub["rider_cost_per_order"] - sub["packaging_cost"]).mean(), 2
                ),
            })

    # Scenario: consolidate Hyderabad & Gurugram from 4 -> 2 stores (assuming 0% demand loss vs 10% demand loss)
    consolidation_scenarios = []
    for city in sorted(night_post["city"].unique()):
        sub = night_post[night_post["city"] == city]
        n_o = len(sub)
        var_cm = float((sub["net_revenue"] - sub["rider_cost_per_order"] - sub["packaging_cost"]).sum())
        var_cm_po = var_cm / n_o
        cur_cost = 4 * 56 * 2300.0
        for keep_stores in [4, 3, 2]:
            new_cost = keep_stores * 56 * 2300.0
            for drop_pct in ([0.0] if keep_stores == 4 else [0.0, 0.10]):
                eff_o = n_o * (1 - drop_pct)
                eff_var_cm = var_cm * (1 - drop_pct)
                tot_cm = eff_var_cm - new_cost
                consolidation_scenarios.append({
                    "city": city,
                    "night_stores": keep_stores,
                    "demand_loss_pct": int(drop_pct * 100),
                    "night_orders": round(eff_o),
                    "store_cost_inr": new_cost,
                    "total_cm_inr": round(tot_cm, 2),
                    "cm_per_order": round(tot_cm / eff_o, 2),
                })

    print("Night vs Day:", json.dumps(econ_day_night, indent=2))
    print("\nCity Night Unit Economics:")
    city_night_df = pd.DataFrame([r for r in econ_city if r["day_or_night"] == "Night"])
    print(city_night_df[["city", "orders", "orders_per_store_night", "breakeven_orders_per_store_night",
                         "cm_before_store_per_order", "store_cost_per_order", "cm_per_order", "total_cm_inr"]].to_string(index=False))

    # =========================================================================
    # M4: EXPERIMENT READOUT (FREE DELIVERY vs CONTROL)
    # =========================================================================
    print("\n=== M4: EXPERIMENT READOUT ===")
    # 1. Sample Ratio Mismatch (SRM) check (expected 50/50)
    n_t = int((exp["experiment_group"] == "free_delivery").sum())
    n_c = int((exp["experiment_group"] == "control").sum())
    n_tot = n_t + n_c
    chi2_srm, p_srm = stats.chisquare([n_t, n_c], f_exp=[n_tot / 2, n_tot / 2])
    srm_result = {
        "free_delivery_users": n_t,
        "control_users": n_c,
        "total_users": n_tot,
        "treatment_share_pct": round(100.0 * n_t / n_tot, 3),
        "chi2": round(float(chi2_srm), 4),
        "p_value": round(float(p_srm), 4),
        "passed_50_50": bool(p_srm >= 0.05),
    }
    print("SRM Check:", srm_result)

    # 2. Covariate balance: City distribution & Pre-launch order history
    exp_cust = exp.merge(customers, on="customer_id", how="left")
    city_ct = pd.crosstab(exp_cust["city"], exp_cust["experiment_group"])
    chi2_city, p_city, _, _ = stats.chi2_contingency(city_ct)
    # Signup date balance (ordinal days)
    exp_cust["signup_ord"] = pd.to_datetime(exp_cust["signup_date"]).map(pd.Timestamp.toordinal)
    signup_bal = welch_ci(
        exp_cust.loc[exp_cust["experiment_group"] == "free_delivery", "signup_ord"].values,
        exp_cust.loc[exp_cust["experiment_group"] == "control", "signup_ord"].values,
    )
    # Pre-launch (W1-W8) orders & GMV per user balance
    pre_user = pre.groupby("customer_id").agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum"))
    u = exp_cust.merge(pre_user, on="customer_id", how="left").fillna({"pre_orders": 0, "pre_gmv": 0.0})
    pre_orders_bal = welch_ci(
        u.loc[u["experiment_group"] == "free_delivery", "pre_orders"].values,
        u.loc[u["experiment_group"] == "control", "pre_orders"].values,
    )
    pre_gmv_bal = welch_ci(
        u.loc[u["experiment_group"] == "free_delivery", "pre_gmv"].values,
        u.loc[u["experiment_group"] == "control", "pre_gmv"].values,
    )

    # 3. Post-launch night & overall user-level outcomes
    night_u = night_post.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_net_rev=("net_revenue", "sum"),
        night_cm=("contribution_margin", "sum"),
        night_cm_var=("contribution_margin", lambda s: 0.0),  # overwritten below
    )
    night_post = night_post.copy()
    night_post["cm_var"] = night_post["net_revenue"] - night_post["rider_cost_per_order"] - night_post["packaging_cost"]
    night_u = night_post.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_net_rev=("net_revenue", "sum"),
        night_cm_var=("cm_var", "sum"),
        night_cm_full=("contribution_margin", "sum"),
        night_refund_gmv=("refund_gmv", "sum"),
    )
    day_u = day_post.groupby("customer_id").agg(
        day_orders=("order_id", "count"),
        day_gmv=("gmv", "sum"),
        day_cm=("contribution_margin", "sum"),
    )
    u = u.merge(night_u, on="customer_id", how="left").merge(day_u, on="customer_id", how="left")
    fill_cols = ["night_orders", "night_gmv", "night_net_rev", "night_cm_var", "night_cm_full", "night_refund_gmv",
                 "day_orders", "day_gmv", "day_cm"]
    u[fill_cols] = u[fill_cols].fillna(0.0)
    u["night_converted"] = (u["night_orders"] >= 1).astype(int)
    u["night_repeat"] = (u["night_orders"] >= 2).astype(int)
    u["total_post_orders"] = u["night_orders"] + u["day_orders"]
    u["total_post_cm"] = u["night_cm_full"] + u["day_cm"]

    t_u = u[u["experiment_group"] == "free_delivery"]
    c_u = u[u["experiment_group"] == "control"]

    # Order-level AOV, margin per night order
    t_no = night_post[night_post["experiment_group"] == "free_delivery"]
    c_no = night_post[night_post["experiment_group"] == "control"]

    exp_metrics = {
        "night_conversion": prop_ci(int(t_u["night_converted"].sum()), len(t_u), int(c_u["night_converted"].sum()), len(c_u)),
        "night_repeat_among_all_assigned": prop_ci(int(t_u["night_repeat"].sum()), len(t_u), int(c_u["night_repeat"].sum()), len(c_u)),
        "night_repeat_among_night_buyers": prop_ci(
            int(t_u.loc[t_u["night_converted"] == 1, "night_repeat"].sum()), int(t_u["night_converted"].sum()),
            int(c_u.loc[c_u["night_converted"] == 1, "night_repeat"].sum()), int(c_u["night_converted"].sum()),
        ),
        "night_orders_per_user": welch_ci(t_u["night_orders"].values, c_u["night_orders"].values),
        "night_orders_per_buyer": welch_ci(
            t_u.loc[t_u["night_converted"] == 1, "night_orders"].values,
            c_u.loc[c_u["night_converted"] == 1, "night_orders"].values,
        ),
        "night_aov_per_order": welch_ci(t_no["gmv"].values, c_no["gmv"].values),
        "night_cm_var_per_order": welch_ci(t_no["cm_var"].values, c_no["cm_var"].values),
        "night_cm_full_per_order": welch_ci(t_no["contribution_margin"].values, c_no["contribution_margin"].values),
        "night_gmv_per_user": welch_ci(t_u["night_gmv"].values, c_u["night_gmv"].values),
        "night_cm_var_per_user": welch_ci(t_u["night_cm_var"].values, c_u["night_cm_var"].values),
        "day_orders_per_user": welch_ci(t_u["day_orders"].values, c_u["day_orders"].values),
        "total_cm_per_user": welch_ci(t_u["total_post_cm"].values, c_u["total_post_cm"].values),
    }

    # IMPORTANT: Did free delivery make incremental margin?
    # Incremental variable margin per assigned user = treatment - control!
    inc_var_cm_per_user = exp_metrics["night_cm_var_per_user"]["diff"]
    total_inc_var_cm = inc_var_cm_per_user * n_t
    print("\nKey Experiment Results:")
    for k, v in exp_metrics.items():
        if "treatment_rate" in v:
            print(f"  {k:32s}: T={v['treatment_rate']*100:.2f}% vs C={v['control_rate']*100:.2f}% | diff={v['diff_pp']:+.2f} pp [{v['ci_low_pp']:+.2f}, {v['ci_high_pp']:+.2f}] | lift={v['rel_lift_pct']:+.2f}% | p={v['p_value']:.4g}")
        else:
            print(f"  {k:32s}: T={v['treatment_mean']:.4f} vs C={v['control_mean']:.4f} | diff={v['diff']:+.4f} [{v['ci_low']:+.4f}, {v['ci_high']:+.4f}] | lift={v['rel_lift_pct']:+.2f}% | p={v['p_value']:.4g}")
    print(f"\n  TOTAL incremental variable CM from free delivery (W9-W16): INR {total_inc_var_cm:,.2f}")

    # 4. Week-by-week novelty effect (W9..W16)
    weekly_exp = []
    for w in sorted(night_post["week_num"].unique()):
        sub_w = night_post[night_post["week_num"] == w]
        t_cnt = sub_w[sub_w["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(t_u["customer_id"], fill_value=0)
        c_cnt = sub_w[sub_w["experiment_group"] == "control"].groupby("customer_id").size().reindex(c_u["customer_id"], fill_value=0)
        res = welch_ci(t_cnt.values, c_cnt.values)
        t_conv = (t_cnt >= 1).mean()
        c_conv = (c_cnt >= 1).mean()
        t_aov = sub_w.loc[sub_w["experiment_group"] == "free_delivery", "gmv"].mean()
        c_aov = sub_w.loc[sub_w["experiment_group"] == "control", "gmv"].mean()
        # Relative CI on lift
        rel_ci_low = (res["ci_low"] / res["control_mean"]) * 100.0
        rel_ci_high = (res["ci_high"] / res["control_mean"]) * 100.0
        weekly_exp.append({
            "week_num": int(w),
            "launch_week": int(w - 8),
            "t_orders": int(t_cnt.sum()),
            "c_orders": int(c_cnt.sum()),
            "t_opu": round(res["treatment_mean"], 4),
            "c_opu": round(res["control_mean"], 4),
            "lift_pct": round(res["rel_lift_pct"], 2),
            "lift_ci_low_pct": round(rel_ci_low, 2),
            "lift_ci_high_pct": round(rel_ci_high, 2),
            "p_value": round(res["p_value"], 5),
            "t_conv_pct": round(t_conv * 100, 2),
            "c_conv_pct": round(c_conv * 100, 2),
            "t_aov": round(float(t_aov), 2),
            "c_aov": round(float(c_aov), 2),
        })
    weekly_df = pd.DataFrame(weekly_exp)
    print("\nWeek-by-Week Experiment Lift (Novelty Effect Check):")
    print(weekly_df[["launch_week", "t_orders", "c_orders", "t_opu", "c_opu", "lift_pct", "lift_ci_low_pct", "lift_ci_high_pct", "p_value"]].to_string(index=False))

    # Linear trend test on weekly lift %
    slope, intercept, r_val, p_trend, std_err = stats.linregress(weekly_df["launch_week"], weekly_df["lift_pct"])
    novelty_trend = {
        "slope_pp_per_week": round(float(slope), 3),
        "intercept": round(float(intercept), 3),
        "r_squared": round(float(r_val ** 2), 3),
        "p_value": round(float(p_trend), 4),
        "first_4w_avg_lift_pct": round(float(weekly_df.loc[weekly_df["launch_week"] <= 4, "lift_pct"].mean()), 2),
        "last_4w_avg_lift_pct": round(float(weekly_df.loc[weekly_df["launch_week"] >= 5, "lift_pct"].mean()), 2),
    }
    print("Novelty trend:", novelty_trend)

    # Experiment by city (heterogeneous effects!)
    city_exp = []
    for city in sorted(customers["city"].unique()):
        tu_c = t_u[t_u["city"] == city]
        cu_c = c_u[c_u["city"] == city]
        r_opu = welch_ci(tu_c["night_orders"].values, cu_c["night_orders"].values)
        r_cm = welch_ci(tu_c["night_cm_var"].values, cu_c["night_cm_var"].values)
        city_exp.append({
            "city": city,
            "t_users": int(len(tu_c)),
            "c_users": int(len(cu_c)),
            "t_opu": round(r_opu["treatment_mean"], 4),
            "c_opu": round(r_opu["control_mean"], 4),
            "lift_pct": round(r_opu["rel_lift_pct"], 2),
            "p_value": round(r_opu["p_value"], 5),
            "inc_var_cm_per_user": round(r_cm["diff"], 2),
        })

    # =========================================================================
    # BONUS 1: DAY HALO EFFECT (Do night users order more during the day?)
    # =========================================================================
    print("\n=== BONUS 1: DAY HALO EFFECT (Difference-in-Differences!) ===")
    # Compare night users vs day-only users BEFORE (W1-W8) vs AFTER (W9-W16) launch!
    pre_day_u = pre.groupby("customer_id").agg(pre_day_orders=("order_id", "count"), pre_day_gmv=("gmv", "sum"))
    halo_u = u[["customer_id", "city", "experiment_group", "night_converted", "night_orders", "day_orders", "day_gmv"]].merge(
        pre_day_u, on="customer_id", how="left"
    ).fillna({"pre_day_orders": 0, "pre_day_gmv": 0.0})
    halo_u["delta_day_orders"] = halo_u["day_orders"] - halo_u["pre_day_orders"]
    halo_u["delta_day_gmv"] = halo_u["day_gmv"] - halo_u["pre_day_gmv"]

    nu = halo_u[halo_u["night_converted"] == 1]
    du = halo_u[halo_u["night_converted"] == 0]
    halo_did_orders = welch_ci(nu["delta_day_orders"].values, du["delta_day_orders"].values)
    halo_did_gmv = welch_ci(nu["delta_day_gmv"].values, du["delta_day_gmv"].values)
    halo_cross_section = welch_ci(nu["day_orders"].values, du["day_orders"].values)
    halo_pre_diff = welch_ci(nu["pre_day_orders"].values, du["pre_day_orders"].values)

    halo_summary = {
        "night_users_count": int(len(nu)),
        "non_night_users_count": int(len(du)),
        "cross_sectional_post_day_orders": halo_cross_section,
        "pre_launch_day_orders_diff": halo_pre_diff,
        "did_delta_day_orders": halo_did_orders,
        "did_delta_day_gmv": halo_did_gmv,
        "night_users_pre_day_mean": round(float(nu["pre_day_orders"].mean()), 3),
        "night_users_post_day_mean": round(float(nu["day_orders"].mean()), 3),
        "non_night_pre_day_mean": round(float(du["pre_day_orders"].mean()), 3),
        "non_night_post_day_mean": round(float(du["day_orders"].mean()), 3),
    }
    print(f"  Night users day orders    : pre={halo_summary['night_users_pre_day_mean']:.3f} -> post={halo_summary['night_users_post_day_mean']:.3f}")
    print(f"  Non-night users day orders: pre={halo_summary['non_night_pre_day_mean']:.3f} -> post={halo_summary['non_night_post_day_mean']:.3f}")
    print(f"  Naive post diff: {halo_cross_section['diff']:+.3f} (p={halo_cross_section['p_value']:.4g})")
    print(f"  Pre-existing diff: {halo_pre_diff['diff']:+.3f} (p={halo_pre_diff['p_value']:.4g})")
    print(f"  DiD true change: {halo_did_orders['diff']:+.3f} orders/user (p={halo_did_orders['p_value']:.4g})")

    # Also check: within night users, does more night orders correlate with higher pre-launch day orders? (selection bias!)
    # Check experiment arm (exogenous!) effect on day orders:
    print(f"  Exogenous A/B test effect on day orders/user: diff={exp_metrics['day_orders_per_user']['diff']:+.4f} (p={exp_metrics['day_orders_per_user']['p_value']:.4g})")

    # =========================================================================
    # BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (Holt / Exponential Smoothing + DOW)
    # =========================================================================
    print("\n=== BONUS 2: 4-WEEK NIGHT DEMAND FORECAST ===")
    daily_night = night_post.groupby("order_date_ist").size().rename("orders").reset_index()
    daily_night["date"] = pd.to_datetime(daily_night["order_date_ist"])
    daily_night = daily_night.sort_values("date").reset_index(drop=True)
    daily_night["dow"] = daily_night["date"].dt.dayofweek

    # Decompose: linear trend + day-of-week seasonal factors (honest, transparent, zero overfitting on 56 days!)
    t = np.arange(len(daily_night))
    X_dow = pd.get_dummies(daily_night["dow"], drop_first=True, dtype=float)
    X = pd.concat([pd.Series(1.0, index=daily_night.index, name="intercept"), pd.Series(t, index=daily_night.index, name="t"), X_dow], axis=1)
    y = daily_night["orders"].values
    beta, _, _, _ = np.linalg.lstsq(X.values, y, rcond=None)
    fitted = X.values @ beta
    resid = y - fitted
    resid_sd = float(np.std(resid, ddof=X.shape[1]))

    # Forecast next 28 days (Nov 23 - Dec 20, 2026)
    last_date = daily_night["date"].max()
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=28, freq="D")
    t_fut = np.arange(len(daily_night), len(daily_night) + 28)
    dow_fut = future_dates.dayofweek
    X_fut = np.zeros((28, X.shape[1]))
    X_fut[:, 0] = 1.0
    X_fut[:, 1] = t_fut
    for idx, d in enumerate(dow_fut):
        if d > 0:
            X_fut[idx, 1 + d] = 1.0
    yhat_fut = X_fut @ beta
    # Prediction interval widens modestly with horizon
    h_mult = np.sqrt(1 + (t_fut - t.mean()) ** 2 / np.sum((t - t.mean()) ** 2) + 1 / len(daily_night))
    fc_df = pd.DataFrame({
        "date": future_dates.strftime("%Y-%m-%d"),
        "forecast_orders": np.round(yhat_fut, 1),
        "lower_95": np.round(np.maximum(0, yhat_fut - 1.96 * resid_sd * h_mult), 1),
        "upper_95": np.round(yhat_fut + 1.96 * resid_sd * h_mult, 1),
        "week_label": ["Forecast W" + str(17 + i // 7) for i in range(28)],
    })
    weekly_fc = fc_df.groupby("week_label", sort=False).agg(
        forecast_orders=("forecast_orders", "sum"),
        lower_95=("lower_95", "sum"),
        upper_95=("upper_95", "sum"),
    ).reset_index()
    weekly_fc["orders_per_store_night_avg"] = (weekly_fc["forecast_orders"] / (16 * 7)).round(2)
    print(f"  Daily trend slope: {beta[1]:+.2f} orders/day ({beta[1]*7:+.1f} orders/week) | Residual SD: {resid_sd:.1f}")
    print(weekly_fc.to_string(index=False))

    # Weekly actuals for night (W9-W16)
    weekly_actual_night = night_post.groupby("week_num").size().reset_index(name="actual_orders")
    weekly_actual_night["week_label"] = "W" + weekly_actual_night["week_num"].astype(str)
    weekly_actual_night["orders_per_store_night_avg"] = (weekly_actual_night["actual_orders"] / (16 * 7)).round(2)

    # Save all structured outputs
    analysis_out = {
        "m2_unit_economics": {
            "day_vs_night": econ_day_night,
            "by_hour_band": econ_hour_band,
            "by_hour": econ_by_hour,
            "by_city_day_night": econ_city,
            "night_city_hour": night_city_hour,
            "consolidation_scenarios": consolidation_scenarios,
        },
        "m4_experiment": {
            "srm": srm_result,
            "balance": {
                "city_chi2": round(float(chi2_city), 4),
                "city_p_value": round(float(p_city), 4),
                "signup_date": signup_bal,
                "pre_launch_orders_per_user": pre_orders_bal,
                "pre_launch_gmv_per_user": pre_gmv_bal,
            },
            "metrics": exp_metrics,
            "total_incremental_var_cm_inr": round(float(total_inc_var_cm), 2),
            "weekly_novelty": weekly_exp,
            "novelty_trend": novelty_trend,
            "by_city": city_exp,
        },
        "bonus_halo": halo_summary,
        "bonus_forecast": {
            "model": "OLS Linear Trend + Day-of-Week Seasonality (56 daily obs)",
            "daily_trend_slope": round(float(beta[1]), 3),
            "weekly_trend_slope": round(float(beta[1] * 7), 2),
            "residual_sd": round(resid_sd, 2),
            "r_squared": round(float(1 - np.sum(resid**2) / np.sum((y - y.mean())**2)), 3),
            "weekly_actuals": weekly_actual_night.to_dict(orient="records"),
            "weekly_forecast": weekly_fc.to_dict(orient="records"),
        },
    }
    (OUT / "analysis_results.json").write_text(json.dumps(analysis_out, indent=2), encoding="utf-8")
    daily_night[["date", "orders"]].assign(date=lambda d: d["date"].dt.strftime("%Y-%m-%d"), fitted=np.round(fitted, 1)).to_csv(OUT / "night_daily_actuals.csv", index=False)
    fc_df.to_csv(OUT / "night_daily_forecast.csv", index=False)

    # =========================================================================
    # GENERATE CLEAN CHARTS FOR PDF REPORT & README
    # =========================================================================
    # Chart 1: Night Order Unit Economics Waterfall
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    ne = econ_day_night["Night"]
    steps = ["22% Margin on\n(GMV−Disc)", "Delivery\nFee", "Net\nRevenue", "Rider\nCost", "Packaging\nCost", "Store Fixed\nCost", "Contribution\nMargin"]
    vals = [ne["gross_margin_goods_per_order"], ne["delivery_fee_per_order"], ne["net_rev_per_order"],
            -ne["rider_cost_per_order"], -ne["packaging_per_order"], -ne["store_cost_per_order"], ne["cm_per_order"]]
    bottoms = [0, ne["gross_margin_goods_per_order"], 0,
               ne["net_rev_per_order"] - ne["rider_cost_per_order"],
               ne["net_rev_per_order"] - ne["rider_cost_per_order"] - ne["packaging_per_order"],
               ne["cm_per_order"], 0]
    heights = [abs(v) for v in vals]
    colors = [TEAL, TEAL, BLUE, RED, RED, RED, RED if ne["cm_per_order"] < 0 else TEAL]
    bars = ax.bar(steps, heights, bottom=[b if v >= 0 else b for b, v in zip(bottoms, vals)], color=colors, width=0.6, edgecolor="white")
    # Adjust negative final bar so it hangs down from 0
    bars[-1].set_y(ne["cm_per_order"])
    bars[-1].set_height(abs(ne["cm_per_order"]))
    ax.axhline(0, color=NAVY, linewidth=1)
    for i, (b, v) in enumerate(zip(bars, vals)):
        if i == 0:
            y_pos, lbl, col = v + 3, f"₹{v:.1f}", NAVY
        elif i == 1:
            y_pos, lbl, col = ne["net_rev_per_order"] + 3, f"+₹{v:.1f}", NAVY
        elif i == 2:
            y_pos, lbl, col = v + 3, f"₹{v:.1f}", NAVY
        elif i in (3, 4):
            y_pos, lbl, col = b.get_y() - 7.5, f"−₹{abs(v):.1f}", NAVY
        elif i == 5:
            y_pos, lbl, col = b.get_y() - 7.5, f"−₹{abs(v):.1f}", NAVY
        else:
            y_pos, lbl, col = ne["cm_per_order"] - 7.5, f"−₹{abs(v):.2f}" if v < 0 else f"₹{v:.2f}", NAVY
        ax.text(i, y_pos, lbl, ha="center", fontsize=8.5, fontweight="bold", color=col)
    ax.set_title("Night Order Unit Economics Waterfall (INR per Order, Since Launch)", fontsize=12, fontweight="bold", color=NAVY, pad=12)
    ax.set_ylabel("INR per Night Order", color=SLATE)
    ax.set_ylim(-36, 136)
    ax.grid(axis="y", alpha=0.6)
    fig.tight_layout()
    fig.savefig(CHARTS / "night_waterfall.png", dpi=180)
    plt.close(fig)

    # Chart 2: Contribution Margin per Night Order by City vs Breakeven Density
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.0))
    cn = city_night_df.sort_values("cm_per_order")
    bar_cols = [RED if v < -20 else AMBER for v in cn["cm_per_order"]]
    ax1.barh(cn["city"], cn["cm_per_order"], color=bar_cols, height=0.55)
    ax1.axvline(0, color=NAVY, linewidth=1)
    for i, v in enumerate(cn["cm_per_order"]):
        if v < -18:
            ax1.text(v + 1.8, i, f"−₹{abs(v):.2f}", va="center", ha="left", fontsize=9, fontweight="bold", color="white")
        else:
            ax1.text(v - 1.5, i, f"−₹{abs(v):.2f}", va="center", ha="right", fontsize=9, fontweight="bold", color=NAVY)
    ax1.set_title("Night Margin per Order by City", fontsize=11, fontweight="bold", color=NAVY)
    ax1.set_xlabel("Contribution Margin (INR / order)", color=SLATE)
    ax1.set_xlim(-62, 6)
    ax1.grid(axis="x", alpha=0.6)

    ax2.barh(cn["city"], cn["orders_per_store_night"], color=BLUE, height=0.55, label="Actual orders/store-night")
    avg_be = cn["breakeven_orders_per_store_night"].mean()
    ax2.axvline(avg_be, color=RED, linestyle="--", linewidth=1.6, label=f"Breakeven (~{avg_be:.1f})")
    for i, v in enumerate(cn["orders_per_store_night"]):
        ax2.text(v + 0.8, i, f"{v:.1f}", va="center", fontsize=9, fontweight="bold", color=NAVY)
    ax2.set_title("Night Order Density vs. Breakeven", fontsize=11, fontweight="bold", color=NAVY)
    ax2.set_xlabel("Orders per Night-Enabled Store per Night", color=SLATE)
    ax2.set_xlim(0, 58)
    ax2.legend(frameon=True, facecolor="white", edgecolor="#E2E8F0", fontsize=7.8, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)
    ax2.grid(axis="x", alpha=0.6)
    fig.tight_layout()
    fig.savefig(CHARTS / "city_night_economics.png", dpi=180)
    plt.close(fig)

    # Chart 3: Weekly Experiment Lift & Novelty Effect
    fig, ax = plt.subplots(figsize=(8.2, 4.1))
    x_w = weekly_df["launch_week"].values
    y_l = weekly_df["lift_pct"].values
    err_lo = y_l - weekly_df["lift_ci_low_pct"].values
    err_hi = weekly_df["lift_ci_high_pct"].values - y_l
    ax.errorbar(x_w, y_l, yerr=[err_lo, err_hi], fmt="o-", color=BLUE, ecolor="#93C5FD",
                elinewidth=2.5, capsize=4, markersize=7, label="Weekly lift % (95% CI)")
    ax.plot(x_w, intercept + slope * x_w, linestyle="--", color=AMBER, linewidth=1.6,
            label=f"Trend ({slope:+.2f} pp/wk, p={p_trend:.3f})")
    ax.axhline(0, color=NAVY, linewidth=0.9, linestyle=":")
    ax.axhline(14.85, color=TEAL, linewidth=1.2, linestyle="-.", label="Overall lift (+14.85%)")
    ax.set_xticks(x_w)
    ax.set_xticklabels([f"W{int(w)+8}\n(L{int(w)})" for w in x_w])
    ax.set_title("Free-Delivery Experiment: Weekly Lift in Night Orders/User (Novelty Check)", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax.set_ylabel("Lift vs. Control (%)", color=SLATE)
    ax.set_xlabel("Calendar Week (Launch Week)", color=SLATE)
    ax.legend(frameon=False, fontsize=8.5, loc="best")
    ax.grid(axis="y", alpha=0.6)
    fig.tight_layout()
    fig.savefig(CHARTS / "experiment_novelty.png", dpi=180)
    plt.close(fig)

    # Chart 4: 4-Week Night Demand Forecast
    fig, ax = plt.subplots(figsize=(8.6, 4.1))
    ax.plot(daily_night["date"], daily_night["orders"], color=NAVY, linewidth=1.4, label="Actual daily night orders (W9–W16)")
    ax.plot(future_dates, yhat_fut, color=BLUE, linewidth=2.0, linestyle="--", label="4-week forecast (Trend + DOW)")
    ax.fill_between(future_dates, fc_df["lower_95"], fc_df["upper_95"], color=BLUE, alpha=0.16, label="95% prediction interval")
    ax.axvline(last_date, color=SLATE, linestyle=":", linewidth=1.2)
    ax.set_title("Daily Night Orders: Actual (8 Weeks) & 4-Week Forecast", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax.set_ylabel("Night Orders per Day (00–04 IST)", color=SLATE)
    ax.legend(frameon=True, facecolor="white", edgecolor="#E2E8F0", fontsize=8.5, loc="upper right")
    ax.grid(axis="y", alpha=0.6)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(CHARTS / "night_forecast.png", dpi=180)
    plt.close(fig)

    print(f"\nSaved outputs/analysis_results.json and 4 charts in {CHARTS}/")


if __name__ == "__main__":
    main()
