# Zippto Night Owl — Project Learning & Q&A Notes

This file records every concluded step in simple, detailed Q&A format based on our chat history (including all doubts asked and answered).

---

## Step 1: Understanding the Problem Statement

### Q: What is the problem statement in simple English?
**A:** Zippto is a 10-minute grocery delivery app (like Blinkit or Zepto). **8 weeks ago** (starting **28 September 2026 at 12:00 AM IST**), Zippto launched **late-night delivery (12:00 AM to 4:00 AM IST)** in **4 cities**.

At the same time, they ran an **experiment (A/B test)**:
- A **random half** of users got **free delivery** (delivery fee waived).
- The **other half** (the **control** group) paid the normal delivery fee.

Two teams inside Zippto disagree:
- **CFO (Finance head):** *"Night orders burn cash (lose us money)."*
- **Growth team:** *"Night orders build a habit (customers keep coming back)."*

Our job is to analyze the data, settle this debate with numbers, and recommend a clear business decision.

---

### Q: What data do we get, and what is the catch?
**A:** We get a zip file (`zippto_night_owl_v1.1.zip`) containing about **300,000 orders over 16 weeks** (8 weeks before night launch + 8 weeks since launch):
- **Orders** (including promo codes/discounts and refunds)
- **Customers**
- **Stores**
- **Riders**
- **Experiment assignment** (who got free delivery vs. control)
- **Cost sheet** (rider cost per order by hour, night store operating costs, packaging cost)
- **`questions.md`** (the exact 12 business questions)

**The catch:** The dataset has intentional real-world mess:
- Duplicate order rows (same order recorded twice)
- Inconsistent city spellings
- Mixed timestamps (**UTC** and **IST** — 5 hours 30 minutes apart, which drastically affects whether an order falls inside the 00:00–04:00 IST night window)
- Refunds recorded as negative rows
- Fake/internal test orders

---

### Q: What are the key rules and definitions?
**A:**
- **Night order:** Placed between **00:00 and 04:00 IST**. Every other time is a **day order**.
- **Since launch:** Orders placed on or after **28 September 2026, 00:00 IST**.
- **Analysis population:** Cleaned, delivered orders (after fixing data quality issues and keeping only delivered orders).
- **GMV (Gross Merchandise Value):** Total value of items ordered before subtracting refunds.
- **Net GMV:** GMV minus refunds.
- **AOV (Average Order Value):** Average order size (`Total GMV ÷ Number of orders`).
- **On-time %:** Percentage of delivered orders that arrived within the promised delivery minutes.
- **Contribution Margin per order:** Profit or loss kept per order after discounts and variable/night costs:
  `Net revenue (after discounts) − Rider cost − Packaging cost − Night store cost`
  *(Crucial detail: night store costs must include store-nights with **zero orders**.)*
- **Repeat rate:** Of customers who placed at least 1 night order since launch, the % who placed **2 or more**.
- **Refund rate:** Refunded GMV as a % of total GMV (`Refunded GMV ÷ GMV`).
- **% Lift (experiment):** How much higher or lower the free-delivery group performed relative to the control group.

---

### Q: What are the mandatory requirements (M1–M7) and bonus items?
**A:**
| Code | Requirement | Simple Meaning | Points |
|---|---|---|---:|
| **M1** | Data quality | Find every data issue, count affected rows, fix them, show counts before & after. | 12 |
| **M2** | Unit economics | Contribution margin per order by hour band and city. Answer whether night orders are margin-positive. | 18 |
| **M3** | 12 questions | Exact answers + SQL queries/code in a clean answer table. | 20 |
| **M4** | Experiment readout | Check randomization, measure effect on conversion, frequency, AOV, and margin with significance & confidence intervals, and check for novelty effect over weeks. | 20 |
| **M5** | Live dashboard | Interactive online dashboard with orders, GMV, AOV, margin/order, repeat rate, on-time %, filtered by city, hour band, week, and experiment group, with drill-down. | 12 |
| **M6** | CFO memo (1 page) | Clear decision, 3 pieces of evidence, and key risks. | 10 |
| **M7** | AI judgment | Where AI helped, how we checked it, and one specific place AI was wrong. | 8 |
| **Bonus** | Optional extras | Day halo effect (do night users order more during the day?), 4-week night demand forecast, and "ask the data" chat. | +30 |

---

### Q: What are the 12 business questions we must answer?
**A:**
1. How many delivered orders are there after cleaning (all 16 weeks)?
2. Net GMV (GMV minus refunds) by city since launch, ranked.
3. Share of orders since launch that are night orders (%).
4. Average order value (GMV) of night and day orders since launch.
5. On-time % (delivered within promised minutes) for night and day orders since launch.
6. Contribution margin per order for night and day orders since launch (including store-nights with no orders).
7. Which city has the most negative contribution margin per night order?
8. Night repeat rate: % of night customers since launch who placed 2 or more night orders.
9. Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
10. How many duplicate order rows did we remove?
11. How many raw rows have timestamps in UTC?
12. Experiment: night orders per assigned user in free-delivery vs. control groups since launch, and the % lift.

---

### Q: What do we have to submit, and what should we prepare for the walkthrough?
**A:**
- **Public GitHub repo** (created after the brief unlocks) with SQL queries / notebooks / code.
- **Public report document** (e.g., PDF in repo or public Google Doc).
- **Live dashboard link** (Streamlit, Power BI, Looker Studio, Metabase, or Tableau Public).
- **Walkthrough readiness:** Be ready to explain (1) a data cleaning decision, (2) how margin was computed, and (3) whether/how the experiment result could be wrong.

### Q: Any extra doubts raised during Step 1?
**A:** None — the explanation was clear and confirmed before moving to Step 2.

---

## Step 2: Project Plan, Tools & Cloud Deployment

### Q: How does a real-world data project work from start to finish?
**A:** It follows 6 clear stages:
1. **Raw data:** Download the messy zip file from the source.
2. **Prep & wash:** Inspect every file for mistakes, remove duplicates, fix timezones, spellings, refunds, and test orders.
3. **Store clean data:** Save clean tables in compact Parquet files and load them into a local SQL database (DuckDB).
4. **Analyze:** Run SQL queries for the 12 questions, build unit economics (margin waterfall), run A/B test statistics, and complete bonus analyses.
5. **Present:** Build an interactive web dashboard (Streamlit + Plotly) and a polished report PDF (including the 1-page CFO memo and AI judgment).
6. **Deploy:** Push code, small clean data files, and report to a **public GitHub repo** using **small, frequent commits**, then connect GitHub to **Streamlit Community Cloud** for a live public URL.

---

### Q: Which tools are we using and why?
**A:**
- **Python (`pandas`, `numpy`):** Data profiling, cleaning, and transformations.
- **DuckDB:** Embedded SQL database (single file, no server setup) so all 12 questions (`M3`) use real, fast, reproducible SQL queries.
- **SciPy / Statsmodels:** A/B test significance, confidence intervals, SRM check, and 4-week demand forecasting.
- **Jupyter Notebook (`.ipynb`) & `.py` scripts:** Reproducible, readable code on GitHub.
- **Plotly:** Interactive charts for both analysis and dashboard.
- **Streamlit:** Turns Python into a live web dashboard (`M5`) with filters, drill-downs, and an "ask the data" chat bonus.
- **Markdown → PDF:** Produces a clean, shareable report document inside the GitHub repo.
- **Git & GitHub:** Version control with **small, frequent commits** (not one giant commit), plus required public repo submission.
- **Streamlit Community Cloud:** Free cloud hosting connected to GitHub that runs the dashboard 24/7 and auto-updates on push.

---

### Q: How does cloud deployment actually work for a beginner?
**A:**
1. Code and dashboard are built and tested locally on your laptop.
2. Project files (excluding giant raw archives via `.gitignore`) are pushed to a **public GitHub repo**.
3. On Streamlit Community Cloud (`share.streamlit.io`), you connect your GitHub account, pick the repo and `dashboard/app.py`, and click **Deploy**.
4. Streamlit installs packages from `requirements.txt` and gives you a public URL (`https://....streamlit.app`) that updates automatically whenever new commits are pushed.

---

### Q: What extra preference was agreed upon before starting execution?
**A:** Keep Git commits **small and frequent** (one clean logical change per commit) rather than committing everything all at once.

### Q: Any extra doubts raised during Step 2?
**A:** None — the plan, tools, and deployment flow were clear and confirmed to begin execution.

---

## Step 3: Execution Summary & Walkthrough Prep Cheat-Sheet

### Q: What were the main findings from the data (in simple English)?
**A:**
- **CFO is right today:** Night orders lose **₹21.52 per order** (**−₹6.32 Lakh** over 8 weeks). Day orders make **+₹97.17 per order**.
- **Why nights lose money (two fixable causes, NOT bad demand):**
  1. **Too many night stores in low-demand cities:** Before store fixed cost, every night order actually makes **+₹48.71** (+₹61.99 with the ₹25 delivery fee). You need ~**47 orders per store-night** to pay off the ₹2,300/store-night fixed cost. **Bengaluru** (45.0 orders/sn, −₹1.77/order) is almost breakeven, while **Hyderabad** (22.6, −₹52.14) and **Gurugram** (23.4, −₹50.65) drive **84% of all night losses**.
  2. **Free delivery burned ₹2.63 Lakh on a temporary novelty spike:** Overall it looked like +14.85% more night orders/user, **but week-by-week lift crashed from +36.6% (Week 1) to −0.03% (Week 8, p = 0.994)!**
- **Growth's "habit & halo" claim is not supported:** There is **no positive day halo** (DiD = −0.053 day orders/user, p = 0.089; A/B test on day orders = +0.033, p = 0.275).
- **Recommended decision:** **Keep Night Owl running — end free delivery immediately and consolidate Hyderabad & Gurugram from 4 → 2 night stores.** Projected turnaround: **−₹6.32 Lakh → +₹1.47 Lakh** per 8 weeks (**+₹7.79 Lakh swing**).

---

### Q: Walkthrough Question 1 — Explain one key data cleaning decision?
**A:** **Cross-system duplicates & UTC→IST timestamps (plus the `-R` refund trap):**
- Running a simple `drop_duplicates()` only catches **1,133** exact duplicate rows. After converting **102,224 UTC (`legacy_pos`) timestamps (+05:30 to IST)** and normalizing **13 city spellings down to 4**, deduplicating on `order_id` removes **3,702** total duplicate rows — catching **2,569 hidden cross-system/variant duplicates**!
- Fixing UTC→IST also prevents **12,164 orders** from landing in the wrong Day/Night bucket (without the fix, night orders look like 23,837 instead of the true **29,343**).
- Bonus catch: refund rows have a **`-R` suffix** (`O0306630-R`) and are stamped **exactly +6 hours** after the order, so linking via base `order_id` prevents **all 1,357 night refunds** from being misclassified as day refunds.

---

### Q: Walkthrough Question 2 — How did you compute contribution margin?
**A:** Using the exact formula from `cost_sheet.json` and `cost_rider_by_hour.csv`:
`Contribution Margin = [0.22 × (GMV − discount) + delivery_fee] − rider_cost_by_hour − ₹7 packaging − night_store_cost`
- Night store cost = **₹2,300 × 16 night-enabled stores × 56 launch nights = ₹20,60,800** (`₹70.23/order` spread across 29,343 night orders).
- Even though all 896 store-nights had ≥1 order in this dataset, our SQL query uses a `CROSS JOIN` between `night_enabled` stores and all 56 launch dates so **zero-order store-nights are structurally guaranteed to be included**.
- We also ran a sensitivity check subtracting 22% margin (night CM: **−₹24.36**) and 100% write-off (**−₹34.44**) of refunded GMV.

---

### Q: Walkthrough Question 3 — Could the experiment result still be wrong?
**A:** Yes — here are 4 honest checks we ran and limits we flagged:
1. **Novelty effect (the biggest trap!):** Reporting only the pooled +14.85% lift is wrong for long-term planning because lift decayed −4.26 pp/week down to **−0.03% (p = 0.99)** by Week 8.
2. **SUTVA / rider interference:** Free-delivery and control users share the **same 16 stores and riders** — extra Week-1 free-delivery demand could slightly slow down or crowd out control orders.
3. **Tiny signup-date imbalance:** SRM passed (p = 0.34), city passed (p = 0.49), pre-launch orders passed (p = 0.83), and pre-launch GMV passed (p = 0.53), though `signup_date` differed by 2.95 days (p = 0.009 due to N = 42,000 — practically tiny).
4. **8-week window:** Very slow multi-quarter habit effects cannot be ruled out, though Week 8 convergence makes that unlikely for a pure fee waiver.

---

### Q: Where did AI fail during the project, and how was it caught (M7)?
**A:** In the first pass of `src/profile_data.py`, joining `REFUNDED` rows directly on `order_id = order_id` returned **0 matched refunds**. Inspecting raw rows revealed the `-R` suffix (`O0306630-R` → `O0306630`) and the `+6h` refund timestamp offset. Stripping `-R` matched **100% (10,005/10,005)** of refunds. We also replaced `df.to_markdown()` (missing `tabulate`) and deprecated Streamlit `use_container_width=True`.
