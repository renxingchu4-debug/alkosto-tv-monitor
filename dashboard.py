#!/usr/bin/env python3
"""
Build self-contained bilingual (zh / es) HTML intelligence dashboards for Alkosto TV.

Top section (daily, brand-agnostic):
  - today's price changes (which brand's which products changed price)
  - today's new launches / delistings
Per-brand sections:
  - the brand's full SKU table (incl. refresh rate Hz)
  - size-share pie chart + display-tech-share pie chart (after the table)
Plus ad-slot monitor and search/filter/sort.

Outputs:
  dashboard.html     (Chinese)
  dashboard_es.html  (Spanish)
"""

import collections
import json
import os
from datetime import datetime, timedelta

import monitor as M
import ads as A

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_ZH = os.path.join(BASE_DIR, "dashboard.html")
OUT_ES = os.path.join(BASE_DIR, "dashboard_es.html")
NEW_DAYS = 45

I18N = {
    "zh": {
        "title": "Alkosto TV 竞品情报仪表盘",
        "subtitle": "按天汇总变动 · 按品牌看尺寸与技术结构 · 数据日期 __DATE__",
        "snapinfo": "已积累 __N__ 份商品快照 · __M__ 份广告快照",
        "sec_daily": "今日动态汇总（__DATE__ · 全品牌）",
        "vs": "对比 __PREV__",
        "price_changes": "价格变动",
        "listing": "上新 / 下架",
        "note_base": "今天是<b>基线日</b>（已建立 __N__ 款 TV 的完整档案）。「价格变动 / 上新下架 / 上次价格」将在明天第二次抓取后自动填充；各品牌占比与 SKU 清单现已可见。",
        "note_diff": "价格涨跌基于 <b>__PREV__</b> → <b>__DATE__</b> 的快照对比；上架日期取自商品建档时间。",
        "sec_brands": "按品牌浏览（SKU 清单 + 尺寸 / 显示技术占比）",
        "search_ph": "搜索型号 / SKU / 显示技术 / 尺寸…",
        "all_tech": "全部显示技术",
        "all_size": "全部尺寸",
        "only_new": "只看新品",
        "only_change": "只看价格变动",
        "rowcount": "显示 __A__ / __B__ 款",
        "th_product": "商品 / SKU",
        "th_size": "尺寸",
        "th_tech": "显示技术",
        "th_res": "分辨率",
        "th_hz": "刷新率",
        "th_price": "现价",
        "th_prev": "上次价格",
        "th_delta": "涨跌",
        "th_created": "上架日期",
        "brand_meta": "共 __N__ 款 SKU · 当前显示 __M__ 款",
        "pie_size": "尺寸占比",
        "pie_tech": "显示技术占比",
        "unspecified": "未标注",
        "badge_new": "新品",
        "badge_refurb": "翻新",
        "badge_add": "上新",
        "badge_rem": "下架",
        "orig_price": "原价",
        "base": "基线",
        "empty_price": "今日无价格变动",
        "empty_listing": "今日无上新或下架",
        "empty_rows": "没有符合条件的商品",
        "empty_pie": "无数据",
        "cnt_price": "__N__ 款",
        "cnt_listing": "上新 __A__ · 下架 __R__",
        "sec_ads": "广告位监控（Kevel Sponsored）",
        "ads_title": "当前广告位 · 品牌投放",
        "ads_hint": "广告位变化将在下次抓取后自动对比",
        "ads_bought": "本期买广告位的品牌：",
        "ads_own": "平台自营 / 活动",
        "ads_diff": "广告位变化",
        "ads_new": "新买广告位的品牌：",
        "ads_drop": "退出广告位的品牌：",
        "ads_creative": "新广告创意：",
        "hint_sort": "点击表头排序 · 价格单位 COP（哥伦比亚比索）",
        "hint_price": "涨价红 · 降价绿",
        "all_brands": "All · 全部品牌",
        "switch_lang": "Ver en español",
        "switch_href": "dashboard_es.html",
        "lang_label": "语言 / Idioma",
        "ads_filter_note": "当前按 <b>__B__</b> 筛选",
        "ads_empty_brand": "该品牌当前无广告位投放",
        "sec_daily": "近 __D__ 天变动汇总（__DATE__ · 全品牌）",
        "sec_daily_hint": "仅展示最近 __D__ 天，更早变动归入月度复盘",
        "empty_price": "近 __D__ 天无价格变动",
        "empty_listing": "近 __D__ 天无上新或下架",
        "th_date": "日期",
        "sec_month": "月度复盘（近 __DM__ 天）",
        "month_hint": "按天汇总 · 点击某天展开明细",
        "m_date": "日期", "m_price": "价格变动", "m_up": "涨价", "m_down": "降价",
        "m_add": "上新", "m_rem": "下架", "m_brands": "涉及品牌", "m_detail": "明细",
        "m_empty": "暂无月度复盘数据（累积快照后自动生成）",
        "m_expand": "展开", "m_collapse": "收起",
        "th_orig": "原价",
        "th_prev": "上次价格",
        "price_note": "所有价格附美金价（按 __P__ 月均汇率 1 USD = __R__ COP 换算）",
        "usd_approx": "≈ US$",
        "pc_hint": "同一 SKU 的多次变动合并展示 · 仅记录客户实付价（不含营销原价）· 涨价红 / 降价绿",
        "pc_filter_label": "筛选品牌",
    },
    "es": {
        "title": "Panel de Inteligencia Competitiva de TV — Alkosto",
        "subtitle": "Resumen diario de cambios · Estructura por marca · Fecha __DATE__",
        "snapinfo": "__N__ instantáneas de productos · __M__ instantáneas de anuncios",
        "sec_daily": "Resumen del día (__DATE__ · todas las marcas)",
        "vs": "vs. __PREV__",
        "price_changes": "Cambios de precio",
        "listing": "Nuevos / Retirados",
        "note_base": "Hoy es el <b>día base</b> (se registraron __N__ modelos de TV). Los <b>cambios de precio / altas y bajas / precio anterior</b> se completarán automáticamente a partir de la próxima captura; las proporciones y el listado ya están disponibles.",
        "note_diff": "Las variaciones comparan <b>__PREV__</b> → <b>__DATE__</b>; la fecha de lanzamiento proviene del registro del producto.",
        "sec_brands": "Explorar por marca (listado de SKU + participación por tamaño / tecnología)",
        "search_ph": "Buscar modelo / SKU / tecnología / tamaño…",
        "all_tech": "Todas las tecnologías",
        "all_size": "Todos los tamaños",
        "only_new": "Solo novedades",
        "only_change": "Solo cambios de precio",
        "rowcount": "Mostrando __A__ / __B__ modelos",
        "th_product": "Producto / SKU",
        "th_size": "Tamaño",
        "th_tech": "Tecnología",
        "th_res": "Resolución",
        "th_hz": "Refresco",
        "th_price": "Precio actual",
        "th_prev": "Precio anterior",
        "th_delta": "Variación",
        "th_created": "Fecha de lanzamiento",
        "brand_meta": "__N__ SKU en total · __M__ mostrados",
        "pie_size": "Participación por tamaño",
        "pie_tech": "Participación por tecnología",
        "unspecified": "Sin especificar",
        "badge_new": "Nuevo",
        "badge_refurb": "Reacondicionado",
        "badge_add": "Nuevo",
        "badge_rem": "Retirado",
        "orig_price": "Precio original",
        "base": "Base",
        "empty_price": "Sin cambios de precio hoy",
        "empty_listing": "Sin altas ni bajas hoy",
        "empty_rows": "No hay productos que coincidan",
        "empty_pie": "Sin datos",
        "cnt_price": "__N__ modelos",
        "cnt_listing": "__A__ nuevos · __R__ retirados",
        "sec_ads": "Monitoreo de espacios publicitarios (Kevel Sponsored)",
        "ads_title": "Anuncios actuales · Marcas anunciantes",
        "ads_hint": "Los cambios se compararán en la próxima captura",
        "ads_bought": "Marcas con anuncios en este período:",
        "ads_own": "Promoción propia de Alkosto",
        "ads_diff": "Cambios en anuncios",
        "ads_new": "Marcas que comenzaron a anunciar:",
        "ads_drop": "Marcas que dejaron de anunciar:",
        "ads_creative": "Nuevas creatividades:",
        "hint_sort": "Clic en encabezado para ordenar · Precios en COP (pesos colombianos)",
        "hint_price": "Alza en rojo · Baja en verde",
        "all_brands": "Todas las marcas",
        "switch_lang": "Ver en chino",
        "switch_href": "dashboard.html",
        "lang_label": "语言 / Idioma",
        "ads_filter_note": "Filtrado por <b>__B__</b>",
        "ads_empty_brand": "Esta marca no tiene anuncios actualmente",
        "sec_daily": "Cambios de los últimos __D__ días (__DATE__ · todas las marcas)",
        "sec_daily_hint": "Solo últimos __D__ días; cambios anteriores van al resumen mensual",
        "empty_price": "Sin cambios de precio en los últimos __D__ días",
        "empty_listing": "Sin altas ni bajas en los últimos __D__ días",
        "th_date": "Fecha",
        "sec_month": "Resumen mensual (últimos __DM__ días)",
        "month_hint": "Agrupado por día · clic en un día para ver detalle",
        "m_date": "Fecha", "m_price": "Cambios de precio", "m_up": "Alzas", "m_down": "Bajas",
        "m_add": "Nuevos", "m_rem": "Retirados", "m_brands": "Marcas", "m_detail": "Detalle",
        "m_empty": "Sin datos mensuales aún (se acumula con las instantáneas diarias)",
        "m_expand": "Ver", "m_collapse": "Ocultar",
        "th_orig": "Precio original",
        "price_note": "Todos los precios incluyen equivalente en USD (tasa media de __P__: 1 USD = __R__ COP)",
        "usd_approx": "≈ US$",
        "pc_hint": "Cambios del mismo SKU agrupados · solo precio que paga el cliente (sin precio de lista) · alza rojo / baja verde",
        "pc_filter_label": "Filtrar marca",
    },
}


TOP_WINDOW_DAYS = 7     # changes shown at top roll off after 7 days
MONTH_WINDOW_DAYS = 30  # monthly review table covers last 30 days


def build_data(cfg):
    snaps = M.list_snapshots()
    if not snaps:
        raise RuntimeError("No product snapshots found")
    curr = M.load_snapshot(snaps[-1])
    prev = M.load_snapshot(snaps[-2]) if len(snaps) >= 2 else None
    products = curr["products"]
    prev_products = prev["products"] if prev else {}

    price_changes, additions, removals = [], [], []
    if prev:
        d = M.diff_catalogs(prev, curr, cfg.get("min_price_change_pct", 0.0))
        price_changes = d["price_changes"]
        additions = d["additions"]
        removals = d["removals"]

    # Rebuild a per-day change ledger from every consecutive snapshot pair.
    # This accumulates naturally as the daily job commits new snapshots.
    daily = []
    for i in range(1, len(snaps)):
        a = M.load_snapshot(snaps[i - 1])
        b = M.load_snapshot(snaps[i])
        dd = M.diff_catalogs(a, b, cfg.get("min_price_change_pct", 0.0))
        daily.append({
            "date": b["date"],
            "price_changes": dd["price_changes"],
            "additions": dd["additions"],
            "removals": dd["removals"],
            "up": sum(1 for c in dd["price_changes"] if c["direction"] == "up"),
            "down": sum(1 for c in dd["price_changes"] if c["direction"] == "down"),
        })

    def window_days(days):
        if not daily:
            return []
        last = datetime.strptime(daily[-1]["date"], "%Y-%m-%d")
        cutoff = last - timedelta(days=days - 1)
        return [x for x in daily if datetime.strptime(x["date"], "%Y-%m-%d") >= cutoff]

    top_daily = window_days(TOP_WINDOW_DAYS)
    month_daily = window_days(MONTH_WINDOW_DAYS)

    # Top price changes: keep EVERY change in the 7-day window (not deduped),
    # each tagged with its date, then group by SKU so one SKU's multiple changes
    # appear as consecutive rows under a single merged SKU cell.
    # Note: only the actual payable price (discountprice_double) is tracked;
    # the platform's marketing list price is intentionally excluded.
    top_price = []
    for day in top_daily:
        for c in day["price_changes"]:
            rec = dict(c)
            rec["date"] = day["date"]
            top_price.append(rec)
    # Group by SKU (and within SKU by date ascending), SKU groups ordered by
    # most recent change date descending so the freshest activity is on top.
    top_price.sort(key=lambda x: (x["sku"], x["date"]))
    sku_order = {}
    for r in top_price:
        sku_order[r["sku"]] = max(sku_order.get(r["sku"], ""), r["date"])
    top_price.sort(key=lambda x: (-int(sku_order[x["sku"]].replace("-", "")), x["sku"], x["date"]))

    def merge_changes(days_list, key):
        latest = {}
        for day in days_list:
            for item in day[key]:
                rec = dict(item)
                rec["date"] = day["date"]
                latest[item["sku"]] = rec
        return sorted(latest.values(), key=lambda x: x["date"], reverse=True)

    top_add = merge_changes(top_daily, "additions")
    top_rem = merge_changes(top_daily, "removals")
    # A SKU both added and removed within the window is not a net listing change
    add_skus = {x["sku"] for x in top_add}
    rem_skus = {x["sku"] for x in top_rem}
    top_add = [x for x in top_add if x["sku"] not in rem_skus]
    top_rem = [x for x in top_rem if x["sku"] not in add_skus]

    change_map = {c["sku"]: c for c in price_changes}
    add_skus_now = {a["sku"] for a in additions}
    cutoff = (datetime.now() - timedelta(days=NEW_DAYS)).strftime("%Y-%m-%d")

    rows = []
    for sku, p in products.items():
        q = dict(p)
        ch = change_map.get(sku)
        q["prev_price"] = ch["old_price"] if ch else (prev_products.get(sku, {}).get("price"))
        q["delta"] = ch["delta"] if ch else None
        q["pct"] = ch["pct"] if ch else None
        q["direction"] = ch["direction"] if ch else None
        q["is_price_change"] = bool(ch)
        q["is_new_snapshot"] = sku in add_skus_now
        cd = p.get("created_date") or ""
        q["is_new_launch"] = bool(cd and cd >= cutoff)
        rows.append(q)

    ad_snaps = A.list_ad_snapshots()
    curr_ads = A.load_ads(ad_snaps[-1]) if ad_snaps else {"ads": [], "ad_brands": [], "date": ""}
    prev_ads = A.load_ads(ad_snaps[-2]) if len(ad_snaps) >= 2 else None
    ad_diff = A.diff_ads(prev_ads, curr_ads) if prev_ads else None

    return {
        "cfg": cfg, "date": curr["date"], "captured_at": curr.get("captured_at", ""),
        "prev_date": prev["date"] if prev else None, "snapshot_count": len(snaps),
        "rows": rows, "price_changes": price_changes, "additions": additions,
        "removals": removals, "curr_ads": curr_ads, "ad_diff": ad_diff,
        "ad_snapshot_count": len(ad_snaps), "new_days": NEW_DAYS,
        "top_price": top_price, "top_add": top_add, "top_rem": top_rem,
        "top_window": TOP_WINDOW_DAYS, "month_window": MONTH_WINDOW_DAYS,
        "month_daily": month_daily,
        "usd_rate": cfg.get("usd_rate"), "usd_rate_period": cfg.get("usd_rate_period", ""),
        "usd_rate_days": cfg.get("usd_rate_days", 0), "usd_rate_source": cfg.get("usd_rate_source", ""),
    }


TEMPLATE = r"""<!DOCTYPE html>
<html lang="__LANG__"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__T_title__</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1f2329;--muted:#6b7280;--line:#e5e7eb;--accent:#2563eb;--up:#dc2626;--down:#16a34a;--new:#7c3aed;--qled:#4338ca;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif;font-size:13px;line-height:1.5}
.wrap{max-width:1500px;margin:0 auto;padding:24px 28px 60px}
header{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:12px;margin-bottom:18px}
h1{font-size:22px;margin:0;font-weight:600;letter-spacing:-.3px}
.sub{color:var(--muted);font-size:12px;margin-top:4px}
.tag{display:inline-block;background:#eef2ff;color:#3730a3;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:500;margin-left:6px}
.sec-title{font-size:15px;font-weight:600;margin:22px 0 10px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.sec-title .small{font-size:11px;color:var(--muted);font-weight:400}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:16px}
.panel h2{font-size:14px;margin:0;padding:12px 16px;border-bottom:1px solid var(--line);font-weight:600;display:flex;justify-content:space-between;align-items:center}
.panel h2 .hint{font-size:11px;color:var(--muted);font-weight:400}
.topgrid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:1000px){.topgrid{grid-template-columns:1fr}}
table{width:100%;border-collapse:collapse;font-size:12px}
th{text-align:left;padding:9px 10px;background:#fafbfc;color:var(--muted);font-weight:500;border-bottom:1px solid var(--line);white-space:nowrap;cursor:pointer;user-select:none}
th:hover{color:var(--ink)}
td{padding:8px 10px;border-bottom:1px solid #f0f1f3;vertical-align:middle}
tr:last-child td{border-bottom:none}
tr:hover td{background:#fafbff}
.prod{display:flex;gap:9px;align-items:center;min-width:250px}
.prod img{width:40px;height:40px;object-fit:contain;border-radius:6px;background:#f5f6f8;flex-shrink:0}
.prod a{color:var(--ink);text-decoration:none;font-weight:500;line-height:1.3}
.prod a:hover{color:var(--accent)}
.prod .sku{color:var(--muted);font-size:10px;margin-top:2px}
.badge{display:inline-block;font-size:10px;padding:1px 6px;border-radius:4px;font-weight:500;margin-left:4px;vertical-align:middle;white-space:nowrap}
.b-new{background:#f3e8ff;color:#7c3aed}
.b-add{background:#dcfce7;color:#16a34a}
.b-rem{background:#fee2e2;color:#dc2626}
.b-tech{background:#eef2ff;color:#4338ca;white-space:nowrap}
.nowrap{white-space:nowrap}
.price{font-weight:600;white-space:nowrap}
.usd{color:var(--muted);font-size:10px;font-weight:400;white-space:nowrap}
.fx-note{background:#eef4ff;color:#1e40af;border:1px solid #dbeafe;border-radius:8px;padding:7px 12px;font-size:11px;margin-bottom:14px}
.sku-grp{border-top:2px solid var(--line)}
.sku-grp:first-child{border-top:none}
.sku-merged{vertical-align:middle;background:#fafbff;border-left:3px solid var(--down);padding:10px 12px;min-width:230px}
.sku-merged a{color:var(--ink);text-decoration:none;font-weight:600;line-height:1.35;display:block}
.sku-merged a:hover{color:var(--accent)}
.sku-merged .sku{margin-top:4px;font-size:10px}
.chg-n{display:inline-block;margin-top:5px;background:#eef2ff;color:#4338ca;font-size:10px;padding:1px 6px;border-radius:4px}
.prev{color:var(--muted);font-size:11px;white-space:nowrap}
.delta.up{color:var(--up);font-weight:600}
.delta.down{color:var(--down);font-weight:600}
.delta.flat{color:var(--muted)}
.num{text-align:right;white-space:nowrap}
.muted{color:var(--muted)}
.empty{padding:22px;color:var(--muted);text-align:center}
.note{background:#fffbeb;border:1px solid #fde68a;color:#92400e;border-radius:8px;padding:9px 13px;font-size:12px;margin-bottom:16px}
.nav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.nav button{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:7px 13px;border-radius:8px;cursor:pointer;font-size:12px;font-weight:500}
.nav button:hover{border-color:var(--accent);color:var(--accent)}
.nav button.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.nav button.active .cnt{color:#d1d5db}
.nav button .cnt{color:var(--muted);font-size:11px;margin-left:3px}
.pc-filter{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:9px 14px;border-bottom:1px solid var(--line);background:#fafbfc}
.pc-filter-label{font-size:11px;color:var(--muted);font-weight:500;white-space:nowrap}
.pc-chips{display:flex;gap:5px;flex-wrap:wrap}
.pc-chip{border:1px solid var(--line);background:var(--card);color:var(--muted);padding:3px 9px;border-radius:6px;cursor:pointer;font-size:11px;font-weight:500}
.pc-chip:hover{border-color:var(--accent);color:var(--accent)}
.pc-chip.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.pc-chip .cnt{opacity:.7;margin-left:3px;font-weight:400}
.hdr-right{display:flex;flex-direction:column;align-items:flex-end;gap:8px}
.lang-switch{display:inline-flex;align-items:center;gap:3px;background:var(--card);border:1px solid var(--line);border-radius:9px;padding:3px 4px}
.lang-label{font-size:11px;color:var(--muted);padding:0 6px 0 4px}
.lang-opt{display:inline-block;padding:4px 11px;border-radius:6px;font-size:12px;font-weight:500;text-decoration:none;color:var(--muted)}
.lang-opt.current{background:var(--ink);color:#fff}
.lang-opt:not(.current):hover{background:#eef4ff;color:var(--accent)}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
input[type=search],select{border:1px solid var(--line);background:var(--card);border-radius:8px;padding:8px 11px;font-size:12px;color:var(--ink);outline:none}
input[type=search]{min-width:240px;flex:1;max-width:380px}
input[type=search]:focus,select:focus{border-color:var(--accent)}
.chk{display:flex;align-items:center;gap:5px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none}
.brand-sec{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:18px;scroll-margin-top:16px}
.brand-head{display:flex;justify-content:space-between;align-items:center;padding:13px 16px;border-bottom:1px solid var(--line);background:#fafbfc}
.brand-head .bname{font-size:16px;font-weight:600;letter-spacing:.3px}
.brand-head .bmeta{color:var(--muted);font-size:12px}
.pies{display:flex;gap:26px;flex-wrap:wrap;padding:16px 18px;border-top:1px solid var(--line);background:#fcfdfe}
.pie-box{display:flex;gap:14px;align-items:center}
.pie-box .ptitle{font-size:12px;font-weight:600;color:var(--muted);align-self:flex-start;margin-top:2px;white-space:nowrap}
.pie-legend{display:grid;gap:3px;font-size:11px}
.pie-legend .lg{display:flex;align-items:center;gap:6px;white-space:nowrap}
.pie-legend .sw{width:10px;height:10px;border-radius:2px;flex-shrink:0}
.pie-legend .lk{color:var(--ink);min-width:44px}
.pie-legend .lv{color:var(--muted);font-variant-numeric:tabular-nums}
.pie-legend .lv b{color:var(--ink);font-weight:600}
.ads-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;padding:14px 16px}
.adcard{border:1px solid var(--line);border-radius:10px;overflow:hidden;background:#fff}
.adcard img{width:100%;height:115px;object-fit:contain;background:#fafbfc}
.adcard .body{padding:9px 11px}
.adcard .brand{font-weight:600;font-size:13px}
.adcard .creative{color:var(--muted);font-size:11px;margin-top:3px;line-height:1.35}
.adcard .adid{color:#9ca3af;font-size:10px;margin-top:5px}
.adbrand-pill{display:inline-block;padding:4px 10px;border-radius:999px;background:#f3e8ff;color:#7c3aed;font-size:12px;font-weight:500;margin:3px}
.mrow{cursor:pointer}
.mrow:hover td{background:#fafbff}
.mdetail td{background:#fbfcfe;padding:10px 14px}
.mtag{display:inline-block;font-size:10px;padding:1px 6px;border-radius:4px;font-weight:500;margin-right:4px}
.mtag.up{background:#fee2e2;color:#dc2626}
.mtag.down{background:#dcfce7;color:#16a34a}
.mtag.add{background:#dcfce7;color:#16a34a}
.mtag.rem{background:#fee2e2;color:#dc2626}
.mlist{font-size:11px;line-height:1.7;color:var(--ink)}
.mlist a{color:var(--ink);text-decoration:none}
.mlist a:hover{color:var(--accent)}
</style></head><body>
<div class="wrap">
<header>
<div><h1>__T_title__ <span class="tag">Televisores y Smart TV</span></h1>
<div class="sub">__T_subtitle__</div></div>
<div class="hdr-right">
__LANG_SWITCH__
<div class="sub" id="snapinfo"></div>
</div>
</header>

<div class="sec-title" style="margin-top:4px"><span class="dot" style="background:var(--up)"></span>__T_sec_daily__<span class="small">__T_sec_daily_hint__</span></div>
<div class="fx-note" id="fxNote"></div>
<div class="topgrid">
  <div class="panel"><h2>__T_price_changes__ <span class="hint" id="pcount"></span></h2>
    <div class="pc-filter"><span class="pc-filter-label">__T_pc_filter_label__</span><div class="pc-chips" id="pcFilter"></div></div>
    <div id="priceChangeBox" style="overflow-x:auto"></div></div>
  <div class="panel"><h2>__T_listing__ <span class="hint" id="lcount"></span></h2><div id="listingBox" style="overflow-x:auto"></div></div>
</div>
<div class="note" id="baselinenote"></div>

<div class="sec-title"><span class="dot" style="background:var(--amber)"></span>__T_sec_month__<span class="small">__T_month_hint__</span></div>
<div class="panel"><div id="monthBox" style="overflow-x:auto"></div></div>

<div class="sec-title"><span class="dot" style="background:var(--accent)"></span>__T_sec_brands__</div>
<div class="nav" id="brandnav">__BRAND_NAV__</div>
<div class="toolbar">
  <input type="search" id="q" placeholder="__T_search_ph__">
  <select id="tech"><option value="">__T_all_tech__</option></select>
  <select id="size"><option value="">__T_all_size__</option></select>
  <label class="chk"><input type="checkbox" id="onlyNew"> __T_only_new__</label>
  <label class="chk"><input type="checkbox" id="onlyChange"> __T_only_change__</label>
  <span class="sub" id="rowcount"></span>
</div>
<div id="brandSections"></div>

<div class="sec-title"><span class="dot" style="background:var(--new)"></span>__T_sec_ads__</div>
<div class="panel"><h2>__T_ads_title__ <span class="hint" id="adFilterNote"></span></h2>
<div style="padding:12px 16px 2px" id="adBrandSummary"></div>
<div class="ads-grid" id="adsGrid"></div></div>
<div class="panel" id="adDiffPanel" style="display:none"><h2>__T_ads_diff__</h2><div style="padding:12px 16px" id="adDiffBody"></div></div>

</div>
<script>
const D = __PAYLOAD_JSON__;
const L = __JS_L__;
const SYM = D.currency_symbol;
const esc = s => String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const cop = v => v==null?'—':SYM+Math.round(v).toLocaleString('en-US').replace(/,/g,'.');
const USD_RATE = D.usd_rate || null;
const usd = v => (USD_RATE && v!=null) ? L.usd_approx+Number(v/USD_RATE).toFixed(2) : '';
const copUsd = v => v==null?'—':`<span class="price">${cop(v)}</span>${usd(v)?`<div class="usd">${usd(v)}</div>`:''}`;
const tpl = (s, m) => s.replace(/__([A-Z_]+)__/g, (_,k)=>m[k]!=null?m[k]:'');
let state = {brand:'ALL', q:'', tech:'', size:'', onlyNew:false, onlyChange:false, sortK:'price', sortDir:-1};

const techs=[...new Set(D.rows.map(r=>r.tech).filter(Boolean))].sort();
const sizes=[...new Set(D.rows.map(r=>r.size_in).filter(Boolean))].sort((a,b)=>a-b);
document.getElementById('tech').innerHTML='<option value="">'+L.all_tech+'</option>'+techs.map(t=>`<option>${esc(t)}</option>`).join('');
document.getElementById('size').innerHTML='<option value="">'+L.all_size+'</option>'+sizes.map(s=>`<option value="${s}">${s} "</option>`).join('');
document.getElementById('snapinfo').textContent=tpl(L.snapinfo,{N:D.snapshot_count,M:D.ad_snapshot_count});
document.getElementById('baselinenote').innerHTML = D.prev_date
  ? tpl(L.note_diff,{PREV:D.prev_date,DATE:D.date})
  : tpl(L.note_base,{N:D.rows.length});

// ---- 饼状图（含"未标注"灰色扇区，保证 100% 闭合）----
const TECH_COLORS = {'QLED':'#4338ca','Mini LED':'#7c3aed','OLED':'#db2777','LED':'#2563eb'};
const SIZE_COLORS = ['#2563eb','#0ea5e9','#14b8a6','#10b981','#f59e0b','#f97316','#8b5cf6','#ec4899','#64748b','#84cc16'];
const NONE_COLOR = '#9ca3af';
function pie(dist, total, colorFn, labelFn){
  if(!dist.length || !total) return '<div class="empty">'+L.empty_pie+'</div>';
  const cx=64, cy=64, R=58;
  let svg;
  if(dist.length===1){
    svg = `<circle cx="${cx}" cy="${cy}" r="${R}" fill="${colorFn(dist[0][0],0)}" stroke="#fff" stroke-width="1.5"><title>${labelFn(dist[0][0])}: ${dist[0][1]} · ${(dist[0][1]/total*100).toFixed(1)}%</title></circle>`;
  } else {
    let angle=-Math.PI/2;
    const paths = dist.map(([k,n],i)=>{
      const a = n/total*Math.PI*2;
      const x1=cx+R*Math.cos(angle), y1=cy+R*Math.sin(angle);
      angle+=a;
      const x2=cx+R*Math.cos(angle), y2=cy+R*Math.sin(angle);
      const large = a>Math.PI?1:0;
      const d = `M ${cx} ${cy} L ${x1.toFixed(2)} ${y1.toFixed(2)} A ${R} ${R} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)} Z`;
      return `<path d="${d}" fill="${colorFn(k,i)}" stroke="#fff" stroke-width="1.5"><title>${labelFn(k)}: ${n} · ${(n/total*100).toFixed(1)}%</title></path>`;
    }).join('');
    svg = `<svg viewBox="0 0 128 128" width="128" height="128">${paths}</svg>`;
  }
  const legend = dist.map(([k,n],i)=>{
    const pct = total ? (n/total*100) : 0;
    return `<div class="lg"><span class="sw" style="background:${colorFn(k,i)}"></span><span class="lk">${labelFn(k)}</span><span class="lv"><b>${n}</b> · ${pct.toFixed(1)}%</span></div>`;
  }).join('');
  return `<div class="pie-box">${svg}<div class="pie-legend">${legend}</div></div>`;
}

// ---- 汇率说明 ----
document.getElementById('fxNote').innerHTML = USD_RATE
  ? tpl(L.price_note,{P:D.usd_rate_period,R:USD_RATE.toLocaleString('en-US')}) : '';

// ---- 顶部：近 7 天价格变动（SKU 单元格跨行合并，右侧每行一条变动）----
// 只关注客户此刻实际支付价（现价） + 上次价格 + 涨跌，不含平台营销原价
// 品牌筛选容器：按品牌过滤变动记录
let pcBrand='ALL';
const pcAll=D.top_price;
function renderPriceChanges(){
  const pc = pcBrand==='ALL' ? pcAll : pcAll.filter(c=>c.brand===pcBrand);
  // 品牌 chip（按变动条数降序）
  const brandCounts={};
  pcAll.forEach(c=>{ brandCounts[c.brand]=(brandCounts[c.brand]||0)+1; });
  const chipBrands=Object.keys(brandCounts).sort((a,b)=>brandCounts[b]-brandCounts[a]);
  document.getElementById('pcFilter').innerHTML =
    `<button class="pc-chip ${pcBrand==='ALL'?'active':''}" data-b="ALL">${L.all_brands} <span class="cnt">${pcAll.length}</span></button>`+
    chipBrands.map(b=>`<button class="pc-chip ${pcBrand===b?'active':''}" data-b="${esc(b)}">${esc(b)} <span class="cnt">${brandCounts[b]}</span></button>`).join('');
  document.getElementById('pcount').textContent = pc.length ? tpl(L.cnt_price,{N:pc.length}) : '';
  // 按 SKU 分组为连续块（pcAll 已按 SKU 分组排序，过滤后同 SKU 仍连续）
  const groups=[];
  pc.forEach(c=>{
    if(!groups.length || groups[groups.length-1].sku!==c.sku) groups.push({sku:c.sku,first:c,rows:[]});
    groups[groups.length-1].rows.push(c);
  });
  document.getElementById('priceChangeBox').innerHTML = pc.length
   ? `<table><thead><tr><th>${L.th_product} / SKU</th><th>${L.th_date}</th><th class="num">${L.th_price}</th><th class="num">${L.th_prev}</th><th class="num">${L.th_delta}</th></tr></thead><tbody>`+
     groups.map(g=>g.rows.map((c,i)=>`<tr>${i===0?`<td rowspan="${g.rows.length}" class="sku-merged"><a href="${esc(g.first.url)}" target="_blank">${esc(g.first.name)}</a><div class="sku muted">${esc(g.first.brand)} · SKU ${esc(g.first.sku)}</div>${g.rows.length>1?`<div class="chg-n">${g.rows.length} 次变动</div>`:''}</td>`:''}
       <td class="nowrap muted">${esc(c.date)}</td>
       <td class="num">${copUsd(c.new_price)}</td>
       <td class="num prev">${copUsd(c.old_price)}</td>
       <td class="num delta ${c.direction}">${c.delta>0?'+':'-'}${cop(Math.abs(c.delta))} (${c.delta>0?'+':'-'}${Math.abs(c.pct).toFixed(1)}%)${usd(Math.abs(c.delta))?`<div class="usd">${c.delta>0?'+':'-'}${usd(Math.abs(c.delta))}</div>`:''}</td></tr>`).join('')).join('')+
     '</tbody></table><div style="padding:0 14px 10px;font-size:11px;color:var(--muted)">'+L.pc_hint+'</div>'
   : '<div class="empty">'+tpl(L.empty_price,{D:D.top_window})+'</div>';
}
renderPriceChanges();
document.getElementById('pcFilter').addEventListener('click',e=>{
  const b=e.target.closest('.pc-chip'); if(!b)return;
  pcBrand=b.dataset.b;
  renderPriceChanges();
});

// ---- 顶部：近 7 天上新 / 下架 ----
const adds=D.top_add, rems=D.top_rem;
document.getElementById('lcount').textContent = (adds.length+rems.length) ? tpl(L.cnt_listing,{A:adds.length,R:rems.length}) : '';
const listingRows = [
  ...adds.map(r=>({r,type:L.badge_add,cls:'b-add'})),
  ...rems.map(r=>({r,type:L.badge_rem,cls:'b-rem'}))
];
document.getElementById('listingBox').innerHTML = listingRows.length
 ? `<table><thead><tr><th>${L.th_date}</th><th></th><th>${L.th_product}</th><th class="num">${L.th_price}</th></tr></thead><tbody>`+
   listingRows.map(({r,type,cls})=>`<tr><td class="nowrap muted">${esc(r.date)}</td><td><span class="badge ${cls}">${type}</span></td>
     <td><a href="${esc(r.url)}" target="_blank">${esc(r.name)}</a><div class="sku muted">${esc(r.brand)} · SKU ${esc(r.sku)}</div></td>
     <td class="num">${copUsd(r.price)}</td></tr>`).join('')+
   '</tbody></table>'
 : '<div class="empty">'+tpl(L.empty_listing,{D:D.top_window})+'</div>';

// ---- 月度复盘：按天汇总，可展开明细 ----
function renderMonth(){
  const days=D.month_daily;
  if(!days.length){ document.getElementById('monthBox').innerHTML='<div class="empty">'+L.m_empty+'</div>'; return; }
  const rowsHtml = [...days].reverse().map((d,i)=>{
    const brands=[...new Set([...d.price_changes,...d.additions,...d.removals].map(x=>x.brand).filter(Boolean))].sort();
    const detail = `
      ${d.price_changes.map(c=>`<div><span class="mtag ${c.direction}">${c.direction==='up'?'+':'-'}${Math.abs(c.pct).toFixed(1)}%</span><a href="${esc(c.url)}" target="_blank">${esc(c.name)}</a> <span class="muted">${cop(c.old_price)} → ${cop(c.new_price)}${usd(c.new_price)?' ('+usd(c.new_price)+')':''}</span></div>`).join('')}
      ${d.additions.map(r=>`<div><span class="mtag add">${L.badge_add}</span><a href="${esc(r.url)}" target="_blank">${esc(r.name)}</a> <span class="muted">${cop(r.price)}${usd(r.price)?' ('+usd(r.price)+')':''}</span></div>`).join('')}
      ${d.removals.map(r=>`<div><span class="mtag rem">${L.badge_rem}</span><a href="${esc(r.url)}" target="_blank">${esc(r.name)}</a> <span class="muted">${cop(r.price)}${usd(r.price)?' ('+usd(r.price)+')':''}</span></div>`).join('')}` || '<div class="muted">—</div>';
    return `<tr class="mrow" data-day="${i}"><td class="nowrap"><b>${esc(d.date)}</b></td>
      <td class="num"><b>${d.price_changes.length}</b></td>
      <td class="num delta up">${d.up}</td><td class="num delta down">${d.down}</td>
      <td class="num">${d.additions.length}</td><td class="num">${d.removals.length}</td>
      <td>${brands.map(b=>`<span class="adbrand-pill" style="font-size:10px;padding:2px 7px">${esc(b)}</span>`).join('')||'—'}</td>
      <td class="nowrap muted">${L.m_expand} ▸</td></tr>
      <tr class="mdetail" id="md-${i}" style="display:none"><td colspan="8"><div class="mlist">${detail}</div></td></tr>`;
  }).join('');
  document.getElementById('monthBox').innerHTML=
    '<table><thead><tr><th>'+L.m_date+'</th><th class="num">'+L.m_price+'</th><th class="num">'+L.m_up+'</th><th class="num">'+L.m_down+'</th><th class="num">'+L.m_add+'</th><th class="num">'+L.m_rem+'</th><th>'+L.m_brands+'</th><th>'+L.m_detail+'</th></tr></thead><tbody>'+rowsHtml+'</tbody></table>';
  document.querySelectorAll('.mrow').forEach(tr=>tr.addEventListener('click',()=>{
    const dt=document.getElementById('md-'+tr.dataset.day);
    const open=dt.style.display!=='none';
    dt.style.display=open?'none':'table-row';
    tr.querySelector('td:last-child').textContent=open?(L.m_expand+' ▸'):(L.m_collapse+' ▾');
  }));
}
renderMonth();

// ---- 按品牌栏目：先 SKU 表，后饼图；受品牌筛选联动 ----
function renderBrands(){
  let visibleTotal=0;
  const shownBrands = state.brand==='ALL' ? D.brand_names : D.brand_names.filter(b=>b===state.brand);
  const html = shownBrands.map(b=>{
    const all = D.rows.filter(r=>r.brand===b);
    const list = all.filter(r=>{
      if(state.tech && r.tech!==state.tech) return false;
      if(state.size && String(r.size_in)!==state.size) return false;
      if(state.onlyNew && !r.is_new_launch && !r.is_new_snapshot) return false;
      if(state.onlyChange && !r.is_price_change) return false;
      if(state.q){
        const q=state.q.toLowerCase();
        const hay=[r.name,r.sku,r.brand,r.tech,r.resolution,r.size_in,r.hz].join(' ').toLowerCase();
        if(!hay.includes(q)) return false;
      }
      return true;
    });
    if(!list.length) return '';
    visibleTotal += list.length;
    const n=all.length;

    // 分布统计：空值归入"未标注"扇区，使饼图总数 == n，完全闭合
    const sizeMap=new Map(), techMap=new Map();
    let sizeNone=0, techNone=0;
    all.forEach(r=>{
      if(r.size_in) sizeMap.set(r.size_in,(sizeMap.get(r.size_in)||0)+1); else sizeNone++;
      if(r.tech) techMap.set(r.tech,(techMap.get(r.tech)||0)+1); else techNone++;
    });
    const sizeDist=[...sizeMap].sort((a,b)=>b[1]-a[1]||a[0]-b[0]);
    const techDist=[...techMap].sort((a,b)=>b[1]-a[1]);
    if(sizeNone) sizeDist.push(['__none__',sizeNone]);
    if(techNone) techDist.push(['__none__',techNone]);

    const k=state.sortK, dir=state.sortDir;
    const sorted=[...list].sort((a,b)=>{
      let x=a[k], y=b[k];
      if(typeof x==='number'||typeof y==='number'){x=x==null?-1e18:x;y=y==null?-1e18:y;return (x-y)*dir;}
      return String(x||'').localeCompare(String(y||''))*dir;
    });
    const rowsHtml = sorted.map(r=>{
      let badges='';
      if(r.is_new_launch||r.is_new_snapshot) badges+='<span class="badge b-new">'+L.badge_new+'</span>';
      if(r.refurbished) badges+='<span class="badge" style="background:#f3f4f6;color:#6b7280">'+L.badge_refurb+'</span>';
      let delta='<span class="delta flat">—</span>';
      if(r.direction){
        const cls=r.direction==='up'?'up':'down';
        const sign=r.delta>0?'+':'-';
        delta=`<span class="delta ${cls}">${sign}${cop(Math.abs(r.delta))} (${sign}${Math.abs(r.pct).toFixed(1)}%)</span>`;
      }
      return `<tr>
        <td><div class="prod">${r.image?`<img src="${esc(r.image)}" loading="lazy">`:''}<div>
          <a href="${esc(r.url)}" target="_blank">${esc(r.name)}</a>${badges}
          <div class="sku">SKU ${esc(r.sku)}</div></div></div></td>
        <td class="num">${r.size_in?r.size_in+'"':'—'}</td>
        <td>${r.tech?`<span class="badge b-tech">${esc(r.tech)}</span>`:'—'}</td>
        <td class="nowrap">${esc(r.resolution||'—')}</td>
        <td class="num nowrap">${r.hz?r.hz+' Hz':'—'}</td>
        <td class="num">${copUsd(r.price)}</td>
        <td class="num prev">${r.prev_price?cop(r.prev_price)+(usd(r.prev_price)?`<div class="usd">${usd(r.prev_price)}</div>`:''):(D.prev_date?'—':L.base)}</td>
        <td class="num nowrap">${delta}${r.delta&&usd(r.delta)?`<div class="usd">${r.delta>0?'+':'-'}${usd(Math.abs(r.delta))}</div>`:''}</td>
        <td class="nowrap">${esc(r.created_date||'—')}</td>
      </tr>`;
    }).join('');
    return `<div class="brand-sec" id="sec-${b}">
      <div class="brand-head"><span class="bname">${esc(b)}</span><span class="bmeta">${tpl(L.brand_meta,{N:n,M:list.length})}</span></div>
      <div style="overflow-x:auto"><table>
        <thead><tr>
          <th data-k="name" style="min-width:280px">${L.th_product}</th>
          <th data-k="size_in" class="num">${L.th_size}</th>
          <th data-k="tech">${L.th_tech}</th>
          <th data-k="resolution">${L.th_res}</th>
          <th data-k="hz" class="num">${L.th_hz}</th>
          <th data-k="price" class="num">${L.th_price}</th>
          <th data-k="prev_price" class="num">${L.th_prev}</th>
          <th data-k="pct" class="num">${L.th_delta}</th>
          <th data-k="created_date">${L.th_created}</th>
        </tr></thead><tbody>${rowsHtml}</tbody></table></div>
      <div class="pies">
        <div class="pie-box"><div class="ptitle">${L.pie_size}</div>${pie(sizeDist,n,(_,i)=>SIZE_COLORS[i%SIZE_COLORS.length],k=>k==='__none__'?L.unspecified:k+'"')}</div>
        <div class="pie-box"><div class="ptitle">${L.pie_tech}</div>${pie(techDist,n,k=>k==='__none__'?NONE_COLOR:(TECH_COLORS[k]||'#64748b'),k=>k==='__none__'?L.unspecified:k)}</div>
      </div>
    </div>`;
  }).join('');
  document.getElementById('brandSections').innerHTML = html || '<div class="empty">'+L.empty_rows+'</div>';
  document.getElementById('rowcount').textContent=tpl(L.rowcount,{A:visibleTotal,B:D.rows.length});
  document.querySelectorAll('#brandSections th[data-k]').forEach(th=>th.addEventListener('click',()=>{
    const k=th.dataset.k;
    if(state.sortK===k) state.sortDir*=-1; else {state.sortK=k;state.sortDir=(k==='name'||k==='tech')?1:-1;}
    renderBrands();
  }));
}
renderBrands();

// ---- 广告位（固定显示全部，不受品牌筛选影响）----
function renderAds(){
  const ads=D.curr_ads.ads||[];
  document.getElementById('adFilterNote').textContent=L.ads_hint;
  document.getElementById('adBrandSummary').innerHTML='<div style="margin-bottom:8px"><b>'+L.ads_bought+'</b>'+
    ((D.curr_ads.ad_brands||[]).map(b=>`<span class="adbrand-pill">${esc(b)}</span>`).join('')||'—')+'</div>';
  document.getElementById('adsGrid').innerHTML=ads.map(a=>`<div class="adcard">
    ${a.image?`<img src="${esc(a.image)}" loading="lazy">`:''}
    <div class="body"><div class="brand">${a.brand?esc(a.brand):'<span class="muted">'+L.ads_own+'</span>'}</div>
    <div class="creative">${esc(a.creative)}</div><div class="adid">Ad ID ${esc(a.ad_id)}</div></div></div>`).join('');
  const diffPanel=document.getElementById('adDiffPanel');
  if(D.ad_diff){
    const ad=D.ad_diff;
    const any=ad.new_brands.length||ad.dropped_brands.length||ad.new_creatives.length||ad.dropped_creatives.length;
    diffPanel.style.display = any ? 'block' : 'none';
    if(any){
      document.getElementById('adDiffBody').innerHTML=
        (ad.new_brands.length?`<p><b style="color:var(--new)">${L.ads_new}</b>${ad.new_brands.join(', ')}</p>`:'')+
        (ad.dropped_brands.length?`<p><b style="color:var(--muted)">${L.ads_drop}</b>${ad.dropped_brands.join(', ')}</p>`:'')+
        (ad.new_creatives.length?`<p><b>${L.ads_creative}</b>${ad.new_creatives.map(c=>esc(c.creative)).join(' / ')}</p>`:'');
    }
  } else { diffPanel.style.display='none'; }
}
renderAds();

// ---- 事件 ----
document.getElementById('brandnav').addEventListener('click',e=>{
  const b=e.target.closest('button'); if(!b)return;
  state.brand=b.dataset.target;
  document.querySelectorAll('#brandnav button').forEach(x=>x.classList.toggle('active',x===b));
  renderBrands();
});
document.getElementById('q').addEventListener('input',e=>{state.q=e.target.value.trim();renderBrands();});
document.getElementById('tech').addEventListener('change',e=>{state.tech=e.target.value;renderBrands();});
document.getElementById('size').addEventListener('change',e=>{state.size=e.target.value;renderBrands();});
document.getElementById('onlyNew').addEventListener('change',e=>{state.onlyNew=e.target.checked;renderBrands();});
document.getElementById('onlyChange').addEventListener('change',e=>{state.onlyChange=e.target.checked;renderBrands();});
</script></body></html>"""


def render(data, lang="zh"):
    cfg = data["cfg"]
    t = I18N[lang]
    rows = data["rows"]
    brands = collections.Counter(r["brand"] for r in rows if r["brand"])
    brand_names = [b for b, _ in brands.most_common()]

    payload = {
        "rows": rows, "brand_names": brand_names,
        "price_changes": data["price_changes"],
        "additions": data["additions"], "removals": data["removals"],
        "curr_ads": data["curr_ads"], "ad_diff": data["ad_diff"],
        "new_days": data["new_days"], "currency_symbol": cfg["currency_symbol"],
        "date": data["date"], "prev_date": data["prev_date"],
        "snapshot_count": data["snapshot_count"], "ad_snapshot_count": data["ad_snapshot_count"],
        "top_price": data["top_price"], "top_add": data["top_add"], "top_rem": data["top_rem"],
        "top_window": data["top_window"], "month_window": data["month_window"],
        "month_daily": [{**d, "price_changes": d["price_changes"], "additions": d["additions"], "removals": d["removals"]}
                        for d in data["month_daily"]],
        "usd_rate": data["usd_rate"], "usd_rate_period": data["usd_rate_period"],
        "usd_rate_days": data["usd_rate_days"], "usd_rate_source": data["usd_rate_source"],
    }
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    brand_nav = (
        f'<button class="active" data-target="ALL">{t["all_brands"]} <span class="cnt">{len(rows)}</span></button>'
        + "".join(
            f'<button data-target="{b}">{b} <span class="cnt">{brands[b]}</span></button>'
            for b in brand_names
        )
    )

    if lang == "zh":
        lang_switch = (
            '<div class="lang-switch"><span class="lang-label">语言 / Idioma</span>'
            '<span class="lang-opt current">中文</span>'
            '<a class="lang-opt" href="dashboard_es.html">Español</a></div>'
        )
    else:
        lang_switch = (
            '<div class="lang-switch"><span class="lang-label">语言 / Idioma</span>'
            '<a class="lang-opt" href="dashboard.html">中文</a>'
            '<span class="lang-opt current">Español</span></div>'
        )

    parts = TEMPLATE.split("<script>", 1)
    head, script = parts[0], "<script>" + parts[1]
    head = head.replace("__LANG_SWITCH__", lang_switch)

    # Head: text placeholders first, then inline variables (in case text expanded new vars)
    for key, text in t.items():
        head = head.replace("__T_" + key + "__", text)
    head = (head
            .replace("__DATE__", str(data["date"]))
            .replace("__PREV__", str(data["prev_date"] or t["base"]))
            .replace("__N__", str(len(rows)))
            .replace("__D__", str(data["top_window"]))
            .replace("__DM__", str(data["month_window"]))
            .replace("__BRAND_NAV__", brand_nav)
            .replace("__LANG__", "zh-CN" if lang == "zh" else "es"))

    # Script: only data + language pack (language pack intentionally keeps __DATE__/__PREV__ for runtime tpl())
    script = (script
              .replace("__PAYLOAD_JSON__", payload_json)
              .replace("__JS_L__", json.dumps(t, ensure_ascii=False)))
    return head + script


def main():
    cfg = M.load_config()
    data = build_data(cfg)
    zh = render(data, "zh")
    es = render(data, "es")
    with open(OUT_ZH, "w", encoding="utf-8") as f:
        f.write(zh)
    with open(OUT_ES, "w", encoding="utf-8") as f:
        f.write(es)
    print(json.dumps({
        "date": data["date"], "products": len(data["rows"]),
        "zh": OUT_ZH, "es": OUT_ES,
        "with_hz": sum(1 for r in data["rows"] if r.get("hz")),
        "size_bytes": {"zh": len(zh), "es": len(es)},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
