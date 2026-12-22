"""
Phase 1: Thorough Data Profiling for Zippto Night Owl (v1.1)
Checks every CSV/JSON table for planted and subtle real-world data issues.
"""

from pathlib import Path
import json
import pandas as pd
import numpy as np

RAW = Path("data/raw/extracted")
OUT = Path("outputs")
OUT.mkdir(exist_ok=True)


def hr(title: str):
    print("\n" + "=" * 72)
    print(f" {title}")
    print("=" * 72)


def main():
    orders = pd.read_csv(RAW / "orders.csv", keep_default_na=False, dtype=str)
    customers = pd.read_csv(RAW / "customers.csv", dtype=str)
    stores = pd.read_csv(RAW / "stores.csv", dtype=str)
    riders = pd.read_csv(RAW / "riders.csv", dtype=str)
    exp = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)
    rider_cost = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text())

    hr("1. TABLE SHAPES")
    for name, df in [
        ("orders", orders),
        ("customers", customers),
        ("stores", stores),
        ("riders", riders),
        ("experiment_assignment", exp),
        ("cost_rider_by_hour", rider_cost),
    ]:
        print(f"  {name:24s}: {len(df):>8,} rows x {df.shape[1]} cols  | cols={list(df.columns)}")
    print("  cost_sheet:", cost_sheet)

    hr("2. ORDERS: EXACT & KEY DUPLICATES")
    exact_dups = orders.duplicated(keep="first").sum()
    print(f"  Exact duplicate rows (all cols identical): {exact_dups:,}")
    oid_counts = orders.groupby("order_id").size()
    print(f"  Unique order_ids: {orders['order_id'].nunique():,}")
    print(f"  order_ids appearing > 1 time: {(oid_counts > 1).sum():,}")
    print("  Frequency of rows per order_id:")
    print(oid_counts.value_counts().sort_index().to_string())

    # Break down multi-row order_ids by status combo
    status_combo = (
        orders[orders["order_id"].isin(oid_counts[oid_counts > 1].index)]
        .groupby("order_id")["status"]
        .apply(lambda s: " + ".join(sorted(s.tolist())))
        .value_counts()
    )
    print("\n  Multi-row order_id status combinations:")
    print(status_combo.to_string())

    # Duplicates within (order_id, status)
    oid_status_dups = orders.duplicated(subset=["order_id", "status"], keep="first").sum()
    print(f"\n  Duplicate (order_id, status) rows: {oid_status_dups:,}")
    # Check if any (order_id, status) dup differs in ANY column
    dup_groups = orders[orders.duplicated(subset=["order_id", "status"], keep=False)]
    if len(dup_groups):
        n_diff = (dup_groups.groupby(["order_id", "status"]).nunique() > 1).any(axis=1).sum()
        print(f"  (order_id, status) groups with differing values in other cols: {n_diff:,}")
        if n_diff:
            sample_keys = (
                (dup_groups.groupby(["order_id", "status"]).nunique() > 1)
                .any(axis=1)
            )
            sample_idx = sample_keys[sample_keys].index[:5]
            for key in sample_idx:
                print(dup_groups[(dup_groups["order_id"] == key[0]) & (dup_groups["status"] == key[1])].to_string(index=False))

    hr("3. ORDERS: BLANK / MISSING VALUES PER COLUMN")
    for col in orders.columns:
        blanks = (orders[col].str.strip() == "").sum()
        if blanks:
            print(f"  {col:20s}: {blanks:>8,} blank/empty")

    hr("4. ORDERS: CATEGORICAL VALUES")
    print("  status:")
    print(orders["status"].value_counts(dropna=False).to_string())
    print("\n  is_test:")
    print(orders["is_test"].value_counts(dropna=False).to_string())
    print("\n  source_system:")
    print(orders["source_system"].value_counts(dropna=False).to_string())
    print("\n  promo_code:")
    print(orders["promo_code"].replace("", "<EMPTY>").value_counts(dropna=False).to_string())
    print("\n  city (RAW repr to spot whitespace):")
    for val, cnt in orders["city"].value_counts().items():
        print(f"    {val!r:20s}: {cnt:>8,}")

    hr("5. ORDERS: TIMESTAMPS & UTC vs IST")
    has_z = orders["created_at"].str.endswith("Z")
    has_t = orders["created_at"].str.contains("T", regex=False)
    has_plus = orders["created_at"].str.contains("+", regex=False)
    has_offset = orders["created_at"].str.contains(r"[+-]\d{2}:\d{2}$", regex=True)
    print(f"  Ends with 'Z'            : {has_z.sum():,}")
    print(f"  Contains 'T'             : {has_t.sum():,}")
    print(f"  Contains '+'             : {has_plus.sum():,}")
    print(f"  Ends with +/-HH:MM       : {has_offset.sum():,}")
    print("\n  Cross-tab source_system vs ends_with_Z:")
    print(pd.crosstab(orders["source_system"], has_z, margins=True).to_string())
    print("\n  Cross-tab source_system vs contains_T:")
    print(pd.crosstab(orders["source_system"], has_t, margins=True).to_string())
    print("\n  Cross-tab source_system vs status:")
    print(pd.crosstab(orders["source_system"], orders["status"], margins=True).to_string())

    # Show sample timestamp shapes per source_system
    for sys_name in orders["source_system"].unique():
        sub = orders[orders["source_system"] == sys_name]["created_at"]
        print(f"\n  Sample created_at for source_system={sys_name!r}:")
        print("   ", sub.head(5).tolist())

    # Check if timestamps in legacy_pos without Z exist, or app with Z exist
    print("\n  Cross-tab ends_with_Z vs is_test:")
    print(pd.crosstab(has_z, orders["is_test"], margins=True).to_string())

    # Duplicate check ignoring timestamp / exact vs legacy
    dup_by_oid_status_exact = orders.duplicated(subset=["order_id", "status"], keep="first")
    print(f"\n  Among duplicate (order_id, status) rows, ends_with_Z breakdown:")
    print(has_z[dup_by_oid_status_exact].value_counts().to_string())

    hr("6. ORDERS: NUMERIC COLUMNS & ANOMALIES")
    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        s = pd.to_numeric(orders[col], errors="coerce")
        non_num = s.isna() & (orders[col].str.strip() != "")
        print(f"  {col:20s}: min={s.min()}  p1={s.quantile(0.01):.2f}  med={s.median():.2f}  p99={s.quantile(0.99):.2f}  max={s.max()}  null={s.isna().sum():,}  non_num={non_num.sum():,}  neg={(s < 0).sum():,}  zero={(s == 0).sum():,}")

    # Check negative GMV rows by status
    gmv_num = pd.to_numeric(orders["gmv"], errors="coerce")
    print("\n  gmv sign vs status:")
    print(pd.crosstab(np.where(gmv_num < 0, "neg", np.where(gmv_num == 0, "zero", "pos")), orders["status"], margins=True).to_string())

    # Check is_test rows details
    test_rows = orders[orders["is_test"].str.lower() == "true"]
    print(f"\n  is_test == True rows: {len(test_rows):,}")
    if len(test_rows):
        print("  is_test status breakdown:\n", test_rows["status"].value_counts().to_string())
        print("  is_test customer_id sample:", test_rows["customer_id"].value_counts().head(10).to_dict())
        print("  is_test city breakdown:\n", test_rows["city"].value_counts().to_string())
        print("  is_test duplicate (order_id, status):", test_rows.duplicated(subset=["order_id", "status"]).sum())

    # Check for hidden test customer IDs or order IDs where is_test == False
    non_test = orders[orders["is_test"].str.lower() != "true"]
    weird_cust = non_test[~non_test["customer_id"].str.match(r"^C\d{6}$", na=False)]
    weird_oid = non_test[~non_test["order_id"].str.match(r"^O\d{7}$", na=False)]
    print(f"\n  Non-test rows with unusual customer_id pattern: {len(weird_cust):,}")
    if len(weird_cust):
        print("   sample:", weird_cust["customer_id"].value_counts().head(10).to_dict())
    print(f"  Non-test rows with unusual order_id pattern: {len(weird_oid):,}")
    if len(weird_oid):
        print("   sample:", weird_oid["order_id"].value_counts().head(10).to_dict())

    hr("7. REFUNDS & STATUS LINKAGE")
    refunds = orders[orders["status"] == "REFUNDED"]
    delivered_oids = set(orders[orders["status"] == "DELIVERED"]["order_id"])
    cancelled_oids = set(orders[orders["status"] == "CANCELLED"]["order_id"])
    print(f"  Total REFUNDED rows: {len(refunds):,}")
    print(f"  Unique REFUNDED order_ids: {refunds['order_id'].nunique():,}")
    print(f"  REFUNDED order_ids also in DELIVERED: {refunds['order_id'].isin(delivered_oids).sum():,} rows")
    print(f"  REFUNDED order_ids also in CANCELLED: {refunds['order_id'].isin(cancelled_oids).sum():,} rows")
    print(f"  REFUNDED order_ids NOT in DELIVERED: {(~refunds['order_id'].isin(delivered_oids)).sum():,} rows")
    print("  Sample REFUNDED rows:")
    print(refunds.head(5).to_string(index=False))

    # Compare refund gmv vs matching delivered order gmv
    dedup_del = orders[orders["status"] == "DELIVERED"].drop_duplicates(subset=["order_id"]).copy()
    dedup_del["gmv_num"] = pd.to_numeric(dedup_del["gmv"])
    dedup_ref = orders[orders["status"] == "REFUNDED"].drop_duplicates(subset=["order_id"]).copy()
    dedup_ref["gmv_num"] = pd.to_numeric(dedup_ref["gmv"])
    ref_cmp = dedup_ref.merge(dedup_del[["order_id", "gmv_num"]], on="order_id", suffixes=("_ref", "_del"))
    ratio = (-ref_cmp["gmv_num_ref"]) / ref_cmp["gmv_num_del"]
    print(f"\n  Refund ratio (-refund_gmv / order_gmv): min={ratio.min():.3f} med={ratio.median():.3f} max={ratio.max():.3f}  exact_1.0={(np.isclose(ratio, 1.0)).sum():,}/{len(ratio):,}")

    hr("8. DELIVERED_MINUTES & PROMISED_MINUTES CHECKS")
    del_rows = orders[orders["status"] == "DELIVERED"].copy()
    del_rows["dm"] = pd.to_numeric(del_rows["delivered_minutes"], errors="coerce")
    del_rows["pm"] = pd.to_numeric(del_rows["promised_minutes"], errors="coerce")
    print(f"  promised_minutes values: {del_rows['pm'].value_counts(dropna=False).to_dict()}")
    print(f"  delivered_minutes missing in DELIVERED: {del_rows['dm'].isna().sum():,}")
    print(f"  delivered_minutes <= 0: {(del_rows['dm'] <= 0).sum():,}")
    print(f"  delivered_minutes > 60: {(del_rows['dm'] > 60).sum():,}")
    print(f"  delivered_minutes > 120: {(del_rows['dm'] > 120).sum():,}")

    hr("9. DIMENSION TABLES & FOREIGN KEY INTEGRITY")
    print(f"  customers unique customer_id: {customers['customer_id'].nunique():,} / {len(customers):,}")
    print("  customers city:\n", customers["city"].value_counts().to_string())
    print(f"  stores unique store_id: {stores['store_id'].nunique():,} / {len(stores):,}")
    print("  stores city x night_enabled:\n", pd.crosstab(stores["city"], stores["night_enabled"]).to_string())
    print(f"  riders unique rider_id: {riders['rider_id'].nunique():,} / {len(riders):,}")
    print(f"  exp unique customer_id: {exp['customer_id'].nunique():,} / {len(exp):,}")
    print("  exp group counts:\n", exp["experiment_group"].value_counts(dropna=False).to_string())
    print("  exp assigned_at counts:\n", exp["assigned_at"].value_counts(dropna=False).to_string())

    # Check if customer in orders missing from customers or exp
    o_cust = set(orders["customer_id"])
    c_cust = set(customers["customer_id"])
    e_cust = set(exp["customer_id"])
    print(f"\n  order customers NOT in customers.csv: {len(o_cust - c_cust):,}")
    if o_cust - c_cust:
        print("   sample:", list(o_cust - c_cust)[:10])
    print(f"  order customers NOT in exp.csv      : {len(o_cust - e_cust):,}")
    print(f"  customers.csv NOT in exp.csv        : {len(c_cust - e_cust):,}")
    print(f"  exp.csv NOT in customers.csv        : {len(e_cust - c_cust):,}")
    print(f"  order stores NOT in stores.csv      : {len(set(orders['store_id']) - set(stores['store_id'])):,}")
    print(f"  order riders NOT in riders.csv      : {len(set(orders['rider_id']) - set(riders['rider_id'])):,}")

    # Check if order city matches store city
    city_map = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "b'luru": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai", "bom": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    }
    o_city_norm = orders["city"].str.strip().str.lower().map(lambda x: city_map.get(x, x))
    store_city = stores.set_index("store_id")["city"]
    matched_store_city = orders["store_id"].map(store_city)
    mismatch = (o_city_norm != matched_store_city) & matched_store_city.notna()
    print(f"\n  City mismatches (orders.city normalized vs stores.city): {mismatch.sum():,}")
    if mismatch.sum():
        print(orders.loc[mismatch, ["city", "store_id"]].value_counts().head(15).to_string())


if __name__ == "__main__":
    main()
