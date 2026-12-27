#!/usr/bin/env python3
"""
Maintain a monthly-average COP -> USD exchange rate in config.json.

Uses the public @fawazahmed0/currency-api historical daily USD/COP series
(hosted on jsDelivr CDN, no API key). The rate for a given month is the mean
of all available daily rates in that month. By default we use the previous
(full) calendar month so the number is stable and complete.

Usage:
  python fx.py            # refresh to previous full month's average if needed
  python fx.py --force    # recompute regardless
"""

import argparse
import json
import os
import statistics
import urllib.request
from datetime import datetime, timezone, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
SOURCE = "currency-api (monthly avg of daily USD/COP)"


def daily_rate(date_str):
    url = f"https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date_str}/v1/currencies/usd.json"
    try:
        with urllib.request.urlopen(url, timeout=12) as r:
            d = json.load(r)
        return d.get("usd", {}).get("cop")
    except Exception:
        return None


def month_average(year, month):
    import calendar
    days = calendar.monthrange(year, month)[1]
    vals = []
    for day in range(1, days + 1):
        v = daily_rate(f"{year}-{month:02d}-{day:02d}")
        if v and 500 < v < 10000:
            vals.append(float(v))
    return round(statistics.mean(vals), 2) if vals else None, len(vals)


def refresh(force=False):
    now = datetime.now(timezone.utc)
    first_of_this = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month = first_of_this - timedelta(days=1)
    period = f"{last_month.year}-{last_month.month:02d}"

    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    if not force and cfg.get("usd_rate_period") == period and cfg.get("usd_rate"):
        return {"updated": False, "period": period, "usd_rate": cfg["usd_rate"]}

    rate, ndays = month_average(last_month.year, last_month.month)
    if rate is None:
        return {"updated": False, "error": "could not compute monthly average", "period": period}

    cfg["usd_rate"] = rate
    cfg["usd_rate_period"] = period
    cfg["usd_rate_source"] = SOURCE
    cfg["usd_rate_days"] = ndays
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return {"updated": True, "period": period, "usd_rate": rate, "days": ndays}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    print(json.dumps(refresh(ap.parse_args().force), ensure_ascii=False))
