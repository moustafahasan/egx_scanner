# -*- coding: utf-8 -*-
"""
EGX Whale Hunter V9.1 - Python port of the Pine Script core signal.

Faithful port of ONLY the trade logic from the TradingView indicator:
  buySignal = crossover(close, TC) and (isWhaleVolume or wae_long)
              and is_delta_spike and close > EMA200 and not inTrade
  SL = entry - ATR14*2.0 ; TP1/TP2/TP3 = entry + risk*[1.618, 2.618, 3.618]
  Trailing: high>=TP1 -> SL=entry ; high>=TP2 -> SL=TP1
  Exit: high>=TP3 (at TP3) or close<SL (at close)
The dashboard / Gann ladder / MTF radar / time-forecast drawing code is
visual only in Pine and does not affect the signal, so it is not ported.
One intentional fix vs the Pine original: the delta-spike test also
requires SMA20(v_delta) > 0 (see add_indicators).

Data: local daily CSVs in egx_daily_csv\\ (Date,Open,High,Low,Close,Volume).
Entry fill is at the signal-bar close, exactly like the Pine indicator
(which is optimistic vs. a real next-open fill; see --next-open todo).
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

ATR_PERIOD = 14
ATR_MULT = 2.0
VOL_MULT = 1.8
WAE_SENS = 150.0
DELTA_MULT = 1.5
DELTA_LOOKBACK = 20
TP_MULTS = (1.618, 2.618, 3.618)
DEFAULT_FEE = 0.0016  # matches egx_scanner.py run_simple_backtest


def rma(s: pd.Series, n: int) -> pd.Series:
    """Wilder's RMA, as in Pine ta.rma / ta.atr."""
    return s.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["Date"] = pd.to_datetime(d["Date"])
    d = d.sort_values("Date").reset_index(drop=True)
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=["Open", "High", "Low", "Close"]).reset_index(drop=True)
    d["Volume"] = d["Volume"].fillna(0.0)

    # --- Data sanity filter (fixes bad ticks found in the source CSVs,
    # e.g. ALEX 2022-12-14 High=4700 vs Close=146). A bar is DROPPED only if
    # egregiously impossible: non-positive price, High<Low, negative volume,
    # or High/Low >60% away from the Open/Close extremes (impossible under
    # EGX daily price limits for a genuine print). Bars whose High/Low do
    # not merely contain Open/Close (a column-sync artefact of the source
    # for whole year ranges, e.g. ALEX 2015-2020) are REPAIRED by clamping
    # High/Low to include Open/Close instead of being dropped.
    oc_max = np.maximum(d["Open"], d["Close"])
    oc_min = np.minimum(d["Open"], d["Close"])
    valid = (
        (d["Open"] > 0) & (d["High"] > 0) & (d["Low"] > 0) & (d["Close"] > 0)
        & (d["High"] >= d["Low"])
        & (d["High"] <= oc_max * 1.6) & (d["Low"] >= oc_min * 0.6)
        & (d["Volume"] >= 0)
    )
    dropped_bad_bars = int((~valid).sum())
    d = d[valid].reset_index(drop=True)
    d["High"] = np.maximum.reduce([d["High"], d["Open"], d["Close"]])
    d["Low"] = np.minimum.reduce([d["Low"], d["Open"], d["Close"]])

    c, h, l, v = d["Close"], d["High"], d["Low"], d["Volume"]
    rng = (h - l) + 1e-10

    # True Range / ATR (RMA) / dead zone input
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    d["ATR"] = rma(tr, ATR_PERIOD)
    d["deadZone"] = rma(tr, 100) * 3.7

    # EMA200 (signal filter) - chart timeframe, like Pine close > ema200
    d["EMA200"] = c.ewm(span=200, adjust=False, min_periods=200).mean()

    # Floor-pivot TC from previous bar: tc = 2*pivot - bc, pivot=(H+L+C)/3, bc=(H+L)/2
    pivot = (h.shift(1) + l.shift(1) + c.shift(1)) / 3.0
    bc = (h.shift(1) + l.shift(1)) / 2.0
    d["TC"] = 2.0 * pivot - bc

    # Whale volume: volume > SMA20(volume) * volMult
    d["VolSMA20"] = v.rolling(20).mean()
    d["RVOL"] = v / d["VolSMA20"].replace(0, np.nan)
    d["isWhaleVolume"] = v > d["VolSMA20"] * VOL_MULT

    # WAE: t1=(EMA20-EMA40)*sens ; e1 = 4*stdev_pop(close,20) ; wae_long as in Pine
    t1 = (c.ewm(span=20, adjust=False).mean() - c.ewm(span=40, adjust=False).mean()) * WAE_SENS
    e1 = 4.0 * c.rolling(20).std(ddof=0)  # Pine ta.stdev default biased=true
    d["wae_long"] = (t1 > 0) & (t1 > e1) & (t1 > d["deadZone"])

    # Delta engine: v_delta from close position inside the bar
    buying = v * ((c - l) / rng)
    selling = v * ((h - c) / rng)
    d["v_delta"] = buying - selling
    d["delta_avg"] = d["v_delta"].rolling(DELTA_LOOKBACK).mean()
    # FIX vs Pine original: require delta_avg > 0. Without this guard, any
    # positive v_delta "spikes" whenever the average is negative, which is
    # almost every bar in a downtrend and clearly not a spike.
    d["delta_spike"] = (
        (d["v_delta"] > 0) & (d["delta_avg"] > 0)
        & (d["v_delta"] > d["delta_avg"] * DELTA_MULT)
    )
    d["delta_ratio"] = d["v_delta"] / d["delta_avg"].where(d["delta_avg"] > 0)

    # Raw signal parts (without the not-inTrade state gate)
    cross = (c > d["TC"]) & (c.shift(1) <= d["TC"].shift(1))
    d["raw_signal"] = cross & (d["isWhaleVolume"] | d["wae_long"]) & d["delta_spike"] & (c > d["EMA200"])
    d.attrs["bad_bars_dropped"] = dropped_bad_bars
    return d


def simulate(d: pd.DataFrame) -> tuple[list[dict], dict | None]:
    """Replay the Pine trade state machine bar by bar. Returns (closed trades, open position or None)."""
    trades: list[dict] = []
    pos: dict | None = None
    cols = {k: d[k].to_numpy() for k in ["High", "Close", "ATR", "raw_signal", "RVOL", "delta_ratio", "wae_long", "isWhaleVolume"]}
    dates = d["Date"]

    for i in range(len(d)):
        close = float(cols["Close"][i])
        high = float(cols["High"][i])

        # 1) Entry check (Pine checks this BEFORE the exit block, using prior inTrade state)
        if pos is None and bool(cols["raw_signal"][i]) and np.isfinite(cols["ATR"][i]):
            risk = float(cols["ATR"][i]) * ATR_MULT
            pos = {
                "entry_date": str(dates.iloc[i].date()),
                "entry": close,
                "risk": risk,
                "sl": close - risk,
                "tp1": close + risk * TP_MULTS[0],
                "tp2": close + risk * TP_MULTS[1],
                "tp3": close + risk * TP_MULTS[2],
                "bars": 0,
                "tp1_reached": False,
                "tp2_reached": False,
                "rvol": float(cols["RVOL"][i]) if np.isfinite(cols["RVOL"][i]) else np.nan,
                "delta_ratio": float(cols["delta_ratio"][i]) if np.isfinite(cols["delta_ratio"][i]) else np.nan,
                "risk_pct": risk / close * 100.0 if close > 0 else np.nan,
                "via_wae": bool(cols["wae_long"][i]),
                "via_whale_vol": bool(cols["isWhaleVolume"][i]),
            }

        # 2) In-trade management (runs on the entry bar too, as in Pine)
        if pos is not None:
            pos["bars"] += 1
            if high >= pos["tp2"]:
                pos["sl"] = pos["tp1"]
            elif high >= pos["tp1"]:
                pos["sl"] = pos["entry"]
            if high >= pos["tp1"]:
                pos["tp1_reached"] = True
            if high >= pos["tp2"]:
                pos["tp2_reached"] = True

            hit_tp3 = high >= pos["tp3"]
            hit_sl = close < pos["sl"]
            if hit_tp3 or hit_sl:
                exit_price = pos["tp3"] if hit_tp3 else close
                reason = "TP3" if hit_tp3 else "SL"
                trades.append({**pos, "exit_date": str(dates.iloc[i].date()),
                               "exit": float(exit_price), "reason": reason})
                pos = None
    return trades, pos


def load_csv(path: str) -> pd.DataFrame:
    df = add_indicators(pd.read_csv(path))
    dropped = df.attrs.get("bad_bars_dropped", 0)
    if dropped:
        print(f"warning: dropped {dropped} bad bars in {os.path.basename(path)}", file=sys.stderr)
    return df


def trade_returns(trades: list[dict], fee_rate: float) -> pd.DataFrame:
    rows = []
    for t in trades:
        gross_pct = (t["exit"] - t["entry"]) / t["entry"] * 100.0
        net_pct = gross_pct - fee_rate * (t["entry"] + t["exit"]) / t["entry"] * 100.0
        rows.append({**t, "gross_pct": gross_pct, "net_pct": net_pct,
                     "R": (t["exit"] - t["entry"]) / t["risk"] if t["risk"] > 0 else np.nan})
    return pd.DataFrame(rows)


def summarize(name: str, trades_df: pd.DataFrame) -> dict:
    if trades_df.empty:
        return {"symbol": name, "trades": 0}
    wins = trades_df[trades_df["net_pct"] > 0]
    losses = trades_df[trades_df["net_pct"] <= 0]
    pf = (wins["net_pct"].sum() / abs(losses["net_pct"].sum())) if (len(losses) and losses["net_pct"].sum() != 0) else float("inf")
    return {
        "symbol": name,
        "trades": len(trades_df),
        "win%": round(len(wins) / len(trades_df) * 100, 1),
        "avg_net%": round(trades_df["net_pct"].mean(), 2),
        "sum_net%": round(trades_df["net_pct"].sum(), 1),
        "avg_R": round(trades_df["R"].mean(), 2),
        "PF": round(pf, 2) if np.isfinite(pf) else "inf",
        "TP3": int((trades_df["reason"] == "TP3").sum()),
        "SL": int((trades_df["reason"] == "SL").sum()),
        "first": trades_df["entry_date"].iloc[0],
        "last_exit": trades_df["exit_date"].iloc[-1],
    }


def cmd_backtest(args) -> int:
    if args.all:
        files = sorted(glob.glob(os.path.join(args.dir, "*.csv")))
    else:
        syms = args.symbols or load_portfolio_symbols()
        files = [os.path.join(args.dir, f"{s.upper().replace('.CA', '')}.csv") for s in syms]
    summaries, all_trades = [], []
    for path in files:
        if not os.path.exists(path):
            print(f"skip (no csv): {path}")
            continue
        sym = os.path.splitext(os.path.basename(path))[0]
        try:
            trades, _open_pos = simulate(load_csv(path))
        except Exception as e:  # noqa: BLE001
            print(f"{sym}: ERROR {e}")
            continue
        tdf = trade_returns(trades, args.fees)
        summaries.append(summarize(sym, tdf))
        if not tdf.empty:
            tdf.insert(0, "symbol", sym)
            all_trades.append(tdf)
    if summaries:
        print(pd.DataFrame(summaries).to_string(index=False))
    if all_trades and args.all:
        agg = summarize("ALL", pd.concat(all_trades, ignore_index=True))
        print("\nAGGREGATE:", agg)
    return 0


def load_portfolio_symbols(path: str = "my_egx_portfolio.json") -> list[str]:
    try:
        with open(path, encoding="utf-8") as f:
            return [x["symbol"].upper() for x in json.load(f) if x.get("symbol")]
    except Exception:
        return ["COMI", "SWDY", "TMGH", "HRHO", "ORAS"]


def screen_row(sym: str, d: pd.DataFrame, names: dict | None = None) -> dict | None:
    """Build the screen row for one symbol from its prepped (add_indicators) frame.
    Returns None when the symbol has no open Whale Hunter position."""
    if d is None or d.empty:
        return None
    _trades, pos = simulate(d)
    if pos is None:
        return None
    names = names or {}
    last_date = str(d["Date"].iloc[-1].date())
    last_close = float(d["Close"].iloc[-1])
    row = {
        "symbol": sym,
        "name": names.get(sym, ""),
        "data_date": last_date,
        "close": round(last_close, 3),
        "entry_date": pos["entry_date"],
        "entry": round(pos["entry"], 3),
        "sl_now": round(pos["sl"], 3),
        "tp1": round(pos["tp1"], 3),
        "tp2": round(pos["tp2"], 3),
        "tp3": round(pos["tp3"], 3),
        "bars_in_trade": pos["bars"],
        "pl_pct": round((last_close - pos["entry"]) / pos["entry"] * 100, 2),
        "tp1_hit": bool(pos["tp1_reached"]),
        "tp2_hit": bool(pos["tp2_reached"]),
        "deadline_warn": bool(pos["bars"] >= 30 and not pos["tp1_reached"]),
        "entry_rvol": round(pos["rvol"], 2) if np.isfinite(pos["rvol"]) else None,
        "entry_delta_ratio": round(pos["delta_ratio"], 2) if np.isfinite(pos["delta_ratio"]) else None,
        "entry_risk_pct": round(pos.get("risk_pct", np.nan), 1) if np.isfinite(pos.get("risk_pct", np.nan)) else None,
        "via_wae": bool(pos["via_wae"]),
        "via_whale_vol": bool(pos["via_whale_vol"]),
    }
    # Data-quality / staleness guards: the Pine state machine never exits on
    # time, and bad ticks in the CSVs can inflate ATR absurdly (e.g. ALEX).
    row["data_warn"] = bool(
        (np.isfinite(pos.get("risk_pct", np.nan)) and pos["risk_pct"] > 30)
        or row["sl_now"] <= 0
    )
    row["stale"] = bool(pos["bars"] > 60)
    return row


def partition_row(row: dict, bucket_lists: tuple[list, list, list]) -> None:
    new_signals, active, excluded = bucket_lists
    if row["data_warn"] or row["stale"]:
        excluded.append(row)
    elif row["entry_date"] == row["data_date"]:
        new_signals.append(row)
    else:
        active.append(row)


def cmd_screen(args) -> int:
    files = sorted(glob.glob(os.path.join(args.dir, "*.csv")))
    names = {}
    try:
        with open("egx_symbols.json", encoding="utf-8") as f:
            names = json.load(f).get("names", {})
    except Exception:
        pass

    new_signals, active, excluded = [], [], []
    for path in files:
        sym = os.path.splitext(os.path.basename(path))[0]
        try:
            d = load_csv(path)
        except Exception:
            continue
        row = screen_row(sym, d, names)
        if row is None:
            continue
        partition_row(row, (new_signals, active, excluded))

    print(f"\n=== NEW SIGNALS on last bar ({len(new_signals)}) ===")
    if new_signals:
        print(pd.DataFrame(new_signals).to_string(index=False))
    print(f"\n=== ACTIVE TRADES last 60 bars ({len(active)}) ===")
    df_active = pd.DataFrame(active)
    if not df_active.empty:
        print(df_active.sort_values("bars_in_trade", ascending=False).to_string(index=False))
    print(f"\n(excluded stale>60 bars or data_warn risk/SL: {len(excluded)} rows, kept in CSV with flags)")

    out = args.out or "whale_hunter_screen.csv"
    pd.DataFrame(new_signals + active + excluded).to_csv(out, index=False, encoding="utf-8-sig")
    print(f"wrote {out} ({len(new_signals) + len(active) + len(excluded)} rows)")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="EGX Whale Hunter V9.1 (Pine port) screener/backtest")
    p.add_argument("--dir", default="egx_daily_csv", help="folder with daily EGX CSVs")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("screen", help="scan all CSVs: new signals + active trades")
    s.add_argument("--out", default=None, help="output CSV (default whale_hunter_screen.csv)")
    s.set_defaults(func=cmd_screen)

    b = sub.add_parser("backtest", help="backtest symbols (default: portfolio symbols)")
    b.add_argument("symbols", nargs="*", help="e.g. COMI SWDY (omit = my_egx_portfolio.json)")
    b.add_argument("--all", action="store_true", help="backtest every CSV in --dir")
    b.add_argument("--fees", type=float, default=DEFAULT_FEE, help="fee rate each side (default 0.0016)")
    b.set_defaults(func=cmd_backtest)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
