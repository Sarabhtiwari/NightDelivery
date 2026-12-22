"""
Phase 1b: Deep Profiling of Subtle Edge Cases
- Refund linkage via stripping '-R'
- Duplicates: verifying UTC+05:30 == IST and exact count before/after test removal
- Date range in IST (pre-launch vs post-launch, weeks 1-16)
- Night orders in non-night-enabled stores and pre-launch nights
- Promo codes & delivery_fee vs experiment_group
"""

from pathlib import Path
import pandas as pd
import numpy as np

RAW = Path("data/raw/extracted")


def main():
    orders = pd.read_csv(RAW / "orders.csv", keep_default_na=False, dtype=str)
    stores = pd.read_csv(RAW / "stores.csv", dtype=str)
    exp = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)

    # Parse timestamps properly to IST
    is_utc = orders["created_at"].str.endswith("Z")
    ts_utc = pd.to_datetime(orders.loc[is_utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ts_ist_app = pd.to_datetime(orders.loc[~is_utc, "created_at"])
    orders["ts_ist"] = pd.NaT
    orders.loc[is_utc, "ts_ist"] = ts_utc
    orders.loc[~is_utc, "ts_ist"] = ts_ist_app
    orders["is_utc"] = is_utc

    city_map = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    }
    orders["city_clean"] = orders["city"].str.strip().str.lower().map(city_map)
    orders["gmv_num"] = pd.to_numeric(orders["gmv"])
    orders["discount_num"] = pd.to_numeric(orders["discount"])
    orders["fee_num"] = pd.to_numeric(orders["delivery_fee"])
    orders["pm"] = pd.to_numeric(orders["promised_minutes"])
    orders["dm"] = pd.to_numeric(orders["delivered_minutes"], errors="coerce")
    orders["is_test_bool"] = orders["is_test"].str.lower() == "true"

    print("=== 1. VERIFY DUPLICATE PAIRS MATCH AFTER UTC->IST ===")
    dups = orders[orders.duplicated(subset=["order_id"], keep=False)].copy()
    print(f"Total rows in duplicate order_ids: {len(dups):,} ({dups['order_id'].nunique():,} unique order_ids)")
    # Compare key numeric & timestamp columns across pairs
    agg = dups.groupby("order_id").agg(
        ts_min=("ts_ist", "min"),
        ts_max=("ts_ist", "max"),
        gmv_nu=("gmv_num", "nunique"),
        disc_nu=("discount_num", "nunique"),
        fee_nu=("fee_num", "nunique"),
        city_nu=("city_clean", "nunique"),
        status_nu=("status", "nunique"),
        cust_nu=("customer_id", "nunique"),
        store_nu=("store_id", "nunique"),
        test_nu=("is_test_bool", "nunique"),
    )
    agg["ts_diff_sec"] = (agg["ts_max"] - agg["ts_min"]).dt.total_seconds()
    print("Differences inside duplicate order_id pairs:")
    for col in ["ts_diff_sec", "gmv_nu", "disc_nu", "fee_nu", "city_nu", "status_nu", "cust_nu", "store_nu", "test_nu"]:
        print(f"  {col:12s}: max={agg[col].max()}, count_non_match={((agg[col] > 0) if col=='ts_diff_sec' else (agg[col] > 1)).sum()}")
    print("\nBreakdown of duplicate order_ids removed (3,702):")
    dup_unique = dups.drop_duplicates(subset=["order_id"])
    print(pd.crosstab(dup_unique["status"], dup_unique["is_test_bool"], margins=True).to_string())

    print("\n=== 2. ALSO CHECK CONTENT-DUPLICATES WITH DIFFERENT order_id ===")
    dedup = orders.drop_duplicates(subset=["order_id"], keep="first").copy()
    non_ref = dedup[dedup["status"] != "REFUNDED"]
    content_dups = non_ref.duplicated(subset=["customer_id", "store_id", "ts_ist", "gmv_num"], keep=False).sum()
    print(f"Content duplicates (same cust, store, ts_ist, gmv, different order_id): {content_dups:,}")

    print("\n=== 3. REFUND LINKAGE (STRIP '-R') ===")
    dedup["base_order_id"] = dedup["order_id"].str.replace(r"-R$", "", regex=True)
    d_del = dedup[dedup["status"] == "DELIVERED"].copy()
    d_can = dedup[dedup["status"] == "CANCELLED"].copy()
    d_ref = dedup[dedup["status"] == "REFUNDED"].copy()
    print(f"Unique REFUNDED rows: {len(d_ref):,}")
    print(f"Base order_id in DELIVERED: {d_ref['base_order_id'].isin(set(d_del['order_id'])).sum():,}")
    print(f"Base order_id in CANCELLED: {d_ref['base_order_id'].isin(set(d_can['order_id'])).sum():,}")
    print(f"Base order_id in neither  : {(~d_ref['base_order_id'].isin(set(d_del['order_id']) | set(d_can['order_id']))).sum():,}")

    ref_m = d_ref.merge(d_del[["order_id", "ts_ist", "gmv_num", "discount_num", "fee_num", "store_id", "city_clean", "is_test_bool"]],
                        left_on="base_order_id", right_on="order_id", suffixes=("_ref", "_del"))
    ref_m["ratio"] = (-ref_m["gmv_num_ref"]) / ref_m["gmv_num_del"]
    ref_m["ts_diff_sec"] = (ref_m["ts_ist_ref"] - ref_m["ts_ist_del"]).dt.total_seconds()
    print(f"Matched refunds: {len(ref_m):,}")
    print(f"Refund ratio (-ref_gmv/del_gmv): min={ref_m['ratio'].min():.4f}, p50={ref_m['ratio'].median():.4f}, max={ref_m['ratio'].max():.4f}, exact_1.0={(np.isclose(ref_m['ratio'], 1.0)).sum():,}")
    print(f"Refund ts - Order ts (sec): min={ref_m['ts_diff_sec'].min()}, med={ref_m['ts_diff_sec'].median()}, max={ref_m['ts_diff_sec'].max()}")
    print(f"Refund city == order city: {(ref_m['city_clean_ref'] == ref_m['city_clean_del']).sum():,}/{len(ref_m):,}")
    print(f"Refund store == order store: {(ref_m['store_id_ref'] == ref_m['store_id_del']).sum():,}/{len(ref_m):,}")
    print(f"Refunds linked to test orders: {ref_m['is_test_bool_del'].sum():,}")

    # Check if any refund timestamp crosses day/night boundary relative to order timestamp
    ref_night = ref_m["ts_ist_ref"].dt.hour.isin([0, 1, 2, 3])
    del_night = ref_m["ts_ist_del"].dt.hour.isin([0, 1, 2, 3])
    print("Refund night vs order night:")
    print(pd.crosstab(del_night, ref_night, rownames=["order_is_night"], colnames=["refund_is_night"]).to_string())

    print("\n=== 4. DATE RANGE & HOURLY DISTRIBUTION (CLEAN DELIVERED) ===")
    clean_del = d_del[~d_del["is_test_bool"]].copy()
    clean_del["hour"] = clean_del["ts_ist"].dt.hour
    clean_del["date"] = clean_del["ts_ist"].dt.date
    launch = pd.Timestamp("2026-09-28 00:00:00")
    clean_del["since_launch"] = clean_del["ts_ist"] >= launch
    print(f"Min ts_ist: {clean_del['ts_ist'].min()}  Max ts_ist: {clean_del['ts_ist'].max()}")
    print(f"Num unique dates: {clean_del['date'].nunique()}")
    print(f"Min/Max date before launch: {clean_del.loc[~clean_del['since_launch'], 'date'].min()} .. {clean_del.loc[~clean_del['since_launch'], 'date'].max()} ({clean_del.loc[~clean_del['since_launch'], 'date'].nunique()} days)")
    print(f"Min/Max date since launch : {clean_del.loc[clean_del['since_launch'], 'date'].min()} .. {clean_del.loc[clean_del['since_launch'], 'date'].max()} ({clean_del.loc[clean_del['since_launch'], 'date'].nunique()} days)")

    print("\nHourly order counts (before launch vs since launch):")
    print(pd.crosstab(clean_del["hour"], clean_del["since_launch"], margins=True).to_string())

    print("\n=== 5. NIGHT ORDERS VS night_enabled STORES (SINCE LAUNCH) ===")
    clean_del = clean_del.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    clean_del["is_night"] = clean_del["hour"].isin([0, 1, 2, 3])
    post = clean_del[clean_del["since_launch"]]
    print("Cross-tab is_night vs night_enabled (since launch):")
    print(pd.crosstab(post["is_night"], post["night_enabled"], margins=True).to_string())
    print("\nNight orders by store_id (since launch):")
    print(post[post["is_night"]].groupby(["city_clean", "store_id", "night_enabled"]).size().to_string())

    print("\n=== 6. NIGHT STORE-NIGHTS CHECK (16 stores x 56 nights = 896) ===")
    night_stores = stores[stores["night_enabled"].str.lower() == "true"]["store_id"].tolist()
    print(f"Night-enabled stores: {len(night_stores)}")
    n_nights = post["date"].nunique()
    print(f"Days since launch: {n_nights}")
    night_post = post[post["is_night"]]
    active_store_nights = night_post[night_post["store_id"].isin(night_stores)].groupby(["store_id", "date"]).size()
    print(f"Store-nights with >=1 order (night-enabled stores): {len(active_store_nights)} / {len(night_stores)*n_nights}")
    print(f"Store-nights with 0 orders (night-enabled stores): {len(night_stores)*n_nights - len(active_store_nights)}")

    print("\n=== 7. PROMO CODES & DELIVERY FEE VS EXPERIMENT GROUP ===")
    post_exp = post.merge(exp, on="customer_id", how="left")
    print("delivery_fee by (is_night, experiment_group) since launch:")
    print(post_exp.groupby(["is_night", "experiment_group", "fee_num"]).size().to_string())
    print("\npromo_code by (is_night, since_launch):")
    clean_del["promo_filled"] = clean_del["promo_code"].replace("", "<NONE>")
    print(pd.crosstab([clean_del["since_launch"], clean_del["is_night"]], clean_del["promo_filled"], margins=True).to_string())

    # Check pre-launch night orders if any, and check UTC conversion effect
    print("\n=== 8. HOW BADLY UTC->IST BUG WOULD AFFECT NIGHT ORDER COUNT ===")
    raw_del = d_del[~d_del["is_test_bool"]].copy()
    naive_ts = pd.to_datetime(raw_del["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False))
    naive_night = (naive_ts >= launch) & naive_ts.dt.hour.isin([0, 1, 2, 3])
    fixed_night = (raw_del["ts_ist"] >= launch) & raw_del["ts_ist"].dt.hour.isin([0, 1, 2, 3])
    print(f"If UTC not fixed -> night orders since launch: {naive_night.sum():,}")
    print(f"After UTC->IST   -> night orders since launch: {fixed_night.sum():,}")
    print(f"Misclassified orders: {(naive_night != fixed_night).sum():,}  (false night: {(naive_night & ~fixed_night).sum():,}, missed night: {(~naive_night & fixed_night).sum():,})")

    print("\n=== 9. CHECK ORDER_ID GAPS OR SPECIAL CASES FOR Q10 (DUPLICATES) ===")
    # Check orders in legacy_pos that are NOT duplicates
    print("source_system distribution after deduplicating (keeping first):")
    print(dedup["source_system"].value_counts().to_string())
    print("Note: duplicate orders where BOTH app and legacy_pos exist:")
    dup_sys = dups.groupby("order_id")["source_system"].apply(lambda s: " + ".join(sorted(s.tolist()))).value_counts()
    print(dup_sys.to_string())

    print("\n=== 10. CHECK IF DISCOUNT > GMV OR UNUSUAL PROMO DISCOUNT % ===")
    p_non = clean_del[clean_del["discount_num"] > 0].copy()
    p_non["disc_pct"] = p_non["discount_num"] / p_non["gmv_num"]
    print(f"discount > gmv: {(p_non['discount_num'] > p_non['gmv_num']).sum()}")
    print(f"discount by promo_code:")
    print(p_non.groupby("promo_code")[["discount_num", "disc_pct"]].describe().round(3).to_string())


if __name__ == "__main__":
    main()
