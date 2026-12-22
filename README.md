# Retail profitability: quantified recommendations (SIMULATED data)

Fictional practice case, not a real client. All amounts are in unstated currency units.

## Question
Which three margin improvements should be pursued first, and what is each worth?

## Contents
| Path | What it is |
|---|---|
| input/ | Original supplied data and data dictionary, unchanged |
| scripts/analyze.py | Cleaning, constraint checks, KPIs, scenarios |
| scripts/run_tests.py | Validation cases |
| output/ | Cleaned orders, flagged rows, KPIs by group, ranked scenarios, metrics |
| tests/ | validation-results.csv, synthetic test inputs, logs |

The decision memo and presentation are separate documents delivered with this package.

All 9 validation cases passed on 2026-12-22 (tests/validation-results.csv).

## Reproduce
Python 3.13 and pandas 3.0.5 (`pip install pandas==3.0.5`). From this folder:

    python scripts/analyze.py input/retail-sales-raw.csv output
    python scripts/run_tests.py

## Original to output
1. 525 rows read; spaces trimmed and category capitalisation unified (9 labels changed).
2. 25 exact duplicate rows removed, leaving 500 orders.
3. 8 orders with blank unit_price excluded from money figures (38 units, 3,705.12 of cost). Not imputed.
4. 10 orders with date "invalid-date" kept, because no figure here depends on date.
5. KPIs on 492 orders, then scenarios on the orders not returned (or returned, for the returns proposal).

## Constraints (input is rejected if broken)
All eight columns and at least one row; non-blank order_id; no order_id with two different records;
region North/South/East/West; category Accessories/Electronics/Home/Office; whole quantity >= 1;
unit_price blank or > 0; unit_cost >= 0; returned 0 or 1. Cost above price is allowed.

## Definitions and assumptions
- Revenue = quantity x unit_price. Gross profit = quantity x (unit_price - unit_cost). Margin = gross profit / revenue.
- "Booked" includes returned orders. "Net" removes them and is the scenario baseline.
- Returned goods are assumed fully refunded and resaleable, with no handling cost. The data does not say.
- "Low margin" = unit margin below 30%.
- Return rate = returned orders / all 500 unique orders (40 / 500 = 8.0%), including the 8 without a price.
- Base cases: 3% unit-cost cut; 25% fewer returns; +2% price with 2% volume loss. These are chosen for
  illustration and are not estimated from the data.

## Decisions
- Proposals are ranked by base-case gross profit gain, not by margin percentage points.
- Proposals act at order level because category margins are close (33.6% to 36.2%).
- Exact duplicates are treated as repeated records, not repeat sales.

## Limitations
- One period (January to May 2026 where dated); impacts are not annualised.
- No product, supplier, customer or return-reason fields. Low-margin orders cannot be traced to products.
- No evidence on price elasticity, supplier willingness or achievable return reduction.
- Gross profit only: no shipping, handling, overhead or discount costs.
- The ranking is sensitive to the assumptions (see output/ranked_scenarios.csv and the memo).
- Return counts per category are small (7 to 14), so differences may be chance.

## Tools
Python and pandas, written and run with Claude (AI assistant).
