# Pipeline Teardown

A Claude skill that turns a CRM deals export (HubSpot, Pipedrive, Salesforce, Attio, Close, Zoho or a spreadsheet, as CSV or XLSX) into a pipeline teardown you can act on this week: the three biggest leaks ranked by value at risk, each with a fix, plus stage conversion, stuck deals and a 0-100 data-hygiene score. It also writes an interactive HTML report that works offline.

Everything runs locally with the Python standard library. The skill reads only the file you give it, makes no network calls, needs no API keys and sends nothing anywhere.

Ask Claude something like "Here's our deals export. Where is the pipeline leaking?" and attach the file.

Source, examples and tests: https://github.com/onedoorz7/pipeline-teardown

Made by EA Analytics (https://ea-analytics.com). MIT license.
