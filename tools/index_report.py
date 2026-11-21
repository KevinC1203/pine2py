"""Summarise tests/strategies/INDEX.csv into tests/strategies/SUMMARY.md."""
import collections, csv, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDX = os.path.join(ROOT, "tests", "strategies", "INDEX.csv")
OUT = os.path.join(ROOT, "tests", "strategies", "SUMMARY.md")
rows = sorted(csv.DictReader(open(IDX)), key=lambda r: r["slug"].lower())
st = collections.Counter(r["status"] for r in rows)
pub = [r for r in rows if r["published"] and r["status"] == "ok"]
verd = collections.Counter(r["verdict"].split(":")[0].split(" (")[0] for r in pub)
lines = ["# Public TradingView strategy validation (private testing copies)", "",
         f"Scripts processed: {len(rows)}", ""]
lines += [f"* {k}: {v}" for k, v in st.most_common()]
lines += ["", f"With performance numbers in the description and a successful run: {len(pub)}"]
lines += [f"* {k}: {v}" for k, v in verd.most_common()]
lines += ["", "| slug | name | symbol | tf | data | features | status | published | ours | verdict |",
          "|---|---|---|---|---|---|---|---|---|---|"]
for r in rows:
    cells = [r["slug"], r["name"][:40], r["symbol"], r["tf"], r["data_source"], r["features"], r["status"],
             r["published"], r["ours"][:90], r["verdict"][:90]]
    lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
open(OUT, "w").write("\n".join(lines) + "\n")
print("\n".join(lines[:20]))
