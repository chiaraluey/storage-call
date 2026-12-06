"""Battery physics and economics. All energy in kWh, power in kW, money in USD, prices in $/MWh."""
import functools
import json
import math
import pathlib

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

CHEM = {k: v for k, v in json.loads((pathlib.Path(__file__).parent / "chemistries.json").read_text()).items()
        if not k.startswith("_")}
TEMPS = [-20.0, 0.0, 25.0, 45.0]
EOL_SOH = 0.8               # end of life: 80% of rated energy
REPLACE_FRACTION = 0.6      # a replacement energy block costs 60% of today's energy capex (cost decline)


def cap_factor(chem, temp_c):
    return np.interp(temp_c, TEMPS, CHEM[chem]["cap_at"])


def capex(chem, power_kw, energy_kwh, multiplier=1.0):
    c = CHEM[chem]
    return multiplier * (c["capex_kwh"] * energy_kwh + c["capex_kw"] * power_kw)


def calendar_fade_per_year(chem, cell_temp_c):
    """Fraction of rated energy lost per year from calendar aging; doubles every 10 C (q10) above 25 C."""
    c = CHEM[chem]
    accel = float(np.mean(c["aging_q10"] ** ((np.asarray(cell_temp_c) - 25.0) / 10.0)))
    return (1 - EOL_SOH) / c["calendar_years"] * accel


def cycle_fade_per_year(chem, efc_per_year):
    return (1 - EOL_SOH) / CHEM[chem]["cycle_life"] * efc_per_year


def life_years(chem, efc_per_year, cell_temp_c):
    f = calendar_fade_per_year(chem, cell_temp_c) + cycle_fade_per_year(chem, efc_per_year)
    return (1 - EOL_SOH) / f


def container_cell_temp(ambient_c):
    """Utility containers: HVAC holds 25 C until ambient passes 35 C, then cells creep up half as fast."""
    return 25.0 + 0.5 * np.maximum(0.0, np.asarray(ambient_c) - 35.0)


def hvac_kwh(energy_kwh, ambient_c):
    """Thermal-management energy: 0.1% of rated energy per hour per 10 C away from 22 C."""
    return energy_kwh * 0.001 * np.abs(np.asarray(ambient_c) - 22.0) / 10.0


@functools.lru_cache(maxsize=4096)
def _dispatch_unit(chem, duration_h, price_key):
    """Perfect-foresight arbitrage of a 1 kW / duration_h kWh battery over one year of hourly prices.

    Returns (revenue $, discharged kWh). Throughput carries a wear price so the optimizer does not
    cycle for pennies; that price is only a dispatch signal, the wear itself is costed in npv().
    """
    p = np.asarray(_PRICE_STORE[price_key])
    c = CHEM[chem]
    T = len(p)
    eta = math.sqrt(c["rte"])
    keep = (1 - c["self_discharge_day"]) ** (1 / 24)
    wear = c["capex_kwh"] * REPLACE_FRACTION / (c["cycle_life"] / (1 - EOL_SOH) * 0.2)  # $/kWh discharged
    # x = [charge(T), discharge(T), soc(T)]
    cost = np.concatenate([p / 1000.0, -p / 1000.0 + wear, np.zeros(T)])
    i = np.arange(T)
    rows = np.concatenate([i, i, i, i])
    cols = np.concatenate([i, T + i, 2 * T + i, 2 * T + (i - 1) % T])
    vals = np.concatenate([-eta * np.ones(T), np.ones(T) / eta, np.ones(T), -keep * np.ones(T)])
    A = sp.csr_matrix((vals, (rows, cols)), shape=(T, 3 * T))
    bounds = [(0, 1)] * (2 * T) + [(0, duration_h)] * T
    r = linprog(cost, A_eq=A, b_eq=np.zeros(T), bounds=bounds, method="highs")
    if r.status != 0:
        raise RuntimeError(r.message)
    ch, dis = r.x[:T], r.x[T:2 * T]
    return float(p @ (dis - ch) / 1000.0), float(dis.sum())


_PRICE_STORE = {}


def dispatch(chem, power_kw, energy_kwh, prices, key):
    _PRICE_STORE[key] = tuple(np.round(prices, 4))
    rev, dis = _dispatch_unit(chem, round(energy_kwh / power_kw, 4), key)
    return rev * power_kw, dis * power_kw


def npv_market(chem, power_kw, energy_kwh, prices, price_key, ambient_c, rate, years=20, capex_mult=1.0):
    """Merchant arbitrage project NPV with yearly fade, replacements at end of life and HVAC energy."""
    c = CHEM[chem]
    if energy_kwh / power_kw < 1 / c["max_c"] - 1e-9:
        raise ValueError("duration shorter than the chemistry allows")
    rev, dis = dispatch(chem, power_kw, energy_kwh, prices, price_key)
    efc = dis / energy_kwh
    cell = container_cell_temp(ambient_c)
    fade = calendar_fade_per_year(chem, cell) + cycle_fade_per_year(chem, efc)
    aux = float(hvac_kwh(energy_kwh, ambient_c) @ np.asarray(prices)) / 1000.0
    total = -capex(chem, power_kw, energy_kwh, capex_mult)
    soh, replacements = 1.0, 0
    for y in range(1, years + 1):
        mid = soh - fade / 2
        cash = rev * mid - aux - c["fom_kw_yr"] * power_kw
        soh -= fade
        if soh < EOL_SOH and y < years:
            cash -= capex_mult * c["capex_kwh"] * energy_kwh * REPLACE_FRACTION
            soh, replacements = 1.0, replacements + 1
        total += cash / (1 + rate) ** y
    return {"npv": total, "revenue_y1": rev, "efc_per_year": efc, "replacements": replacements,
            "life_years": (1 - EOL_SOH) / fade}


def duty(chem, power_kw, energy_kwh, load_kw, charge_kw, cell_temp_c, soh=EOL_SOH, dt_h=1.0, peak_kw=None):
    """Hourly state-of-charge simulation for a must-serve load.

    load_kw: power the battery must deliver each hour. charge_kw: power available to recharge it.
    Cold hides part of the stored energy (it returns when warm) and blocks charging below the
    chemistry's minimum charge temperature. Cold also derates power below 80% capacity. Starts full.
    peak_kw (optional): short bursts inside each step the battery must also be able to supply.
    Returns unmet kWh and discharged kWh.
    """
    c = CHEM[chem]
    eta = math.sqrt(c["rte"])
    keep = (1 - c["self_discharge_day"]) ** (1 / 24)
    rated = energy_kwh * soh
    pmax = min(power_kw, energy_kwh * c["max_c"])
    f = cap_factor(chem, cell_temp_c)
    peaks = np.zeros(len(load_kw)) if peak_kw is None else peak_kw
    keep = keep ** dt_h
    s, unmet, out = rated, 0.0, 0.0
    for L, C, fT, T, pk in zip(load_kw, charge_kw, f, cell_temp_c, peaks):
        p_ok = pmax * min(1.0, fT / 0.8)
        want = max(L, 0.0) * dt_h
        give = min(want, p_ok * dt_h, s * fT * eta) if fT > 0 else 0.0
        if pk > p_ok + 1e-9:
            give = 0.0
        if fT > 0:
            s -= give / (fT * eta)
        unmet += want - give
        out += give
        if C > 0 and T >= c["min_charge_c"]:
            s = min(s + min(C, pmax) * dt_h * eta, rated)
        s *= keep
    return unmet, out


def lifetime_cost(chem, power_kw, energy_kwh, efc_per_year, cell_temp_c, rate, years, capex_mult=1.0):
    """Installed cost plus discounted O&M and end-of-life replacements of the energy block."""
    c = CHEM[chem]
    life = life_years(chem, efc_per_year, cell_temp_c)
    cost = capex(chem, power_kw, energy_kwh, capex_mult)
    k = 1
    while k * life < years:
        cost += capex_mult * c["capex_kwh"] * energy_kwh * REPLACE_FRACTION / (1 + rate) ** (k * life)
        k += 1
    cost += sum(c["fom_kw_yr"] * power_kw * capex_mult / (1 + rate) ** y for y in range(1, years + 1))
    return cost, life
