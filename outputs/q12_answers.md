# Zippto Night Owl — Answers to the 12 Business Questions (M3)

All queries executed directly in **DuckDB** against cleaned data (`outputs/zippto.duckdb`). Full SQL file: [`sql/12_questions.sql`](../sql/12_questions.sql).

## Q1: How many delivered orders are there after cleaning (all 16 weeks)?

| delivered_orders_all_16_weeks |
| --- |
| 316981 |

<details><summary>SQL Query</summary>

```sql
-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered;
```
</details>

## Q2: Net GMV (GMV minus refunds) by city since launch, ranked.

| rank | city | delivered_orders | gross_gmv_inr | refunded_gmv_inr | net_gmv_inr |
| --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | 58749 | 32768928.7 | 645156.96 | 32123771.74 |
| 2 | Mumbai | 53326 | 29750190.0 | 586162.51 | 29164027.49 |
| 3 | Gurugram | 31009 | 17351666.92 | 334294.26 | 17017372.66 |
| 4 | Hyderabad | 30642 | 17133019.82 | 317167.3 | 16815852.52 |

<details><summary>SQL Query</summary>

```sql
-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv_inr
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY city
ORDER BY net_gmv_inr DESC;
```
</details>

## Q3: Share of orders since launch that are night orders (%).

| total_orders_since_launch | night_orders | day_orders | night_share_pct |
| --- | --- | --- | --- |
| 173726 | 29343.0 | 144383.0 | 16.89 |

<details><summary>SQL Query</summary>

```sql
-- Q3: Share of orders since launch that are night orders (%).
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM orders_delivered
WHERE since_launch = TRUE;
```
</details>

## Q4: Average order value (GMV) of night and day orders since launch.

| day_or_night | orders | total_gmv_inr | aov_gmv_inr |
| --- | --- | --- | --- |
| Night | 29343 | 13940154.26 | 475.08 |
| Day | 144383 | 83063651.18 | 575.3 |

<details><summary>SQL Query</summary>

```sql
-- Q4: Average order value (GMV) of night and day orders since launch.
SELECT
    day_or_night,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY day_or_night
ORDER BY day_or_night DESC;
```
</details>

## Q5: On-time % (delivered within promised minutes) for night and day since launch.

| day_or_night | orders | on_time_orders | on_time_pct | avg_delivered_min | avg_promised_min |
| --- | --- | --- | --- | --- | --- |
| Night | 29343 | 23566.0 | 80.31 | 12.51 | 15.0 |
| Day | 144383 | 96136.0 | 66.58 | 9.12 | 10.0 |

<details><summary>SQL Query</summary>

```sql
-- Q5: On-time % (delivered within promised minutes) for night and day since launch.
SELECT
    day_or_night,
    COUNT(*) AS orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY day_or_night
ORDER BY day_or_night DESC;
```
</details>

## Q6: Contribution margin per order for night and day orders since launch

| day_or_night | orders | net_rev_per_order | rider_cost_per_order | packaging_per_order | store_cost_per_order | contribution_margin_per_order | total_contribution_margin_inr |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 113.71 | 58.0 | 7.0 | 70.23 | -21.52 | -631513.43 |
| Day | 144383 | 138.99 | 34.81 | 7.0 | 0.0 | 97.17 | 14030313.76 |

<details><summary>SQL Query</summary>

```sql
-- Q6: Contribution margin per order for night and day orders since launch
-- (net revenue after discounts, minus rider, packaging and night store cost,
--  explicitly including store-nights with zero orders).
WITH launch_dates AS (
    SELECT DISTINCT order_date_ist
    FROM orders_delivered
    WHERE since_launch = TRUE
),
night_store_calendar AS (
    SELECT s.store_id, d.order_date_ist, 2300.0 AS store_night_cost
    FROM stores s
    CROSS JOIN launch_dates d
    WHERE s.night_enabled = TRUE
),
total_night_store_cost AS (
    SELECT SUM(store_night_cost) AS night_store_cost_inr
    FROM night_store_calendar
),
order_agg AS (
    SELECT
        day_or_night,
        COUNT(*) AS orders,
        SUM(0.22 * (gmv - discount) + delivery_fee) AS net_revenue_inr,
        SUM(rider_cost_per_order) AS rider_cost_inr,
        SUM(7.0) AS packaging_cost_inr
    FROM orders_delivered
    WHERE since_launch = TRUE
    GROUP BY day_or_night
)
SELECT
    o.day_or_night,
    o.orders,
    ROUND(o.net_revenue_inr / o.orders, 2) AS net_rev_per_order,
    ROUND(o.rider_cost_inr / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.packaging_cost_inr / o.orders, 2) AS packaging_per_order,
    ROUND(CASE WHEN o.day_or_night = 'Night' THEN t.night_store_cost_inr / o.orders ELSE 0.0 END, 2) AS store_cost_per_order,
    ROUND((o.net_revenue_inr - o.rider_cost_inr - o.packaging_cost_inr
           - CASE WHEN o.day_or_night = 'Night' THEN t.night_store_cost_inr ELSE 0.0 END) / o.orders, 2) AS contribution_margin_per_order,
    ROUND(o.net_revenue_inr - o.rider_cost_inr - o.packaging_cost_inr
           - CASE WHEN o.day_or_night = 'Night' THEN t.night_store_cost_inr ELSE 0.0 END, 2) AS total_contribution_margin_inr
FROM order_agg o
CROSS JOIN total_night_store_cost t
ORDER BY o.day_or_night DESC;
```
</details>

## Q7: Which city has the most negative contribution margin per night order?

| city | night_orders | net_rev_per_order | rider_cost_per_order | packaging_per_order | store_cost_per_order | cm_per_night_order_inr | total_night_cm_inr |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Hyderabad | 5061 | 114.65 | 58.0 | 7.0 | 101.8 | -52.14 | -263896.17 |
| Gurugram | 5239 | 112.68 | 58.0 | 7.0 | 98.34 | -50.65 | -265379.95 |
| Mumbai | 8973 | 113.01 | 58.0 | 7.0 | 57.42 | -9.41 | -84421.58 |
| Bengaluru | 10070 | 114.39 | 58.0 | 7.0 | 51.16 | -1.77 | -17815.72 |

<details><summary>SQL Query</summary>

```sql
-- Q7: Which city has the most negative contribution margin per night order?
WITH launch_dates AS (
    SELECT DISTINCT order_date_ist
    FROM orders_delivered
    WHERE since_launch = TRUE
),
city_store_cost AS (
    SELECT s.city, COUNT(*) * 2300.0 AS night_store_cost_inr
    FROM stores s
    CROSS JOIN launch_dates d
    WHERE s.night_enabled = TRUE
    GROUP BY s.city
),
city_night_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(0.22 * (gmv - discount) + delivery_fee) AS net_revenue_inr,
        SUM(rider_cost_per_order) AS rider_cost_inr,
        SUM(7.0) AS packaging_cost_inr
    FROM orders_delivered
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    ROUND(o.net_revenue_inr / o.night_orders, 2) AS net_rev_per_order,
    ROUND(o.rider_cost_inr / o.night_orders, 2) AS rider_cost_per_order,
    ROUND(o.packaging_cost_inr / o.night_orders, 2) AS packaging_per_order,
    ROUND(c.night_store_cost_inr / o.night_orders, 2) AS store_cost_per_order,
    ROUND((o.net_revenue_inr - o.rider_cost_inr - o.packaging_cost_inr - c.night_store_cost_inr) / o.night_orders, 2) AS cm_per_night_order_inr,
    ROUND(o.net_revenue_inr - o.rider_cost_inr - o.packaging_cost_inr - c.night_store_cost_inr, 2) AS total_night_cm_inr
FROM city_night_orders o
JOIN city_store_cost c USING (city)
ORDER BY cm_per_night_order_inr ASC;
```
</details>

## Q8: Night repeat rate: of customers with >=1 night order since launch,

| night_customers | repeat_night_customers | night_repeat_rate_pct |
| --- | --- | --- |
| 8968 | 7687.0 | 85.72 |

<details><summary>SQL Query</summary>

```sql
-- Q8: Night repeat rate: of customers with >=1 night order since launch,
-- what % placed 2 or more night orders?
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_order_cnt
    FROM orders_delivered
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_order_cnt >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_cnt >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;
```
</details>

## Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.

| day_or_night | orders | refunded_orders | gross_gmv_inr | refunded_gmv_inr | refund_rate_pct |
| --- | --- | --- | --- | --- | --- |
| Night | 29343 | 1357.0 | 13940154.26 | 378998.28 | 2.72 |
| Day | 144383 | 4320.0 | 83063651.18 | 1503782.75 | 1.81 |

<details><summary>SQL Query</summary>

```sql
-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
-- (Refunds are linked to the original delivered order_id by stripping '-R'.)
SELECT
    day_or_night,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY day_or_night
ORDER BY day_or_night DESC;
```
</details>

## Q10: How many duplicate order rows did you remove?

| duplicate_order_rows_removed | raw_rows | unique_order_ids |
| --- | --- | --- |
| 3702 | 340249 | 336547 |

<details><summary>SQL Query</summary>

```sql
-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed,
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids
FROM raw_orders;
```
</details>

## Q11: How many raw rows have timestamps stamped in UTC?

| raw_rows_in_utc | total_raw_rows | pct_raw_rows_in_utc |
| --- | --- | --- |
| 102224.0 | 340249 | 30.04 |

<details><summary>SQL Query</summary>

```sql
-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    SUM(is_utc) AS raw_rows_in_utc,
    COUNT(*) AS total_raw_rows,
    ROUND(100.0 * SUM(is_utc) / COUNT(*), 2) AS pct_raw_rows_in_utc
FROM raw_orders;
```
</details>

## Q12: Experiment: night orders per assigned user in free_delivery vs control

| experiment_group | assigned_users | night_orders | night_orders_per_user | lift_vs_control_pct |
| --- | --- | --- | --- | --- |
| free_delivery | 21098 | 15754 | 0.7467 | 14.85 |
| control | 20902 | 13589 | 0.6501 | 0.0 |

<details><summary>SQL Query</summary>

```sql
-- Q12: Experiment: night orders per assigned user in free_delivery vs control
-- since launch, and the % lift.
WITH group_users AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
group_orders AS (
    SELECT
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN orders_delivered o
        ON e.customer_id = o.customer_id
       AND o.since_launch = TRUE
       AND o.is_night = TRUE
    GROUP BY e.experiment_group
),
summary AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        o.night_orders,
        CAST(o.night_orders AS DOUBLE) / u.assigned_users AS night_orders_per_user
    FROM group_users u
    JOIN group_orders o USING (experiment_group)
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(
        100.0 * (
            night_orders_per_user
            / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
            - 1.0
        ),
        2
    ) AS lift_vs_control_pct
FROM summary
ORDER BY experiment_group DESC;
```
</details>
