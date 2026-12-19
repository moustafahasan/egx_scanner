# -*- coding: utf-8 -*-
"""
EGX Whale Hunter Pro — V11.5
مصدر الأسعار التاريخية: مباشر (mubasher.info) — تغطية كل أسهم البورصة المصرية.

الـ API العام ده هو نفس المصدر اللي بيغذّي صفحة سهم واحد على موقع مباشر
(endpoint: /api/v1/tadawuly/companyPrices/chartData)، بدون تسجيل وبدون مفتاح.
بيرجع التاريخ اليومي الكامل (منذ الإدراج، ~8 سنين) OHLCV + فوليوم.

ملاحظات مهمة:
- الأسعار هنا "خام" (raw) زي ما بتظهر على موقع مباشر وموقع البورصة —
  مش معدّلة للتحولات (توزيعات أسهم مجانية/تجزئة). دي نفس الأسعار اللي
  بيتداول عليها السوق فعلياً.
- التغطية عملية (~87% من رموز TradingView): الأسهم اللي مش متاحة هنا
  بيرجع الـ caller وي_FALLBACK لـ Yahoo Finance (fetch_single_stock_history).
- المعادن (ذهب/نفط GC=F, CL=F) بره النطاق ده — بتفضل على Yahoo.

الوحدات التانية:
- depth_snapshot(): حساب انحراف/تفوق أفضل طلب وعرض من بيانات لحظية
  (دالة نقية من غير شبكة عشان تتختبر).
"""
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

MUBASHER_API = "https://www.mubasher.info/api/v1/tadawuly"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
_HEADERS = {
    "User-Agent": _UA,
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.mubasher.info/markets/EGX/stocks/COMI",
    "Accept-Language": "en,ar;q=0.8",
}
# مهل قصيرة مقصودة (V11.5): فشل سريع ثم fallback لـ Yahoo بدل تجميد الواجهة.
_TIMEOUT = 15
_RETRIES = 1


def normalize_symbol(ticker) -> str:
    """'COMI.CA' / ' comi ' -> 'COMI'. الرموز غير المصرية (GC=F) بترجع زي ما هي."""
    s = str(ticker or "").upper().strip()
    if s.endswith(".CA"):
        s = s[:-3]
    return s


def is_egx_symbol(symbol) -> bool:
    """True لو الرمز شكله رمز بورصة مصرية (حروف/أرقام، بدون = أو ^ زي عقود المعادن)."""
    s = normalize_symbol(symbol)
    if not s or len(s) > 12:
        return False
    if any(c in s for c in "=^"):
        return False
    return s.replace("-", "").replace(".", "").isalnum()


def _get_json(url: str, timeout: int = _TIMEOUT, retries: int = _RETRIES):
    """GET مع إعادة محاولة بسيطة. بيرمي آخر استثناء لو كل المحاولات فشلت."""
    last_exc = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001 — أي خطأ شبكة/تحليل netsel
            last_exc = exc
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
    raise last_exc if last_exc else RuntimeError("unknown error")


def _f_opt(x):
    """رقم اختياري: None لو القيمة ناقصة/نص (عشان VWAP يفضل NaN مش صفر كاذب)."""
    if x is None or x == "":
        return None
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def parse_chart_payload(payload) -> pd.DataFrame:
    """تحويل JSON استجابة chartData لـ DataFrame.

    الأعمدة الأساسية: Open/High/Low/Close/Volume — والفهرس DatetimeIndex باسم Date.
    وأعمدة السيولة اليومية (V11.5): Turnover (قيمة المتداول بالجنيه)، VWAP،
    NumTrades (عدد الصفقات)، CashIn (قيمة التداول من جانب الشراء)، CashOut (جانب البيع).
    ملاحظة: مصدر الاحتياطي (Yahoo) مش فيه السيولة التفصيلية — الكود
    المستخدم بيتحقق من وجود العمود قبل الاستخدام.
    بيرجع فاضي لو مفيش بيانات صالحة (بيفلتر الصفوف الناقصة ويشيل التكرار).
    """
    rows = (payload or {}).get("data") if isinstance(payload, dict) else payload
    if not isinstance(rows, list) or not rows:
        return pd.DataFrame()
    recs = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        try:
            ts = r.get("time")
            o, h, l, c = r.get("open"), r.get("highPrice"), r.get("lowPrice"), r.get("closePrice")
            if ts is None or o is None or h is None or l is None or c is None:
                continue
            dt = datetime.fromtimestamp(int(ts), tz=timezone.utc).date()
            recs.append({
                "Date": dt,
                "Open": float(o),
                "High": float(h),
                "Low": float(l),
                "Close": float(c),
                "Volume": float(r.get("volume") or 0.0),
                "Turnover": float(r.get("turnover") or 0.0),
                "VWAP": _f_opt(r.get("vwap")),
                "NumTrades": float(r.get("numberOfTrades") or 0.0),
                "CashIn": float(r.get("cashInTurnover") or 0.0),
                "CashOut": float(r.get("cashOutTurnover") or 0.0),
            })
        except (TypeError, ValueError):
            continue
    if not recs:
        return pd.DataFrame()
    df = pd.DataFrame(recs)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    return df


def fetch_ohlcv(symbol, timeout: int = _TIMEOUT) -> pd.DataFrame:
    """جلب التاريخ اليومي لسهم من مباشر. DataFrame فاضي لو الرمز غير متاح أو الشبكة فشلت."""
    sym = normalize_symbol(symbol)
    if not sym or not is_egx_symbol(sym):
        return pd.DataFrame()
    url = f"{MUBASHER_API}/companyPrices/chartData?symbol={urllib.parse.quote(sym)}"
    try:
        payload = _get_json(url, timeout=timeout)
    except Exception:  # noqa: BLE001 — السقوط لـ Yahoo بيتعامل معاه الـ caller
        return pd.DataFrame()
    return parse_chart_payload(payload)


def ema_breadth(tv_map) -> dict:
    """اتساع السوق من البيانات اللحظية: كم سهم فوق EMA50/EMA200 وترتيب المتوسطات.

    tv_map: قاموس {رمز: dict فيه close/ema50/ema200} زي ما بيرجع الماسح الحي.
    score = 40% فوق EMA50 + 40% فوق EMA200 + 20% اتفاق EMA50>EMA200.
    """
    qs = [q for q in (tv_map or {}).values()
          if isinstance(q, dict) and float(q.get("close") or 0) > 0]
    n = len(qs)
    if n == 0:
        return {"count": 0, "above_ema50_pct": 0.0, "above_ema200_pct": 0.0,
                "ema50_above_ema200_pct": 0.0, "score": 0.0, "label": "⚪ لا بيانات"}
    a50 = sum(1 for q in qs if float(q.get("close") or 0) > float(q.get("ema50") or 0))
    a200 = sum(1 for q in qs if float(q.get("close") or 0) > float(q.get("ema200") or 0))
    align = sum(1 for q in qs if float(q.get("ema50") or 0) > float(q.get("ema200") or 0))
    p50, p200, pal = a50 / n * 100.0, a200 / n * 100.0, align / n * 100.0
    score = 0.4 * p50 + 0.4 * p200 + 0.2 * pal
    label = "🟢 صاعد" if score >= 60 else ("🔴 هابط" if score <= 40 else "🟡 محايد")
    return {"count": n, "above_ema50_pct": p50, "above_ema200_pct": p200,
            "ema50_above_ema200_pct": pal, "score": score, "label": label}


def range_52w(df) -> dict:
    """نطاق 52 أسبوع (آخر ~250 جلسة) من التاريخ اليومي: القمة/القاع وموقع السعر."""
    if df is None or len(df) == 0:
        return {}
    try:
        sub = df.tail(250)
        hi = float(sub["High"].max())
        lo = float(sub["Low"].min())
        last = float(sub["Close"].iloc[-1])
    except (KeyError, TypeError, ValueError):
        return {}
    if hi <= 0 or lo <= 0 or hi <= lo:
        return {}
    return {
        "high": hi,
        "low": lo,
        "last": last,
        "pos_pct": (last - lo) / (hi - lo) * 100.0,
        "from_high_pct": (last / hi - 1.0) * 100.0,
        "from_low_pct": (last / lo - 1.0) * 100.0,
    }


def period_perf(df, days: int):
    """نسبة التغير % في آخر `days` جلسة تداول (None لو البيانات مش كافية)."""
    try:
        days = int(days)
    except (TypeError, ValueError):
        return None
    if df is None or len(df) < days + 1:
        return None
    try:
        c0 = float(df["Close"].iloc[-(days + 1)])
        c1 = float(df["Close"].iloc[-1])
    except (KeyError, TypeError, ValueError):
        return None
    if c0 <= 0:
        return None
    return (c1 / c0 - 1.0) * 100.0


def liquidity_stats(df) -> dict:
    """إحصاءات السيولة اليومية (Turnover بالجنيه) وتدفق الأموال من التاريخ اليومي.

    بيرجع {} لو العمود مش موجود (مصدر Yahoo الاحتياطي) أو مفيش سيولة مسجلة.
    المفاتيح: today, avg_10d, avg_30d, net_flow_10d, net_flow_30d,
    buy_share_30d_pct (نسبة الشراء من إجمالي التدفق)، avg_trades_30d.
    """
    if df is None or len(df) == 0 or "Turnover" not in getattr(df, "columns", []):
        return {}
    try:
        to = df["Turnover"].astype(float)
        if float(to.tail(60).sum()) <= 0:
            return {}
    except (TypeError, ValueError):
        return {}
    out = {"today": float(to.iloc[-1]) if len(to) else 0.0}
    for w in (10, 30):
        out[f"avg_{w}d"] = float(to.tail(w).mean()) if len(to) >= w else None
    if "CashIn" in df.columns and "CashOut" in df.columns:
        try:
            ci = df["CashIn"].astype(float)
            co = df["CashOut"].astype(float)
            for w in (10, 30):
                out[f"net_flow_{w}d"] = float((ci.tail(w) - co.tail(w)).sum())
            tot30 = float((ci.tail(30) + co.tail(30)).sum())
            out["buy_share_30d_pct"] = (float(ci.tail(30).sum()) / tot30 * 100.0) if tot30 > 0 else None
        except (TypeError, ValueError):
            pass
    if "NumTrades" in df.columns:
        try:
            out["avg_trades_30d"] = float(df["NumTrades"].astype(float).tail(30).mean())
        except (TypeError, ValueError):
            pass
    return out


def depth_snapshot(bid, ask, bid_size, ask_size) -> dict:
    """تحليل أفضل طلب/عرض (Top of Book) من بيانات لحظية — دالة نقية.

    بيرجع: spread, spread_pct, imbalance_pct (من -100 عرض كامل لـ +100 طلب كامل),
    total_size, و verdict نصي عربي. أي قيمة None/صفر بتتعامل بأمان.
    """
    def _f(x):
        try:
            v = float(x)
            return v if v == v and v > 0 else 0.0  # يتجاهل NaN والسالب
        except (TypeError, ValueError):
            return 0.0

    bid, ask = _f(bid), _f(ask)
    bid_sz, ask_sz = _f(bid_size), _f(ask_size)
    tot = bid_sz + ask_sz
    spread = (ask - bid) if (bid > 0 and ask > 0) else 0.0
    mid = (ask + bid) / 2.0 if (bid > 0 and ask > 0) else 0.0
    spread_pct = (spread / mid * 100.0) if mid > 0 else 0.0
    imb = ((bid_sz - ask_sz) / tot * 100.0) if tot > 0 else 0.0
    if tot <= 0:
        verdict = "⚪ لا بيانات دفتر أوامر"
    elif imb >= 25:
        verdict = "🟢 تفوق قوي للطلب (ضغوط شرائية)"
    elif imb >= 8:
        verdict = "🟢 ميل شرائي"
    elif imb <= -25:
        verdict = "🔴 تفوق قوي للعرض (ضغوط بيعية)"
    elif imb <= -8:
        verdict = "🔴 ميل بيعي"
    else:
        verdict = "🟡 توازن بين الطلب والعرض"
    return {
        "bid": bid,
        "ask": ask,
        "bid_size": bid_sz,
        "ask_size": ask_sz,
        "total_size": tot,
        "spread": spread,
        "spread_pct": spread_pct,
        "imbalance_pct": imb,
        "verdict": verdict,
    }
