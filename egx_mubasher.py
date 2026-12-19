# -*- coding: utf-8 -*-
"""
EGX Whale Hunter Pro — V11.5
تكامل مباشر (mubasher.info): أساسيات ربعية + أخبار السهم + أخبار السوق.

المصدر: حالة Angular المرفقة بخادم في صفحة السهم (JSON نظيف — من غير
scraping هش لـ HTML) + API الأخبار العام بدون تسجيل:
  - صفحة السهم:  https://english.mubasher.info/markets/EGX/stocks/{TICKER}
    → P/E، P/B، القطاع، و17 ربع من: صافي الربح، الإيرادات، الأصول،
      حقوق الملكية، التدفق النقدي التشغيلي والاستثماري.
  - أخبار السهم: من نفس الصفحة (عربي + إنجليزي، بتاريخ ومصدر).
  - أخبار السوق: https://www.mubasher.info/api/v1/news/all/{page}/{size}
  - رابط الخبر:  https://www.mubasher.info/news/{newsId} (يعيد توجيهه للمقال).

كل دوال التحليل هنا نقية (parse/compute) عشان تتختبر من غير شبكة.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

_CAIRO = timezone(timedelta(hours=3))
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
_HEADERS = {
    "User-Agent": _UA,
    "Accept": "*/*",
    "Accept-Language": "ar,en;q=0.8",
}
# مهل قصيرة مقصودة (V11.5): التطبيق عنده بدائل/حالات فاضية أنيقة،
# فمن الأفضل فشل سريع مع سقوط أنيق من انتظار طويل يجمّد الواجهة.
_TIMEOUT = 15
_RETRIES = 1
_SCRIPT_MIN_LEN = 4000
NEWS_BASE = "https://www.mubasher.info/news"


def _get(url: str, timeout: int = _TIMEOUT, retries: int = _RETRIES) -> str:
    """GET مع إعادة محاولة بسيطة — بيرمي آخر استثناء لو كل المحاولات فشلت."""
    last_exc = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
    raise last_exc if last_exc else RuntimeError("unknown error")


def get_stock_page_state(symbol) -> dict:
    """جلب حالة Angular المرفقة بصفحة السهم (dict) — {} لو مفيش/فشلت الشبكة."""
    sym = str(symbol or "").upper().strip()
    if not sym:
        return {}
    url = f"https://english.mubasher.info/markets/EGX/stocks/{urllib.parse.quote(sym)}"
    try:
        html = _get(url)
    except Exception:
        return {}
    for s in re.findall(r"<script[^>]*>(.*?)</script>", html, re.S):
        s = s.strip()
        if len(s) < _SCRIPT_MIN_LEN:
            continue
        try:
            j = json.loads(s)
        except Exception:
            continue
        if isinstance(j, dict):
            return j
    return {}


def _walk_find(o, pred, out, depth: int = 0):
    """يجمع كل القواميس المطابقة لـ pred (بعمق محدود عشان الأمان)."""
    if depth > 8 or len(out) > 50:
        return
    if isinstance(o, dict):
        if pred(o):
            out.append(o)
        for v in o.values():
            _walk_find(v, pred, out, depth + 1)
    elif isinstance(o, list):
        for v in o:
            _walk_find(v, pred, out, depth + 1)


def _to_float(x):
    try:
        if x is None:
            return None
        v = float(str(x).replace(",", "").strip())
        return v if v == v else None  # يتجاهل NaN
    except (TypeError, ValueError):
        return None


def _series_to_dict(series) -> dict:
    """[{"time": "Q3 2026", "value": "123.4"}] -> {"Q3 2026": 123.4}"""
    out = {}
    if isinstance(series, list):
        for it in series:
            if isinstance(it, dict):
                t = str(it.get("time") or "").strip()
                v = _to_float(it.get("value"))
                if t and v is not None:
                    out[t] = v
    return out


# الحقول الربعية: اسم المخرج <- اسم المفتاح في حالة الصفحة
_QUARTER_FIELDS = {
    "net_income": "netIncome",
    "revenue": "operatingIncomeRevenue",
    "total_assets": "totalAssets",
    "total_equity": "totalEquity",
    "ocf": "cashFlowFromOperatingActivities",
    "icf": "cashFlowFromInvestingActivities",
}


def extract_fundamentals(state) -> dict:
    """استخراج بلوك الأساسيات من حالة الصفحة. {} لو مش موجود."""
    if not isinstance(state, dict):
        return {}
    found = []
    _walk_find(state, lambda d: "ratios" in d and ("netIncome" in d or "totalAssets" in d), found)
    if not found:
        return {}
    blk = found[0]
    ratios = {}
    for r in blk.get("ratios") or []:
        if isinstance(r, dict):
            name = str(r.get("name") or "").strip().lower()
            v = _to_float(r.get("values"))
            if name and v is not None:
                ratios[name] = v
    maps = {fk: _series_to_dict(blk.get(sk)) for fk, sk in _QUARTER_FIELDS.items()}
    # تواريخ الأرباع (أحدث أولاً زي ما مباشر بيرجعهم) — اتحاد عبر كل السلاسل
    times, seen_t = [], set()
    for fk in _QUARTER_FIELDS:
        for t in maps[fk]:
            if t not in seen_t:
                seen_t.add(t)
                times.append(t)
    quarters = [{"time": t, **{fk: maps[fk].get(t) for fk in _QUARTER_FIELDS}} for t in times]
    return {
        "sector": (str(blk.get("sector") or "").strip() or None),
        "pe": ratios.get("p/e ratio", _to_float(blk.get("pe_Ratio"))),
        "pb": ratios.get("p/b ratio", _to_float(blk.get("pb_Ratio"))),
        "date_string": (str(blk.get("dateString") or "").strip() or None),
        "quarters": quarters,
    }


def _parse_qlabel(s):
    """"Q3 2026" -> (2026, 3) أو None."""
    m = re.match(r"^Q([1-4])\s+(\d{4})$", str(s or "").strip())
    return (int(m.group(2)), int(m.group(1))) if m else None


def compute_fundamental_metrics(fund) -> dict:
    """مشتقات من البيانات الربعية: ROE/ROA/هامش (TTM) + نمو سنوي + جودة أرباح.

    الترتيب المتوقع للأرباع: الأحدث أولاً. أي قيمة مش متاحة بترجع None/مش موجودة.
    """
    if not isinstance(fund, dict):
        return {}
    qs = [q for q in (fund.get("quarters") or []) if isinstance(q, dict)][:8]
    if len(qs) < 2:
        return {}
    out = {}

    def _ttm(field, n=4):
        vals = [q.get(field) for q in qs[:n]]
        if any(v is None for v in vals):
            return None
        return sum(vals)

    ni_ttm = _ttm("net_income")
    rev_ttm = _ttm("revenue")
    ta = qs[0].get("total_assets")
    te = qs[0].get("total_equity")
    if ni_ttm is not None and te:
        out["roe_ttm_pct"] = ni_ttm / te * 100.0
    if ni_ttm is not None and ta:
        out["roa_ttm_pct"] = ni_ttm / ta * 100.0
    if ni_ttm is not None and rev_ttm:
        out["net_margin_pct"] = ni_ttm / rev_ttm * 100.0
    ocf_ttm = _ttm("ocf")
    if ocf_ttm is not None and ni_ttm and ni_ttm > 0:
        out["ocf_to_ni"] = ocf_ttm / ni_ttm

    # نمو سنوي: الربع الحالي مقابل نفس الربع من سنة (الفرق 4 أرباع)
    if len(qs) >= 5:
        q0, q4 = qs[0], qs[4]
        l0, l4 = _parse_qlabel(q0.get("time")), _parse_qlabel(q4.get("time"))
        if l0 and l4 and (l0[0] - l4[0]) == 1 and l0[1] == l4[1]:
            for field, key in (("revenue", "revenue_growth_yoy_pct"),
                               ("net_income", "ni_growth_yoy_pct"),
                               ("total_assets", "assets_growth_yoy_pct"),
                               ("total_equity", "equity_growth_yoy_pct")):
                a, b = q0.get(field), q4.get(field)
                if a is not None and b not in (None, 0):
                    out[key] = (a / b - 1.0) * 100.0
    return out


def _normalize_news(items, limit: int) -> list:
    """توحيد شكل الأخبار: id/title/date/lang/source/teaser/category/link."""
    seen, out = set(), []
    for n in items:
        if not isinstance(n, dict):
            continue
        nid = n.get("newsId")
        title = str(n.get("headline") or "").strip()
        if nid is None or nid in seen or len(title) < 10:
            continue
        seen.add(nid)
        ts = n.get("publishDate")
        date_s = ""
        if isinstance(ts, (int, float)) and ts > 0:
            try:
                date_s = datetime.fromtimestamp(ts / 1000.0, _CAIRO).strftime("%Y-%m-%d")
            except (OverflowError, OSError, ValueError):
                date_s = ""
        cat = n.get("category")
        out.append({
            "id": nid,
            "title": title,
            "date": date_s,
            "lang": str(n.get("lang") or "").upper(),
            "source": str(n.get("source") or n.get("provider") or "Mubasher"),
            "teaser": str(n.get("teaser") or "").strip()[:220],
            "category": (cat.get("name") if isinstance(cat, dict) else None),
            "stock_codes": [str(c).upper() for c in (n.get("stockCodes") or [])],
            "link": f"{NEWS_BASE}/{nid}",
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    return out[:limit]


def extract_stock_news(state, limit: int = 12) -> list:
    """أخبار السهم من حالة الصفحة (مربوطة بالرمز عبر stockCodes)."""
    if not isinstance(state, dict):
        return []
    found = []
    _walk_find(state, lambda d: "headline" in d and "newsId" in d, found)
    return _normalize_news(found, limit)


def fetch_market_news(limit: int = 12) -> list:
    """أخبار السوق من API مباشر العام (بدون تسجيل). [] عند الفشل."""
    try:
        size = max(1, min(int(limit), 30))
        j = json.loads(_get(f"https://www.mubasher.info/api/v1/news/all/0/{size}", timeout=20))
    except Exception:
        return []
    content = j.get("content") if isinstance(j, dict) else None
    if not isinstance(content, list):
        return []
    return _normalize_news(content, limit)
