"""Exhaustive/bisection oracle for every test and scenario -> results/oracle.json (takes a few minutes)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from storagecall.suite import TESTS  # noqa: E402

out = {}
for t in TESTS:
    out[t.id] = []
    for s in [t.nominal] + t.hidden:
        d, r = t.oracle(s)
        out[t.id].append({"scenario": s["name"], "design": d, "value": r["value"]})
        print(t.id, s["name"], d["chemistry"], round(d["power_kw"]), round(d["energy_kwh"]), round(r["value"]), flush=True)
path = pathlib.Path(__file__).resolve().parent.parent / "results" / "oracle.json"
path.parent.mkdir(exist_ok=True)
path.write_text(json.dumps(out, indent=1))
