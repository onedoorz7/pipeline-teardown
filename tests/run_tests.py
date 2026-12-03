"""Run: python3 tests/run_tests.py  (no dependencies). Checks each CRM format parses as expected."""
import os, subprocess, sys, json, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "plugin", "skills", "pipeline-teardown", "scripts", "teardown.py")
FIX = os.path.join(HERE, "fixtures")


def run(args):
    with tempfile.TemporaryDirectory() as d:
        j = os.path.join(d, "out.json")
        h = os.path.join(d, "out.html")
        subprocess.run([sys.executable, SCRIPT, *args, "--json", j, "--html", h, "--today", "2026-12-02"],
                       check=True, capture_output=True)
        assert os.path.getsize(h) > 10000
        return json.load(open(j))


def counts(r):
    return (r["counts"]["open"], r["counts"]["won"], r["counts"]["lost"])


failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += not ok
    print(("PASS" if ok else "FAIL"), name, got if ok else f"got {got!r}, want {want!r}")


r = run(["--demo"])
check("demo: deals parsed", r["counts"]["total"], 140)
check("demo: stage history used", r["order_src"], "stage history")

r = run([os.path.join(FIX, "pipedrive-deals.csv")])
check("pipedrive: open/won/lost (deleted row skipped)", counts(r), (2, 2, 2))
check("pipedrive: currency from separate column", r["columns"]["amount"], "Deal - Value")
check("pipedrive: cycle uses won time", round(r["median_cycle"]), 88)

r = run([os.path.join(FIX, "salesforce-report.csv")])
check("salesforce report: title rows and totals skipped", counts(r), (2, 1, 1))
check("salesforce report: open value", r["open_value"], 50000.0)

r = run([os.path.join(FIX, "hubspot-api-deals.csv")])
check("hubspot api: one report per pipeline", [x["pipeline"] for x in r], ["Sales", "Investors"])
check("hubspot api: stage labels, not IDs", counts(r[0]), (2, 1, 1))
check("hubspot api: stage IDs mapped to names for history", r[0]["order_src"], "stage history")

print("\nAll passed." if not failures else f"\n{failures} failed.")
sys.exit(1 if failures else 0)
