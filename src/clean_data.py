"""
Phase 2: Reproducible Data Cleaning & SQL Database Build (M1)
Reads raw extracted CSVs/JSON, fixes every data quality issue, logs exact
before/after counts to outputs/data_quality_audit.json, and saves:
  - data/clean/orders_delivered.csv.gz   (or .parquet if pyarrow available)
  - data/clean/refunds_clean.csv.gz      (linked to delivered orders via base_order_id)
  - data/clean/orders_cancelled.csv.gz
  - data/clean/stores.csv, customers.csv, riders.csv, experiment_assignment.csv,
    cost_rider_by_hour.csv, cost_sheet.json
  - outputs/zippto.duckdb (if duckdb installed)
  - outputs/zippto.sqlite (always, zero external dependency)
"""

from pathlib import Path
import json
import sqlite3
import pandas as pd
import numpy as np

RAW = Path("data/raw/extracted")
CLEAN = Path("data/clean")
OUT = Path("outputs")
CLEAN.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
DATASET_START = pd.Timestamp("2026-08-03 00:00:00")


def main():
    # Load raw tables
    raw_orders = pd.read_csv(RAW / "orders.csv", keep_default_na=False, dtype=str)
    customers = pd.read_csv(RAW / "customers.csv", dtype=str)
    stores = pd.read_csv(RAW / "stores.csv", dtype=str)
    stores["night_enabled"] = stores["night_enabled"].str.lower() == "true"
    riders = pd.read_csv(RAW / "riders.csv", dtype=str)
    exp = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)
    rider_cost = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text())

    audit = {"raw_rows": int(len(raw_orders)), "issues": []}

    # --- Issue 1: Raw UTC timestamps (source_system == legacy_pos, trailing 'Z') ---
    is_utc = raw_orders["created_at"].str.endswith("Z")
    n_utc_raw = int(is_utc.sum())
    df = raw_orders.copy()
    df["is_utc_raw"] = is_utc

    ts_utc = pd.to_datetime(df.loc[is_utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ts_app = pd.to_datetime(df.loc[~is_utc, "created_at"])
    df["created_at_ist"] = pd.NaT
    df.loc[is_utc, "created_at_ist"] = ts_utc
    df.loc[~is_utc, "created_at_ist"] = ts_app

    # --- Issue 2: Inconsistent city spellings / casing / trailing whitespace ---
    raw_city_variants = int(df["city"].nunique())
    df["city_raw"] = df["city"]
    city_key = df["city"].str.strip().str.lower()
    unmapped = set(city_key.unique()) - set(CITY_MAP.keys())
    assert not unmapped, f"Unmapped city spellings: {unmapped}"
    df["city"] = city_key.map(CITY_MAP)
    n_city_fixed = int((df["city_raw"] != df["city"]).sum())

    # Convert numeric & boolean columns
    df["gmv"] = pd.to_numeric(df["gmv"])
    df["discount"] = pd.to_numeric(df["discount"])
    df["delivery_fee"] = pd.to_numeric(df["delivery_fee"])
    df["promised_minutes"] = pd.to_numeric(df["promised_minutes"]).astype(int)
    df["delivered_minutes"] = pd.to_numeric(df["delivered_minutes"], errors="coerce")
    df["is_test"] = df["is_test"].str.lower() == "true"
    df["promo_code"] = df["promo_code"].replace("", np.nan)

    # Check UTC boundary misclassification impact on non-test delivered (computed before/after info)
    audit["issues"].append({
        "id": "UTC_IST_MIXED",
        "name": "Mixed UTC and IST timestamps",
        "raw_rows_affected": n_utc_raw,
        "exact_rule": "source_system='legacy_pos' timestamps end with 'Z' (UTC); convert +05:30 to Asia/Kolkata (IST).",
        "before": f"{n_utc_raw:,} rows in UTC across {raw_orders['source_system'].nunique()} systems",
        "after": "0 rows in UTC; 100% standardized to Asia/Kolkata (IST)",
    })
    audit["issues"].append({
        "id": "CITY_SPELLINGS",
        "name": "Inconsistent city spellings, casing, and trailing spaces",
        "raw_rows_affected": n_city_fixed,
        "exact_rule": "Strip whitespace, lowercase, map Bombay->Mumbai, Bangalore/BLR->Bengaluru, Gurgaon->Gurugram, Hyd->Hyderabad.",
        "before": f"{raw_city_variants} distinct city strings ({n_city_fixed:,} non-canonical rows)",
        "after": f"{df['city'].nunique()} canonical cities: {sorted(df['city'].unique().tolist())}",
    })

    # --- Issue 3: Duplicate rows (exact AND cross-system UTC/IST + city spelling variants) ---
    n_exact_dups = int(raw_orders.duplicated(keep="first").sum())
    # Sort deterministically: prefer 'app' over 'legacy_pos', then canonical raw city match
    df["_src_rank"] = np.where(df["source_system"] == "app", 0, 1)
    df["_city_rank"] = np.where(df["city_raw"] == df["city"], 0, 1)
    df = df.sort_values(["order_id", "_src_rank", "_city_rank"]).reset_index(drop=True)
    n_before_dedup = len(df)
    dup_mask = df.duplicated(subset=["order_id"], keep="first")
    removed_dups = df[dup_mask]
    dup_breakdown = removed_dups.groupby(["status", "is_test"]).size().to_dict()
    df = df[~dup_mask].drop(columns=["_src_rank", "_city_rank"]).reset_index(drop=True)
    n_dups_removed = int(n_before_dedup - len(df))

    audit["issues"].append({
        "id": "DUPLICATES",
        "name": "Duplicate order rows (exact + cross-system)",
        "raw_rows_affected": n_dups_removed,
        "exact_rule": "Deduplicate on order_id after UTC->IST conversion and city normalization (preferring source_system='app').",
        "before": f"{n_before_dedup:,} rows ({n_exact_dups:,} exact duplicates; {n_dups_removed - n_exact_dups:,} cross-system/variant duplicates)",
        "after": f"{len(df):,} unique order_id rows (0 duplicates)",
        "breakdown_removed": {f"{k[0]}|test={k[1]}": int(v) for k, v in dup_breakdown.items()},
    })

    # --- Issue 4: QA / internal test orders ---
    n_test_raw = int((raw_orders["is_test"].str.lower() == "true").sum())
    n_test_after_dedup = int(df["is_test"].sum())
    test_status = df[df["is_test"]]["status"].value_counts().to_dict()
    df = df[~df["is_test"]].reset_index(drop=True)

    audit["issues"].append({
        "id": "TEST_ORDERS",
        "name": "Internal QA test orders",
        "raw_rows_affected": n_test_raw,
        "exact_rule": "Exclude rows where is_test=True (all belong to customer_id='C_TEST_QA').",
        "before": f"{n_test_raw:,} raw test rows ({n_test_after_dedup:,} after deduplication)",
        "after": "0 test rows",
        "breakdown_removed_after_dedup": {str(k): int(v) for k, v in test_status.items()},
    })

    # --- Issue 5: Separate refunds (negative GMV rows, suffix '-R') & cancelled orders ---
    df["base_order_id"] = df["order_id"].str.replace(r"-R$", "", regex=True)

    refunds = df[df["status"] == "REFUNDED"].copy()
    cancelled = df[df["status"] == "CANCELLED"].copy()
    delivered = df[df["status"] == "DELIVERED"].copy()

    # Sanity checks
    assert len(refunds) == refunds["base_order_id"].nunique(), "Multiple refund rows per order!"
    assert refunds["base_order_id"].isin(set(delivered["order_id"])).all(), "Unmatched refund rows!"
    assert (refunds["gmv"] < 0).all(), "Expected all REFUNDED rows to have negative GMV!"
    assert (delivered["gmv"] > 0).all(), "Expected all DELIVERED rows to have positive GMV!"
    assert delivered["delivered_minutes"].notna().all(), "Missing delivered_minutes in DELIVERED!"

    # Check how many refund rows would switch day/night if their own timestamp (+6h) were used
    del_ts_map = delivered.set_index("order_id")["created_at_ist"]
    refunds["order_created_at_ist"] = refunds["base_order_id"].map(del_ts_map)
    refunds["refund_gmv_abs"] = -refunds["gmv"]
    refund_own_night = refunds["created_at_ist"].dt.hour.isin([0, 1, 2, 3])
    refund_order_night = refunds["order_created_at_ist"].dt.hour.isin([0, 1, 2, 3])
    n_ref_ts_shift = int((refund_own_night != refund_order_night).sum())

    # Enrich delivered orders with refund, time features, night flag, launch flag, store, experiment, cost
    ref_lookup = refunds[["base_order_id", "refund_gmv_abs", "created_at_ist"]].rename(
        columns={"base_order_id": "order_id", "refund_gmv_abs": "refund_gmv", "created_at_ist": "refund_at_ist"}
    )
    delivered = delivered.merge(ref_lookup, on="order_id", how="left")
    delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)
    delivered["is_refunded"] = delivered["refund_gmv"] > 0

    delivered["order_date_ist"] = delivered["created_at_ist"].dt.strftime("%Y-%m-%d")
    delivered["order_hour_ist"] = delivered["created_at_ist"].dt.hour.astype(int)
    delivered["week_num"] = (((delivered["created_at_ist"] - DATASET_START).dt.days) // 7 + 1).astype(int)
    delivered["since_launch"] = delivered["created_at_ist"] >= LAUNCH_IST
    delivered["is_night"] = delivered["order_hour_ist"].isin([0, 1, 2, 3])
    delivered["day_or_night"] = np.where(delivered["is_night"], "Night", "Day")
    delivered["is_on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Hour bands for M2 unit economics & M5 dashboard
    def assign_hour_band(h: int) -> str:
        if 0 <= h <= 3:
            return "00-04 Night"
        elif 6 <= h <= 11:
            return "06-12 Morning"
        elif 12 <= h <= 16:
            return "12-17 Afternoon"
        elif 17 <= h <= 21:
            return "17-22 Evening"
        else:
            return "22-24 Late Eve"

    delivered["hour_band"] = delivered["order_hour_ist"].map(assign_hour_band)

    # Join store night_enabled, experiment_group, rider cost
    delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    delivered = delivered.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
    delivered = delivered.merge(
        rider_cost.rename(columns={"hour": "order_hour_ist"}), on="order_hour_ist", how="left"
    )
    assert delivered["experiment_group"].notna().all()
    assert delivered["rider_cost_per_order"].notna().all()

    # Check UTC boundary impact on delivered orders since launch
    raw_non_test_del = raw_orders[(raw_orders["status"] == "DELIVERED") & (raw_orders["is_test"].str.lower() != "true")].copy()
    raw_non_test_del = raw_non_test_del.drop_duplicates(subset=["order_id"], keep="first")
    naive_ts = pd.to_datetime(raw_non_test_del["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False))
    is_utc_d = raw_non_test_del["created_at"].str.endswith("Z")
    fixed_ts = pd.Series(pd.NaT, index=raw_non_test_del.index, dtype="datetime64[ns]")
    fixed_ts.loc[is_utc_d] = pd.to_datetime(raw_non_test_del.loc[is_utc_d, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    fixed_ts.loc[~is_utc_d] = pd.to_datetime(raw_non_test_del.loc[~is_utc_d, "created_at"])
    naive_night = (naive_ts >= LAUNCH_IST) & naive_ts.dt.hour.isin([0, 1, 2, 3])
    fixed_night = (fixed_ts >= LAUNCH_IST) & fixed_ts.dt.hour.isin([0, 1, 2, 3])
    audit["utc_night_impact"] = {
        "naive_night_orders_since_launch": int(naive_night.sum()),
        "fixed_night_orders_since_launch": int(fixed_night.sum()),
        "total_misclassified": int((naive_night != fixed_night).sum()),
        "false_night_orders": int((naive_night & ~fixed_night).sum()),
        "missed_night_orders": int((~naive_night & fixed_night).sum()),
    }

    # Unit economics per order (store cost allocated per night-enabled store-night, incl. 0-order nights!)
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_night_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    delivered["net_revenue"] = gm_rate * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    delivered["packaging_cost"] = pkg_cost
    # Store-night order count for night orders since launch
    night_sn_counts = (
        delivered[delivered["is_night"] & delivered["since_launch"] & delivered["night_enabled"]]
        .groupby(["store_id", "order_date_ist"])["order_id"]
        .transform("count")
    )
    delivered["night_store_cost_alloc"] = 0.0
    delivered.loc[night_sn_counts.index, "night_store_cost_alloc"] = store_night_cost / night_sn_counts
    delivered["contribution_margin"] = (
        delivered["net_revenue"]
        - delivered["rider_cost_per_order"]
        - delivered["packaging_cost"]
        - delivered["night_store_cost_alloc"]
    )
    # Also compute refund-adjusted contribution margin for sensitivity analysis in M2
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_gmv"]

    # Check total night store cost allocated vs theoretical (16 stores * 56 nights * 2300)
    n_night_stores = int(stores["night_enabled"].sum())
    n_launch_days = int(delivered.loc[delivered["since_launch"], "order_date_ist"].nunique())
    expected_total_store_cost = n_night_stores * n_launch_days * store_night_cost
    allocated_total_store_cost = float(delivered["night_store_cost_alloc"].sum())
    assert abs(expected_total_store_cost - allocated_total_store_cost) < 1e-4, (
        f"Store cost mismatch: {expected_total_store_cost} vs {allocated_total_store_cost}"
    )

    audit["issues"].append({
        "id": "REFUNDS_NEGATIVE_ROWS",
        "name": "Refunds recorded as separate negative-GMV rows with '-R' suffix",
        "raw_rows_affected": int((raw_orders["status"] == "REFUNDED").sum()),
        "exact_rule": "Separate REFUNDED rows, strip '-R' to link to original DELIVERED order_id (not refund's own +6h timestamp).",
        "before": f"{int((raw_orders['status'] == 'REFUNDED').sum()):,} raw refund rows ({len(refunds):,} unique after dedup); {n_ref_ts_shift:,} cross day/night boundary if using refund timestamp",
        "after": f"{len(refunds):,} clean refunds linked 100% to delivered orders; 0 negative GMV rows in orders_delivered",
    })
    audit["issues"].append({
        "id": "CANCELLED_EXCLUDED",
        "name": "Cancelled orders excluded from delivered-order metrics",
        "raw_rows_affected": int((raw_orders["status"] == "CANCELLED").sum()),
        "exact_rule": "Keep in orders_cancelled table for transparency; exclude from delivered-order KPIs per brief.",
        "before": f"{int((raw_orders['status'] == 'CANCELLED').sum()):,} raw cancelled rows ({len(cancelled):,} unique non-test)",
        "after": "0 cancelled rows in orders_delivered",
    })

    audit["final_counts"] = {
        "raw_rows": int(len(raw_orders)),
        "after_dedup": int(n_before_dedup - n_dups_removed),
        "after_test_removal": int(len(delivered) + len(refunds) + len(cancelled)),
        "orders_delivered": int(len(delivered)),
        "orders_delivered_pre_launch": int((~delivered["since_launch"]).sum()),
        "orders_delivered_since_launch": int(delivered["since_launch"].sum()),
        "night_orders_since_launch": int((delivered["since_launch"] & delivered["is_night"]).sum()),
        "day_orders_since_launch": int((delivered["since_launch"] & ~delivered["is_night"]).sum()),
        "orders_cancelled": int(len(cancelled)),
        "refunds_clean": int(len(refunds)),
        "expected_night_store_cost_total": expected_total_store_cost,
        "night_enabled_stores": n_night_stores,
        "launch_days": n_launch_days,
        "zero_order_store_nights": int(
            n_night_stores * n_launch_days
            - delivered[delivered["is_night"] & delivered["since_launch"] & delivered["night_enabled"]]
            .groupby(["store_id", "order_date_ist"]).ngroups
        ),
    }

    # Drop redundant cols for clean schema
    del_out = delivered.drop(columns=["city_raw", "base_order_id", "is_test"]).copy()
    ref_out = refunds[["order_id", "base_order_id", "customer_id", "store_id", "rider_id", "city", "created_at_ist", "order_created_at_ist", "source_system", "refund_gmv_abs", "is_utc_raw"]].copy()
    can_out = cancelled.drop(columns=["city_raw", "base_order_id", "is_test"]).copy()

    # Convert timestamps to ISO strings for portable SQLite / CSV
    for col in ["created_at_ist", "refund_at_ist"]:
        del_out[col] = pd.to_datetime(del_out[col]).dt.strftime("%Y-%m-%d %H:%M:%S")
    del_out["refund_at_ist"] = del_out["refund_at_ist"].replace("NaT", "")
    ref_out["created_at_ist"] = ref_out["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    ref_out["order_created_at_ist"] = ref_out["order_created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    can_out["created_at_ist"] = can_out["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")

    # Save cleaned files (Parquet if available, else csv.gz)
    use_parquet = False
    try:
        import pyarrow  # noqa: F401
        use_parquet = True
    except ImportError:
        pass

    if use_parquet:
        del_out.to_parquet(CLEAN / "orders_delivered.parquet", index=False)
        ref_out.to_parquet(CLEAN / "refunds_clean.parquet", index=False)
        can_out.to_parquet(CLEAN / "orders_cancelled.parquet", index=False)
        print("Saved Parquet files to data/clean/")
    else:
        del_out.to_csv(CLEAN / "orders_delivered.csv.gz", index=False, compression="gzip")
        ref_out.to_csv(CLEAN / "refunds_clean.csv.gz", index=False, compression="gzip")
        can_out.to_csv(CLEAN / "orders_cancelled.csv.gz", index=False, compression="gzip")
        print("Saved gzipped CSV files to data/clean/ (pyarrow not yet installed)")

    # Save clean small dimension tables
    customers.to_csv(CLEAN / "customers.csv", index=False)
    stores.to_csv(CLEAN / "stores.csv", index=False)
    riders.to_csv(CLEAN / "riders.csv", index=False)
    exp.to_csv(CLEAN / "experiment_assignment.csv", index=False)
    rider_cost.to_csv(CLEAN / "cost_rider_by_hour.csv", index=False)
    (CLEAN / "cost_sheet.json").write_text(json.dumps(cost_sheet, indent=2))

    # Build SQLite database (always works!)
    sqlite_path = OUT / "zippto.sqlite"
    if sqlite_path.exists():
        sqlite_path.unlink()
    con = sqlite3.connect(sqlite_path)
    # Also load raw_orders_meta minimal columns needed for Q10 & Q11 SQL queries!
    raw_min = raw_orders[["order_id", "source_system", "created_at", "status", "is_test", "city"]].copy()
    raw_min["is_utc"] = raw_orders["created_at"].str.endswith("Z").astype(int)
    raw_min.to_sql("raw_orders", con, index=False)
    del_out.to_sql("orders_delivered", con, index=False)
    ref_out.to_sql("refunds_clean", con, index=False)
    can_out.to_sql("orders_cancelled", con, index=False)
    customers.to_sql("customers", con, index=False)
    stores.to_sql("stores", con, index=False)
    riders.to_sql("riders", con, index=False)
    exp.to_sql("experiment_assignment", con, index=False)
    rider_cost.to_sql("cost_rider_by_hour", con, index=False)

    # Helpful indexes
    con.execute("CREATE INDEX idx_del_oid ON orders_delivered(order_id)")
    con.execute("CREATE INDEX idx_del_cust ON orders_delivered(customer_id)")
    con.execute("CREATE INDEX idx_del_launch_night ON orders_delivered(since_launch, is_night)")
    con.execute("CREATE INDEX idx_ref_base ON refunds_clean(base_order_id)")
    con.execute("CREATE INDEX idx_exp_cust ON experiment_assignment(customer_id)")
    con.commit()
    con.close()
    print(f"Built SQLite database: {sqlite_path} ({sqlite_path.stat().st_size / 1e6:.2f} MB)")

    # Build DuckDB database if installed
    try:
        import duckdb
        duck_path = OUT / "zippto.duckdb"
        if duck_path.exists():
            duck_path.unlink()
        dcon = duckdb.connect(str(duck_path))
        dcon.register("raw_df", raw_min)
        dcon.register("del_df", del_out)
        dcon.register("ref_df", ref_out)
        dcon.register("can_df", can_out)
        dcon.register("cust_df", customers)
        dcon.register("store_df", stores)
        dcon.register("rider_df", riders)
        dcon.register("exp_df", exp)
        dcon.register("rc_df", rider_cost)
        for tbl, src in [
            ("raw_orders", "raw_df"), ("orders_delivered", "del_df"), ("refunds_clean", "ref_df"),
            ("orders_cancelled", "can_df"), ("customers", "cust_df"), ("stores", "store_df"),
            ("riders", "rider_df"), ("experiment_assignment", "exp_df"), ("cost_rider_by_hour", "rc_df"),
        ]:
            dcon.execute(f"CREATE TABLE {tbl} AS SELECT * FROM {src}")
        dcon.close()
        print(f"Built DuckDB database: {duck_path} ({duck_path.stat().st_size / 1e6:.2f} MB)")
    except ImportError:
        print("duckdb not yet installed; skipped zippto.duckdb for now.")

    # Save audit JSON
    (OUT / "data_quality_audit.json").write_text(json.dumps(audit, indent=2))
    print("\n=== DATA QUALITY AUDIT SUMMARY ===")
    for iss in audit["issues"]:
        print(f"  [{iss['id']}] {iss['raw_rows_affected']:,} rows | {iss['before']} -> {iss['after']}")
    print("\nFinal counts:", json.dumps(audit["final_counts"], indent=2))
    print("UTC boundary impact:", json.dumps(audit["utc_night_impact"], indent=2))


if __name__ == "__main__":
    main()
