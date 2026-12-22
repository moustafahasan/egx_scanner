# -*- coding: utf-8 -*-
"""
عميل تنزيل البيانات التاريخية اليومية (Daily) من موقع Investing.com
لكل أسهم البورصة المصرية EGX - من بداية تداول كل سهم حتى اليوم.

المصدر: Investing فقط (من غير Yahoo ولا أي مصدر بديل) - حسب طلب المستخدم.
المخرج: ملف CSV لكل سهم فيه: Date,Open,High,Low,Close,Volume

طريقة العمل:
  1) بيجيب قائمة كل أسهم EGX من TradingView Scanner (نفس الطريقة اللي في egx_scanner.py)
     أو من --symbols / --symbols-file / --portfolio
  2) بيدوّر على pair_id الخاص بكل سهم على Investing API وبيحفظه في pair_ids.json
     (عشان التشغيلات اللي بعد كده تبقى أسرع، وتقدر تعدّل أي pair_id يدويًا لو لزم)
  3) بينزّل التاريخ اليومي كامل من 1990-01-01 (الـ API بيرجع من أول يوم تداول فعلي)
  4) لو ملف CSV موجود من قبل: بينزّله بس من آخر تاريخ ناقص 7 أيام ويدمج (تحديث)
     استخدم --force لإعادة تنزيل كل حاجة من الصفر

 ملحوظات مهمة:
  - موقع Investing بيحظر الـ scraping كتير (Cloudflare / SSL resets)، عشان كده العميل:
      * بيستخدم curl_cffi بمحاكاة متصفح Chrome لو متاح (وهو متاح عندك)، وإلا requests
      * retries مع backoff، و-interval بين الطلبات (--delay) عشان ما يتحظرش بسرعة
      * شغّل على مهل (الـ --delay)، ولو اتحظر مؤقتًا شغّل تاني (استئناف تلقائي: الملفات الموجودة بتتحدّث بس)
  - أي سهم مش هيتلاقى pair_id بتاعه بثقة على Investing مش هيتخمن غلط،
    هيتكتب في failed_symbols.txt بالسبب وتكمل باقي الأسهم.

أمثلة التشغيل:
  py investing_downloader.py                         # كل أسهم EGX (مع تحديث الموجود)
  py investing_downloader.py --force                 # إعادة تنزيل كاملة من الصفر
  py investing_downloader.py --symbols COMI,TMGH,HRHO
  py investing_downloader.py --portfolio             # بس أسهم my_egx_portfolio.json
  py investing_downloader.py --symbols-file my.txt   # سطر لكل رمز أو مفصول بكوما
  py investing_downloader.py --limit 5               # تجربة أول 5 أسهم بس
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone

try:  # Windows consoles (cp1256/cp850) crash on characters like the Arabic text + arrows
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
API_BASE = "https://api.investing.com"
TV_SCANNER_URL = "https://scanner.tradingview.com/egypt/scan"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "domain-id": "www",
    "Origin": "https://www.investing.com",
    "Referer": "https://www.investing.com/",
}

FULL_START = "1990-01-01"  # قبل بداية تداول أي سهم مصري فعليًا


# ===================== HTTP مع retries =====================
def _one_request(method, url, params=None, data=None, timeout=40):
    """طلب واحد: curl_cffi (محاكاة Chrome) لو متاح، وإلا requests."""
    try:
        from curl_cffi import requests as creq

        return creq.request(
            method, url, params=params, data=data,
            headers=HEADERS, impersonate="chrome124", timeout=timeout,
        )
    except ImportError:
        import requests

        return requests.request(
            method, url, params=params, data=data, headers=HEADERS, timeout=timeout,
        )


def http_request(method, url, params=None, data=None, retries=4, timeout=30):
    """طلب مع retries وbackoff. بيرجع (response أو None, آخر خطأ)."""
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            resp = _one_request(method, url, params=params, data=data, timeout=timeout)
            if resp.status_code in (403, 429, 500, 502, 503, 504) and attempt < retries:
                wait = min(2 ** attempt * 2, 30)
                print(f"    [محاولة {attempt}] HTTP {resp.status_code} من {url} - انتظار {wait}ث...")
                time.sleep(wait)
                continue
            return resp, None
        except Exception as e:  # SSL reset / DNS timeout / مهلة - شائعة مع Investing
            last_err = e
            if attempt < retries:
                wait = min(2 ** attempt * 2, 30)
                print(f"    [محاولة {attempt}] خطأ اتصال ({type(e).__name__}) - انتظار {wait}ث...")
                time.sleep(wait)
    return None, last_err


# ===================== قائمة أسهم EGX =====================
def fetch_egx_symbols_from_tradingview(cache_file, refresh=False):
    """كل الرموز الحالية في البورصة المصرية من TradingView Scanner."""
    if not refresh and os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            syms = [str(s).upper().strip() for s in data.get("symbols", []) if str(s).strip()]
            if syms:
                print(f"  (قائمة الأسهم من الكاش: {len(syms)} سهم - {data.get('fetched_at','؟')})")
                return syms, (data.get("names") or {})
        except Exception:
            pass

    cols = ["name", "description", "close"]
    body = json.dumps({
        "filter": [{"left": "type", "operation": "in_range", "right": ["stock", "dr", "fund"]}],
        "options": {"lang": "en"},
        "markets": ["egypt"],
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": cols,
        "sort": {"sortBy": "name", "sortOrder": "asc"},
        "range": [0, 400],
    }).encode("utf-8")

    import urllib.request
    req = urllib.request.Request(
        TV_SCANNER_URL, data=body,
        headers={"Content-Type": "application/json", "User-Agent": HEADERS["User-Agent"]},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    syms, names = [], {}
    for row in raw.get("data", []):
        d = row.get("d", [])
        if not d:
            continue
        sym = str(d[0] or "").upper().strip().replace(".CA", "")
        if sym and sym not in names:
            syms.append(sym)
            names[sym] = str(d[1] or "").strip()
    syms.sort()
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(
                {"fetched_at": datetime.now().isoformat(timespec="seconds"),
                 "symbols": syms, "names": names},
                f, ensure_ascii=False, indent=2,
            )
    except Exception:
        pass
    return syms, names


def load_tv_names(cache_file):
    """أسماء الشركات الإنجليزية من كاش TradingView (مفيدة للبحث على Investing بالاسم)."""
    try:
        if os.path.exists(cache_file):
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f).get("names") or {}
    except Exception:
        pass
    return {}


def load_symbols_from_file(path):
    syms = []
    if path.lower().endswith(".json"):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for item in data:
            if isinstance(item, dict) and item.get("symbol"):
                syms.append(str(item["symbol"]).upper().strip())
            elif isinstance(item, str):
                syms.append(item.upper().strip())
    else:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        syms = [s.strip().upper() for s in re.split(r"[\s,;]+", text) if s.strip()]
    # تنظيف: إزالة .CA وأي رموز مش منطقية
    out = []
    for s in syms:
        s = s.replace(".CA", "").strip()
        if re.fullmatch(r"[A-Z0-9.\-]{1,10}", s) and s not in out:
            out.append(s)
    return out


# ===================== pair_id : كاش =====================
def load_pair_cache(path):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # يدعم فورماتين: {"COMI": 12345} أو {"COMI": {"pair_id": 12345, ...}}
            cache = {}
            for k, v in data.items():
                if isinstance(v, dict) and v.get("pair_id"):
                    cache[k.upper()] = v
                elif isinstance(v, (int, str)) and str(v).isdigit():
                    cache[k.upper()] = {"pair_id": int(v)}
            return cache
        except Exception:
            pass
    return {}


def save_pair_cache(path, cache):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"  تحذير: ما قدرتش أحفظ كاش الـ pair_id ({e})")


# ===================== pair_id : بحث Investing =====================
def _iter_dicts(obj):
    """تجوّل recursively في JSON وطلّع كل dict جواه."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _iter_dicts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _iter_dicts(v)


def _get_any(d, *keys):
    low = {str(k).lower(): v for k, v in d.items()}
    for k in keys:
        if k.lower() in low and low[k.lower()] not in (None, ""):
            return low[k.lower()]
    return None


def _looks_egyptian_exchange(text):
    t = str(text or "").lower()
    return any(w in t for w in ("egypt", "cairo", "egx", "egb"))


def _core_name(name):
    """اسم الشركة من غير اللي بين قوسين، lowercase - للمقارنة الضبابية."""
    return re.sub(r"\(.*?\)", "", str(name or "")).strip().lower()


_NAME_STOPWORDS = {"the", "for", "of", "and", "co", "company", "sae", "egp",
                   "egypt", "egyptian", "misr", "el", "inc", "ltd", "com"}


def _name_tokens(name):
    """كلمات اسم الشركة (من غير كلمات الحشو) بعد توحيد إملائي بسيط."""
    s = _core_name(name).replace("aluminium", "aluminum").replace("organisation", "organization")
    return {t for t in re.findall(r"[a-z0-9]+", s) if t not in _NAME_STOPWORDS}


def _name_match_bonus(tv_name, inv_name):
    """
    مكافأة تطابق الاسم الإنجليزي بين TradingView وInvesting:
    +6 لو تشابه الكلمات (Jaccard) >= 0.75 أو الاسم المدموج من غير مسافات
    أحدهما جزء من التاني (بيحل حالات زي Acrow Misr مقابل Acrowmisr).
    """
    a, b = _name_tokens(tv_name), _name_tokens(inv_name)
    if a and b:
        jaccard = len(a & b) / len(a | b)
        if jaccard >= 0.75:
            return 6
    ja = re.sub(r"[^a-z0-9]", "", _core_name(tv_name))
    jb = re.sub(r"[^a-z0-9]", "", _core_name(inv_name))
    if ja and jb and min(len(ja), len(jb)) >= 8 and (ja in jb or jb in ja):
        return 6
    return 0


INSTRUMENTS_SEARCH_URL = "https://endpoints.investing.com/pd-instruments/v1/instruments/search"


def search_pair_id(symbol, english_name=None, delay=0.8):
    """
    بيدوّر على السهم على Investing Instruments API (نفس اللي بيستخدمه بحث الموقع نفسه):
      GET https://endpoints.investing.com/pd-instruments/v1/instruments/search?query=COMI&edition=www
    بيرجع instruments فيها: id (= pair_id), display_symbol/symbol, country,
    exchange_short_name, long_name/short_name, link.
    بيجرّب البحث بالرمز أولًا، ولو ما لقاش تطابق مصري واثق بيجرّب الاسم الإنجليزي.
    القبول الواثق = رمز مطابق بالظبط + بلد/بورصة مصر (مهم: نفس الرمز ممكن يبقى في
    دولة تانية زي COMI في رومانيا - بيانات غلط أخطر من مفيش بيانات).
    بيرجع (pair_id, info_dict) أو (None, سبب).
    """
    symbol = symbol.upper().strip()
    queries = [symbol]
    if english_name and english_name.strip() and english_name.strip().upper() != symbol:
        queries.append(english_name.strip())

    candidates = []  # (score, pid, info)
    last_err = None
    last_status = None
    for q in queries:
        resp, err = http_request(
            "GET", INSTRUMENTS_SEARCH_URL,
            params={"query": q, "edition": "www"},
        )
        time.sleep(delay)
        if err is not None:
            last_err = err
            continue
        last_status = resp.status_code
        if resp.status_code != 200:
            continue
        try:
            payload = resp.json()
        except Exception:
            continue
        items = []
        if isinstance(payload, dict):
            for key in ("instruments", "quotes", "data", "results"):
                if isinstance(payload.get(key), list):
                    items = payload[key]
                    break
            if not items:
                items = [d for d in _iter_dicts(payload) if _get_any(d, "id") is not None]
        elif isinstance(payload, list):
            items = payload

        for d in items:
            if not isinstance(d, dict):
                continue
            pid = _get_any(d, "pairId", "pair_id", "id")
            dsym = _get_any(d, "display_symbol", "symbol", "ticker")
            if pid is None or dsym is None:
                continue
            try:
                pid = int(pid)
            except Exception:
                continue
            dsym_norm = str(dsym).upper().replace(".CA", "").strip()
            country = str(_get_any(d, "country", "country_name") or "")
            exch = str(_get_any(d, "exchange_short_name", "exchange", "exchangeName",
                                "exchange_name", "market") or "")
            name = str(_get_any(d, "long_name", "short_name", "name", "description",
                                "fullName", "companyName") or "")
            is_egypt = _looks_egyptian_exchange(country) or _looks_egyptian_exchange(exch)
            score = 0
            if dsym_norm == symbol:
                score += 10
            if is_egypt:
                score += 5
            # مطابقة اسم الشركة (للبحث بالاسم الإنجليزي: tokens + اسم مدموج)
            if english_name and name:
                score += _name_match_bonus(english_name, name)
            candidates.append((score, pid, {
                "symbol": dsym_norm, "exchange": exch, "country": country,
                "name": name, "link": str(_get_any(d, "link") or ""),
            }))
        # تطابق رمز مصري قوي لقيناه خلاص ما نكملش بحث بالاسم (توفير طلبات)
        if candidates and max(c[0] for c in candidates) >= 15:
            break

    if not candidates:
        if last_err is not None:
            return None, f"فشل الاتصال ببحث Investing: {last_err}"
        return None, f"لا توجد نتيجة بحث على Investing (آخر HTTP={last_status})"

    candidates.sort(key=lambda x: -x[0])
    top_score, top_pid, top_info = candidates[0]
    # قبول واثق: رمز مطابق + مصر (15) أو اسم مطابق + مصر (11)
    if top_score >= 15 or top_score >= 11:
        return top_pid, top_info
    return None, f"نتائج البحث غير واثقة (الأعلى {top_info}): {[(c[0], c[1], c[2].get('symbol'), c[2].get('country')) for c in candidates[:3]]}"


# ===================== البيانات التاريخية =====================
def _date_styles(start, end):
    """صيغ باراميتر التاريخ المختلفة اللي الـ API بيقبلها (بنحاول بالترتيب ونحفظ اللي نجح)."""
    def iso(d):
        return f"{d}T00:00:00.000Z"
    return [
        # الصيغة الحقيقية المستخدمة في موقع Investing نفسه (تم التحقق من كود الواجهة الأمامية):
        # GET /api/financialdata/historical/{id}?start-date=YYYY-MM-DD&end-date=YYYY-MM-DD
        #     &time-frame=Daily&add-missing-rows=true   + هيدر domain-id: www
        {"start-date": start, "end-date": end, "time-frame": "Daily", "add-missing-rows": "true"},
        {"interval": "P1D", "startdate": start, "enddate": end},
        {"interval": "P1D", "startDate": iso(start), "endDate": iso(end)},
        {"interval": "P1D", "StartDate": start, "EndDate": end},
        {"interval": "P1D", "startDate": start, "endDate": end},
        {"interval": "P1D", "startdate": iso(start), "enddate": iso(end)},
        {"interval": "P1D", "start": start, "end": end},
        {"interval": "P1D", "from": start, "to": end},
    ]


_working_style = [None]  # مؤشر الصيغة اللي نجحت (بنحفظها لباقي الأسهم)


def _parse_volume(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).replace(",", "").replace("٬", "").strip().upper()
    mult = 1
    if s.endswith("K"):
        mult, s = 1_000, s[:-1]
    elif s.endswith("M"):
        mult, s = 1_000_000, s[:-1]
    elif s.endswith("B"):
        mult, s = 1_000_000_000, s[:-1]
    try:
        return int(float(s) * mult)
    except Exception:
        return 0


def _parse_number(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except Exception:
        return None


def _parse_date_value(v):
    """بيحوّل أي قيمة تاريخ جاية من الـ API لـ YYYY-MM-DD أو None."""
    if v is None:
        return None
    if isinstance(v, (int, float)):  # unix timestamp (ثانية أو ملي ثانية)
        ts = float(v)
        if ts > 1e12:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
        except Exception:
            return None
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%m/%d/%Y", "%b %d, %Y", "%B %d, %Y",
                "%d %b %Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def parse_historical_payload(payload):
    """
    بيحوّل رد الـ API لـ list of dicts: {Date, Open, High, Low, Close, Volume}
    مرن: بيقبل rows كـ dict أو list، وأسماء أعمدة مختلفة.
    """
    rows_raw = None
    if isinstance(payload, list):
        rows_raw = payload
    elif isinstance(payload, dict):
        for key in ("data", "historical", "rows", "results", "history"):
            if isinstance(payload.get(key), list):
                rows_raw = payload[key]
                break
        if rows_raw is None:
            # دور على أول list قيمتها rows (حتى لو key مختلف)
            for v in payload.values():
                if isinstance(v, list) and v and isinstance(v[0], (dict, list)):
                    rows_raw = v
                    break

    out = []
    if not rows_raw:
        return out
    for r in rows_raw:
        if isinstance(r, dict):
            # أسماء أعمدة Investing الحقيقية: rowDateRaw (يونكس ثواني), last_open,
            # last_max, last_min, last_close, volume
            d = _parse_date_value(_get_any(r, "rowDateRaw", "rowDateTimestamp", "date",
                                           "timestamp", "time", "datetime", "day"))
            o = _parse_number(_get_any(r, "last_openRaw", "last_open", "open"))
            h = _parse_number(_get_any(r, "last_maxRaw", "last_max", "high"))
            l = _parse_number(_get_any(r, "last_minRaw", "last_min", "low"))
            c = _parse_number(_get_any(r, "last_closeRaw", "last_close", "close", "price", "last"))
            v = _parse_volume(_get_any(r, "volumeRaw", "volume", "vol"))
        elif isinstance(r, (list, tuple)):
            # فورمات شائعة: [timestamp, open, high, low, close, volume] أو [date, open, high, low, close, volume]
            if len(r) < 5:
                continue
            d = _parse_date_value(r[0])
            # لو أول عنصر رقم صغير (rowId) جرّب التاني كتاريخ
            vals = [_parse_number(x) for x in r[1:5]]
            if d is None and len(r) >= 6:
                d = _parse_date_value(r[1])
                vals = [_parse_number(x) for x in r[2:6]]
            o, h, l, c = vals[0], vals[1], vals[2], vals[3]
            v = _parse_volume(r[5] if len(r) > 5 else (r[-1] if d == _parse_date_value(r[1]) and len(r) > 6 else 0))
        else:
            continue
        if d and None not in (o, h, l, c):
            # تقريب الأسعار لـ 4 خانات: بيشيل ذيول float32 الطويلة من حقول Raw
            out.append({"Date": d, "Open": round(o, 4), "High": round(h, 4),
                        "Low": round(l, 4), "Close": round(c, 4), "Volume": int(v or 0)})
    return out


def fetch_daily_history(pair_id, start, end, delay=0.8):
    """
    بينزّل اليومي لـ pair_id بين start و end.
    بيرجع (rows, error_msg). بيجرّب الصيغة الناجحة الأول بعد أول نجاح.
    """
    styles = _date_styles(start, end)
    order = list(range(len(styles)))
    if _working_style[0] is not None:
        order = [_working_style[0]] + [i for i in order if i != _working_style[0]]

    last_msg = "لا توجد بيانات"
    for idx in order:
        resp, err = http_request(
            "GET", f"{API_BASE}/api/financialdata/historical/{pair_id}",
            params=styles[idx],
        )
        time.sleep(delay)
        if resp is None:
            last_msg = f"فشل الاتصال بالـ API: {err}"
            continue
        if resp.status_code == 400:
            last_msg = f"HTTP 400 (باراميتر تاريخ مرفوض): {resp.text[:200]}"
            continue  # جرّب الصيغة اللي بعدها
        if resp.status_code != 200:
            last_msg = f"HTTP {resp.status_code}: {resp.text[:200]}"
            continue
        try:
            payload = resp.json()
        except Exception as e:
            last_msg = f"رد الـ API مش JSON: {e}"
            continue
        rows = parse_historical_payload(payload)
        _working_style[0] = idx  # الصيغة دي شغالة - هنستخدمها على طول
        return rows, None
    return [], last_msg


def fetch_daily_history_all(pair_id, start, end, delay=0.8, step_days=365 * 9):
    """
    بينزّل المدى كامل على نوافذ (الـ API بيقصّ الرد عند 5000 صف كحد أقصى في الطلب الواحد،
    و 9 سنين تداول ≈ 2200 يوم فأقل من الحد بكتير).
    بيرجع (rows, errors) - errors قائمة أخطاء النوافذ اللي فشلت (ممكن تبقى فاضية).
    لو نافذة فشلت بنكمّل الباقي وبنبلّغ عنها في errors (الجزئي أحسن من والو خالص،
    والتشغيل اللي بعده هيحدّث الفجوة لأن آخر تاريخ هيبقى أقدم).
    """
    try:
        cur = datetime.strptime(start, "%Y-%m-%d").date()
        end_d = datetime.strptime(end, "%Y-%m-%d").date()
    except Exception:
        rows, err = fetch_daily_history(pair_id, start, end, delay=delay)
        return rows, ([err] if err else [])

    by_date, errors = {}, []
    while cur <= end_d:
        w_end = min(end_d, cur + timedelta(days=step_days - 1))
        rows, err = fetch_daily_history(pair_id, cur.isoformat(), w_end.isoformat(), delay=delay)
        if err is not None:
            errors.append(f"{cur.isoformat()}..{w_end.isoformat()}: {err}")
        else:
            for r in rows:
                by_date[r["Date"]] = r
        cur = w_end + timedelta(days=1)
    return [by_date[d] for d in sorted(by_date)], errors


# ===================== CSV =====================
CSV_FIELDS = ["Date", "Open", "High", "Low", "Close", "Volume"]


def read_existing_csv(path):
    rows = {}
    if not os.path.exists(path):
        return rows
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                d = r.get("Date", "").strip()
                if d:
                    rows[d] = r
    except Exception:
        pass
    return rows


def write_csv(path, rows_by_date):
    dates = sorted(rows_by_date.keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_FIELDS)
        for d in dates:
            r = rows_by_date[d]
            w.writerow([d, r["Open"], r["High"], r["Low"], r["Close"], r["Volume"]])
    return dates


# ===================== الرئيسي =====================
def main():
    p = argparse.ArgumentParser(
        description="تنزيل البيانات التاريخية اليومية من Investing.com لكل أسهم EGX بصيغة CSV",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--output", default=os.path.join(SCRIPT_DIR, "egx_daily_csv"),
                   help="مجلد الخرج لملفات CSV")
    p.add_argument("--symbols", default="", help="قائمة رموز مفصولة بكوما (مثال: COMI,TMGH)")
    p.add_argument("--symbols-file", default="", help="ملف رموز: txt/csv/json (أو my_egx_portfolio.json)")
    p.add_argument("--portfolio", action="store_true",
                   help="استخدم رموز my_egx_portfolio.json فقط")
    p.add_argument("--refresh-symbols", action="store_true", help="تحديث قائمة أسهم EGX من TradingView")
    p.add_argument("--force", action="store_true", help="إعادة تنزيل كاملة حتى لو الملف موجود")
    p.add_argument("--limit", type=int, default=0, help="أقصى عدد أسهم (0 = الكل) - للتجربة")
    p.add_argument("--delay", type=float, default=0.8, help="تأخير بالثواني بين كل طلبين على Investing")
    p.add_argument("--start", default=FULL_START, help="تاريخ البداية YYYY-MM-DD (الافتراضي من بداية التداول)")
    args = p.parse_args()

    os.makedirs(args.output, exist_ok=True)
    pair_cache_file = os.path.join(SCRIPT_DIR, "pair_ids.json")
    symbols_cache_file = os.path.join(SCRIPT_DIR, "egx_symbols.json")
    log_file = os.path.join(SCRIPT_DIR, "download_log.csv")
    failed_file = os.path.join(SCRIPT_DIR, "failed_symbols.txt")

    # ---- قائمة الرموز ----
    tv_names = {}
    if args.symbols:
        symbols = [s.strip().upper().replace(".CA", "") for s in args.symbols.split(",") if s.strip()]
        tv_names = load_tv_names(symbols_cache_file)
    elif args.symbols_file:
        symbols = load_symbols_from_file(args.symbols_file)
        tv_names = load_tv_names(symbols_cache_file)
    elif args.portfolio:
        symbols = load_symbols_from_file(os.path.join(SCRIPT_DIR, "my_egx_portfolio.json"))
        tv_names = load_tv_names(symbols_cache_file)
    else:
        print("جاري جلب قائمة كل أسهم البورصة المصرية من TradingView...")
        symbols, tv_names = fetch_egx_symbols_from_tradingview(
            symbols_cache_file, refresh=args.refresh_symbols)
    if not tv_names:
        # الأسماء الإنجليزية بتساعد البحث الاحتياطي على Investing لأسهم رمزها مش موجود
        # عنده بنفس الشكل (مثلًا ARAB المصري مش ARAB الكويتي) - بنجيبها من كاش TradingView
        try:
            _, tv_names = fetch_egx_symbols_from_tradingview(symbols_cache_file, refresh=False)
        except Exception:
            tv_names = {}
    if args.limit > 0:
        symbols = symbols[: args.limit]

    print(f"عدد الأسهم المستهدف: {len(symbols)}")
    if not symbols:
        print("لا توجد رموز! استخدم --symbols أو --refresh-symbols")
        return 1

    pair_cache = load_pair_cache(pair_cache_file)
    today = date.today().isoformat()
    log_rows, failures = [], []
    ok_count = skip_count = 0

    for i, sym in enumerate(symbols, 1):
        csv_path = os.path.join(args.output, f"{sym}.csv")
        prefix = f"[{i}/{len(symbols)}] {sym}"
        print(prefix, end=" ... ", flush=True)

        existing = {} if args.force else read_existing_csv(csv_path)
        if existing:
            last_date = max(existing.keys())
            if last_date >= today:
                print(f"محدث (آخر تاريخ {last_date}) - تخطي")
                skip_count += 1
                continue
            try:
                fetch_start = (datetime.strptime(last_date, "%Y-%m-%d").date()
                               - timedelta(days=7)).isoformat()
            except Exception:
                fetch_start = args.start
        else:
            fetch_start = args.start

        # ---- pair_id ----
        pid = (pair_cache.get(sym) or {}).get("pair_id")
        if pid is None:
            pid, info = search_pair_id(sym, english_name=tv_names.get(sym, ""), delay=args.delay)
            if pid is None:
                print(f"فشل: {info}")
                failures.append((sym, f"pair_id: {info}"))
                log_rows.append([sym, "", fetch_start, today, 0, f"FAIL pair_id: {info}"])
                continue
            pair_cache[sym] = {"pair_id": pid, "name": info.get("name", ""),
                               "exchange": info.get("exchange", ""), "found_symbol": info.get("symbol", "")}
            save_pair_cache(pair_cache_file, pair_cache)
            print(f"(pair_id={pid})", end=" ", flush=True)

        # ---- التاريخ اليومي (على نوافذ لأن الـ API بيقصّ عند 5000 صف) ----
        rows, win_errors = fetch_daily_history_all(pid, fetch_start, today, delay=args.delay)
        if not rows and win_errors:
            err = win_errors[0]
            print(f"فشل التنزيل: {err}")
            failures.append((sym, err))
            log_rows.append([sym, pid, fetch_start, today, 0, f"FAIL {err}"])
            continue
        if not rows and existing:
            print("مفيش بيانات جديدة (محدث)")
            skip_count += 1
            continue
        if not rows:
            print("الـ API رجّع 0 صف - لا توجد بيانات لهذا السهم على Investing")
            failures.append((sym, "0 صف من API"))
            log_rows.append([sym, pid, fetch_start, today, 0, "FAIL 0 rows"])
            continue

        merged = dict(existing)
        for r in rows:
            merged[r["Date"]] = {
                "Open": r["Open"], "High": r["High"], "Low": r["Low"],
                "Close": r["Close"], "Volume": r["Volume"],
            }
        dates = write_csv(csv_path, merged)
        ok_count += 1
        status = "OK"
        if win_errors:
            status = f"PARTIAL الباقي نجح لكن فشل: {'; '.join(win_errors)}"
            failures.append((sym, status))
            print(f"تم جزئيًا: {len(dates)} يوم ({dates[0]} ← {dates[-1]}) - أخطاء: {win_errors}")
        else:
            print(f"تم: {len(dates)} يوم ({dates[0]} ← {dates[-1]})")
        log_rows.append([sym, pid, fetch_start, today, len(dates), status])

    # ---- لوج وملخص ----
    write_header = not os.path.exists(log_file)
    with open(log_file, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(["symbol", "pair_id", "from", "to", "rows_total", "status"])
        w.writerows(log_rows)
    with open(failed_file, "w", encoding="utf-8") as f:
        f.write(f"آخر تشغيل: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"نجح: {ok_count} | تخطي/محدث: {skip_count} | فشل: {len(failures)}\n\n")
        for sym, reason in failures:
            f.write(f"{sym}\t{reason}\n")

    print("\n================ ملخص ================")
    print(f"نجح: {ok_count} | تخطي (محدث أصلًا): {skip_count} | فشل: {len(failures)}")
    print(f"ملفات CSV في: {args.output}")
    print(f"سجل الفشل بالتفاصيل: {failed_file}")
    print(f"كاش الـ pair_id: {pair_cache_file}")
    if failures:
        print("\nأمثلة الفشل (شوف failed_symbols.txt للكل):")
        for sym, reason in failures[:10]:
            print(f"  - {sym}: {reason}")
    return 0 if (ok_count + skip_count) > 0 else 2


if __name__ == "__main__":
    sys.exit(main())
