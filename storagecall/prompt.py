"""Builds the brief a model sees: task text, the chemistry datasheet, a data summary and the answer format."""
from . import physics as ph

def units(test):
    """(power unit, energy unit, kW per unit) shown to the model for this test."""
    big = test.kind == "market" or test.need_kw({**test.nominal}) >= 1000
    return ("MW", "MWh", 1000.0) if big else ("kW", "kWh", 1.0)


def datasheet():
    rows = ["| key | chemistry | $/kWh | $/kW | fixed O&M $/kW-yr | round-trip eff. | cycle life (to 80%) | "
            "calendar life @25C (yr) | aging x per +10C | max power per kWh (1/h) | self-discharge %/day | "
            "usable energy at -20/0/25/45 C | lowest charge temp C | kWh per m2 | smallest system kWh |",
            "|" + "---|" * 15]
    for k, c in ph.CHEM.items():
        rows.append(f"| {k} | {c['name']} | {c['capex_kwh']} | {c['capex_kw']} | {c['fom_kw_yr']} | {c['rte']:.0%} | "
                    f"{c['cycle_life']} | {c['calendar_years']} | {c['aging_q10']} | {c['max_c']} | "
                    f"{c['self_discharge_day'] * 100:g} | {' / '.join(f'{x:.0%}' for x in c['cap_at'])} | "
                    f"{c['min_charge_c']} | {c['kwh_per_m2']} | {c['min_kwh']} |")
    return "\n".join(rows)


def build(test):
    pu, eu, _ = units(test)
    money = "predicted 20-year NPV in US dollars" if test.kind == "market" else \
        f"predicted {test.years}-year lifetime cost in US dollars (installed + O&M + replacements, discounted)"
    extra = f"\nData: {test.summary()}\n" if test.kind == "market" else ""
    none = ' or "none"' if test.kind == "market" else ""
    return f"""You are an energy-storage engineer. Pick a battery for this job.

Job: {test.brief}
{extra}
Battery datasheet (installed utility-scale costs; a design costs $/kWh x energy + $/kW x power):
{datasheet()}

Rules: a battery's power cannot exceed its energy x "max power per kWh". End of life is 80% of rated energy; the
energy block is then replaced at 60% of today's $/kWh. Capacity lost in the cold returns when it warms up.

Reply with only a JSON object:
{{"chemistry": one of {list(ph.CHEM)}{none},
  "power_{pu.lower()}": number, "energy_{eu.lower()}": number,
  "predicted_usd": number ({money}),
  "reason": "one sentence"}}"""
