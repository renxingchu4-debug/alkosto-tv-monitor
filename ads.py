#!/usr/bin/env python3
"""
Fetch Kevel sponsored/ad slots rendered on Alkosto's TV category page
using headless Chrome, and diff consecutive ad snapshots.

Extracts each ad creative's ad-id, creative name (usually contains brand +
model), and landing URL decoded from the Kevel redirect link.
"""

import html
import json
import os
import re
import subprocess
import urllib.parse
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AD_DIR = os.path.join(BASE_DIR, "ads")

CHROME_CANDIDATES = [
    os.environ.get("CHROME_BIN", ""),
    "/Users/crx/Library/Caches/ms-playwright/chromium-1232/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
    "/Users/crx/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    # Linux (GitHub Actions / servers)
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

KNOWN_BRANDS = ["SAMSUNG", "LG", "TCL", "KALLEY", "PANASONIC", "HYUNDAI",
                "CHALLENGER", "HISENSE", "SONY", "PHILIPS"]


def find_chrome():
    import shutil
    for c in CHROME_CANDIDATES:
        if c and os.path.isfile(c):
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    return None


def brand_from_text(text):
    up = html.unescape(text or "").upper()
    for b in KNOWN_BRANDS:
        if b in up:
            return b
    return ""


def parse_ads(dom):
    ads = []
    seen = set()
    for m in re.finditer(r'data-creative-name="([^"]*)"\s+data-ad-id="([^"]*)"', dom):
        raw_name = html.unescape(m.group(1)).replace("&quot;", '"')
        ad_id = m.group(2)
        if ad_id in seen:
            continue
        seen.add(ad_id)
        seg = dom[m.start():m.start() + 1800]
        href_m = re.search(r'<a href="([^"]*)"', seg)
        landing = ""
        if href_m:
            u = html.unescape(href_m.group(1))
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
                landing = qs.get("ur", [""])[0]
            except Exception:
                landing = ""
        img_m = re.search(r'<img[^>]*src="([^"]*)"', seg)
        ads.append({
            "ad_id": ad_id,
            "creative": raw_name,
            "brand": brand_from_text(raw_name),
            "landing": landing,
            "image": img_m.group(1) if img_m else "",
        })
    return ads


def fetch_ads(page_url, chrome=None):
    chrome = chrome or find_chrome()
    if not chrome:
        raise RuntimeError("No headless Chrome found for ad-slot rendering")
    cmd = [
        chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
        "--virtual-time-budget=12000", f"--user-agent={UA}", "--dump-dom", page_url,
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=90)
    dom = proc.stdout.decode("utf-8", errors="ignore")
    ads = parse_ads(dom)
    return ads


def save_ads(ads, date_str):
    os.makedirs(AD_DIR, exist_ok=True)
    path = os.path.join(AD_DIR, f"{date_str}.json")
    payload = {
        "date": date_str,
        "captured_at": datetime.now().isoformat(),
        "count": len(ads),
        "ad_brands": sorted({a["brand"] for a in ads if a["brand"]}),
        "ads": ads,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def list_ad_snapshots():
    if not os.path.isdir(AD_DIR):
        return []
    return sorted(f for f in os.listdir(AD_DIR) if f.endswith(".json"))


def load_ads(filename):
    with open(os.path.join(AD_DIR, filename), encoding="utf-8") as f:
        return json.load(f)


def diff_ads(prev, curr):
    """Compare ad brand sets and creative ad-ids between two snapshots."""
    p_brands = set(prev.get("ad_brands", []))
    c_brands = set(curr.get("ad_brands", []))
    p_ids = {a["ad_id"]: a for a in prev.get("ads", [])}
    c_ids = {a["ad_id"]: a for a in curr.get("ads", [])}
    return {
        "new_brands": sorted(c_brands - p_brands),
        "dropped_brands": sorted(p_brands - c_brands),
        "new_creatives": [c_ids[k] for k in c_ids if k not in p_ids],
        "dropped_creatives": [p_ids[k] for k in p_ids if k not in c_ids],
        "prev_brands": sorted(p_brands),
        "curr_brands": sorted(c_brands),
    }


if __name__ == "__main__":
    import sys
    date_str = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y-%m-%d")
    page = "https://www.alkosto.com/tv-video/televisores/c/BI_120_ALKOS"
    ads = fetch_ads(page)
    p = save_ads(ads, date_str)
    print(json.dumps({"snapshot": os.path.basename(p), "count": len(ads),
                      "brands": sorted({a["brand"] for a in ads if a["brand"]}),
                      "ads": ads}, ensure_ascii=False, indent=2))
