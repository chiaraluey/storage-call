"""Download the real data the eval runs on (needs internet; output is committed).

ERCOT day-ahead hub prices (NP4-180-ER via gridstatus) and hourly weather from Open-Meteo's ERA5 archive.
"""
import json
import pathlib
import urllib.request

import gridstatus
import pandas as pd

OUT = pathlib.Path(__file__).resolve().parent.parent / "data"
ERCOT_YEARS = [2021, 2022, 2023, 2024]
ERCOT_HUBS = ["HB_HOUSTON", "HB_WEST", "HB_NORTH"]
SITES = {"houston": (29.76, -95.37), "midland": (31.99, -102.08), "ithaca": (42.44, -76.50),
         "dallas": (32.78, -96.80)}


def ercot():
    e = gridstatus.Ercot()
    frames = []
    for y in ERCOT_YEARS:
        df = e.get_dam_spp(y)
        df = df[df["Location"].isin(ERCOT_HUBS)]
        frames.append(df.pivot_table(index="Interval Start", columns="Location", values="SPP"))
    df = pd.concat(frames).sort_index()
    df.index = df.index.tz_convert("US/Central").strftime("%Y-%m-%dT%H:%M%z")
    df.round(2).to_csv(OUT / "ercot_dam_hubs.csv", index_label="time")
    print("ercot", df.shape)


def weather():
    for name, (lat, lon) in SITES.items():
        url = ("https://archive-api.open-meteo.com/v1/archive?"
               f"latitude={lat}&longitude={lon}&start_date=2021-01-01&end_date=2024-12-31"
               "&hourly=temperature_2m,shortwave_radiation&timezone=UTC")
        with urllib.request.urlopen(url, timeout=120) as r:
            h = json.load(r)["hourly"]
        df = pd.DataFrame({"time": h["time"], "temp_c": h["temperature_2m"], "ghi_wm2": h["shortwave_radiation"]})
        df.to_csv(OUT / f"weather_{name}.csv", index=False)
        print("weather", name, len(df))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    weather()
    ercot()
