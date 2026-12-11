#!/usr/bin/env python3
"""
DIY Anti-Manipulation Sniper Gate (4-Lapis):
1. Killzone Liquidity Filter (London 14:00-17:00 WIB & NY 19:30-23:00 WIB)
2. SMT Divergence Detector (XAUUSD vs XAGUSD / SI=F)
3. Rolling CVD Divergence & Absorption Proxy
4. FBS Spread & GOLD.xyz Basis Guard
"""
from __future__ import annotations
from datetime import datetime, timezone, timedelta
from typing import Any, Dict

WIB = timezone(timedelta(hours=7))


def check_killzone_wib(now_wib: datetime | None = None) -> Dict[str, Any]:
    dt = now_wib or datetime.now(WIB)
    hhmm = dt.hour * 60 + dt.minute
    in_london = (14 * 60) <= hhmm <= (17 * 60)
    in_ny = (19 * 60 + 30) <= hhmm <= (23 * 60)
    session = "LONDON_KILLZONE" if in_london else ("NY_OVERLAP_KILLZONE" if in_ny else "OFF_KILLZONE")
    return {
        "allowed": in_london or in_ny,
        "session": session,
        "time_wib": dt.strftime("%H:%M WIB"),
    }


def detect_smt_divergence_xau_xag() -> Dict[str, Any]:
    try:
        import yfinance as yf
        xau = yf.download("GC=F", period="2d", interval="15m", progress=False)
        xag = yf.download("SI=F", period="2d", interval="15m", progress=False)
        if xau is None or xag is None or len(xau) < 20 or len(xag) < 20:
            return {"status": "NO_DATA", "smt_signal": "NONE", "bonus_score": 0}

        xau_lows = xau["Low"].squeeze().tail(16).tolist()
        xag_lows = xag["Low"].squeeze().tail(16).tolist()
        xau_highs = xau["High"].squeeze().tail(16).tolist()
        xag_highs = xag["High"].squeeze().tail(16).tolist()

        xau_ll = xau_lows[-1] < min(xau_lows[:-2])
        xag_hl = xag_lows[-1] > min(xag_lows[:-2])

        xau_hh = xau_highs[-1] > max(xau_highs[:-2])
        xag_lh = xag_highs[-1] < max(xag_highs[:-2])

        if xau_ll and xag_hl:
            return {"status": "OK", "smt_signal": "BULLISH_SMT_SWEEP", "bonus_score": 12}
        if xau_hh and xag_lh:
            return {"status": "OK", "smt_signal": "BEARISH_SMT_SWEEP", "bonus_score": 12}
        return {"status": "OK", "smt_signal": "ALIGNED_NO_SMT", "bonus_score": 0}
    except Exception as exc:
        return {"status": f"ERR:{exc}", "smt_signal": "NONE", "bonus_score": 0}


def compute_cvd_and_valid_close() -> Dict[str, Any]:
    try:
        import yfinance as yf
        df = yf.download("GC=F", period="1d", interval="5m", progress=False)
        if df is None or len(df) < 15:
            return {"status": "NO_DATA", "cvd_div": "NONE", "valid_close": False, "bonus_score": 0}

        opens = df["Open"].squeeze().tail(12).tolist()
        highs = df["High"].squeeze().tail(12).tolist()
        lows = df["Low"].squeeze().tail(12).tolist()
        closes = df["Close"].squeeze().tail(12).tolist()
        vols = df["Volume"].squeeze().tail(12).tolist()

        cvd = []
        running = 0.0
        for o, h, l, c, v in zip(opens, highs, lows, closes, vols):
            rng = max(h - l, 1e-6)
            delta = ((c - o) / rng) * float(v or 0.0)
            running += delta
            cvd.append(running)

        bull_div = (lows[-2] <= min(lows[:-2])) and (cvd[-2] > min(cvd[:-2]))
        bear_div = (highs[-2] >= max(highs[:-2])) and (cvd[-2] < max(cvd[:-2]))

        last_body = abs(closes[-1] - opens[-1])
        last_rng = max(highs[-1] - lows[-1], 1e-6)
        valid_close = (last_body / last_rng) >= 0.60

        div_label = "BULLISH_CVD_DIV" if bull_div else ("BEARISH_CVD_DIV" if bear_div else "NEUTRAL")
        bonus = (10 if div_label != "NEUTRAL" else 0) + (5 if valid_close else 0)
        return {
            "status": "OK",
            "cvd_div": div_label,
            "valid_close": valid_close,
            "body_ratio": round(last_body / last_rng, 2),
            "bonus_score": bonus,
        }
    except Exception as exc:
        return {"status": f"ERR:{exc}", "cvd_div": "NONE", "valid_close": False, "bonus_score": 0}


def check_fbs_spread_and_basis(spread_points: float = 18.0, basis_usd: float = 0.8, max_spread_pts: float = 25.0) -> Dict[str, Any]:
    spread_ok = spread_points <= max_spread_pts
    basis_ok = abs(basis_usd) <= 3.5
    return {
        "passed": spread_ok and basis_ok,
        "spread_points": spread_points,
        "max_spread_pts": max_spread_pts,
        "basis_usd": basis_usd,
    }


def evaluate_antimanip_combo(symbol: str = "XAUUSD", spread_points: float = 18.0, basis_usd: float = 0.8) -> Dict[str, Any]:
    kz = check_killzone_wib()
    guard = check_fbs_spread_and_basis(spread_points=spread_points, basis_usd=basis_usd)
    smt = detect_smt_divergence_xau_xag() if "XAU" in symbol.upper() else {"smt_signal": "N/A", "bonus_score": 0}
    cvd = compute_cvd_and_valid_close() if "XAU" in symbol.upper() else {"cvd_div": "N/A", "valid_close": True, "bonus_score": 0}

    total_bonus = int(smt.get("bonus_score", 0)) + int(cvd.get("bonus_score", 0))
    gate_passed = bool(kz["allowed"] and guard["passed"] and cvd.get("valid_close", False))

    return {
        "symbol": symbol,
        "gate_passed": gate_passed,
        "killzone": kz,
        "spread_basis_guard": guard,
        "smt_divergence": smt,
        "cvd_valid_close": cvd,
        "combo_bonus_score": total_bonus,
    }
