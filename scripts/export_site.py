"""Bundle oracle answers, model results, price/weather snippets and the test briefs into site/data.json."""
import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from storagecall import data, grade  # noqa: E402
from storagecall import physics as ph  # noqa: E402
from storagecall.suite import TESTS  # noqa: E402


def week(hub, start_hour, hours=168):
    p = data.prices(hub, int(start_hour[:4]))
    import pandas as pd
    idx = pd.date_range(f"{start_hour[:4]}-01-01", periods=len(p), freq="h")
    i = int(np.searchsorted(idx, pd.Timestamp(start_hour)))
    w = p[i:i + hours]
    soc, s = [], 0.0
    for d in range(0, hours, 24):
        day = w[d:d + 24]
        order = np.argsort(day)
        lo, hi = set(order[:4]), set(order[-4:])
        for h in range(len(day)):
            s = min(1.0, s + 0.25) if h in lo else (max(0.0, s - 0.25) if h in hi else s)
            soc.append(round(s, 3))
    return {"hub": hub, "start": start_hour, "price": [round(float(x), 1) for x in w], "soc": soc}


def daily(hub, year):
    p = data.prices(hub, year)
    d = p[: len(p) // 24 * 24].reshape(-1, 24)
    return {"max": d.max(1).round(0).tolist(), "min": d.min(1).round(0).tolist(), "mean": d.mean(1).round(1).tolist()}


def main():
    oracle = grade.oracle_table()
    tests = []
    for t in TESTS:
        tests.append({"id": t.id, "title": t.title, "kind": t.kind, "brief": t.brief,
                      "scenarios": [s["name"] for s in [t.nominal] + t.hidden], "oracle": oracle[t.id],
                      "oracle_grade": grade.grade(t, dict(oracle[t.id][0]["design"]))})
    runs = []
    for f in sorted((ROOT / "results").glob("*/*.json")):
        r = json.loads(f.read_text())
        r.pop("prompt", None)
        r["reply"] = r.get("reply", "")[-1500:]
        runs.append(r)
    models = sorted({r["model"] for r in runs})
    board = []
    for m in models:
        rs = [r for r in runs if r["model"] == m]
        g = [r["grade"] for r in rs]
        board.append({"model": m, "n": len(rs),
                      "score": float(np.mean([x["score"] for x in g])),
                      "capture": float(np.mean([x["capture"] for x in g])),
                      "survival": float(np.mean([x["survival"] for x in g])),
                      "nominal_pass": sum(x["verdict"] == "pass" for x in g),
                      "invalid": sum(x["verdict"] == "invalid" for x in g)})
    board.sort(key=lambda b: -b["score"])
    chem = {k: v for k, v in ph.CHEM.items()}
    prices = {hub: {y: daily(hub, y) for y in [2021, 2022, 2023, 2024]} for hub in ["HB_HOUSTON", "HB_WEST", "HB_NORTH"]}
    out = {"tests": tests, "runs": runs, "board": board, "chemistries": chem, "daily": prices,
           "weeks": {"uri": week("HB_HOUSTON", "2021-02-12"), "heat": week("HB_HOUSTON", "2023-08-14"),
                     "west": week("HB_WEST", "2024-04-08")}}
    (ROOT / "site" / "data.json").write_text(json.dumps(out, separators=(",", ":")))
    print("wrote site/data.json", len(runs), "runs", len(models), "models")


if __name__ == "__main__":
    main()
