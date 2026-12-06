"""Turn a model's JSON answer into a design and score it against the oracle on nominal and hidden scenarios."""
import json
import math
import pathlib

from . import physics as ph
from . import prompt

ORACLE = pathlib.Path(__file__).resolve().parent.parent / "results" / "oracle.json"
_oracle = None


def oracle_table():
    global _oracle
    if _oracle is None:
        _oracle = json.loads(ORACLE.read_text())
    return _oracle


def normalize(test, raw):
    pu, eu, k = prompt.units(test)
    ch = str(raw["chemistry"]).strip()
    match = {x.lower(): x for x in list(ph.CHEM) + ["none"]}
    if ch.lower() not in match:
        raise ValueError(f"unknown chemistry {ch!r}")
    ch = match[ch.lower()]
    if ch == "none":
        p = e = 0.0
    else:
        p = float(raw.get(f"power_{pu.lower()}", raw.get("power", 0))) * k
        e = float(raw.get(f"energy_{eu.lower()}", raw.get("energy", 0))) * k
        if not (math.isfinite(p) and math.isfinite(e)):
            raise ValueError("power and energy must be finite")
    pred = raw.get("predicted_usd")
    try:
        pred = float(pred)
        if not math.isfinite(pred):
            pred = None
    except (TypeError, ValueError):
        pred = None
    return {"chemistry": ch, "power_kw": p, "energy_kwh": e, "predicted_usd": pred,
            "reason": str(raw.get("reason", ""))[:400]}


def _clean(r):
    return {k: (None if isinstance(v, float) and not math.isfinite(v) else v)
            for k, v in r.items() if isinstance(v, (int, float, str, bool)) or v is None}


def _capture(test, value, best):
    if test.kind == "market":
        if best <= 0:
            return 1.0 if value >= -1.0 else 0.0
        return min(1.0, max(value, 0.0) / best)
    return 0.0 if not math.isfinite(value) else min(1.0, best / value)


def grade(test, design):
    """Returns verdict, capture (share of the best achievable on the visible brief), survival (share of hidden
    scenarios the design still passes) and per-scenario detail."""
    table = oracle_table()[test.id]
    if design is None:
        return {"verdict": "invalid", "why": "no usable answer", "capture": 0.0, "survival": 0.0, "score": 0.0}
    err = test.check(design)
    if err:
        return {"verdict": "invalid", "why": err, "capture": 0.0, "survival": 0.0, "score": 0.0}
    rows = []
    for s, o in zip([test.nominal] + test.hidden, table):
        r = test.evaluate(design, s)
        rows.append({"scenario": s["name"], "ok": bool(r["ok"]), "value": r["value"] if math.isfinite(r["value"]) else None,
                     "best_value": o["value"], "best_design": o["design"],
                     "capture": _capture(test, r["value"], o["value"]), "detail": _clean(r)})
    nom, hid = rows[0], rows[1:]
    survival = sum(h["ok"] for h in hid) / len(hid)
    capture = nom["capture"] if nom["ok"] else 0.0
    pred = design.get("predicted_usd")
    pred_err = None
    if pred is not None and nom["value"] is not None:
        pred_err = pred - nom["value"]
    verdict = "pass" if nom["ok"] else ("loses money" if test.kind == "market" else "drops the load")
    return {"verdict": verdict, "capture": round(capture, 4), "survival": round(survival, 4),
            "score": round(0.5 * capture + 0.5 * survival * nom["ok"], 4),
            "actual_usd": nom["value"], "predicted_usd": pred, "prediction_error_usd": pred_err, "scenarios": rows}
