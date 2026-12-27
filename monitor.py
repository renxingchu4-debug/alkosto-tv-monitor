#!/usr/bin/env python3
"""
Alkosto TV competitor monitor.

Fetches TV/Smart TV products from Alkosto's public Algolia index, stores daily
snapshots, and diffs consecutive snapshots to detect:
  - price changes (up / down, with amount and percentage)
  - new listings (上新)
  - delisted products (下架)

Also generates English (optionally Spanish) reports and sends email via SMTP
when configured.

Usage:
  python3 monitor.py run        # fetch + snapshot + diff, print JSON summary
  python3 monitor.py diff       # diff the two most recent snapshots (no network)
  python3 monitor.py report     # generate weekly English report from recent snapshots
  python3 monitor.py send FILE  # send an HTML report file by email (requires email.enabled)
"""

import argparse
import json
import os
import re
import smtplib
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from email.headerregistry import Address

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
SNAP_DIR = os.path.join(BASE_DIR, "snapshots")
REPORT_DIR = os.path.join(BASE_DIR, "reports")
STATE_PATH = os.path.join(BASE_DIR, "state.json")


def load_config():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def fetch_products(cfg):
    """Fetch all TV products from Algolia, handling pagination."""
    alg = cfg["algolia"]
    url = f"{alg['host']}/1/indexes/{alg['index']}/query"
    headers = {
        "X-Algolia-Application-Id": alg["app_id"],
        "X-Algolia-API-Key": alg["api_key"],
        "Content-Type": "application/json",
    }
    all_hits = []
    page = 0
    while True:
        body = {
            "query": "",
            "hitsPerPage": 1000,
            "page": page,
            "facetFilters": [f"categorypath_string_mv:{cfg['category_path']}"],
        }
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("hits", [])
        all_hits.extend(hits)
        nb_pages = data.get("nbPages", 1)
        page += 1
        if page >= nb_pages or not hits:
            break
    return all_hits


KNOWN_BRANDS = ["SAMSUNG", "LG", "TCL", "KALLEY", "PANASONIC", "HYUNDAI", "CHALLENGER", "HISENSE", "SONY", "PHILIPS"]


def first(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def created_date(ts):
    """Convert Algolia createddate_long (epoch seconds) to YYYY-MM-DD (Bogota UTC-5)."""
    if not ts:
        return ""
    try:
        return (datetime.fromtimestamp(float(ts), timezone(timedelta(hours=-5)))).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return ""


HZ_RE = re.compile(r'\b(\d{2,3})\s*hz\b', re.I)


def extract_hz(h):
    """Extract refresh rate (Hz) from product marketing text; return highest plausible value."""
    blob = " ".join(str(h.get(k, "")) for k in (
        "name_text_es", "keyfeatures_string_mv", "characteristics_es_string",
        "resumenEmotivo_es_string", "comparableattributes_string_mv",
        "comparableattributes_detailed_string_mv",
    ))
    vals = [int(v) for v in HZ_RE.findall(blob) if 50 <= int(v) <= 240]
    # Exclude implausible odd numbers; prefer common refresh rates
    vals = [v for v in vals if v in (50, 60, 100, 120, 144, 165, 200, 240)]
    return max(vals) if vals else None


def normalize(hits, cfg):
    """Turn raw Algolia hits into a clean SKU-keyed catalog with full TV attributes."""
    price_field = cfg["price_field"]
    list_field = cfg["list_price_field"]
    site_url = cfg["site_url"].rstrip("/")
    catalog = {}
    for h in hits:
        sku = str(h.get("code_string") or h.get("objectID") or "").strip()
        if not sku:
            continue
        price = h.get(price_field)
        if price is None:
            price = h.get("pricevalue_cop_double") or h.get("lowestprice_double")
        list_price = h.get(list_field) or h.get("baseprice_cop_string")
        name = (h.get("name_text_es") or "").strip()
        url_path = h.get("url_es_string") or ""
        url = site_url + url_path if url_path.startswith("/") else url_path
        brands = h.get("brand_string_mv") or []
        brand = brands[0] if brands else (h.get("marca_text") or "")
        # Refurbished TVs are tagged brand=ALKOSTO; recover the real brand from the title
        if brand.upper() == "ALKOSTO":
            up = name.upper()
            for kb in KNOWN_BRANDS:
                if kb in up:
                    brand = kb
                    break
        size = first(h.get("pantalla-tv-pulgadas_int_mv"))
        tech = first(h.get("tipo-pantalla-tv-monitor_string_mv")) or ""
        resolution = first(h.get("resolucion-pantalla-tv-monitor_string_mv")) or ""
        tier = first(h.get("gama-producto_string_mv")) or ""
        os_name = first(h.get("sistema-operativo-tv_string_mv")) or ""
        created = created_date(h.get("createddate_long"))
        catalog[sku] = {
            "sku": sku,
            "name": name,
            "brand": brand,
            "size_in": int(size) if size is not None else None,
            "tech": tech,
            "resolution": resolution,
            "hz": extract_hz(h),
            "tier": tier,
            "os": os_name,
            "price": float(price) if price is not None else None,
            "list_price": float(list_price) if list_price is not None else None,
            "in_stock": bool(h.get("instockflag_boolean")),
            "stock_level": h.get("stocklevel_int"),
            "url": url,
            "image": h.get("img-310wx310h_string") or "",
            "created_date": created,
            "created_ts": h.get("createddate_long"),
            "reviews": h.get("totalreviews_int") or 0,
            "rating": h.get("averagescore_double") or 0.0,
            "heat_score": h.get("salesproducts_double"),
            "updated": h.get("last_updated_date") or "",
            "refurbished": bool(h.get("isRefurbished_boolean")) or ("reacondicionado" in name.lower()),
        }
    return catalog


def save_snapshot(catalog, date_str):
    os.makedirs(SNAP_DIR, exist_ok=True)
    path = os.path.join(SNAP_DIR, f"{date_str}.json")
    payload = {
        "date": date_str,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "count": len(catalog),
        "products": catalog,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def list_snapshots():
    if not os.path.isdir(SNAP_DIR):
        return []
    return sorted(
        f for f in os.listdir(SNAP_DIR) if f.endswith(".json")
    )


def load_snapshot(filename):
    with open(os.path.join(SNAP_DIR, filename), encoding="utf-8") as f:
        return json.load(f)


def diff_catalogs(prev, curr, min_pct=0.0):
    """Compare two SKU-keyed catalogs and return structured changes."""
    prev_p = prev["products"]
    curr_p = curr["products"]
    price_changes = []
    additions = []
    removals = []
    restocks = []

    for sku, item in curr_p.items():
        if sku not in prev_p:
            additions.append(item)
        else:
            old = prev_p[sku]
            op, np = old.get("price"), item.get("price")
            if op is not None and np is not None and op != np:
                delta = np - op
                pct = (delta / op * 100) if op else 0.0
                if abs(pct) >= min_pct:
                    price_changes.append({
                        "sku": sku,
                        "name": item["name"],
                        "brand": item["brand"],
                        "url": item["url"],
                        "old_price": op,
                        "new_price": np,
                        "delta": delta,
                        "pct": round(pct, 2),
                        "direction": "up" if delta > 0 else "down",
                    })
            if not old.get("in_stock") and item.get("in_stock"):
                restocks.append(item)

    for sku, item in prev_p.items():
        if sku not in curr_p:
            removals.append(item)

    price_changes.sort(key=lambda x: abs(x["pct"]), reverse=True)
    additions.sort(key=lambda x: x["name"])
    removals.sort(key=lambda x: x["name"])
    return {
        "price_changes": price_changes,
        "additions": additions,
        "removals": removals,
        "restocks": restocks,
        "summary": {
            "price_changes": len(price_changes),
            "additions": len(additions),
            "removals": len(removals),
            "restocks": len(restocks),
            "prev_count": len(prev_p),
            "curr_count": len(curr_p),
        },
    }


def fmt_cop(value, cfg):
    if value is None:
        return "N/A"
    try:
        return cfg["currency_symbol"] + f"{float(value):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return str(value)


def has_changes(changes):
    return any(changes[k] for k in ("price_changes", "additions", "removals"))


def render_html_report(changes, cfg, period_label, date_str, include_spanish=False):
    """Render a clean English HTML email report."""
    sym = cfg["currency_symbol"]
    s = changes["summary"]

    def esc(t):
        return (
            str(t or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    rows_price = ""
    for c in changes["price_changes"]:
        color = "#c0392b" if c["direction"] == "up" else "#1e8449"
        arrow = "▲" if c["direction"] == "up" else "▼"
        sign = "+" if c["delta"] > 0 else "-"
        rows_price += (
            f"<tr>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eee;'>"
            f"<a href='{esc(c['url'])}' style='color:#1a73e8;text-decoration:none;'>{esc(c['name'])}</a>"
            f"<div style='font-size:11px;color:#888;'>SKU {esc(c['sku'])} · {esc(c['brand'])}</div></td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eee;white-space:nowrap;color:#888;'>{fmt_cop(c['old_price'],cfg)}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eee;white-space:nowrap;font-weight:600;'>{fmt_cop(c['new_price'],cfg)}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eee;white-space:nowrap;color:{color};font-weight:600;'>{arrow} {sign}{fmt_cop(abs(c['delta']),cfg)} ({sign}{abs(c['pct']):.1f}%)</td>"
            f"</tr>"
        )
    if not rows_price:
        rows_price = "<tr><td colspan='4' style='padding:10px;color:#888;'>No price changes.</td></tr>"

    def simple_rows(items, empty_msg):
        if not items:
            return f"<tr><td colspan='2' style='padding:10px;color:#888;'>{empty_msg}</td></tr>"
        out = ""
        for it in items:
            out += (
                f"<tr>"
                f"<td style='padding:8px 10px;border-bottom:1px solid #eee;'>"
                f"<a href='{esc(it['url'])}' style='color:#1a73e8;text-decoration:none;'>{esc(it['name'])}</a>"
                f"<div style='font-size:11px;color:#888;'>SKU {esc(it['sku'])} · {esc(it['brand'])}</div></td>"
                f"<td style='padding:8px 10px;border-bottom:1px solid #eee;white-space:nowrap;font-weight:600;'>{fmt_cop(it['price'],cfg)}</td>"
                f"</tr>"
            )
        return out

    es_note = ""
    if include_spanish:
        es_note = (
            "<p style='font-size:12px;color:#888;margin:16px 0 0;'>"
            "<b>Español:</b> {p} cambios de precio, {a} productos nuevos, {r} productos retirados "
            "en {cat} de Alkosto.</p>"
        ).format(p=s["price_changes"], a=s["additions"], r=s["removals"], cat=esc(cfg["category_name"]))

    html = f"""<div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;max-width:760px;color:#222;">
<h2 style="margin:0 0 4px;font-size:20px;">Alkosto TV &amp; Smart TV — {esc(period_label)}</h2>
<p style="margin:0 0 16px;color:#666;font-size:13px;">Category: {esc(cfg['category_name'])} · Report date: {esc(date_str)} · Prices in {esc(cfg['currency'])}</p>
<div style="display:table;width:100%;margin-bottom:18px;">
  <div style="display:table-cell;background:#f4f6f8;padding:12px;border-radius:8px;text-align:center;">
    <div style="font-size:22px;font-weight:600;color:#c0392b;">{s['price_changes']}</div><div style="font-size:12px;color:#666;">Price changes</div></div>
  <div style="display:table-cell;width:8px;"></div>
  <div style="display:table-cell;background:#f4f6f8;padding:12px;border-radius:8px;text-align:center;">
    <div style="font-size:22px;font-weight:600;color:#1e8449;">{s['additions']}</div><div style="font-size:12px;color:#666;">New listings</div></div>
  <div style="display:table-cell;width:8px;"></div>
  <div style="display:table-cell;background:#f4f6f8;padding:12px;border-radius:8px;text-align:center;">
    <div style="font-size:22px;font-weight:600;color:#7f8c8d;">{s['removals']}</div><div style="font-size:12px;color:#666;">Delisted</div></div>
</div>
<h3 style="font-size:15px;margin:0 0 8px;">Price changes</h3>
<table style="width:100%;border-collapse:collapse;font-size:13px;">
<thead><tr style="background:#fafafa;text-align:left;color:#666;font-weight:600;">
<th style="padding:8px 10px;">Product</th><th style="padding:8px 10px;">Was</th><th style="padding:8px 10px;">Now</th><th style="padding:8px 10px;">Change</th>
</tr></thead><tbody>{rows_price}</tbody></table>
<h3 style="font-size:15px;margin:22px 0 8px;">New listings ({s['additions']})</h3>
<table style="width:100%;border-collapse:collapse;font-size:13px;"><tbody>{simple_rows(changes['additions'],'No new listings.')}</tbody></table>
<h3 style="font-size:15px;margin:22px 0 8px;">Delisted products ({s['removals']})</h3>
<table style="width:100%;border-collapse:collapse;font-size:13px;"><tbody>{simple_rows(changes['removals'],'No delisted products.')}</tbody></table>
{es_note}
<p style="font-size:11px;color:#aaa;margin-top:20px;border-top:1px solid #eee;padding-top:10px;">
Automated competitor monitoring · {esc(cfg['site_url'])} · Tracked SKUs: {s.get('prev_count','-')} → {s.get('curr_count', s.get('snapshots', '-'))}
</p>
</div>"""
    return html


def send_email(cfg, subject, html_body):
    ec = cfg["email"]
    if not ec.get("enabled"):
        raise RuntimeError("Email is not enabled in config.json")
    recipients = ec.get("recipients") or []
    if not recipients:
        raise RuntimeError("No email recipients configured")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = Address(display_name=ec.get("from_name", "Monitor"), addr_spec=ec["smtp_user"])
    msg["To"] = ", ".join(recipients)
    msg.set_content("Please view this report in HTML format.")
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(ec["smtp_host"], int(ec["smtp_port"]), timeout=30) as smtp:
        if ec.get("use_tls"):
            smtp.starttls()
        smtp.login(ec["smtp_user"], ec["smtp_password"])
        smtp.send_message(msg)
    return len(recipients)


def aggregate_range(snap_files, cfg):
    """Aggregate changes across a range of consecutive snapshots (for weekly report)."""
    merged = {"price_changes": [], "additions": [], "removals": [], "restocks": []}
    for i in range(1, len(snap_files)):
        prev = load_snapshot(snap_files[i - 1])
        curr = load_snapshot(snap_files[i])
        d = diff_catalogs(prev, curr, cfg.get("min_price_change_pct", 0.0))
        # For price changes, keep latest price per SKU; dedupe additions/removals by SKU
        for c in d["price_changes"]:
            merged["price_changes"].append(c)
        merged["additions"].extend(d["additions"])
        merged["removals"].extend(d["removals"])
    # Keep the latest price change record per SKU
    latest = {}
    for c in merged["price_changes"]:
        latest[c["sku"]] = c
    merged["price_changes"] = sorted(latest.values(), key=lambda x: abs(x["pct"]), reverse=True)
    # A product that appeared then disappeared within the week is not a net addition/removal
    added_skus = {x["sku"] for x in merged["additions"]}
    removed_skus = {x["sku"] for x in merged["removals"]}
    net_add = [x for x in merged["additions"] if x["sku"] not in removed_skus]
    net_rem = [x for x in merged["removals"] if x["sku"] not in added_skus]
    merged["additions"] = net_add
    merged["removals"] = net_rem
    merged["summary"] = {
        "price_changes": len(merged["price_changes"]),
        "additions": len(net_add),
        "removals": len(net_rem),
        "snapshots": len(snap_files),
    }
    return merged


def cmd_run(cfg, date_str=None, with_ads=True):
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")
    hits = fetch_products(cfg)
    catalog = normalize(hits, cfg)
    snaps = list_snapshots()
    # Compare against the most recent snapshot strictly BEFORE date_str.
    # This keeps repeated runs on the same day idempotent (always vs previous day).
    prev_files = [f for f in snaps if f[:-5] < date_str]
    prev = load_snapshot(prev_files[-1]) if prev_files else None
    curr = {"date": date_str, "captured_at": datetime.now(timezone.utc).isoformat(),
            "count": len(catalog), "products": catalog}
    path = save_snapshot(catalog, date_str)

    ad_info = None
    if with_ads:
        try:
            import ads as ads_mod
            page_url = cfg["site_url"].rstrip("/") + "/tv-video/televisores/c/BI_120_ALKOS"
            ad_list = ads_mod.fetch_ads(page_url)
            ads_mod.save_ads(ad_list, date_str)
            ad_prev = [f for f in ads_mod.list_ad_snapshots() if f[:-5] < date_str]
            ad_diff = None
            if ad_prev:
                ad_diff = ads_mod.diff_ads(ads_mod.load_ads(ad_prev[-1]),
                                           ads_mod.load_ads(f"{date_str}.json"))
            ad_info = {
                "count": len(ad_list),
                "brands": sorted({a["brand"] for a in ad_list if a["brand"]}),
                "diff": ad_diff,
            }
        except Exception as e:
            ad_info = {"error": str(e)}

    if prev is None:
        result = {
            "mode": "baseline", "date": date_str, "snapshot": os.path.basename(path),
            "count": len(catalog), "changes": None, "ads": ad_info,
            "message": "Baseline created. No previous snapshot to compare."
        }
    else:
        changes = diff_catalogs(prev, curr, cfg.get("min_price_change_pct", 0.0))
        result = {
            "mode": "diff", "date": date_str, "snapshot": os.path.basename(path),
            "prev_snapshot": prev_files[-1], "changes": changes,
            "has_changes": has_changes(changes), "ads": ad_info,
        }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run", "diff", "report", "send", "baseline-info"])
    parser.add_argument("--date", default=None)
    parser.add_argument("--file", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    cfg = load_config()
    if args.action == "run":
        print(json.dumps(cmd_run(cfg, args.date), ensure_ascii=False, indent=2))
    elif args.action == "diff":
        snaps = list_snapshots()
        if len(snaps) < 2:
            print(json.dumps({"error": "Need at least 2 snapshots", "snapshots": snaps}))
            return
        prev, curr = load_snapshot(snaps[-2]), load_snapshot(snaps[-1])
        changes = diff_catalogs(prev, curr, cfg.get("min_price_change_pct", 0.0))
        print(json.dumps({"prev": snaps[-2], "curr": snaps[-1],
                          "has_changes": has_changes(changes), "changes": changes},
                         ensure_ascii=False, indent=2))
    elif args.action == "report":
        snaps = list_snapshots()
        if not snaps:
            print(json.dumps({"error": "No snapshots found"}))
            return
        week = snaps[-8:]  # last 7 days of snapshots
        if len(week) >= 2:
            changes = aggregate_range(week, cfg)
        else:
            changes = diff_catalogs(load_snapshot(week[0]), load_snapshot(week[-1]))
            changes["summary"] = {
                "price_changes": len(changes["price_changes"]),
                "additions": len(changes["additions"]),
                "removals": len(changes["removals"]),
                "snapshots": len(week),
            }
        today = datetime.now().strftime("%Y-%m-%d")
        label = "Weekly Report"
        html = render_html_report(changes, cfg, label, today, include_spanish=True)
        os.makedirs(REPORT_DIR, exist_ok=True)
        out = args.out or os.path.join(REPORT_DIR, f"weekly_{today}.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(html)
        print(json.dumps({
            "report": out, "period": f"{week[0]} .. {week[-1]}",
            "summary": changes["summary"], "has_changes": has_changes(changes)
        }, ensure_ascii=False, indent=2))
    elif args.action == "send":
        if not args.file:
            print(json.dumps({"error": "--file required"}))
            return
        with open(args.file, encoding="utf-8") as f:
            html = f.read()
        subject = f"Alkosto TV & Smart TV — Weekly Report ({datetime.now().strftime('%Y-%m-%d')})"
        n = send_email(cfg, subject, html)
        print(json.dumps({"sent": True, "recipients": n, "subject": subject}))
    elif args.action == "baseline-info":
        snaps = list_snapshots()
        print(json.dumps({"snapshots": snaps, "count": len(snaps)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
