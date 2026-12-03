#!/usr/bin/env python3
"""Pipeline Teardown: a local, read-only health check of a CRM deals export.

Reads a deals/opportunities CSV exported from HubSpot, Pipedrive, Salesforce,
Attio, Close, Zoho or a spreadsheet, and writes a Markdown report:
headline numbers, stage funnel, stuck deals, a data-hygiene score and the
three biggest leaks.

Standard library only. Nothing is sent anywhere: the file is read on this
machine and the report is written on this machine.

Usage:
  python3 teardown.py deals.csv [--out report.md] [--json out.json]
  python3 teardown.py --demo            # run on a built-in synthetic pipeline
Options:
  --today YYYY-MM-DD       date to measure ages against (default: today)
  --stale-days N           days without activity before a deal counts as stale (default 30)
  --stage-order "A,B,C"    open stages in pipeline order (default: inferred)
  --map field=Column       force a column mapping, e.g. --map amount="ARR (USD)"
                           fields: name stage amount created close owner activity status lost_reason pipeline
  --currency SYMBOL        currency symbol for the report (default: inferred, else none)
"""

import argparse
import csv
import io
import json
import math
import random
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

VERSION = "1.0.0"
NUDGE_URL = "https://ea-analytics.com/contact?utm_source=pipeline-teardown&utm_medium=skill#book"

# ----------------------------------------------------------------------------
# Column detection
# ----------------------------------------------------------------------------

ALIASES = {
    "name": ["deal name", "deal title", "title", "opportunity name", "opportunity", "name", "deal", "record name", "company", "company name", "account name", "account"],
    "stage": ["deal stage", "stage", "dealstage", "opportunity stage", "stage name", "sales stage", "pipeline stage"],
    "amount": ["amount", "deal value", "value", "deal amount", "opportunity amount", "amount in company currency",
               "annual contract value", "acv", "arr", "total contract value", "tcv", "expected revenue", "deal size",
               "weighted amount"],
    "created": ["create date", "created date", "deal created", "created at", "created", "date created", "add time",
                "deal created on", "creation date", "created time", "created on"],
    "close": ["close date", "closed date", "expected close date", "deal close date", "close time", "won time",
              "closing date", "target close date", "estimated close date"],
    "owner": ["deal owner", "owner", "opportunity owner", "assigned to", "sales rep", "account executive",
              "owner name", "user", "rep"],
    "activity": ["last activity date", "last activity", "last contacted", "last engagement date", "last activity date time",
                 "last activity at", "last interaction", "last touch", "next activity date", "last modified date",
                 "last modified", "updated at", "update time", "modified date", "last updated"],
    "status": ["status", "deal status", "outcome", "is won", "won", "result"],
    "lost_reason": ["closed lost reason", "lost reason", "loss reason", "reason lost", "closed lost reason category"],
    "pipeline": ["pipeline", "deal pipeline", "sales pipeline"],
}
# Activity columns that describe edits rather than real activity: used only as a fallback.
WEAK_ACTIVITY = {"last modified date", "last modified", "updated at", "update time", "modified date", "last updated"}

STAGE_ENTRY_RE = re.compile(r"^date entered\s*[\"'“”]?(.+?)[\"'“”]?\s*$", re.I)


def norm(h):
    h = (h or "").strip().lower().replace("﻿", "")
    h = re.sub(r"^(deal|opportunity|record)\s*[-–:]\s*", r"\1 ", h)  # Pipedrive "Deal - Stage"
    h = re.sub(r"[^a-z0-9]+", " ", h).strip()
    return h


def detect_columns(headers, overrides):
    found, used = {}, set()
    normalized = {h: norm(h) for h in headers}
    for field, col in overrides.items():
        if col not in headers:
            raise SystemExit(f"--map {field}={col!r}: no such column. Columns are: {', '.join(headers)}")
        found[field] = col
        used.add(col)
    for field, aliases in ALIASES.items():
        if field in found:
            continue
        for alias in aliases:  # alias order = preference
            for h in headers:
                if h in used:
                    continue
                n = normalized[h]
                if n == alias or n == "deal " + alias or n == "opportunity " + alias:
                    found[field] = h
                    used.add(h)
                    break
            if field in found:
                break
    # Stage entry columns (HubSpot "Date entered 'Stage (Pipeline)'")
    entries = {}
    for h in headers:
        m = STAGE_ENTRY_RE.match(h.strip())
        if m:
            label = re.sub(r"\s*\([^)]*\)\s*$", "", m.group(1)).strip()
            entries[label] = h
    return found, entries


# ----------------------------------------------------------------------------
# Value parsing
# ----------------------------------------------------------------------------

DATE_FORMATS = ["%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d",
                "%m/%d/%Y", "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M %p", "%m/%d/%y", "%d/%m/%Y", "%d/%m/%Y %H:%M",
                "%d/%m/%y", "%d.%m.%Y", "%d.%m.%Y %H:%M", "%d-%m-%Y", "%b %d, %Y", "%d %b %Y", "%B %d, %Y"]


def _try(fmt, s):
    try:
        return datetime.strptime(s, fmt).date()
    except ValueError:
        return None


def _clean_date(s):
    s = (s or "").strip()
    if not s:
        return ""
    s = re.sub(r"(\.\d+)?(Z|[+-]\d{2}:?\d{2})$", "", s)  # ISO tz / millis
    s = re.sub(r"\s+(GMT|UTC).*$", "", s)
    return s


def pick_date_format(values):
    """Choose the format that parses the most values in a column (handles day/month order)."""
    sample = [_clean_date(v) for v in values if _clean_date(v)][:500]
    if not sample:
        return None
    best, best_n = None, 0
    for fmt in DATE_FORMATS:
        n = sum(1 for v in sample if _try(fmt, v))
        if n > best_n:
            best, best_n = fmt, n
    return best


def parse_date(s, fmt):
    s = _clean_date(s)
    if not s:
        return None
    d = _try(fmt, s) if fmt else None
    if d:
        return d
    for f in DATE_FORMATS[:5]:  # ISO-ish fallbacks
        d = _try(f, s)
        if d:
            return d
    return None


CURRENCY_SIGNS = {"$": "$", "€": "€", "£": "£", "₪": "₪", "usd": "$", "eur": "€", "gbp": "£", "ils": "₪", "nis": "₪"}


def parse_amount(s):
    s = (s or "").strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    t = re.sub(r"[^0-9,.\-]", "", s)
    if not t or t in "-.,":
        return None
    if "," in t and "." in t:
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif "," in t:
        parts = t.split(",")
        t = t.replace(",", "") if all(len(p) == 3 for p in parts[1:]) else t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def guess_currency(values):
    c = Counter()
    for v in values[:300]:
        low = (v or "").lower()
        for k, sym in CURRENCY_SIGNS.items():
            if k in low:
                c[sym] += 1
    return c.most_common(1)[0][0] if c else ""


# ----------------------------------------------------------------------------
# Deal model
# ----------------------------------------------------------------------------

WON_WORDS = re.compile(r"\b(closed\s*won|won|signed|customer|closed\s*-\s*won)\b", re.I)
LOST_WORDS = re.compile(r"\b(closed\s*lost|lost|disqualified|churned|dead|rejected|closed\s*-\s*lost|no\s*decision)\b", re.I)

STAGE_RANKS = [
    (re.compile(r"lead|new|inbound|prospect|mql|sql|backlog|cold", re.I), 1),
    (re.compile(r"contact|qualif|discover|intro|first call|connect|outreach|engaged", re.I), 2),
    (re.compile(r"meeting|demo|appointment|scheduled|presentation|evaluation|trial|pilot|poc|solution", re.I), 3),
    (re.compile(r"proposal|quote|pricing|offer|business case|sow", re.I), 4),
    (re.compile(r"negotiat|contract|legal|commit|decision|verbal|procurement|closing|signature", re.I), 5),
]


def status_of(row, cols):
    raw = (row.get(cols["status"], "") if "status" in cols else "").strip().lower()
    if raw in ("won", "true", "yes", "1", "closed won", "win"):
        return "won"
    if raw in ("lost", "closed lost", "loss"):
        return "lost"
    if raw in ("open", "active", "in progress"):
        return "open"
    if "status" in cols and norm(cols["status"]) in ("is won", "won") and raw in ("false", "no", "0"):
        stage_txt = row.get(cols.get("stage", ""), "")
        return "lost" if LOST_WORDS.search(stage_txt or "") else "open"
    stage = row.get(cols.get("stage", ""), "") or ""
    if LOST_WORDS.search(stage):
        return "lost"
    if WON_WORDS.search(stage):
        return "won"
    if raw in ("deleted",):
        return "deleted"
    return "open"


def load(path_or_text, overrides, is_text=False):
    if is_text:
        f = io.StringIO(path_or_text)
    else:
        raw = open(path_or_text, "rb").read()
        for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        f = io.StringIO(text)
    sample = f.read(4096)
    f.seek(0)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(f, dialect=dialect)
    headers = [h for h in (reader.fieldnames or []) if h is not None]
    rows = [r for r in reader if any((v or "").strip() for v in r.values() if isinstance(v, str))]
    cols, entries = detect_columns(headers, overrides)
    if "stage" not in cols and "status" not in cols:
        raise SystemExit("Could not find a stage or status column. Use --map stage=\"Your Column\". "
                         f"Columns found: {', '.join(headers)}")
    fmts = {}
    for field in ("created", "close", "activity"):
        if field in cols:
            fmts[field] = pick_date_format([r.get(cols[field], "") for r in rows])
    entry_fmts = {lab: pick_date_format([r.get(h, "") for r in rows]) for lab, h in entries.items()}
    currency = guess_currency([r.get(cols["amount"], "") for r in rows]) if "amount" in cols else ""
    cur_col = next((h for h in headers if norm(h) in ("currency", "deal currency", "opportunity currency", "currency code")), None)
    if not currency and cur_col:
        currency = guess_currency([r.get(cur_col, "") for r in rows])
    deals = []
    for i, r in enumerate(rows):
        d = {
            "name": (r.get(cols["name"], "") if "name" in cols else "").strip() or f"Deal #{i + 1}",
            "stage": (r.get(cols["stage"], "") if "stage" in cols else "").strip() or "(no stage)",
            "amount": parse_amount(r.get(cols["amount"], "")) if "amount" in cols else None,
            "created": parse_date(r.get(cols["created"], ""), fmts.get("created")) if "created" in cols else None,
            "close": parse_date(r.get(cols["close"], ""), fmts.get("close")) if "close" in cols else None,
            "owner": (r.get(cols["owner"], "") if "owner" in cols else "").strip(),
            "activity": parse_date(r.get(cols["activity"], ""), fmts.get("activity")) if "activity" in cols else None,
            "lost_reason": (r.get(cols["lost_reason"], "") if "lost_reason" in cols else "").strip(),
            "pipeline": (r.get(cols["pipeline"], "") if "pipeline" in cols else "").strip(),
            "entered": {lab: parse_date(r.get(h, ""), entry_fmts[lab]) for lab, h in entries.items()},
        }
        d["status"] = status_of(r, cols)
        if d["status"] == "deleted":
            continue
        deals.append(d)
    return deals, cols, entries, headers, currency


# ----------------------------------------------------------------------------
# Analysis helpers
# ----------------------------------------------------------------------------

def money(v, cur):
    if v is None:
        return "n/a"
    a = abs(v)
    if a >= 1_000_000:
        s = f"{a / 1_000_000:.1f}M"
    elif a >= 10_000:
        s = f"{a / 1000:.0f}K"
    elif a >= 1000:
        s = f"{a / 1000:.1f}K"
    else:
        s = f"{a:.0f}"
    return ("-" if v < 0 else "") + f"{cur}{s}"


def deals_n(n):
    return f"{n} open deal" + ("" if n == 1 else "s")


def pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def stage_rank(stage):
    if LOST_WORDS.search(stage):
        return 10
    if WON_WORDS.search(stage):
        return 9
    for rx, rank in STAGE_RANKS:
        if rx.search(stage):
            return rank
    return 3.5


def order_stages(deals, explicit, entries):
    open_stages = [s for s, _ in Counter(d["stage"] for d in deals if d["status"] == "open").most_common()]
    if explicit:
        wanted = [s.strip() for s in explicit.split(",") if s.strip()]
        rest = [s for s in open_stages if s not in wanted]
        return wanted + rest, "you gave"
    if entries:
        # Order entry columns by median entry date relative to created date.
        offs = {}
        for lab in entries:
            ds = [(d["entered"][lab] - d["created"]).days for d in deals if d["entered"].get(lab) and d["created"]]
            if ds:
                offs[lab] = statistics.median(ds)
        entry_order = [lab for lab in sorted(offs, key=lambda k: (offs[k], stage_rank(k)))
                       if not WON_WORDS.search(lab) and not LOST_WORDS.search(lab)]
        rest = [s for s in open_stages if s not in entry_order]
        return entry_order + sorted(rest, key=stage_rank), "stage history"
    return sorted(open_stages, key=lambda s: (stage_rank(s), s)), "guessed from stage names"


def analyse(deals, cols, entries, today, stale_days, stage_order_arg, currency):
    open_ = [d for d in deals if d["status"] == "open"]
    won = [d for d in deals if d["status"] == "won"]
    lost = [d for d in deals if d["status"] == "lost"]
    has = {k: k in cols for k in ("amount", "created", "close", "owner", "activity", "lost_reason")}
    activity_weak = has["activity"] and norm(cols["activity"]) in WEAK_ACTIVITY

    for d in deals:
        d["age"] = (today - d["created"]).days if d["created"] else None
        d["idle"] = (today - d["activity"]).days if d["activity"] else None
        # days in current stage, when stage history exists
        cur = d["entered"].get(d["stage"]) if entries else None
        d["in_stage"] = (today - cur).days if cur else None

    closed = len(won) + len(lost)
    win_rate = len(won) / closed if closed else None
    won_amounts = [d["amount"] for d in won if d["amount"]]
    cycle = [(d["close"] - d["created"]).days for d in won if d["close"] and d["created"] and d["close"] >= d["created"]]
    open_value = sum(d["amount"] or 0 for d in open_)

    stages, order_src = order_stages(deals, stage_order_arg, entries)

    # --- snapshot of open pipeline by stage
    by_stage = []
    for s in stages:
        ds = [d for d in open_ if d["stage"] == s]
        if not ds:
            continue
        by_stage.append({
            "stage": s, "deals": len(ds), "value": sum(d["amount"] or 0 for d in ds),
            "median_age": med([d["age"] for d in ds]),
            "median_in_stage": med([d["in_stage"] for d in ds]),
        })

    # --- conversion funnel from stage history
    funnel = []
    if entries:
        idx = {s: i for i, s in enumerate(stages)}
        for i, s in enumerate(stages):
            reached = 0
            for d in deals:
                if d["entered"].get(s):
                    reached += 1
                elif d["status"] == "won":
                    reached += 1
                elif d["status"] == "open" and idx.get(d["stage"], -1) >= i:
                    reached += 1
                elif any(d["entered"].get(t) for t in stages[i + 1:]):
                    reached += 1
            funnel.append({"stage": s, "reached": reached})
        funnel.append({"stage": "Won", "reached": len(won)})
        for i in range(len(funnel) - 1):
            a, b = funnel[i]["reached"], funnel[i + 1]["reached"]
            funnel[i]["to_next"] = b / a if a else None
        # where lost deals died: furthest stage entered
        died = Counter()
        for d in lost:
            reached = [s for s in stages if d["entered"].get(s)]
            died[reached[-1] if reached else "(before first stage)"] += 1
    else:
        died = Counter(d["stage"] for d in lost) if lost else Counter()
        died = Counter() if all(LOST_WORDS.search(k) for k in died) else died

    # --- stuck deals
    stage_age_med = {r["stage"]: (r["median_in_stage"] if r["median_in_stage"] is not None else r["median_age"])
                     for r in by_stage}
    long_cycle = (2 * med(cycle)) if cycle else None
    stuck = []
    for d in open_:
        reasons = []
        if d["idle"] is not None and d["idle"] > stale_days:
            reasons.append(f"no activity for {d['idle']} days" if not activity_weak else f"not updated for {d['idle']} days")
        if d["close"] and d["close"] < today:
            reasons.append(f"close date passed {(today - d['close']).days} days ago")
        ref = d["in_stage"] if d["in_stage"] is not None else None
        m = stage_age_med.get(d["stage"])
        if ref is not None and m and ref > max(2 * m, 21):
            reasons.append(f"{ref} days in this stage (typical: {m:.0f})")
        if long_cycle and d["age"] is not None and d["age"] > max(long_cycle, 60):
            reasons.append(f"open {d['age']} days, over 2x a typical won cycle")
        if reasons:
            stuck.append({**d, "reasons": reasons})
    stuck.sort(key=lambda d: (-(d["amount"] or 0), -len(d["reasons"])))

    # --- hygiene score
    checks = []

    def check(label, weight, passed, total, applicable=True):
        if applicable and total:
            checks.append({"label": label, "weight": weight, "rate": passed / total, "passed": passed, "total": total})
        else:
            checks.append({"label": label, "weight": weight, "rate": None, "passed": 0, "total": 0})

    n_open = len(open_)
    check("Open deals have an amount", 25, sum(1 for d in open_ if d["amount"]), n_open, has["amount"])
    check("Open deals have a future close date", 20, sum(1 for d in open_ if d["close"] and d["close"] >= today), n_open, has["close"])
    check(f"Open deals touched in the last {stale_days} days", 20,
          sum(1 for d in open_ if d["idle"] is not None and d["idle"] <= stale_days), n_open, has["activity"])
    check("Deals have an owner", 10, sum(1 for d in deals if d["owner"]), len(deals), has["owner"])
    check("Deals have a created date", 10, sum(1 for d in deals if d["created"]), len(deals), has["created"])
    check("Lost deals have a lost reason", 10, sum(1 for d in lost if d["lost_reason"]), len(lost), has["lost_reason"] and bool(lost))
    names = Counter(d["name"].strip().lower() for d in deals)
    dupes = sum(c for c in names.values() if c > 1)
    check("No duplicate deal names", 5, len(deals) - dupes, len(deals))
    scored = [c for c in checks if c["rate"] is not None]
    wsum = sum(c["weight"] for c in scored)
    hygiene = round(sum(c["weight"] * c["rate"] for c in scored) / wsum * 100) if wsum else None

    # --- leak candidates, ranked by value at risk (share of open pipeline) with a floor for count-based issues
    leaks = []
    avg_won = statistics.mean(won_amounts) if won_amounts else (statistics.mean([d["amount"] for d in open_ if d["amount"]]) if any(d["amount"] for d in open_) else 0)
    past_due = [d for d in open_ if d["close"] and d["close"] < today]
    if past_due:
        v = sum(d["amount"] or 0 for d in past_due)
        leaks.append({"key": "past_due", "ids": {id(d) for d in past_due}, "impact": v or len(past_due) * avg_won,
                      "title": f"{deals_n(len(past_due))} ({money(v, currency)}) " + ("has" if len(past_due) == 1 else "have") + " a close date in the past",
                      "why": "The forecast counts these as closing, but the date already passed. Either they slipped or they are dead, and either way the forecast is overstated.",
                      "fix": "In one 30-minute review, give each a new close date with a next step, or mark it lost with a reason."})
    if has["activity"]:
        stale = [d for d in open_ if d["idle"] is not None and d["idle"] > stale_days]
        if stale:
            v = sum(d["amount"] or 0 for d in stale)
            leaks.append({"key": "stale", "ids": {id(d) for d in stale}, "impact": (v or len(stale) * avg_won) * 0.9,
                          "title": f"{deals_n(len(stale))} ({money(v, currency)}) had no activity for {stale_days}+ days",
                          "why": "Deals that go quiet rarely come back on their own. This is the pipeline you think you have but don't.",
                          "fix": "Send one real next-step message to each this week. Close out anything with no reply in 2 weeks."})
    no_amount = [d for d in open_ if not d["amount"]]
    if has["amount"] and no_amount and n_open and len(no_amount) / n_open >= 0.1:
        leaks.append({"key": "no_amount", "ids": {id(d) for d in no_amount}, "impact": len(no_amount) * avg_won * 0.6,
                      "title": f"{len(no_amount)} of {n_open} open deals ({pct(len(no_amount) / n_open)}) " + ("has" if len(no_amount) == 1 else "have") + " no amount",
                      "why": "Without amounts the pipeline total and the forecast are guesses, and you can't see which deals deserve the most time.",
                      "fix": "Make amount required from the qualification stage on. Use a typical deal size as a placeholder until pricing is known."})
    if funnel and len(funnel) > 2:
        steps = [(f["stage"], funnel[i + 1]["stage"], f.get("to_next"), f["reached"]) for i, f in enumerate(funnel[:-1])
                 if f.get("to_next") is not None and f["reached"] >= 5]
        if steps:
            a, b, conv, n = min(steps, key=lambda x: x[2])
            if conv < 0.5:
                lost_here = n - round(n * conv)
                leaks.append({"key": "funnel_drop", "impact": lost_here * avg_won * 0.4,
                              "title": f"Only {pct(conv)} of deals move from {a} to {b}",
                              "why": f"This is the weakest step in the funnel: {lost_here} of {n} deals stopped here. Fixing the biggest drop usually beats adding more leads at the top.",
                              "fix": f"Read the last 10 deals that stalled at {a}. Look for one shared cause (wrong fit, no champion, pricing) and fix the entry rule or the next step for that stage."})
    if long_cycle:
        zombies = [d for d in open_ if d["age"] is not None and d["age"] > max(long_cycle, 60)]
        if zombies:
            v = sum(d["amount"] or 0 for d in zombies)
            leaks.append({"key": "zombies", "ids": {id(d) for d in zombies}, "impact": (v or len(zombies) * avg_won) * 0.7,
                          "title": f"{deals_n(len(zombies))} ({money(v, currency)}) " + ("is" if len(zombies) == 1 else "are") + f" older than 2x your typical won cycle ({med(cycle):.0f} days)",
                          "why": "Deals this old almost never close. Keeping them open inflates coverage and hides how much new pipeline you really need.",
                          "fix": "Close them as lost with a reason, and keep a 'revive' list if you want to try again next quarter."})
    if by_stage and n_open >= 8:
        top = max(by_stage, key=lambda r: r["deals"])
        if top["deals"] / n_open > 0.5 and len(by_stage) > 1:
            leaks.append({"key": "pileup", "impact": top["value"] * 0.4 or top["deals"] * avg_won * 0.4,
                          "title": f"{pct(top['deals'] / n_open)} of open deals sit in one stage: {top['stage']}",
                          "why": "A pile-up in one stage means deals enter but don't leave. The stage either has no clear exit rule or is a parking lot.",
                          "fix": f"Write a one-line exit rule for {top['stage']} (what must be true to move on) and review every deal in it against that rule."})
    if lost and has["lost_reason"]:
        missing = sum(1 for d in lost if not d["lost_reason"])
        if missing / len(lost) > 0.4 and len(lost) >= 5:
            leaks.append({"key": "no_reason", "impact": missing * avg_won * 0.3,
                          "title": f"{pct(missing / len(lost))} of lost deals have no lost reason",
                          "why": "Lost reasons are the cheapest market research you have. Without them you can't tell a pricing problem from a targeting problem.",
                          "fix": "Make lost reason a required picklist with 5-7 options, and review the split once a month."})
    if win_rate is not None and closed >= 10 and win_rate < 0.15 and not any(l["key"] == "funnel_drop" for l in leaks):
        leaks.append({"key": "win_rate", "impact": len(lost) * avg_won * 0.2,
                      "title": f"Win rate is {pct(win_rate)} ({len(won)} won of {closed} closed)",
                      "why": "A low win rate usually means too many poor-fit deals enter the pipeline, which eats selling time.",
                      "fix": "Compare won vs lost deals by source, size and segment, and tighten who gets a pipeline slot."})
    owners = Counter()
    for d in open_:
        if d["owner"]:
            owners[d["owner"]] += d["amount"] or 0
    if len(owners) > 1 and open_value and n_open >= 8:
        o, v = owners.most_common(1)[0]
        if v / open_value > 0.6:
            leaks.append({"key": "concentration", "impact": v * 0.15,
                          "title": f"One owner holds {pct(v / open_value)} of open pipeline value",
                          "why": "If that person is out or leaves, the pipeline stalls. It can also mean deals aren't being reassigned.",
                          "fix": "Check that each big deal has a backup contact on your side and that new deals are routed evenly."})
    # Pick the top 3 greedily, discounting leaks that mostly repeat deals already counted.
    chosen, seen, pool = [], set(), list(leaks)
    while pool and len(chosen) < 3:
        def adj(l):
            ids = l.get("ids")
            if not ids:
                return l["impact"]
            return l["impact"] * (1 - len(ids & seen) / len(ids))
        best = max(pool, key=adj)
        if adj(best) <= 0:
            break
        pool.remove(best)
        chosen.append(best)
        seen |= best.get("ids", set())
    leaks.sort(key=lambda l: -l["impact"])

    missing_cols = [f for f in ("amount", "created", "close", "owner", "activity", "lost_reason") if not has[f]]

    return {
        "counts": {"total": len(deals), "open": n_open, "won": len(won), "lost": len(lost)},
        "open_value": open_value, "win_rate": win_rate,
        "avg_won": statistics.mean(won_amounts) if won_amounts else None,
        "median_cycle": med(cycle), "won_value": sum(won_amounts),
        "by_stage": by_stage, "funnel": funnel, "died": died, "order_src": order_src,
        "stuck": stuck, "checks": checks, "hygiene": hygiene,
        "leaks": [{k: v for k, v in l.items() if k != "ids"} for l in chosen],
        "all_leaks": [{k: v for k, v in l.items() if k != "ids"} for l in leaks],
        "missing_cols": missing_cols, "activity_weak": activity_weak,
    }


# ----------------------------------------------------------------------------
# Report
# ----------------------------------------------------------------------------

def grade(score):
    if score is None:
        return "n/a"
    return "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 45 else "F"


def render(a, cols, entries, source, today, stale_days, cur):
    c = a["counts"]
    L = []
    L.append("# Pipeline Teardown")
    L.append("")
    L.append(f"_{source} · {c['total']} deals · measured on {today.isoformat()} · Pipeline Teardown v{VERSION}_")
    L.append("")
    L.append("## Headline numbers")
    L.append("")
    L.append("| | |")
    L.append("|---|---|")
    L.append(f"| Open deals | {c['open']} ({money(a['open_value'], cur)}) |")
    L.append(f"| Won / lost | {c['won']} / {c['lost']} |")
    L.append(f"| Win rate (won ÷ closed) | {pct(a['win_rate'])} |")
    L.append(f"| Average won deal | {money(a['avg_won'], cur)} |")
    cyc = "n/a" if a["median_cycle"] is None else f"{a['median_cycle']:.0f} days"
    L.append(f"| Median sales cycle (won) | {cyc} |")
    L.append(f"| Stuck deals | {len(a['stuck'])} |")
    L.append(f"| Data hygiene score | {a['hygiene'] if a['hygiene'] is not None else 'n/a'}/100 ({grade(a['hygiene'])}) |")
    L.append("")

    L.append("## The 3 biggest leaks" if len(a["leaks"]) >= 3 else "## The biggest leaks")
    L.append("")
    if not a["leaks"]:
        L.append("No major leaks found in this export. Nice. The hygiene section below shows what to keep an eye on.")
    for i, l in enumerate(a["leaks"], 1):
        L.append(f"**{i}. {l['title']}.**  ")
        L.append(f"{l['why']}  ")
        L.append(f"_Fix:_ {l['fix']}")
        L.append("")

    L.append("## Where open deals sit")
    L.append("")
    L.append(f"Stage order: {a['order_src']}." + (" If it looks wrong, rerun with `--stage-order`." if a["order_src"] == "guessed from stage names" else ""))
    L.append("")
    has_in_stage = any(r["median_in_stage"] is not None for r in a["by_stage"])
    L.append("| Stage | Deals | Value | Median age (days)" + (" | Median days in stage |" if has_in_stage else " |"))
    L.append("|---|---:|---:|---:" + ("|---:|" if has_in_stage else "|"))
    for r in a["by_stage"]:
        age = "n/a" if r["median_age"] is None else f"{r['median_age']:.0f}"
        row = f"| {r['stage']} | {r['deals']} | {money(r['value'], cur)} | {age}"
        if has_in_stage:
            ins = "n/a" if r["median_in_stage"] is None else f"{r['median_in_stage']:.0f}"
            row += f" | {ins}"
        L.append(row + " |")
    L.append("")

    if a["funnel"]:
        L.append("## Stage conversion")
        L.append("")
        L.append("Built from the stage-entry dates in the export: how many deals ever reached each stage, and how many moved on.")
        L.append("")
        L.append("| Stage | Deals that reached it | Moved to next stage |")
        L.append("|---|---:|---:|")
        for f in a["funnel"]:
            L.append(f"| {f['stage']} | {f['reached']} | {pct(f.get('to_next')) if 'to_next' in f else ''} |")
        L.append("")
    if a["died"]:
        L.append("**Where lost deals stopped:** " + ", ".join(f"{k} ({v})" for k, v in a["died"].most_common(6)) + ".")
        L.append("")
    if not a["funnel"]:
        L.append("_No stage history in this export, so stage-to-stage conversion can't be measured. In HubSpot, add the \"Date entered [stage]\" columns to the export to get it._")
        L.append("")

    L.append("## Stuck deals")
    L.append("")
    if a["stuck"]:
        L.append(f"Open deals that look stuck, biggest first (showing {min(15, len(a['stuck']))} of {len(a['stuck'])}).")
        L.append("")
        L.append("| Deal | Stage | Amount | Owner | Why it's flagged |")
        L.append("|---|---|---:|---|---|")
        for d in a["stuck"][:15]:
            L.append(f"| {d['name'][:40]} | {d['stage']} | {money(d['amount'], cur)} | {d['owner'] or '—'} | {'; '.join(d['reasons'])} |")
    else:
        L.append("Nothing looks stuck. Every open deal has recent activity and a future close date.")
    L.append("")

    L.append("## Data hygiene score")
    L.append("")
    L.append(f"**{a['hygiene'] if a['hygiene'] is not None else 'n/a'}/100 ({grade(a['hygiene'])}).** A pipeline report is only as good as the fields under it.")
    L.append("")
    L.append("| Check | Weight | Result |")
    L.append("|---|---:|---:|")
    for ch in a["checks"]:
        res = "not in export" if ch["rate"] is None else f"{pct(ch['rate'])} ({ch['passed']}/{ch['total']})"
        L.append(f"| {ch['label']} | {ch['weight']} | {res} |")
    L.append("")
    if a["activity_weak"]:
        L.append(f"_Note: the only activity column found was `{cols['activity']}`, which tracks edits, not sales activity. Treat staleness as approximate._")
        L.append("")

    L.append("## What this export could and couldn't show")
    L.append("")
    used = ", ".join(f"{k} → `{v}`" for k, v in cols.items())
    L.append(f"Columns used: {used}." + (f" Stage history columns: {len(entries)}." if entries else ""))
    if a["missing_cols"]:
        L.append("")
        L.append("Not found, so those checks were skipped: " + ", ".join(a["missing_cols"]) + ". Add them to the export for a fuller teardown.")
    L.append("")
    L.append("---")
    L.append("")
    L.append("Made with **Pipeline Teardown**, a free skill by [EA Analytics](https://ea-analytics.com). "
             f"Want a human to go through this with you, or to fix the leaks for you? [Book a free 30-minute teardown call]({NUDGE_URL}).")
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------
# Demo data
# ----------------------------------------------------------------------------

def demo_csv(today, seed=7):
    """A synthetic HubSpot-style export. Every name and number is made up."""
    rnd = random.Random(seed)
    stages = ["Appointment Scheduled", "Qualified To Buy", "Presentation Scheduled", "Decision Maker Bought-In",
              "Contract Sent"]
    owners = ["Dana Levi", "Sam Cohen", "Alex Park"]
    reasons = ["Price", "No decision", "Went with competitor", "Bad timing", ""]
    prefixes = ["Acme", "Northwind", "Bluebird", "Orbit", "Kite", "Lumen", "Pixel", "Harbor", "Atlas", "Nimbus",
                "Cedar", "Quartz", "Vector", "Summit", "Ember", "Delta", "Maple", "Onyx", "Polar", "Zephyr"]
    suffixes = ["Labs", "Health", "Logistics", "AI", "Analytics", "Cloud", "Pay", "Security", "Robotics", "HR"]
    header = ["Record ID", "Deal Name", "Deal Stage", "Amount", "Create Date", "Close Date", "Deal owner",
              "Last Activity Date", "Closed Lost Reason", "Pipeline"] + [f'Date entered "{s} (Sales Pipeline)"' for s in stages] + \
             ['Date entered "Closed Won (Sales Pipeline)"', 'Date entered "Closed Lost (Sales Pipeline)"']
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    pass_rate = [0.7, 0.62, 0.35, 0.75, 0.6]  # Presentation -> Decision is the weak step
    combos = [f"{a} {b}" for a in prefixes for b in suffixes]
    rnd.shuffle(combos)
    for i in range(140):
        name = combos[i] if rnd.random() > 0.04 else combos[i - 1]  # a few real duplicates
        created = today - timedelta(days=rnd.randint(5, 330))
        amount = rnd.choice([6, 8, 9, 12, 15, 18, 24, 30, 45]) * 1000
        entered, t, outcome = {}, created, None
        for k, s in enumerate(stages):
            entered[s] = t
            if k == len(stages) - 1 or rnd.random() > pass_rate[k]:
                break
            t = t + timedelta(days=rnd.randint(4, 25))
        last = max(entered, key=lambda s: entered[s])
        reached_all = last == stages[-1]
        age = (today - created).days
        if reached_all and rnd.random() < 0.8 and age > 40:
            outcome = "won"
        elif age > 60 and rnd.random() < 0.55:
            outcome = "lost"
        close = None
        if outcome:
            close = min(today - timedelta(days=1), entered[last] + timedelta(days=rnd.randint(3, 30)))
        else:
            close = created + timedelta(days=rnd.randint(30, 120))
            if rnd.random() < 0.7:
                close = today + timedelta(days=rnd.randint(-10, 90))
        activity = (close if outcome else today - timedelta(days=int(rnd.expovariate(1 / 25))))
        stage = {"won": "Closed Won", "lost": "Closed Lost"}.get(outcome, last)
        if not outcome and rnd.random() < 0.15:
            amount = None
        owner = rnd.choices(owners, weights=[6, 3, 2])[0] if rnd.random() > 0.05 else ""
        row = [100000 + i, name, stage, "" if amount is None else amount, created.isoformat(),
               close.isoformat() if close and rnd.random() > 0.07 else "", owner,
               activity.isoformat() if activity <= today else today.isoformat(),
               rnd.choice(reasons) if outcome == "lost" else "", "Sales Pipeline"]
        row += [entered[s].isoformat() if s in entered else "" for s in stages]
        row += [close.isoformat() if outcome == "won" else "", close.isoformat() if outcome == "lost" else ""]
        w.writerow(row)
    return out.getvalue()


# ----------------------------------------------------------------------------

def main(argv=None):
    p = argparse.ArgumentParser(description="Local health check of a CRM deals export.")
    p.add_argument("csv", nargs="?", help="deals CSV export")
    p.add_argument("--out", help="write the Markdown report here (default: print)")
    p.add_argument("--json", help="also write the numbers as JSON here")
    p.add_argument("--today", help="YYYY-MM-DD (default: today)")
    p.add_argument("--stale-days", type=int, default=30)
    p.add_argument("--stage-order")
    p.add_argument("--map", action="append", default=[], metavar="FIELD=COLUMN")
    p.add_argument("--currency")
    p.add_argument("--demo", action="store_true", help="run on built-in synthetic data")
    p.add_argument("--write-demo", metavar="PATH", help="save the synthetic demo CSV to PATH and exit")
    args = p.parse_args(argv)

    today = datetime.strptime(args.today, "%Y-%m-%d").date() if args.today else date.today()
    overrides = {}
    for m in args.map:
        if "=" not in m:
            raise SystemExit(f"--map expects field=Column, got {m!r}")
        k, v = m.split("=", 1)
        if k not in ALIASES:
            raise SystemExit(f"--map: unknown field {k!r}. Fields: {', '.join(ALIASES)}")
        overrides[k] = v

    if args.write_demo:
        with open(args.write_demo, "w", newline="", encoding="utf-8") as f:
            f.write(demo_csv(today))
        print(f"Wrote synthetic demo export to {args.write_demo}")
        return
    if args.demo:
        deals, cols, entries, headers, cur = load(demo_csv(today), overrides, is_text=True)
        source = "Synthetic demo pipeline"
        cur = cur or "$"
    elif args.csv:
        deals, cols, entries, headers, cur = load(args.csv, overrides)
        source = f"`{args.csv.split('/')[-1]}`"
    else:
        p.error("give a CSV path, or --demo")
    if not deals:
        raise SystemExit("The file has no deal rows.")
    cur = args.currency if args.currency is not None else (cur or "")
    a = analyse(deals, cols, entries, today, args.stale_days, args.stage_order, cur)
    report = render(a, cols, entries, source, today, args.stale_days, cur)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"Report written to {args.out}")
    else:
        sys.stdout.write(report)
    if args.json:
        out = {k: v for k, v in a.items() if k not in ("stuck", "all_leaks", "died")}
        out["died"] = dict(a["died"])
        out["stuck"] = [{"name": d["name"], "stage": d["stage"], "amount": d["amount"], "owner": d["owner"],
                         "reasons": d["reasons"]} for d in a["stuck"]]
        out["columns"] = cols
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, default=str)


if __name__ == "__main__":
    main()
