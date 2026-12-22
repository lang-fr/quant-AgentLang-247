#!/usr/bin/env python3
"""
DIY Anti-Manipulation Sniper Gate (v3 - Real-Time Hyperliquid xyz & Fail-Safe):
1. Killzone Liquidity Filter (London 14:00-17:00 WIB & NY 19:30-23:00 WIB)
2. SMT Divergence Detector (Hyperliquid xyz:GOLD vs xyz:SILVER M15, fallback yfinance)
3. M5 Real-Time Structure Suite (Hyperliquid xyz:GOLD 5m closed candles, T < now_ms):
   - True EMA 21 / 50 / 200 stack
   - Session VPVR Proxy (POC, VAH, VAL, nearest LVN) using real HyperCore volume
   - Rolling CVD Divergence (OHLCV candle-delta proxy)
   - Explicit OCL / OCHC Manipulation Wick Pattern
   - Direction-aware Valid Displacement Close & Stale-Bar Guard (>900s)
4. M1 Real-Time Micro Telemetry (Hyperliquid xyz:GOLD 1m closed candle)
5. Fail-Safe Spread & GOLD.xyz Basis Guard (rejects static fallback spreads)
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import requests

WIB = timezone(timedelta(hours=7))
HL_INFO_URL = "https://api.hyperliquid.xyz/info"
MAX_M5_BAR_AGE_SEC = 900.0


def _col_to_floats(df: Any, col: str) -> List[float]:
    series = df[col]
    if hasattr(series, "ndim") and series.ndim > 1:
        series = series.iloc[:, 0]
    out: List[float] = []
    for v in series.tolist():
        try:
            fv = float(v)
            out.append(0.0 if fv != fv else fv)
        except Exception:
            out.append(0.0)
    return out


def _clean_ohlcv(df: Any) -> Any:
    if df is None or len(df) == 0:
        return None
    try:
        cols = df.columns
        if hasattr(cols, "nlevels") and cols.nlevels > 1:
            df = df.copy()
            df.columns = [c[0] for c in df.columns]
        req = [c for c in ("Open", "High", "Low", "Close") if c in df.columns]
        if len(req) < 4:
            return None
        return df.dropna(subset=req)
    except Exception:
        return None


def _fmt_ts_wib(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=WIB).strftime("%Y-%m-%d %H:%M:%S WIB")


def _hl_fetch_closed_candles(
    coin: str,
    interval: str,
    lookback_minutes: int,
    timeout: int = 8,
) -> List[Dict[str, float]]:
    """Ambil candle Hyperliquid yang SUDAH CLOSE secara eksplisit (T < now_ms)."""
    now_ms = int(time.time() * 1000)
    payload = {
        "type": "candleSnapshot",
        "req": {
            "coin": coin,
            "interval": interval,
            "startTime": now_ms - int(lookback_minutes) * 60 * 1000,
            "endTime": now_ms,
        },
    }
    r = requests.post(HL_INFO_URL, json=payload, timeout=timeout)
    if r.status_code != 200:
        return []
    raw = r.json()
    if not isinstance(raw, list):
        return []
    by_t: Dict[int, Dict[str, float]] = {}
    for b in raw:
        if not isinstance(b, dict):
            continue
        try:
            t_open = int(b["t"])
            t_close = int(b["T"])
            if t_close >= now_ms:
                continue  # buang candle yang masih berjalan
            by_t[t_open] = {
                "t": t_open,
                "T": t_close,
                "o": float(b["o"]),
                "h": float(b["h"]),
                "l": float(b["l"]),
                "c": float(b["c"]),
                "v": max(0.0, float(b.get("v") or 0.0)),
            }
        except Exception:
            continue
    return [by_t[k] for k in sorted(by_t.keys())]


def _ema_last(values: List[float], span: int) -> float:
    if not values:
        return 0.0
    k = 2.0 / (span + 1.0)
    ema = float(values[0])
    for v in values[1:]:
        ema = (float(v) - ema) * k + ema
    return round(ema, 2)


def _compute_vpvr_proxy(
    highs: List[float],
    lows: List[float],
    vols: List[float],
    cur_price: float,
    bins: int = 40,
    status_label: str = "OK_HL_5M_VPVR",
) -> Dict[str, Any]:
    if not highs or not lows or len(highs) < 10:
        return {"status": "NO_DATA"}
    p_min = min(lows)
    p_max = max(highs)
    if p_max <= p_min:
        return {"status": "FLAT_RANGE"}

    use_unit_weight = sum(float(v or 0.0) for v in vols) <= 0.0
    step = (p_max - p_min) / float(bins)
    hist = [0.0] * bins
    for h, l, v in zip(highs, lows, vols):
        w = 1.0 if use_unit_weight else max(0.0, float(v or 0.0))
        if w <= 0.0:
            continue
        b0 = max(0, min(bins - 1, int((l - p_min) / step)))
        b1 = max(0, min(bins - 1, int((h - p_min) / step)))
        if b1 < b0:
            b0, b1 = b1, b0
        share = w / float(b1 - b0 + 1)
        for idx in range(b0, b1 + 1):
            hist[idx] += share

    total_vol = sum(hist)
    if total_vol <= 0.0:
        return {"status": "ZERO_VOL"}

    poc_idx = max(range(bins), key=lambda i: hist[i])
    lo_idx = poc_idx
    hi_idx = poc_idx
    acc = hist[poc_idx]
    target = total_vol * 0.70
    while acc < target and (lo_idx > 0 or hi_idx < bins - 1):
        left_v = hist[lo_idx - 1] if lo_idx > 0 else -1.0
        right_v = hist[hi_idx + 1] if hi_idx < bins - 1 else -1.0
        if right_v >= left_v:
            hi_idx += 1
            acc += hist[hi_idx]
        else:
            lo_idx -= 1
            acc += hist[lo_idx]

    def _mid(i: int) -> float:
        return round(p_min + (i + 0.5) * step, 2)

    poc = _mid(poc_idx)
    vah = round(p_min + (hi_idx + 1) * step, 2)
    val = round(p_min + lo_idx * step, 2)

    sorted_vols = sorted(hist)
    lvn_thresh = sorted_vols[max(0, int(bins * 0.20) - 1)]
    lvn_levels = [_mid(i) for i in range(bins) if hist[i] <= lvn_thresh]
    nearest_lvn = min(lvn_levels, key=lambda lv: abs(lv - cur_price)) if lvn_levels else 0.0

    tol = max(step * 1.2, cur_price * 0.0004)
    if cur_price > vah + tol:
        loc = "ABOVE_VAH"
    elif abs(cur_price - vah) <= tol:
        loc = "AT_VAH"
    elif cur_price < val - tol:
        loc = "BELOW_VAL"
    elif abs(cur_price - val) <= tol:
        loc = "AT_VAL"
    elif abs(cur_price - poc) <= tol:
        loc = "AT_POC_CHOP_RISK"
    else:
        loc = "INSIDE_VALUE_AREA"

    return {
        "status": status_label,
        "bars_used": len(highs),
        "poc": poc,
        "vah": vah,
        "val": val,
        "nearest_lvn": nearest_lvn,
        "location": loc,
    }


def _detect_ocl_pattern(opens: List[float], highs: List[float], lows: List[float], closes: List[float]) -> str:
    if len(closes) < 6:
        return "NONE"
    o_l, h_l, l_l, c_l = opens[-1], highs[-1], lows[-1], closes[-1]
    last_body = abs(c_l - o_l)
    last_rng = max(h_l - l_l, 1e-6)
    lower_wick = max(0.0, min(o_l, c_l) - l_l)
    upper_wick = max(0.0, h_l - max(o_l, c_l))
    swept_low = l_l < min(lows[-6:-1])
    swept_high = h_l > max(highs[-6:-1])
    if swept_low and c_l > o_l and lower_wick >= max(last_body * 1.1, last_rng * 0.35):
        return "BULL_OCL_MANIPULATION_RECLAIM"
    if swept_high and c_l < o_l and upper_wick >= max(last_body * 1.1, last_rng * 0.35):
        return "BEAR_OCHC_MANIPULATION_REJECT"
    return "NONE"


def check_killzone_wib(now_wib: datetime | None = None) -> Dict[str, Any]:
    dt = now_wib or datetime.now(WIB)
    hhmm = dt.hour * 60 + dt.minute
    in_london = (14 * 60) <= hhmm <= (17 * 60)
    in_ny = (19 * 60 + 30) <= hhmm <= (23 * 60)
    session = "LONDON_KILLZONE" if in_london else ("NY_OVERLAP_KILLZONE" if in_ny else "OFF_KILLZONE")
    return {
        "allowed": bool(in_london or in_ny),
        "session": session,
        "time_wib": dt.strftime("%H:%M WIB"),
    }


def detect_smt_divergence_xau_xag() -> Dict[str, Any]:
    """Utamakan Hyperliquid real-time xyz:GOLD vs xyz:SILVER M15; fallback ke yfinance."""
    try:
        g_bars = _hl_fetch_closed_candles("xyz:GOLD", "15m", lookback_minutes=720)
        s_bars = _hl_fetch_closed_candles("xyz:SILVER", "15m", lookback_minutes=720)
        g_map = {int(b["t"]): b for b in g_bars}
        s_map = {int(b["t"]): b for b in s_bars}
        common_ts = sorted(set(g_map.keys()) & set(s_map.keys()))
        if len(common_ts) >= 16:
            tail_ts = common_ts[-16:]
            g_lows = [g_map[t]["l"] for t in tail_ts]
            s_lows = [s_map[t]["l"] for t in tail_ts]
            g_highs = [g_map[t]["h"] for t in tail_ts]
            s_highs = [s_map[t]["h"] for t in tail_ts]
            last_t = tail_ts[-1]
            last_close_ms = int(g_map[last_t]["T"])
            age_sec = round(time.time() - (last_close_ms / 1000.0), 1)
            bar_ts = _fmt_ts_wib(last_close_ms)

            xau_ll = g_lows[-1] < min(g_lows[:-1])
            xag_hl = s_lows[-1] > min(s_lows[:-1])
            xau_hh = g_highs[-1] > max(g_highs[:-1])
            xag_lh = s_highs[-1] < max(s_highs[:-1])

            sig = "BULLISH_SMT_SWEEP" if (xau_ll and xag_hl) else ("BEARISH_SMT_SWEEP" if (xau_hh and xag_lh) else "ALIGNED_NO_SMT")
            return {
                "status": "OK_HL_XYZ_M15",
                "bar_time": bar_ts,
                "bar_age_sec": age_sec,
                "aligned_bars": len(tail_ts),
                "smt_signal": sig,
                "bonus_score": 12 if sig != "ALIGNED_NO_SMT" else 0,
            }
    except Exception:
        pass

    # Fallback yfinance jika Hyperliquid tidak tersedia
    try:
        import yfinance as yf

        xau_raw = _clean_ohlcv(yf.download("GC=F", period="2d", interval="15m", progress=False))
        xag_raw = _clean_ohlcv(yf.download("SI=F", period="2d", interval="15m", progress=False))
        if xau_raw is None or xag_raw is None:
            return {"status": "NO_DATA", "smt_signal": "NONE", "bonus_score": 0}
        common = xau_raw.index.intersection(xag_raw.index)
        closed_idx = common[:-1]
        if len(closed_idx) < 16:
            return {"status": "INSUFFICIENT_CLOSED", "smt_signal": "NONE", "bonus_score": 0}
        xa = xau_raw.loc[closed_idx].tail(16)
        xg = xag_raw.loc[closed_idx].tail(16)
        xau_lows = _col_to_floats(xa, "Low")
        xag_lows = _col_to_floats(xg, "Low")
        xau_highs = _col_to_floats(xa, "High")
        xag_highs = _col_to_floats(xg, "High")
        xau_ll = xau_lows[-1] < min(xau_lows[:-1])
        xag_hl = xag_lows[-1] > min(xag_lows[:-1])
        xau_hh = xau_highs[-1] > max(xau_highs[:-1])
        xag_lh = xag_highs[-1] < max(xag_highs[:-1])
        sig = "BULLISH_SMT_SWEEP" if (xau_ll and xag_hl) else ("BEARISH_SMT_SWEEP" if (xau_hh and xag_lh) else "ALIGNED_NO_SMT")
        return {
            "status": "FALLBACK_YF_M15",
            "bar_time": str(closed_idx[-1]),
            "smt_signal": sig,
            "bonus_score": 12 if sig != "ALIGNED_NO_SMT" else 0,
        }
    except Exception as exc:
        return {"status": f"ERR:{exc}", "smt_signal": "NONE", "bonus_score": 0}


def compute_m1_micro_check() -> Dict[str, Any]:
    """Telemetri mikro M1 real-time dari Hyperliquid xyz:GOLD (murni candle closed)."""
    try:
        bars = _hl_fetch_closed_candles("xyz:GOLD", "1m", lookback_minutes=60)
        if len(bars) < 20:
            return {"status": "NO_DATA", "valid_close": False, "close_dir": "NONE", "ocl_pattern": "NONE"}
        last = bars[-1]
        opens = [b["o"] for b in bars[-10:]]
        highs = [b["h"] for b in bars[-10:]]
        lows = [b["l"] for b in bars[-10:]]
        closes = [b["c"] for b in bars[-10:]]
        last_body = abs(last["c"] - last["o"])
        last_rng = max(last["h"] - last["l"], 1e-6)
        body_ratio = round(last_body / last_rng, 2)
        close_dir = "BULLISH" if last["c"] > last["o"] else ("BEARISH" if last["c"] < last["o"] else "DOJI")
        valid_close = (last["h"] > last["l"]) and (body_ratio >= 0.60) and (close_dir in ("BULLISH", "BEARISH"))
        ocl = _detect_ocl_pattern(opens, highs, lows, closes)

        prev_vols = [b["v"] for b in bars[-21:-1]]
        avg_vol = (sum(prev_vols) / len(prev_vols)) if prev_vols else 0.0
        vol_ratio = round(last["v"] / avg_vol, 2) if avg_vol > 0.0 else 0.0
        age_sec = round(time.time() - (int(last["T"]) / 1000.0), 1)
        return {
            "status": "OK_HL_XYZ_M1",
            "bar_time": _fmt_ts_wib(int(last["T"])),
            "bar_age_sec": age_sec,
            "close": round(last["c"], 2),
            "close_dir": close_dir,
            "body_ratio": body_ratio,
            "valid_close": valid_close,
            "ocl_pattern": ocl,
            "vol_ratio_20": vol_ratio,
        }
    except Exception as exc:
        return {"status": f"ERR:{exc}", "valid_close": False, "close_dir": "NONE", "ocl_pattern": "NONE"}


def compute_cvd_and_valid_close() -> Dict[str, Any]:
    """
    Suite M5 pada candle SUDAH CLOSE:
    - Utama: Hyperliquid xyz:GOLD 5m real-time (volume riil HyperCore)
    - Cadangan: yfinance GC=F jika Hyperliquid gagal (ditandai jelas FALLBACK_YF_M5)
    """
    source = "HYPERLIQUID_XYZ_GOLD"
    bars_5m: List[Dict[str, float]] = []
    bar_ts = ""
    bar_age_sec: float | None = None
    try:
        bars_5m = _hl_fetch_closed_candles("xyz:GOLD", "5m", lookback_minutes=2500)
        if len(bars_5m) >= 25:
            last_close_ms = int(bars_5m[-1]["T"])
            bar_ts = _fmt_ts_wib(last_close_ms)
            bar_age_sec = round(time.time() - (last_close_ms / 1000.0), 1)
    except Exception:
        bars_5m = []

    if len(bars_5m) < 25:
        source = "FALLBACK_YF_GCF"
        try:
            import yfinance as yf

            df = _clean_ohlcv(yf.download("GC=F", period="5d", interval="5m", progress=False))
            if df is None or len(df) < 30:
                return {
                    "status": "NO_DATA",
                    "source": "NONE",
                    "bar_age_sec": None,
                    "data_stale": True,
                    "cvd_div": "NONE",
                    "valid_close": False,
                    "close_dir": "NONE",
                    "ocl_pattern": "NONE",
                    "ema_stack": {"status": "NO_DATA"},
                    "vpvr_proxy": {"status": "NO_DATA"},
                    "m1_micro": {"status": "NO_DATA"},
                    "bonus_score": 0,
                }
            df_c = df.iloc[:-1]
            oo = _col_to_floats(df_c, "Open")
            hh = _col_to_floats(df_c, "High")
            ll = _col_to_floats(df_c, "Low")
            cc = _col_to_floats(df_c, "Close")
            vv = _col_to_floats(df_c, "Volume") if "Volume" in df_c.columns else [1.0] * len(df_c)
            bars_5m = [{"t": 0, "T": 0, "o": o, "h": h, "l": l, "c": c, "v": v} for o, h, l, c, v in zip(oo, hh, ll, cc, vv)]
            bar_ts = str(df_c.index[-1])
            try:
                bar_age_sec = round(time.time() - df_c.index[-1].timestamp() - 300.0, 1)
            except Exception:
                bar_age_sec = None
        except Exception as exc:
            return {
                "status": f"ERR:{exc}",
                "source": "NONE",
                "bar_age_sec": None,
                "data_stale": True,
                "cvd_div": "NONE",
                "valid_close": False,
                "close_dir": "NONE",
                "ocl_pattern": "NONE",
                "ema_stack": {"status": "ERR"},
                "vpvr_proxy": {"status": "ERR"},
                "m1_micro": {"status": "ERR"},
                "bonus_score": 0,
            }

    all_closes = [b["c"] for b in bars_5m]
    all_highs = [b["h"] for b in bars_5m]
    all_lows = [b["l"] for b in bars_5m]
    all_vols = [b["v"] for b in bars_5m]

    cur_close = all_closes[-1]
    ema21 = _ema_last(all_closes, 21)
    ema50 = _ema_last(all_closes, 50)
    has_ema200 = len(all_closes) >= 200
    ema200 = _ema_last(all_closes, 200) if has_ema200 else 0.0
    if has_ema200 and cur_close > ema21 > ema50 > ema200:
        ema_bias = "BULL_STACK"
    elif has_ema200 and cur_close < ema21 < ema50 < ema200:
        ema_bias = "BEAR_STACK"
    else:
        ema_bias = "MIXED_OR_PARTIAL"
    ema_stack = {
        "status": f"OK_CLOSED_M5_{source}" if has_ema200 else "PARTIAL_LT_200_BARS",
        "bars_used": len(all_closes),
        "close": round(cur_close, 2),
        "ema21": ema21,
        "ema50": ema50,
        "ema200": ema200 if has_ema200 else None,
        "bias": ema_bias,
    }

    vp_win = min(len(bars_5m), 288)
    vp_lbl = "OK_HL_5M_VPVR" if source == "HYPERLIQUID_XYZ_GOLD" else "FALLBACK_YF_5M_VPVR"
    vpvr = _compute_vpvr_proxy(all_highs[-vp_win:], all_lows[-vp_win:], all_vols[-vp_win:], cur_close, bins=40, status_label=vp_lbl)

    tail = bars_5m[-14:]
    opens = [b["o"] for b in tail]
    highs = [b["h"] for b in tail]
    lows = [b["l"] for b in tail]
    closes = [b["c"] for b in tail]
    vols = [b["v"] for b in tail]
    use_unit_vol = sum(vols) <= 0.0

    cvd: List[float] = []
    running = 0.0
    for o, h, l, c, v in zip(opens, highs, lows, closes, vols):
        rng = max(h - l, 1e-6)
        w = 1.0 if use_unit_vol else max(0.0, float(v))
        running += ((c - o) / rng) * w
        cvd.append(running)

    bull_div = (lows[-1] <= min(lows[:-1])) and (cvd[-1] > min(cvd[:-1]))
    bear_div = (highs[-1] >= max(highs[:-1])) and (cvd[-1] < max(cvd[:-1]))
    div_label = "BULLISH_CVD_DIV" if bull_div else ("BEARISH_CVD_DIV" if bear_div else "NEUTRAL")

    o_l, h_l, l_l, c_l = opens[-1], highs[-1], lows[-1], closes[-1]
    last_body = abs(c_l - o_l)
    last_rng = max(h_l - l_l, 1e-6)
    body_ratio = round(last_body / last_rng, 2)
    close_dir = "BULLISH" if c_l > o_l else ("BEARISH" if c_l < o_l else "DOJI")
    valid_close = (h_l > l_l) and (body_ratio >= 0.60) and (close_dir in ("BULLISH", "BEARISH"))
    ocl_pattern = _detect_ocl_pattern(opens, highs, lows, closes)

    m1_micro = compute_m1_micro_check() if source == "HYPERLIQUID_XYZ_GOLD" else {"status": "SKIPPED_NON_HL"}
    data_stale = (bar_age_sec is not None) and (bar_age_sec > MAX_M5_BAR_AGE_SEC)

    bonus = (
        (10 if div_label != "NEUTRAL" else 0)
        + (5 if valid_close else 0)
        + (6 if ocl_pattern != "NONE" else 0)
        + (5 if ema_bias in ("BULL_STACK", "BEAR_STACK") else 0)
        + (4 if vpvr.get("location") in ("AT_VAH", "AT_VAL", "ABOVE_VAH", "BELOW_VAL") else 0)
        + (3 if m1_micro.get("ocl_pattern") not in (None, "NONE") else 0)
    )
    return {
        "status": "OK_HL_XYZ_M5" if source == "HYPERLIQUID_XYZ_GOLD" else "FALLBACK_YF_M5",
        "source": source,
        "bar_time": bar_ts,
        "bar_age_sec": bar_age_sec,
        "data_stale": data_stale,
        "cvd_div": div_label,
        "valid_close": valid_close,
        "close_dir": close_dir,
        "body_ratio": body_ratio,
        "ocl_pattern": ocl_pattern,
        "ema_stack": ema_stack,
        "vpvr_proxy": vpvr,
        "m1_micro": m1_micro,
        "bonus_score": bonus,
    }


def check_fbs_spread_and_basis(
    spread_points: float | None = None,
    basis_usd: float | None = None,
    max_spread_pts: float = 25.0,
    max_basis_usd: float = 3.5,
    spread_source: str = "OANDA_TV_PROXY_NOT_FBS_LIVE",
) -> Dict[str, Any]:
    if spread_points is None or basis_usd is None:
        return {
            "passed": False,
            "data_available": False,
            "reason": "MISSING_LIVE_SPREAD_OR_BASIS",
            "spread_points": spread_points,
            "max_spread_pts": max_spread_pts,
            "basis_usd": basis_usd,
            "max_basis_usd": max_basis_usd,
            "spread_source": "MISSING",
        }
    sp_v = float(spread_points)
    bs_v = float(basis_usd)
    spread_ok = 0.0 < sp_v <= float(max_spread_pts)
    basis_ok = abs(bs_v) <= float(max_basis_usd)
    reasons: List[str] = []
    if not spread_ok:
        reasons.append(f"SPREAD_{sp_v}_OUT_OF_RANGE(0,{max_spread_pts}]")
    if not basis_ok:
        reasons.append(f"BASIS_{bs_v}_EXCEEDS_{max_basis_usd}")
    return {
        "passed": bool(spread_ok and basis_ok),
        "data_available": True,
        "reason": "OK" if (spread_ok and basis_ok) else ";".join(reasons),
        "spread_points": sp_v,
        "max_spread_pts": max_spread_pts,
        "basis_usd": bs_v,
        "max_basis_usd": max_basis_usd,
        "spread_source": spread_source,
    }


def evaluate_antimanip_combo(
    symbol: str = "XAUUSD",
    spread_points: float | None = None,
    basis_usd: float | None = None,
    direction: str = "",
) -> Dict[str, Any]:
    sym_u = (symbol or "").upper()
    dir_u = (direction or "").upper().strip()
    is_gold = ("XAU" in sym_u) or ("GOLD" in sym_u)
    kz = check_killzone_wib()

    if not is_gold:
        return {
            "symbol": symbol,
            "direction": dir_u or "UNSPECIFIED",
            "gate_passed": True,
            "skipped": "NON_GOLD_SYMBOL",
            "killzone": kz,
            "spread_basis_guard": {"passed": True, "skipped": "NON_GOLD_SYMBOL"},
            "smt_divergence": {"smt_signal": "N/A", "bonus_score": 0},
            "cvd_valid_close": {"cvd_div": "N/A", "valid_close": True, "close_dir": "N/A", "bonus_score": 0},
            "m1_micro": {"status": "N/A"},
            "ema_21_50_200": {"status": "N/A"},
            "vpvr_proxy": {"status": "N/A"},
            "hl_orderflow_l2": {"status": "N/A"},
            "ocl_pattern": "N/A",
            "block_reasons": [],
            "combo_bonus_score": 0,
        }

    import os

    guard = check_fbs_spread_and_basis(spread_points=spread_points, basis_usd=basis_usd)
    smt = detect_smt_divergence_xau_xag()
    m5 = compute_cvd_and_valid_close()

    hl_of: Dict[str, Any] = {"combined_signal": "DATA_UNAVAILABLE", "bonus_score": 0}
    try:
        from hl_orderflow_l2 import get_hl_orderflow_bundle

        hl_of = get_hl_orderflow_bundle(coin="xyz:GOLD")
        if not isinstance(hl_of, dict):
            hl_of = {"combined_signal": "DATA_UNAVAILABLE"}
    except Exception as _hl_exc:
        hl_of = {"combined_signal": "DATA_UNAVAILABLE", "error": str(_hl_exc)[:160]}

    l2 = hl_of.get("l2_orderbook") if isinstance(hl_of.get("l2_orderbook"), dict) else {}
    tr = hl_of.get("recent_trades") if isinstance(hl_of.get("recent_trades"), dict) else {}
    l2_ok = l2.get("status") == "OK_HL_L2_BOOK"
    tr_ok = tr.get("status") == "OK_HL_RECENT_TRADES"

    bs_num = float(basis_usd) if basis_usd is not None else None
    cal_bid_wall = None
    cal_ask_wall = None
    if l2_ok and bs_num is not None:
        bw = l2.get("largest_bid_wall") or {}
        aw = l2.get("largest_ask_wall") or {}
        if bw.get("px"):
            cal_bid_wall = round(float(bw["px"]) + bs_num, 2)
        if aw.get("px"):
            cal_ask_wall = round(float(aw["px"]) + bs_num, 2)

    wb = str(l2.get("wall_bias") or "NEUTRAL")
    imb20 = float(l2.get("ob_imbalance_pct_20") or 0.0)
    last10 = tr.get("last10_snapshot") if isinstance(tr.get("last10_snapshot"), dict) else {}
    rtape = tr.get("rolling_tape") if isinstance(tr.get("rolling_tape"), dict) else {}
    last10_usd = float(last10.get("buy_usd") or 0.0) + float(last10.get("sell_usd") or 0.0)
    rtape_usd = float(rtape.get("buy_usd") or 0.0) + float(rtape.get("sell_usd") or 0.0)
    rtape_cnt = int(rtape.get("count") or 0)
    tb = str(last10.get("bias") or "BALANCED")
    rb = str(rtape.get("bias") or "BALANCED")

    l2_bonus = 0
    wall_conflict = False
    if l2_ok:
        if dir_u in ("BUY", "LONG"):
            if wb == "BID_SUPPORT_DOMINANT":
                l2_bonus += 6
            elif wb == "ASK_RESISTANCE_DOMINANT":
                wall_conflict = True
        elif dir_u in ("SELL", "SHORT"):
            if wb == "ASK_RESISTANCE_DOMINANT":
                l2_bonus += 6
            elif wb == "BID_SUPPORT_DOMINANT":
                wall_conflict = True
        elif wb in ("BID_SUPPORT_DOMINANT", "ASK_RESISTANCE_DOMINANT"):
            l2_bonus += 3

    tape_low_sample = bool((not tr_ok) or last10_usd < 2000.0)
    if tr_ok and not tape_low_sample:
        if (dir_u in ("BUY", "LONG") and tb == "TAKER_BUY") or (dir_u in ("SELL", "SHORT") and tb == "TAKER_SELL"):
            l2_bonus += 4
        elif not dir_u and tb in ("TAKER_BUY", "TAKER_SELL"):
            l2_bonus += 2
    if tr_ok and rtape_cnt >= 30 and rtape_usd >= 5000.0:
        if (dir_u in ("BUY", "LONG") and rb == "TAKER_BUY") or (dir_u in ("SELL", "SHORT") and rb == "TAKER_SELL"):
            l2_bonus += 2

    hl_of["calibrated_fbs_walls"] = {
        "basis_usd_used": bs_num,
        "bid_wall_fbs": cal_bid_wall,
        "ask_wall_fbs": cal_ask_wall,
    }
    hl_of["wall_conflict_with_direction"] = wall_conflict
    hl_of["tape_low_sample"] = tape_low_sample
    hl_of["tape_last10_notional_usd"] = round(last10_usd, 2)
    hl_of["bonus_score"] = l2_bonus

    close_dir = str(m5.get("close_dir") or "NONE").upper()
    if dir_u in ("BUY", "LONG"):
        dir_aligned = close_dir == "BULLISH"
    elif dir_u in ("SELL", "SHORT"):
        dir_aligned = close_dir == "BEARISH"
    else:
        dir_aligned = True

    block_reasons: List[str] = []
    if not kz["allowed"]:
        block_reasons.append(f"OFF_KILLZONE({kz['time_wib']})")
    if not guard["passed"]:
        block_reasons.append(str(guard.get("reason") or "SPREAD_BASIS_BLOCKED"))
    if m5.get("data_stale"):
        block_reasons.append(f"STALE_M5_DATA(age={m5.get('bar_age_sec')}s)")
    if not m5.get("valid_close", False):
        block_reasons.append(f"INVALID_M5_CLOSE(body_ratio={m5.get('body_ratio', 0)})")
    elif not dir_aligned:
        block_reasons.append(f"M5_CLOSE_DIR_MISMATCH({close_dir}_vs_{dir_u})")

    _l2_hard_block = str(os.getenv("ANTIMANIP_L2_HARD_BLOCK", "false")).strip().lower() in ("1", "true", "yes", "on")
    if _l2_hard_block and l2_ok:
        if dir_u in ("BUY", "LONG") and imb20 <= -35.0:
            block_reasons.append(f"OPPOSING_L2_ASK_WALL(imb20={imb20}%)")
        elif dir_u in ("SELL", "SHORT") and imb20 >= 35.0:
            block_reasons.append(f"OPPOSING_L2_BID_WALL(imb20={imb20}%)")

    total_bonus = int(smt.get("bonus_score", 0)) + int(m5.get("bonus_score", 0)) + int(l2_bonus)
    gate_passed = len(block_reasons) == 0

    return {
        "symbol": symbol,
        "direction": dir_u or "UNSPECIFIED",
        "gate_passed": gate_passed,
        "block_reasons": block_reasons,
        "killzone": kz,
        "spread_basis_guard": guard,
        "smt_divergence": smt,
        "cvd_valid_close": m5,
        "m1_micro": m5.get("m1_micro", {}),
        "ema_21_50_200": m5.get("ema_stack", {}),
        "vpvr_proxy": m5.get("vpvr_proxy", {}),
        "hl_orderflow_l2": hl_of,
        "ocl_pattern": m5.get("ocl_pattern", "NONE"),
        "combo_bonus_score": total_bonus,
    }
