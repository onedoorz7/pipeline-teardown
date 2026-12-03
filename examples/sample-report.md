# Pipeline Teardown

_`sample-hubspot-deals.csv` · 140 deals · measured on 2026-12-02 · Pipeline Teardown v1.0.0_

## Headline numbers

| | |
|---|---|
| Open deals | 68 ($1.1M) |
| Won / lost | 7 / 65 |
| Win rate (won ÷ closed) | 10% |
| Average won deal | $12K |
| Median sales cycle (won) | 75 days |
| Stuck deals | 37 |
| Data hygiene score | 83/100 (B) |

## The 3 biggest leaks

**1. 13 open deals ($253K) had no activity for 30+ days.**  
Deals that go quiet rarely come back on their own. This is the pipeline you think you have but don't.  
_Fix:_ Send one real next-step message to each this week. Close out anything with no reply in 2 weeks.

**2. Only 30% of deals move from Presentation Scheduled to Decision Maker Bought-In.**  
This is the weakest step in the funnel: 40 of 57 deals stopped here. Fixing the biggest drop usually beats adding more leads at the top.  
_Fix:_ Read the last 10 deals that stalled at Presentation Scheduled. Look for one shared cause (wrong fit, no champion, pricing) and fix the entry rule or the next step for that stage.

**3. 24 open deals ($317K) are older than 2x your typical won cycle (75 days).**  
Deals this old almost never close. Keeping them open inflates coverage and hides how much new pipeline you really need.  
_Fix:_ Close them as lost with a reason, and keep a 'revive' list if you want to try again next quarter.

## Where open deals sit

Stage order: stage history.

| Stage | Deals | Value | Median age (days) | Median days in stage |
|---|---:|---:|---:|---:|
| Appointment Scheduled | 18 | $300K | 78 | 78 |
| Qualified To Buy | 20 | $337K | 98 | 86 |
| Presentation Scheduled | 22 | $307K | 84 | 60 |
| Decision Maker Bought-In | 3 | $12K | 71 | 38 |
| Contract Sent | 5 | $114K | 69 | 15 |

## Stage conversion

Built from the stage-entry dates in the export: how many deals ever reached each stage, and how many moved on.

| Stage | Deals that reached it | Moved to next stage |
|---|---:|---:|
| Appointment Scheduled | 140 | 71% |
| Qualified To Buy | 100 | 57% |
| Presentation Scheduled | 57 | 30% |
| Decision Maker Bought-In | 17 | 76% |
| Contract Sent | 13 | 54% |
| Won | 7 |  |

**Where lost deals stopped:** Qualified To Buy (23), Appointment Scheduled (22), Presentation Scheduled (18), Decision Maker Bought-In (1), Contract Sent (1).

## Stuck deals

Open deals that look stuck, biggest first (showing 15 of 37).

| Deal | Stage | Amount | Owner | Why it's flagged |
|---|---|---:|---|---|
| Vector Health | Presentation Scheduled | $45K | Dana Levi | close date passed 2 days ago |
| Cedar Analytics | Appointment Scheduled | $45K | Dana Levi | no activity for 75 days |
| Pixel Logistics | Qualified To Buy | $45K | — | no activity for 119 days |
| Atlas Pay | Qualified To Buy | $30K | Dana Levi | no activity for 55 days; close date passed 215 days ago; 267 days in this stage (typical: 86); open 278 days, over 2x a typical won cycle |
| Vector Analytics | Qualified To Buy | $30K | Dana Levi | close date passed 194 days ago; 259 days in this stage (typical: 86); open 279 days, over 2x a typical won cycle |
| Bluebird Labs | Appointment Scheduled | $30K | Dana Levi | close date passed 201 days ago; 239 days in this stage (typical: 78); open 239 days, over 2x a typical won cycle |
| Vector AI | Presentation Scheduled | $30K | Alex Park | 164 days in this stage (typical: 60); open 174 days, over 2x a typical won cycle |
| Harbor Logistics | Presentation Scheduled | $24K | Dana Levi | no activity for 141 days; 256 days in this stage (typical: 60); open 290 days, over 2x a typical won cycle |
| Onyx HR | Appointment Scheduled | $24K | — | 196 days in this stage (typical: 78); open 196 days, over 2x a typical won cycle |
| Lumen Health | Contract Sent | $24K | Dana Levi | no activity for 65 days |
| Orbit Cloud | Qualified To Buy | $18K | — | no activity for 32 days; 291 days in this stage (typical: 86); open 295 days, over 2x a typical won cycle |
| Delta Security | Presentation Scheduled | $18K | Dana Levi | 222 days in this stage (typical: 60); open 247 days, over 2x a typical won cycle |
| Quartz Labs | Appointment Scheduled | $18K | Dana Levi | 235 days in this stage (typical: 78); open 235 days, over 2x a typical won cycle |
| Nimbus Labs | Contract Sent | $18K | Sam Cohen | 254 days in this stage (typical: 15); open 310 days, over 2x a typical won cycle |
| Polar Analytics | Qualified To Buy | $18K | Alex Park | 310 days in this stage (typical: 86); open 326 days, over 2x a typical won cycle |

## Data hygiene score

**83/100 (B).** A pipeline report is only as good as the fields under it.

| Check | Weight | Result |
|---|---:|---:|
| Open deals have an amount | 25 | 78% (53/68) |
| Open deals have a future close date | 20 | 75% (51/68) |
| Open deals touched in the last 30 days | 20 | 81% (55/68) |
| Deals have an owner | 10 | 94% (132/140) |
| Deals have a created date | 10 | 100% (140/140) |
| Lost deals have a lost reason | 10 | 85% (55/65) |
| No duplicate deal names | 5 | 91% (128/140) |

## What this export could and couldn't show

Columns used: name → `Deal Name`, stage → `Deal Stage`, amount → `Amount`, created → `Create Date`, close → `Close Date`, owner → `Deal owner`, activity → `Last Activity Date`, lost_reason → `Closed Lost Reason`, pipeline → `Pipeline`. Stage history columns: 7.

---

Made with **Pipeline Teardown**, a free skill by [EA Analytics](https://ea-analytics.com). Want a human to go through this with you, or to fix the leaks for you? [Book a free 30-minute teardown call](https://ea-analytics.com/contact?utm_source=pipeline-teardown&utm_medium=skill#book).
