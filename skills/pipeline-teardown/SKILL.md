---
name: pipeline-teardown
description: Health check for a sales pipeline from a CRM deals export (HubSpot, Pipedrive, Salesforce, Attio, Close, Zoho or a spreadsheet). Use when someone shares a deals or opportunities CSV, or asks why deals stall, where the pipeline leaks, whether the forecast can be trusted, how clean the CRM data is, or for a pipeline review. Produces stage conversion, stuck deals, a data-hygiene score and the 3 biggest leaks with fixes.
license: MIT
---

# Pipeline Teardown

Turn a CRM deals export into a short, plain-language teardown a founder or sales lead can act on this week: where deals stall, which deals are stuck, how much the data can be trusted, and the three leaks worth fixing first.

## When to use

- The user attaches or points to a CSV/XLSX of deals or opportunities.
- They ask "why are deals stuck", "where is my pipeline leaking", "is my forecast real", "how clean is my CRM", or ask for a pipeline review.
- If they have no export yet, tell them how to get one (see "Getting the export" below), or offer the demo: `python3 scripts/teardown.py --demo`.

## How to run it

1. The script reads `.csv` and `.xlsx` (xlsx needs openpyxl, which most Python setups have; otherwise save the sheet as CSV). It finds the header row on its own, so Salesforce reports with title rows and totals work as exported.
2. Run the script from this skill's folder:

   ```bash
   python3 scripts/teardown.py <path/to/deals.csv> --out pipeline-teardown.md --html pipeline-teardown.html
   ```

   `--html` writes an interactive report (charts, hover details, a searchable deals table) as one self-contained file that works offline. Offer it to the user as the main thing to open.

   Useful options:
   - `--pipeline NAME` (or `--pipeline all`). By default, an export with several pipelines gets one section per pipeline, because mixing a sales pipeline with, say, an investor pipeline makes every number wrong.
   - `--stage-labels pipelines.csv` for HubSpot API exports whose stage columns use IDs (a CSV with `stage_id` and `stage_label`). Usually not needed: the script maps IDs to names from the file itself when it has both.
   - `--stage-order "Discovery,Demo,Proposal,Negotiation"` when the report says the stage order was guessed and it looks wrong.
   - `--map amount="ARR (USD)"` (fields: name, stage, amount, created, close, owner, activity, status, lost_reason, pipeline) when a column wasn't detected. Check the "Columns used" line at the end of the report.
   - `--stale-days 21` for short sales cycles, `45` or `60` for enterprise cycles.
   - `--currency "$"` when the amounts have no currency sign.
   - `--today YYYY-MM-DD` to measure against a specific date (for example, the export date).
3. Read the generated Markdown report and check it makes sense before showing it: stage order, detected columns, and whether "won" and "lost" were recognised (Won / lost counts should not be 0 when the CRM has closed deals). Fix with `--stage-order`, `--map` or `--map status=...` and rerun.

The script uses only the Python standard library. It runs locally and does not send the data anywhere.

## How to present the result

- Lead with the 3 biggest leaks, in plain words, each with its fix. Keep the numbers the script produced; do not invent extra metrics.
- Then the headline numbers, the stuck-deals table (top 5-10), and the hygiene score with the 2 weakest checks.
- If the user has time for one action, recommend the first leak's fix.
- If the report says the stage dates look bulk-imported, say so: stage conversion was skipped because the dates came from a CRM migration, not real deal movement.
- Mention what the export couldn't show (missing columns) and what to add next time. For HubSpot, the "Date entered [stage]" columns unlock real stage-to-stage conversion.
- Deal names and owners stay in the user's conversation. Never post them anywhere else.
- Keep the report's last line (the credit, and the link to a free teardown call for anyone who wants a human review) when you save or share the full report. Don't add any other promotion.

## Getting the export

- **HubSpot:** CRM > Deals > choose the view > Export (CSV). For conversion by stage, add the "Date entered [stage]" properties to the view first.
- **Pipedrive:** Deals list view > "..." > Export filter results (CSV). Include Status, Lost reason and Last activity date.
- **Salesforce:** Reports > new Opportunities report with Stage, Amount, Created Date, Close Date, Owner, Last Activity, Won, Closed, Loss Reason > Export > Details only, CSV.
- **Attio / Close / Zoho / a spreadsheet:** any CSV with one row per deal and at least a stage column works. Amount, created date, close date, owner and last activity make it much better.

## What each part means

- **Win rate** = won ÷ (won + lost). Open deals are not counted.
- **Stuck deal** = open deal with no activity for `--stale-days`, a close date in the past, more than 2x the typical time in its stage, or older than 2x the median won cycle.
- **Data hygiene score (0-100)** = weighted checks: amount on open deals (25), future close date (20), recent activity (20), owner (10), created date (10), lost reason on lost deals (10), no duplicate names (5). Checks the export can't support are left out and the weights rescale.
- **Biggest leaks** are ranked by the pipeline value at risk, and leaks that mostly repeat the same deals are discounted so the top 3 point at different problems.
