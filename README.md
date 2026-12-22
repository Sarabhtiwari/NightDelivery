# Zippto Night Owl — Midnight Delivery Profitability & Experiment Readout

> **India AI Open · Round 2 · Data Analyst (Build)**  
> Should Zippto keep its midnight–4 AM grocery delivery running, and did waiving the delivery fee build a profitable habit?

[![Dashboard](https://img.shields.io/badge/Dashboard-Streamlit%20Community%20Cloud-2563EB)](#live-links)
[![Report](https://img.shields.io/badge/Report-PDF%20(6%20pages)-0D9488)](report/Zippto_Night_Owl_Report.pdf)
[![SQL](https://img.shields.io/badge/SQL-DuckDB%20(12%20Queries)-0F172A)](sql/12_questions.sql)

---

## Executive Decision (TL;DR)

**Keep Night Owl running — end free delivery immediately and consolidate Hyderabad & Gurugram from 4 → 2 night-enabled dark stores.**

- **CFO is right today:** Night orders lose **₹21.52/order** (**−₹6.32 Lakh** over 8 weeks vs. **+₹97.17/order** day margin).
- **Losses are a density problem, not a demand problem:** Every night order earns **+₹48.71 variable margin** before store fixed cost (**+₹61.99** with the ₹25 delivery fee). Bengaluru (**45.0 orders/store-night**, **−₹1.77/order**) is nearly breakeven; Hyderabad (**22.6**, **−₹52.14**) and Gurugram (**23.4**, **−₹50.65**) generate **84%** of total losses.
- **Free delivery burned ₹2.63 Lakh on a novelty spike:** Pooled **+14.85%** lift (p < 10⁻⁹) decayed at **−4.26 pp/week** (R² = 0.81, p = 0.0022) — from **+36.6%** in Week 1 to **−0.03% (p = 0.994)** in Week 8 — destroying **−₹12.48 variable CM/assigned user**.
- **No positive day halo:** DiD day orders/user = **−0.053** (p = 0.089); exogenous A/B test on day orders = **+0.033** (p = 0.275).
- **Projected turnaround:** Executing both levers flips Night Owl from **−₹6.32 Lakh** to **+₹1.47 Lakh** per 8 weeks (**+₹7.79 Lakh swing**).

---

## Live Links
- **Report PDF (incl. 1-page CFO Memo M6):** [`report/Zippto_Night_Owl_Report.pdf`](report/Zippto_Night_Owl_Report.pdf)
- **Live Streamlit Dashboard:** *(will be added upon Streamlit Community Cloud deployment)*
- **SQL Answers & Queries (M3):** [`sql/12_questions.sql`](sql/12_questions.sql) & [`outputs/q12_answers.md`](outputs/q12_answers.md)

---

## Headline Numbers (12 Business Questions)

| # | Question | Answer |
|---|---|---|
| Q1 | Delivered orders (all 16 weeks, cleaned) | **316,981** |
| Q2 | Net GMV by city since launch (ranked) | 1. **Bengaluru** ₹3.21 Cr · 2. **Mumbai** ₹2.92 Cr · 3. **Gurugram** ₹1.70 Cr · 4. **Hyderabad** ₹1.68 Cr |
| Q3 | Night order share since launch | **16.89%** (29,343 / 173,726) |
| Q4 | AOV (GMV) — Night vs. Day | **₹475.08** vs. **₹575.30** |
| Q5 | On-time % — Night vs. Day | **80.31%** (12.51 / 15 min) vs. **66.58%** (9.12 / 10 min) |
| Q6 | Contribution margin / order (incl. store-nights) | **−₹21.52** (Night) vs. **+₹97.17** (Day) |
| Q7 | Most negative city CM / night order | **Hyderabad (−₹52.14 / order)** |
| Q8 | Night repeat rate (2+ night orders) | **85.72%** (7,687 / 8,968 night buyers) |
| Q9 | Refund rate (refunded GMV / GMV) | **2.72%** (Night) vs. **1.81%** (Day) |
| Q10 | Duplicate order rows removed | **3,702** (1,133 exact + 2,569 cross-system/variant) |
| Q11 | Raw rows stamped in UTC | **102,224** (30.04% of 340,249 raw rows) |
| Q12 | Experiment lift (night orders/assigned user) | **0.7467** vs. **0.6501** (**+14.85%**) |

---

## Key Charts

![Night Order Unit Economics Waterfall](outputs/charts/night_waterfall.png)
![City Night Margin and Density vs Breakeven](outputs/charts/city_night_economics.png)
![Experiment Weekly Lift Novelty Check](outputs/charts/experiment_novelty.png)
![4-Week Night Demand Forecast](outputs/charts/night_forecast.png)

---

## Requirements Coverage

| Code | Requirement | Where to Find It |
|---|---|---|
| **M1** | Data quality audit (before/after counts) | `src/clean_data.py`, `outputs/data_quality_audit.json`, PDF Section 1, Dashboard Tab 5 |
| **M2** | Unit economics waterfall by city & hour band | `src/analyze_economics_experiment.py`, PDF Section 3, Dashboard Tab 2 |
| **M3** | 12 business questions + SQL queries | `sql/12_questions.sql`, `outputs/q12_answers.md`, PDF Section 2, Dashboard Tab 4 |
| **M4** | Experiment readout (SRM, balance, CI, novelty) | `src/analyze_economics_experiment.py`, PDF Section 4, Dashboard Tab 3 |
| **M5** | Live interactive dashboard with filters & drill-down | `dashboard/app.py` (7 tabs + simulator) |
| **M6** | 1-page CFO memo | PDF Page 1 (`report/Zippto_Night_Owl_Report.pdf`) |
| **M7** | Honest AI judgment | PDF Section 6 (includes real `-R` refund linkage bug caught & fixed) |
| **Bonus** | Day halo (DiD), 4-week forecast, Ask-the-Data chat | PDF Section 5, Dashboard Tabs 6 & 7 |

---

## Project Structure

```text
NightDelivery/
├── data/clean/                     # Compact Parquet + dimension tables (used by live dashboard)
├── sql/12_questions.sql            # Standalone DuckDB SQL queries for Q1–Q12
├── src/
│   ├── profile_data.py             # Phase 1a: raw schema & anomaly profiling
│   ├── profile_deep.py             # Phase 1b: refund -R, UTC boundary & promo deep checks
│   ├── clean_data.py               # Phase 2: reproducible cleaning -> Parquet + DuckDB
│   ├── run_12_questions.py         # Phase 3: executes sql/12_questions.sql & exports tables
│   ├── analyze_economics_experiment.py  # Phases 4–6: M2, M4, halo, forecast & charts
│   └── build_report.py             # Phase 8: generates ReportLab PDF report
├── dashboard/app.py                # Phase 7: 7-tab Streamlit dashboard + Ask-the-Data SQL chat
├── outputs/                        # Audit JSON, Q12 answers, analysis JSON, forecast CSV, PNG charts
├── report/Zippto_Night_Owl_Report.pdf  # Public 6-page report (Page 1 = CFO Memo)
├── project_notes.md                # Plain-English learning & Q&A notes
└── requirements.txt
```

---

## Run Locally

```bash
pip install -r requirements.txt

# (Optional) Regenerate everything from raw zip placed in data/raw/
python src/clean_data.py
python src/run_12_questions.py
python src/analyze_economics_experiment.py
python src/build_report.py

# Launch the interactive dashboard
streamlit run dashboard/app.py
```
