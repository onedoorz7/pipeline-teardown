# Pipeline Teardown

A free Claude skill that turns a CRM deals export into a pipeline teardown you can act on this week.

Export your deals from HubSpot, Pipedrive, Salesforce, Attio, Close, Zoho or a spreadsheet, hand the CSV to Claude, and get:

- **The 3 biggest leaks**, ranked by the pipeline value at risk, each with a concrete fix
- **Headline numbers:** open pipeline, win rate, average won deal, median sales cycle
- **Stage conversion:** how many deals reach each stage and move on (when the export has stage history)
- **Stuck deals:** open deals with no activity, past close dates, or far longer in a stage than usual
- **A data-hygiene score (0-100)** that shows how far you can trust your pipeline numbers
- **An interactive HTML report**: charts with hover details, a map of quiet deals, and a searchable deals table, in one file that works offline

It is built for founders and first sales or RevOps hires at early-stage B2B companies who run the pipeline themselves and want a straight answer without a BI project.

**Your data stays on your machine.** The script uses only the Python standard library, reads the file locally and sends nothing anywhere. There are no API keys, accounts or dependencies.

## See it first

[`examples/sample-report.html`](examples/sample-report.html) (download and open it in a browser) and [`examples/sample-report.md`](examples/sample-report.md) are full reports run on [`examples/sample-hubspot-deals.csv`](examples/sample-hubspot-deals.csv), a synthetic HubSpot export. Every company, person and number in it is made up.

## Install

**Claude Code (plugin):**

```
/plugin marketplace add onedoorz7/pipeline-teardown
/plugin install ea-pipeline-teardown@ea-analytics
```

**Any agent that supports Agent Skills** (Claude Code, Codex, Cursor, Gemini CLI and others):

```
npx skills add onedoorz7/pipeline-teardown
```

**Claude.ai or the Claude desktop app:** download [`pipeline-teardown.zip`](https://github.com/onedoorz7/pipeline-teardown/releases/latest) from the latest release, then go to Customize > Skills > Upload a skill.

**No agent at all:** you only need Python 3.8+.

```
python3 skills/pipeline-teardown/scripts/teardown.py deals.csv --out report.md --html report.html
python3 skills/pipeline-teardown/scripts/teardown.py --demo   # try it on synthetic data
```

## Use

Attach your export and ask something like:

> Here's our HubSpot deals export. Where is the pipeline leaking?

> Run a pipeline teardown on deals.csv. Our cycles are long, so count a deal as stale after 45 days.

## Getting a good export

| CRM | How | Add these columns if you can |
|---|---|---|
| HubSpot | CRM > Deals > Export view (CSV) | "Date entered [stage]" for each stage, Last Activity Date, Closed Lost Reason |
| Pipedrive | Deals list > ... > Export filter results | Status, Lost reason, Last activity date |
| Salesforce | Opportunities report > Export > Details only (CSV) | Won, Closed, Last Activity, Loss Reason |
| Attio, Close, Zoho, sheets | Export the deals list as CSV | Stage, Amount, Created, Close date, Owner, Last activity |

CSV and XLSX both work, including Salesforce reports exported with their title rows and totals, and HubSpot API exports with stage IDs. Exports with several pipelines get one section per pipeline. Only a stage (or status) column is required. Every extra column unlocks more checks, and the report says which ones it skipped.

## Options

| Option | What it does |
|---|---|
| `--stage-order "A,B,C"` | Set the order of open stages when the guessed order is wrong |
| `--map field="Column"` | Point a field at a column the script missed: name, stage, amount, created, close, owner, activity, status, lost_reason, pipeline |
| `--stale-days N` | Days without activity before a deal counts as stale (default 30) |
| `--currency "$"` | Currency sign for the report |
| `--today YYYY-MM-DD` | Measure ages against a fixed date, such as the export date |
| `--html out.html` | Also write the interactive report |
| `--pipeline NAME` | Analyse one pipeline, or `all` to combine (default: each separately) |
| `--sheet NAME` | Worksheet to read in an .xlsx file |
| `--json out.json` | Also save the numbers as JSON |

## How the numbers work

- **Win rate** is won ÷ (won + lost). Open deals are left out.
- **Stuck** means any of: no activity for `--stale-days`, a close date in the past, more than 2x the typical time in its stage, or open for more than 2x the median won cycle.
- **Hygiene score** weights: amount on open deals 25, future close date 20, recent activity 20, owner 10, created date 10, lost reason 10, no duplicate names 5. Checks the export can't support are dropped and the rest rescale.
- **Leaks** are ranked by value at risk. A leak that mostly repeats deals already counted in a higher one is discounted, so the top 3 point at different problems.

## Does it work on real exports?

It has been run on real HubSpot (API export, 4 pipelines, 281 deals) and Salesforce (formatted opportunity report, 206 deals) data, which is how v1.1 learned to handle report headers, stage IDs, bulk-imported stage dates and several pipelines in one file. Those files are private and not in this repo. [`tests/`](tests/) holds synthetic files in each CRM's export format; run `python3 tests/run_tests.py` to check them.

## Want a human to look at it?

This skill is the self-serve version of the free pipeline teardown I do for founders. If you'd like someone to go through your report with you, or to fix the leaks for you, [book a free 30-minute call](https://ea-analytics.com/contact?utm_source=pipeline-teardown&utm_medium=github#book).

Made by [Elisha Amir](https://www.linkedin.com/in/elisha-amir) at [EA Analytics](https://ea-analytics.com): RevOps and pipeline analytics for founder-led B2B teams.

## License

MIT. Issues and pull requests are welcome, especially column mappings for CRMs the script doesn't recognise yet.
