"""Real hourly inputs: ERCOT day-ahead hub prices and ERA5 weather, aligned on UTC hours."""
import functools
import pathlib

import numpy as np
import pandas as pd

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


@functools.lru_cache(None)
def _prices():
    df = pd.read_csv(DATA / "ercot_dam_hubs.csv")
    df.index = pd.to_datetime(df.pop("time"), utc=True)
    return df


@functools.lru_cache(None)
def _weather(site):
    df = pd.read_csv(DATA / f"weather_{site}.csv")
    df.index = pd.to_datetime(df.pop("time"), utc=True)
    return df


def _year_index(year):
    start = pd.Timestamp(f"{year}-01-01", tz="US/Central").tz_convert("UTC")
    end = pd.Timestamp(f"{year + 1}-01-01", tz="US/Central").tz_convert("UTC")
    return pd.date_range(start, end, freq="h", inclusive="left")


def prices(hub, year):
    """$/MWh, one value per hour of the local (US/Central) calendar year."""
    s = _prices()[hub].reindex(_year_index(year))
    return s.interpolate(limit_direction="both").to_numpy()


def weather(site, start, hours):
    """(temp_c, ghi_wm2) arrays for `hours` hours from local timestamp `start` (str, US/Central for TX, US/Eastern for NY)."""
    tz = "US/Eastern" if site == "ithaca" else "US/Central"
    t0 = pd.Timestamp(start, tz=tz).tz_convert("UTC")
    df = _weather(site).reindex(pd.date_range(t0, periods=hours, freq="h")).interpolate(limit_direction="both")
    return df["temp_c"].to_numpy(), df["ghi_wm2"].to_numpy()


def weather_year(site, year):
    tz = "US/Eastern" if site == "ithaca" else "US/Central"
    start = pd.Timestamp(f"{year}-01-01", tz=tz)
    hours = int((pd.Timestamp(f"{year + 1}-01-01", tz=tz) - start) / pd.Timedelta("1h"))
    return weather(site, f"{year}-01-01", hours)


def local_hours(site, start, hours):
    tz = "US/Eastern" if site == "ithaca" else "US/Central"
    return pd.date_range(pd.Timestamp(start, tz=tz), periods=hours, freq="h").hour.to_numpy()


def ema(x, tau_h):
    """Thermal-mass smoothing: first-order lag with time constant tau_h hours."""
    a = 1.0 / tau_h
    out = np.empty_like(x, dtype=float)
    acc = x[0]
    for i, v in enumerate(x):
        acc += a * (v - acc)
        out[i] = acc
    return out
