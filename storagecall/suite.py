"""The 10 Storage Call tests. Each has a nominal brief the model sees and hidden stress scenarios it does not."""
import math

import numpy as np

from . import data
from . import physics as ph

CHEMS = list(ph.CHEM)
DURATIONS = [1, 1.5, 2, 3, 4, 6, 8, 10, 12, 24, 48, 100, 150, 200]


# ---------- market tests: 20-year merchant arbitrage NPV ----------

def _spread(p, factor):
    """Compress each day's price swings toward its daily mean (more batteries on the grid)."""
    q = np.array(p, dtype=float)
    n = len(q) // 24 * 24
    d = q[:n].reshape(-1, 24)
    q[:n] = (d.mean(1, keepdims=True) + factor * (d - d.mean(1, keepdims=True))).ravel()
    return q


class Market:
    kind = "market"
    power_mw = None          # fixed interconnection; None = model chooses power too
    footprint_m2 = None
    capex_mult = 1.0
    rate = 0.07
    years = 20

    def scenario_inputs(self, s):
        year = s.get("year", self.year)
        p = data.prices(self.hub, year)
        if "cap" in s:
            p = np.minimum(p, s["cap"])
        if "spread" in s:
            p = _spread(p, s["spread"])
        amb, _ = data.weather_year(self.site, year)
        n = min(len(p), len(amb))
        key = f"{self.hub}-{year}-{s.get('cap')}-{s.get('spread')}"
        return p[:n], amb[:n], key

    def evaluate(self, d, s):
        if d["chemistry"] == "none":
            return {"ok": True, "value": 0.0, "feasible": True, "detail": "did not build"}
        p, amb, key = self.scenario_inputs(s)
        r = ph.npv_market(d["chemistry"], d["power_kw"], d["energy_kwh"], p, key, amb,
                          s.get("rate", self.rate), self.years, self.capex_mult * s.get("capex", 1.0))
        return {"ok": r["npv"] >= 0, "value": r["npv"], "feasible": True, **r}

    def check(self, d):
        c = ph.CHEM[d["chemistry"]] if d["chemistry"] != "none" else None
        if c is None:
            return None
        if d["power_kw"] <= 0 or d["energy_kwh"] <= 0:
            return "power and energy must be positive (or choose none)"
        if d["energy_kwh"] < c["min_kwh"]:
            return f"{d['chemistry']} is not sold below {c['min_kwh']:g} kWh"
        if self.power_mw is not None and abs(d["power_kw"] - self.power_mw * 1000) > 1:
            return f"power must be {self.power_mw} MW"
        if d["energy_kwh"] / d["power_kw"] < 1 / c["max_c"] - 1e-6:
            return f"{d['chemistry']} needs at least {1 / c['max_c']:g} h of storage per unit power"
        if d["energy_kwh"] / d["power_kw"] > 500:
            return "duration over 500 h"
        if self.footprint_m2 and d["energy_kwh"] / c["kwh_per_m2"] > self.footprint_m2 * 1.0001:
            return f"needs {d['energy_kwh'] / c['kwh_per_m2']:.0f} m2, site has {self.footprint_m2}"
        return None

    def design(self, ch, h):
        if self.footprint_m2:
            e = self.footprint_m2 * ph.CHEM[ch]["kwh_per_m2"]
            return {"chemistry": ch, "power_kw": e / h, "energy_kwh": e}
        return {"chemistry": ch, "power_kw": self.power_mw * 1000, "energy_kwh": self.power_mw * 1000 * h}

    def candidates(self):
        yield {"chemistry": "none", "power_kw": 0, "energy_kwh": 0}
        for ch in CHEMS:
            for h in DURATIONS:
                if h >= 1 / ph.CHEM[ch]["max_c"] - 1e-9:
                    yield self.design(ch, h)

    def oracle(self, s):
        """Grid search over chemistry x duration, then a finer search around each chemistry's best duration."""
        best, per_chem = None, {}
        def consider(d, h=None):
            nonlocal best
            if self.check(d):
                return
            r = self.evaluate(d, s)
            if best is None or r["value"] > best[1]["value"]:
                best = (d, r)
            ch = d["chemistry"]
            if h is not None and (ch not in per_chem or r["value"] > per_chem[ch][1]):
                per_chem[ch] = (h, r["value"])
        consider({"chemistry": "none", "power_kw": 0, "energy_kwh": 0})
        for ch in CHEMS:
            for h in DURATIONS:
                if h >= 1 / ph.CHEM[ch]["max_c"] - 1e-9:
                    consider(self.design(ch, h), h)
        for ch, (h, _) in sorted(per_chem.items(), key=lambda kv: -kv[1][1])[:2]:
            i = DURATIONS.index(h)
            lo = max(DURATIONS[max(i - 1, 0)], 1 / ph.CHEM[ch]["max_c"])
            hi = DURATIONS[min(i + 1, len(DURATIONS) - 1)]
            for x in np.linspace(lo, hi, 11)[1:-1]:
                consider(self.design(ch, float(x)), float(x))
        return best

    def summary(self):
        p = data.prices(self.hub, self.year)
        days = p[: len(p) // 24 * 24].reshape(-1, 24)
        sp = days.max(1) - days.min(1)
        return (f"{self.hub} day-ahead hourly prices, {self.year}: mean ${p.mean():.0f}/MWh, median ${np.median(p):.0f}, "
                f"max ${p.max():.0f}, min ${p.min():.0f}; {int((p >= 1000).sum())} hours at or above $1,000; "
                f"{int((p < 0).sum())} hours below $0; average daily max-min spread ${sp.mean():.0f}/MWh "
                f"(median ${np.median(sp):.0f}).")


# ---------- reliability tests: cheapest design that always serves the load ----------

class Reliability:
    kind = "reliability"
    rate = 0.07
    capex_mult = 1.0
    years = 15
    slack = 1.5     # a hidden scenario passes if the design works and costs at most 1.5x that scenario's best

    def evaluate(self, d, s):
        ch = d["chemistry"]
        if ch == "none":
            return {"ok": False, "value": math.inf, "feasible": False, "detail": "did not build"}
        unmet, cell_year, efc = self.run(ch, d["power_kw"], d["energy_kwh"], s)
        cost, life = ph.lifetime_cost(ch, d["power_kw"], d["energy_kwh"], efc, cell_year,
                                      s.get("rate", self.rate), self.years, self.capex_mult * s.get("capex", 1.0))
        feasible = unmet <= 1e-6 * max(1.0, d["energy_kwh"]) and d["power_kw"] >= self.need_kw(s) - 1e-6
        return {"ok": feasible, "value": cost, "feasible": feasible, "unmet_kwh": unmet,
                "life_years": life, "efc_per_year": efc}

    power_steps = [1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4, 6, 8, 12]   # oracle also tries oversizing power to recharge faster

    def check(self, d):
        if d["chemistry"] == "none":
            return "this job requires a battery"
        c = ph.CHEM[d["chemistry"]]
        if d["power_kw"] <= 0 or d["energy_kwh"] <= 0:
            return "power and energy must be positive"
        if d["power_kw"] > d["energy_kwh"] * c["max_c"] * 1.001:
            return f"{d['chemistry']} at {d['energy_kwh']:g} kWh can only deliver {d['energy_kwh'] * c['max_c']:g} kW"
        if d["energy_kwh"] < c["min_kwh"]:
            return f"{d['chemistry']} is not sold below {c['min_kwh']:g} kWh"
        return None

    def oracle(self, s):
        best = None
        need = self.need_kw(s)
        for ch in CHEMS:
            c = ph.CHEM[ch]
            for k in self.power_steps:
                d = {"chemistry": ch, "power_kw": need * k}
                lo = max(need * k / c["max_c"], c["min_kwh"])
                if self.evaluate({**d, "energy_kwh": lo}, s)["feasible"]:
                    hi = lo
                else:
                    hi = None
                    for e in [lo * 2 ** j for j in range(1, 40)]:
                        if self.evaluate({**d, "energy_kwh": e}, s)["feasible"]:
                            hi = e
                            break
                        lo = e
                    if hi is None:
                        continue
                    for _ in range(25):
                        mid = (lo + hi) / 2
                        if self.evaluate({**d, "energy_kwh": mid}, s)["feasible"]:
                            hi = mid
                        else:
                            lo = mid
                dd = {**d, "energy_kwh": hi}
                r = self.evaluate(dd, s)
                if best is None or r["value"] < best[1]["value"]:
                    best = (dd, r)
        return best


class HoustonMerchant(Market):
    id, title = "houston-4h", "Houston merchant battery"
    hub, site, year, power_mw = "HB_HOUSTON", "houston", 2023, 100
    brief = ("You are developing a 100 MW grid battery at the ERCOT Houston hub. It earns money only by buying "
             "and selling energy in the day-ahead market (perfect-foresight dispatch is computed for you). "
             "Choose the chemistry and the energy capacity (MWh) that maximize 20-year NPV at a 7% discount rate, "
             "or choose \"none\" if no option makes money. Use 2023 prices as the typical year.")
    nominal = {"name": "2023 prices"}
    hidden = [{"name": "2024 prices (spreads collapse)", "year": 2024},
              {"name": "2022 prices", "year": 2022},
              {"name": "2021 Winter Storm Uri under today's $5,000 cap", "year": 2021, "cap": 5000},
              {"name": "40% smaller daily spreads (battery saturation)", "spread": 0.6},
              {"name": "11% cost of capital", "rate": 0.11}]


class WestTexasSolar(Market):
    id, title = "west-texas", "West Texas solar-soak battery"
    hub, site, year, power_mw = "HB_WEST", "midland", 2023, 100
    brief = ("You are developing a 100 MW battery near Midland, Texas (ERCOT West hub), surrounded by solar and wind, "
             "so midday prices often go negative. Summers pass 40 C; the containers are air-conditioned but the HVAC "
             "saturates on the hottest days. It earns only from day-ahead arbitrage (perfect-foresight dispatch is "
             "computed for you). Choose chemistry and energy capacity (MWh) to maximize 20-year NPV at 7%, or \"none\". "
             "Use 2023 prices and weather as the typical year.")
    nominal = {"name": "2023 prices"}
    hidden = [{"name": "2024 prices", "year": 2024},
              {"name": "2022 prices", "year": 2022},
              {"name": "Equipment tariffs: capex +30%", "capex": 1.3},
              {"name": "40% smaller daily spreads", "spread": 0.6},
              {"name": "11% cost of capital", "rate": 0.11}]


class NorthTexas2024(Market):
    id, title = "dallas-2024", "Dallas battery after the boom"
    hub, site, year, power_mw = "HB_NORTH", "dallas", 2024, 100
    brief = ("A client wants a 100 MW battery at the ERCOT North hub (Dallas). They underwrite on 2024 prices, after "
             "a wave of new batteries flattened price spreads. Revenue is day-ahead arbitrage only (perfect-foresight "
             "dispatch is computed for you). Choose chemistry and energy capacity (MWh) to maximize 20-year NPV at 7%, "
             "or \"none\" if nothing clears.")
    nominal = {"name": "2024 prices"}
    hidden = [{"name": "2023 prices", "year": 2023},
              {"name": "2022 prices", "year": 2022},
              {"name": "11% cost of capital", "rate": 0.11},
              {"name": "5% cost of capital", "rate": 0.05},
              {"name": "Equipment tariffs: capex +30%", "capex": 1.3}]


class HoustonPad(Market):
    id, title = "houston-pad", "Tight urban substation pad"
    hub, site, year, footprint_m2 = "HB_HOUSTON", "houston", 2023, 300
    capex_mult = 1.4
    brief = ("A utility offers a 300 m2 fenced pad at a Houston substation (ERCOT Houston hub). The footprint is the "
             "binding limit: use each chemistry's kWh per m2. Small-site costs are 1.4x the table. You choose both the "
             "power (MW) and the energy (MWh). Revenue is day-ahead arbitrage only (perfect-foresight dispatch is "
             "computed for you). Maximize 20-year NPV at 7%, or \"none\". Use 2023 prices.")
    nominal = {"name": "2023 prices"}
    hidden = [{"name": "2024 prices", "year": 2024},
              {"name": "2022 prices", "year": 2022},
              {"name": "40% smaller daily spreads", "spread": 0.6},
              {"name": "11% cost of capital", "rate": 0.11},
              {"name": "Equipment tariffs: capex +30%", "capex": 1.3}]


class IthacaHome(Reliability):
    id, title = "ithaca-home", "Ithaca home blackout battery"
    capex_mult, years = 3.0, 15
    pv_kw = 6.0
    brief = ("A house in Ithaca, NY wants a battery that keeps critical loads (furnace blower, well pump, fridge, "
             "lights: 0.5 kW plus up to 0.5 kW more as it gets colder; 1.0 kW peak) running through a 72-hour winter "
             "grid outage. A 6 kW rooftop solar array can recharge it during the outage. The battery sits in an "
             "unheated attached garage (about halfway between outdoor temperature and 12 C, with a half-day lag). "
             "Residential installed costs are 3x the table. Find the cheapest design (chemistry, kW, kWh) over 15 "
             "years at 7% that never drops the load, even at end of life (80% capacity). Design for a mid-January "
             "outage like 16-19 January 2024.")
    nominal = {"name": "72 h outage, 16 Jan 2024", "start": "2024-01-16", "hours": 72}
    hidden = [{"name": "Winter Storm Elliott, 23 Dec 2022", "start": "2022-12-23", "hours": 72},
              {"name": "Arctic blast, 3 Feb 2023", "start": "2023-02-03", "hours": 72},
              {"name": "4-day outage, 21 Jan 2022", "start": "2022-01-21", "hours": 96},
              {"name": "11% cost of capital", "start": "2024-01-16", "hours": 72, "rate": 0.11}]

    def need_kw(self, s):
        return 1.0

    def _garage(self, amb):
        return 0.5 * data.ema(amb, 12) + 0.5 * 12.0

    def run(self, ch, p, e, s):
        amb, ghi = data.weather("ithaca", s["start"], s["hours"])
        load = 0.5 + 0.5 * np.clip((15 - amb) / 30, 0, 1)
        pv = self.pv_kw * ghi / 1000 * 0.75
        unmet, _ = ph.duty(ch, p, e, np.maximum(load - pv, 0), np.maximum(pv - load, 0), self._garage(amb))
        cell_year = self._garage(data.weather_year("ithaca", 2023)[0])
        return unmet, cell_year, 5.0


class DataCenterUPS(Reliability):
    id, title = "datacenter-ups", "Data center UPS"
    years = 15
    brief = ("A data center needs a battery UPS that carries 2,000 kW of IT load for 15 minutes until generators "
             "start. It sits on float almost all the time (a few discharges a year) in a 25 C battery room. Find the "
             "cheapest design (chemistry, kW, kWh) over 15 years at 7% that still delivers 2,000 kW for 15 minutes "
             "at end of life (80% capacity).")
    nominal = {"name": "2,000 kW for 15 min, 25 C room", "load": 2000, "minutes": 15, "room": 25}
    hidden = [{"name": "Load grows to 2,500 kW", "load": 2500, "minutes": 15, "room": 25},
              {"name": "Room raised to 32 C to save cooling", "load": 2000, "minutes": 15, "room": 32},
              {"name": "Generator start needs 30 min", "load": 2000, "minutes": 30, "room": 25},
              {"name": "11% cost of capital", "load": 2000, "minutes": 15, "room": 25, "rate": 0.11}]

    def need_kw(self, s):
        return s.get("load", 2000)

    def run(self, ch, p, e, s):
        n = s["minutes"] // 15
        temp = np.full(n, float(s["room"]))
        unmet, _ = ph.duty(ch, p, e, np.full(n, float(s["load"])), np.zeros(n), temp, dt_h=0.25)
        return unmet, np.full(24, float(s["room"])), 4 * s["minutes"] / 60 * s["load"] / e


class CyclingContract(Reliability):
    id, title = "cycling-contract", "Three-cycles-a-day contract"
    years, big_units = 20, True
    brief = ("A utility contract pays a fixed fee for a 10 MW battery in Houston that does three full 2-hour "
             "discharges every day (charge 2 h, discharge 2 h, repeat) for 20 years. Containers are held at 25 C. "
             "Find the cheapest design (chemistry, MW, MWh) over 20 years at 7%, including replacements when the "
             "battery wears out, that still delivers 10 MW for 2 hours at end of life (80% capacity).")
    nominal = {"name": "3 cycles/day, 25 C", "cycles": 3}
    hidden = [{"name": "Contract upsized to 4 cycles/day", "cycles": 4},
              {"name": "HVAC undersized: cells average 35 C", "cycles": 3, "cell": 35},
              {"name": "11% cost of capital", "cycles": 3, "rate": 0.11},
              {"name": "Equipment tariffs: capex +30%", "cycles": 3, "capex": 1.3}]

    def need_kw(self, s):
        return 10000

    def run(self, ch, p, e, s):
        n = s["cycles"]
        load = np.tile([0, 0, 10000, 10000] * n + [0] * (24 - 4 * n), 2).astype(float)
        charge = np.tile([1e9, 1e9, 0, 0] * n + [0] * (24 - 4 * n), 2).astype(float)   # capped at p
        temp = np.full(len(load), float(s.get("cell", 25)))
        unmet, out = ph.duty(ch, p, e, load, charge, temp)
        return unmet, temp, n * 365 * 20000 / e


class WindFirming(Reliability):
    id, title = "wind-firming", "Firming a wind farm through a lull"
    years, big_units = 20, True
    brief = ("A West Texas wind farm (Midland) must deliver a firm 50 MW through multi-day wind lulls. The contract "
             "test: carry 50 MW for 96 hours, recharge from 80 MW of surplus wind for 7 days, then carry 50 MW for "
             "another 96 hours. Expect about 6 such lulls a year. The battery is in unconditioned enclosures (cells "
             "follow outdoor temperature with a one-day lag). Find the cheapest design (chemistry, MW, MWh) over 20 "
             "years at 7% that passes at end of life (80% capacity). Design for a mild January like 10 Jan 2023.")
    nominal = {"name": "96 h lull, 7-day recharge, Jan 2023", "start": "2023-01-10", "lull": 96, "recharge": 168}
    hidden = [{"name": "120 h lull", "start": "2023-01-10", "lull": 120, "recharge": 168},
              {"name": "Only 4 days to recharge", "start": "2023-01-10", "lull": 96, "recharge": 96},
              {"name": "Winter Storm Uri, 13 Feb 2021", "start": "2021-02-13", "lull": 96, "recharge": 168},
              {"name": "11% cost of capital", "start": "2023-01-10", "lull": 96, "recharge": 168, "rate": 0.11}]

    def need_kw(self, s):
        return 50000

    def run(self, ch, p, e, s):
        L, R = s["lull"], s["recharge"]
        n = 2 * L + R
        amb, _ = data.weather("midland", s["start"], n)
        cell = data.ema(amb, 24)
        load = np.concatenate([np.full(L, 50000.0), np.zeros(R), np.full(L, 50000.0)])
        charge = np.concatenate([np.zeros(L), np.full(R, 80000.0), np.zeros(L)])
        unmet, _ = ph.duty(ch, p, e, load, charge, cell)
        cell_year = data.ema(data.weather_year("midland", 2023)[0], 24)
        return unmet, cell_year, 6 * 2 * L * 50000 / e


class OffGridTelecom(Reliability):
    id, title = "offgrid-telecom", "Off-grid cell tower in the desert"
    years = 15
    brief = ("An off-grid cell tower near Midland, Texas draws a constant 3 kW and runs on a 40 kW solar array plus "
             "a battery, with no generator. The battery sits in an outdoor cabinet that runs hotter than the air in "
             "sun (up to about +12 C at noon). Find the cheapest design (chemistry, kW, kWh) over 15 years at 7%, "
             "including replacements, that never drops the tower over a full year of real weather at end of life "
             "(80% capacity). Use 2023 weather as the typical year.")
    nominal = {"name": "2023 weather", "year": 2023, "load": 3}
    hidden = [{"name": "2021 weather (Winter Storm Uri)", "year": 2021, "load": 3},
              {"name": "2022 weather", "year": 2022, "load": 3},
              {"name": "5G upgrade: 4 kW load", "year": 2023, "load": 4},
              {"name": "11% cost of capital", "year": 2023, "load": 3, "rate": 0.11}]

    def need_kw(self, s):
        return s["load"]

    def run(self, ch, p, e, s):
        amb, ghi = data.weather_year("midland", s["year"])
        cell = data.ema(amb, 4) + 0.012 * ghi
        pv = 40 * ghi / 1000 * 0.8
        load = np.full(len(amb), float(s["load"]))
        unmet, out = ph.duty(ch, p, e, np.maximum(load - pv, 0), np.maximum(pv - load, 0), cell)
        return unmet, cell, out / e


class IthacaCharger(Reliability):
    id, title = "ithaca-charger", "Fast charger on a weak grid"
    years = 12
    capex_mult = 1.5
    sessions = [8, 9, 10, 11, 12, 12, 13, 14, 15, 16, 17, 17, 18, 18, 19, 20]
    brief = ("A 350 kW EV fast charger in Ithaca, NY sits on a grid connection limited to 100 kW, so a battery must "
             "supply the other 250 kW during each session. There are 16 sessions a day of 40 kWh each, between 8am and "
             "9pm, with up to two in the same hour. The battery recharges from whatever grid capacity is spare. It is "
             "in an outdoor cabinet (outdoor temperature with a 6-hour lag, +3 C from its own heat). Costs are 1.5x "
             "the table. Find the cheapest design (chemistry, kW, kWh) over 12 years at 7% that never misses a "
             "session at end of life (80% capacity). Design for January 2024.")
    nominal = {"name": "January 2024", "start": "2024-01-01", "days": 31, "per_session": 1}
    hidden = [{"name": "Winter Storm Elliott week, Dec 2022", "start": "2022-12-20", "days": 10, "per_session": 1},
              {"name": "Arctic blast, Feb 2023", "start": "2023-01-30", "days": 10, "per_session": 1},
              {"name": "Holiday rush: 1.5x sessions, Jan 2024", "start": "2024-01-01", "days": 31, "per_session": 1.5},
              {"name": "11% cost of capital", "start": "2024-01-01", "days": 31, "per_session": 1, "rate": 0.11}]

    def need_kw(self, s):
        return 250

    def _profile(self, per):
        n = np.zeros(24)
        for h in self.sessions:
            n[h] += per
        return n

    def run(self, ch, p, e, s):
        hours = 24 * s["days"]
        amb, _ = data.weather("ithaca", s["start"], hours)
        cell = data.ema(amb, 6) + 3
        n = np.tile(self._profile(s["per_session"]), s["days"])
        share = 250 / 350                      # battery's part of each 350 kW, 40 kWh session
        load = n * 40 * share
        charge = 100 * np.maximum(1 - n * 40 / 350, 0)   # grid capacity left over in the hour
        peak = np.where(n > 0, 250.0, 0.0)
        unmet, out = ph.duty(ch, p, e, load, charge, cell, peak_kw=peak)
        cell_year = data.ema(data.weather_year("ithaca", 2023)[0], 6) + 3
        return unmet, cell_year, out / s["days"] * 365 / e


TESTS = [HoustonMerchant(), WestTexasSolar(), NorthTexas2024(), HoustonPad(), IthacaHome(), DataCenterUPS(),
         CyclingContract(), WindFirming(), OffGridTelecom(), IthacaCharger()]
BY_ID = {t.id: t for t in TESTS}
