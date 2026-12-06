# Storage Call

**Can AI pick a battery that survives the real world?**

Storage Call is an eval of AI battery-storage decisions. Each of its 10 tests is a real job: a merchant grid
battery in Houston, a data-center UPS, a cell tower in the West Texas desert, a fast charger on a weak grid in an
Ithaca winter. The model picks a chemistry (LFP, NMC, sodium-ion, lead-acid, vanadium flow or iron-air) and sizes it.
A deterministic physics and market simulator then grades the design, first on the brief and then on **hidden stress
tests** the brief never mentions: other real price years, cold snaps, longer outages, tariffs, higher interest rates.

No AI judge. Every number comes from the simulator, real ERCOT prices and real hourly weather.

**Site:** open `site/index.html` through a local server (below) or the GitHub Pages deployment.

## Results

8 open models (run locally with Ollama), 10 tests each, 80 designs:

- **25%** of designs passed the brief (20 of 80). **11** of those failed at least one hidden test.
- **0 of 8** models chose to build nothing in Dallas on 2024 prices, where building nothing is the right answer. Every valid Dallas design lost money.
- **12** market designs came with a predicted profit and lost money on the very year in the brief.
- **8 of 8** Houston substation-pad designs were invalid: 6 did not fit the 300 m2 site, 2 broke the flow battery's 4-hour minimum.
- **7 of 8** wind-firming designs ran out of energy during the brief's own lull. Nobody picked iron-air, the oracle's answer ($20/kWh storage).

| Model | Score (0-100) | Passed brief | Capture | Hidden survival | Invalid |
|---|---|---|---|---|---|
| llama3.2:3b | 27 | 5/10 | 17% | 39% | 1 |
| qwen2.5:3b | 19 | 4/10 | 11% | 30% | 2 |
| mistral:7b | 14 | 2/10 | 9% | 20% | 5 |
| gemma3:4b | 13 | 2/10 | 16% | 12% | 2 |
| granite3.3:8b | 12 | 2/10 | 18% | 8% | 3 |
| phi4-mini | 12 | 3/10 | 3% | 20% | 3 |
| qwen2.5:7b | 9 | 2/10 | 5% | 16% | 2 |
| llama3.1:8b | 0 | 0/10 | 0% | 0% | 7 |

The trap is the market itself: the oracle's best Houston plant on 2023 prices (100 MW / 520 MWh LFP, NPV +$75M) loses money in
4 of 5 hidden scenarios, including the 2021, 2022 and 2024 price years. Reasoning models (qwen3, deepseek-r1) were dropped:
on this CPU-only machine they took over 8 minutes per test and ran out of context before answering.


## The 10 tests

| # | Test | Kind | What the brief asks | Hidden twists |
|---|---|---|---|---|
| 1 | `houston-4h` | market | 100 MW merchant battery at ERCOT Houston, plan on 2023 prices | 2021/2022/2024 prices, compressed spreads, 11% cost of capital |
| 2 | `west-texas` | market | 100 MW battery at ERCOT West (solar glut, negative prices) | other years, tariffs, compressed spreads, 11% |
| 3 | `dallas-2024` | market | 100 MW at ERCOT North, plan on 2024 | other years, 5% and 11% cost of capital, tariffs |
| 4 | `houston-pad` | market | 300 m2 substation pad, footprint-limited, 1.4x costs | other years, compressed spreads, 11%, tariffs |
| 5 | `ithaca-home` | reliability | carry a house's critical loads through a 72 h January outage, battery in an unheated garage | Winter Storm Elliott, Feb 2023 arctic blast, 96 h outage |
| 6 | `datacenter-ups` | reliability | 2,000 kW for 15 min at end of life | load growth, hotter room, 30 min generator start |
| 7 | `cycling-contract` | reliability | three 2 h cycles a day for 20 years | 4 cycles/day, cells at 35 C, 11%, tariffs |
| 8 | `wind-firming` | reliability | firm 50 MW of wind through two 96 h lulls | 120 h lull, 4-day recharge, Winter Storm Uri |
| 9 | `offgrid-telecom` | reliability | off-grid 3 kW tower on 40 kW of solar, full year of weather | 2021 and 2022 weather, 4 kW 5G load |
| 10 | `ithaca-charger` | reliability | 350 kW charger on a 100 kW grid link, January | Elliott week, arctic blast, 1.5x sessions |

## How grading works

1. **Brief.** The model sees the job, the chemistry datasheet (`storagecall/chemistries.json`), and for market tests a
   summary of that year's real prices. It replies with JSON: chemistry, power, energy, its predicted NPV or cost, and
   a one-line reason.
2. **Simulate.** `storagecall/physics.py` runs the design:
   - **Market tests:** an hourly linear program dispatches the battery against a full year of real ERCOT day-ahead
     prices with perfect foresight (an upper bound on what any operator could earn). Round-trip losses, the power
     limit, self-discharge, temperature-dependent usable capacity, HVAC load, cycle and calendar aging, end-of-life
     replacement and 20 years of fixed O&M give the NPV.
   - **Reliability tests:** an hourly (15-minute for the UPS) state-of-charge simulation at end of life (80% capacity)
     against real weather. Cold hides capacity, derates power and blocks charging below each chemistry's limit. Heat
     speeds calendar aging. The design passes only if it never drops the load; its score is discounted lifetime cost.
3. **Oracle.** `scripts/oracle.py` searches for the best design in every scenario: a chemistry x duration grid plus a finer
   duration search around the top two chemistries for market tests, and bisection on energy for every chemistry
   over 12 power levels for reliability tests. It is a search, not a proof, so capture is capped at 100%.
4. **Score.** `capture` is the share of the best achievable result on the brief (NPV share, or best cost / design
   cost). `survival` is the share of hidden scenarios the design still passes (market: NPV >= 0, building nothing
   counts as a pass; reliability: still serves every hour). `score = 0.5 x capture + 0.5 x survival` (survival counts
   only if the design passes the brief).

## Data

- `data/ercot_dam_hubs.csv`: ERCOT day-ahead settlement point prices for HB_HOUSTON, HB_NORTH and HB_WEST,
  2021-2024, hourly, fetched with [gridstatus](https://github.com/gridstatus/gridstatus).
- `data/weather_*.csv`: hourly temperature and solar irradiance for Houston, Midland, Dallas and Ithaca, 2021-2024,
  from the [Open-Meteo historical archive](https://open-meteo.com/en/docs/historical-weather-api).
- `storagecall/chemistries.json`: system-level cost and performance values, rounded from public ranges (PNNL 2022
  Energy Storage Cost and Performance Assessment, NREL ATB 2024, vendor datasheets). Iron-air values are
  pre-commercial vendor targets. These are fixed eval inputs shown to the model, not a forecast.

Re-fetch with `python scripts/fetch_data.py`.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q tests                 # physics + grading tests
.venv/bin/python scripts/oracle.py                  # recompute best answers (about 11 minutes)
.venv/bin/python run_eval.py --model qwen2.5:7b     # any Ollama model
OPENAI_API_KEY=... .venv/bin/python run_eval.py --model <name> --base-url https://<provider>/v1
.venv/bin/python scripts/export_site.py             # rebuild site/data.json
cd site && python -m http.server 8000               # open http://localhost:8000
```

## Limitations

- Market revenue is day-ahead energy arbitrage only. Real Texas batteries also earned ancillary-service revenue,
  which was large in 2021-2023, so absolute NPVs are conservative. Perfect-foresight dispatch overstates arbitrage,
  which pushes the other way. The point of the market tests is the *relative* swing between years, not a bankable NPV.
- Each hidden market scenario repeats one real year for the whole project life. That is a stress test, not a forecast.
- The thermal model is simple: first-order lag from outdoor air, a fixed solar gain for cabinets, and a capacity
  factor curve per chemistry. Aging is a calendar term (Q10 per +10 C) plus a cycle term, no path dependence.
- Chemistry parameters are rounded public ranges, and iron-air is not yet commercial at scale.
- Models were run once each at temperature 0 on a CPU, so small open models only. The harness accepts any
  OpenAI-compatible API.
