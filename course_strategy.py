"""
EGX Whale Hunter — Course Strategy (V11.5)
استراتيجيات الكورس (دعم/انعكاس، تصحيح+فيبوناتشي، اختراق، spring/upthrust) مدمجة مع منطق V11.5.
مكتبات: pandas/numpy + egx_schools.
"""
import numpy as np
import pandas as pd

import egx_schools as schools
import egx_core as core


def _atr(df, n=14):
    if "ATR14" in df.columns:
        return float(df["ATR14"].iloc[-1])
    tr = pd.concat([df["High"]-df["Low"], (df["High"]-df["Close"].shift(1)).abs(),
                    (df["Low"]-df["Close"].shift(1)).abs()], axis=1).max(axis=1)
    return float(tr.ewm(alpha=1/n, adjust=False, min_periods=n).mean().iloc[-1])


def entry_from_support(df: pd.DataFrame) -> dict:
    """Entry 1 (الدعم/انعكاس): price near support + reversal candle (hammer/engulfing) + volume."""
    if df is None or len(df) < 20:
        return {"signal": False, "reason": "بيانات غير كافية", "entry": None, "sl": None, "tp": None}
    sub = df.tail(60)
    curr = float(sub["Close"].iloc[-1])
    sr = schools.analyze_support_resistance(sub, lookback=60)
    sup = sr.get("nearest_support")
    if sup is None:
        return {"signal": False, "reason": "لا يوجد دعم قريب", "entry": None, "sl": None, "tp": None}
    dist_pct = (curr - sup) / sup * 100
    if dist_pct > 3.0:
        return {"signal": False, "reason": f"السعر ببعيد عن الدعم ({dist_pct:.1f}%)", "entry": None, "sl": None, "tp": None}
    cp = schools.analyze_candlestick_patterns(sub)
    bull = [p for p in cp.get("patterns", []) if "صعود" in p.get("النمط", "") or "Bullish" in p.get("النمط", "") or "Morning" in p.get("النمط", "")]
    vol_ok = float(sub["Volume"].iloc[-1]) >= float(sub["Volume"].tail(20).mean()) * 0.8
    if not bull:
        return {"signal": False, "reason": "لا توجد شمعة انعكاس صعودية", "entry": None, "sl": None, "tp": None}
    if not vol_ok:
        return {"signal": False, "reason": "فوليوم ضعيف (لا تأكيد)", "entry": None, "sl": None, "tp": None}
    atr = _atr(sub)
    sl = round(max(0.01, sup * 0.99), 4)
    tp = round(curr + 2.0 * atr, 4)
    return {"signal": True, "reason": f"دعم {sup:.4f} + {bull[-1]['النمط']} + فوليوم OK", "entry": round(curr, 4), "sl": sl, "tp": tp, "support": sup}


def entry_from_correction(df: pd.DataFrame) -> dict:
    """Entry from correction (تصحيح + فيبوناتشي 50%): price pulled back to 50% Fib + reversal candle."""
    if df is None or len(df) < 30:
        return {"signal": False, "reason": "بيانات غير كافية", "entry": None, "sl": None, "tp": None}
    sub = df.tail(60)
    # Find last swing high/low
    pivs = schools.extract_zigzag_pivots(sub, pct_thresh=0.05)
    if len(pivs) < 2:
        return {"signal": False, "reason": "لا توجد قمم/قيعان كافية", "entry": None, "sl": None, "tp": None}
    last_high = max(p["price"] for p in pivs if p["type"] == "H") if any(p["type"] == "H" for p in pivs) else None
    last_low = min(p["price"] for p in pivs if p["type"] == "L") if any(p["type"] == "L" for p in pivs) else None
    if last_high is None or last_low is None:
        return {"signal": False, "reason": "لا توجد قمة/قاع", "entry": None, "sl": None, "tp": None}
    curr = float(sub["Close"].iloc[-1])
    fib50 = last_high - (last_high - last_low) * 0.5
    dist = abs(curr - fib50) / fib50 * 100
    if dist > 2.0:
        return {"signal": False, "reason": f"السعر ببعيد عن Fib 50% ({dist:.1f}%)", "entry": None, "sl": None, "tp": None}
    cp = schools.analyze_candlestick_patterns(sub)
    bull = [p for p in cp.get("patterns", []) if "صعود" in p.get("النمط", "") or "Bullish" in p.get("النمط", "") or "Morning" in p.get("النمط", "")]
    if not bull:
        return {"signal": False, "reason": "لا توجد شمعة انعكاس", "entry": None, "sl": None, "tp": None}
    atr = _atr(sub)
    sl = round(max(0.01, last_low * 0.99), 4)
    tp = round(last_high, 4)
    return {"signal": True, "reason": f"Fib 50% ({fib50:.4f}) + {bull[-1]['النمط']} + انعكاس", "entry": round(curr, 4), "sl": sl, "tp": tp, "fib50": fib50}


def entry_from_breakout(df: pd.DataFrame) -> dict:
    """Entry 2 (اختراق/إعادة اختبار): price broke resistance + retest + hold."""
    if df is None or len(df) < 30:
        return {"signal": False, "reason": "بيانات غير كافية", "entry": None, "sl": None, "tp": None}
    sub = df.tail(60)
    sr = schools.analyze_support_resistance(sub, lookback=60)
    res = sr.get("nearest_resistance")
    if res is None:
        return {"signal": False, "reason": "لا توجد مقاومة", "entry": None, "sl": None, "tp": None}
    curr = float(sub["Close"].iloc[-1])
    # Check if price broke above resistance recently and retested
    recent_high = float(sub["High"].tail(5).max())
    broke = recent_high > res * 1.005
    retested = (sub["Low"].tail(3).min() <= res * 1.01) and (curr > res * 0.99)
    vol_spike = float(sub["Volume"].iloc[-1]) >= float(sub["Volume"].tail(20).mean()) * 1.3
    if not (broke and retested):
        return {"signal": False, "reason": "لا اختراق+إعادة اختبار", "entry": None, "sl": None, "tp": None}
    atr = _atr(sub)
    sl = round(max(0.01, res * 0.99), 4)
    tp = round(curr + 2.0 * atr, 4)
    return {"signal": True, "reason": f"اختراق {res:.4f} + إعادة اختبار + hold" + (" + volume spike" if vol_spike else ""), "entry": round(curr, 4), "sl": sl, "tp": tp, "resistance": res}


def entry_from_spring(df: pd.DataFrame) -> dict:
    """Spring (سبرينغ): false breakdown below support + reclaim + volume."""
    if df is None or len(df) < 40:
        return {"signal": False, "reason": "بيانات غير كافية", "entry": None, "sl": None, "tp": None}
    sub = df.tail(40)
    curr = float(sub["Close"].iloc[-1])
    prior_low = float(sub["Low"].iloc[:-3].min()) if len(sub) > 3 else float(sub["Low"].min())
    last3_low = float(sub["Low"].tail(3).min())
    if not (last3_low < prior_low and curr > prior_low):
        return {"signal": False, "reason": "لا يوجد Spring", "entry": None, "sl": None, "tp": None}
    cp = schools.analyze_candlestick_patterns(sub)
    bull = [p for p in cp.get("patterns", []) if "صعود" in p.get("النمط", "") or "Bullish" in p.get("النمط", "") or "Morning" in p.get("النمط", "")]
    if not bull:
        return {"signal": False, "reason": "لا شمعة انعكاس", "entry": None, "sl": None, "tp": None}
    atr = _atr(sub)
    sl = round(max(0.01, prior_low * 0.99), 4)
    tp = round(curr + 2.0 * atr, 4)
    return {"signal": True, "reason": f"Spring (كسر كاذب {prior_low:.4f}) + {bull[-1]['النمط']}", "entry": round(curr, 4), "sl": sl, "tp": tp, "prior_low": prior_low}


def course_strategy_summary(df: pd.DataFrame, live: dict = None) -> dict:
    """ملخص جميع استراتيجيات الكورس."""
    if df is None or df.empty or len(df) < 30:
        return {"signals": [], "verdict": "⚪ بيانات غير كافية", "score": 0}
    e1 = entry_from_support(df)
    e2 = entry_from_correction(df)
    e3 = entry_from_breakout(df)
    e4 = entry_from_spring(df)
    signals = []
    if e1["signal"]:
        signals.append(("Entry 1 (دعم/انعكاس)", e1))
    if e2["signal"]:
        signals.append(("Entry 2 (تصحيح+Fib50%)", e2))
    if e3["signal"]:
        signals.append(("Entry 3 (اختراق+إعادة اختبار)", e3))
    if e4["signal"]:
        signals.append(("Entry 4 (Spring)", e4))
    if not signals:
        return {"signals": [], "verdict": "⚪ لا توجد إشارات (لا دعم، لا تصحيح، لا اختراق، لا Spring)", "score": 0}
    # Score: number of signals * 25
    score = min(100, len(signals) * 25)
    if len(signals) >= 3:
        verdict = "🟢 إشارات متعددة (High Confluence)"
    elif len(signals) == 2:
        verdict = "🟡 إشارتان (Medium Confluence)"
    else:
        verdict = "🔵 إشارة واحدة (Low Confluence)"
    return {"signals": signals, "verdict": verdict, "score": score}
