import math
import os
import threading
import time
import requests
from typing import Dict, Any, Optional

_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_CACHE_LOCK = threading.Lock()


def _to_finite_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        fv = float(val)
        return fv if math.isfinite(fv) else None
    except (TypeError, ValueError):
        return None


def fetch_oanda_xauusd_tv() -> Dict[str, Any]:
    """
    Menarik data real-time OANDA:XAUUSD & OANDA:XAGUSD langsung dari feed TradingView
    (https://www.tradingview.com/chart/?symbol=OANDA%3AXAUUSD) yang selaras dengan harga broker FBS.
    """
    tv_url = "https://scanner.tradingview.com/cfd/scan"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Origin": "https://www.tradingview.com",
        "Referer": "https://www.tradingview.com/chart/?symbol=OANDA%3AXAUUSD",
        "Content-Type": "application/json",
    }
    payload = {
        "symbols": {
            "tickers": ["OANDA:XAUUSD", "OANDA:XAGUSD"],
            "query": {"types": []},
        },
        "columns": [
            "close",
            "bid",
            "ask",
            "open",
            "high",
            "low",
            "volume",
            "change",
            "RSI",
            "ADX",
            "EMA20",
            "EMA50",
            "EMA200",
            "close|5",
            "close|15",
            "close|60",
            "close|240",
            "Recommend.All",
        ],
    }
    try:
        r = requests.post(tv_url, json=payload, headers=headers, timeout=7)
        r.raise_for_status()
        rows = r.json().get("data", [])
        parsed = {}
        for row in rows:
            sym = row.get("s", "")
            d = row.get("d", [])
            if sym and len(d) >= 18:
                _c_raw = _to_finite_float(d[0])
                _c = _c_raw if (_c_raw is not None and _c_raw > 0.0) else 0.0
                _b_raw = _to_finite_float(d[1])
                _a_raw = _to_finite_float(d[2])
                _bid_live = (
                    _c > 0.0
                    and _b_raw is not None
                    and _b_raw > 0.0
                    and _b_raw <= _c
                    and (_c - _b_raw) <= 1.0
                )
                _ask_live = (
                    _c > 0.0
                    and _a_raw is not None
                    and _a_raw > 0.0
                    and _a_raw >= _c
                    and (_a_raw - _c) <= 1.0
                )
                _spread_live = bool(_bid_live and _ask_live and (_a_raw > _b_raw))
                _b = round(_b_raw, 3) if _spread_live else None
                _a = round(_a_raw, 3) if _spread_live else None
                _spread = round(_a_raw - _b_raw, 3) if _spread_live else None
                parsed[sym] = {
                    "close": _c,
                    "bid": _b,
                    "ask": _a,
                    "spread": _spread,
                    "spread_is_live": _spread_live,
                    "spread_source": "TRADINGVIEW_OANDA_BID_ASK" if _spread_live else "MISSING_OR_INVALID_BID_ASK",
                    "bid_ask_synthetic": False,
                    "open": float(d[3] or 0.0),
                    "high": float(d[4] or 0.0),
                    "low": float(d[5] or 0.0),
                    "volume": float(d[6] or 0.0),
                    "change_pct": round(float(d[7] or 0.0), 3),
                    "rsi_14": round(float(d[8] or 50.0), 2),
                    "adx_14": round(float(d[9] or 0.0), 2),
                    "ema20": round(float(d[10] or 0.0), 2),
                    "ema50": round(float(d[11] or 0.0), 2),
                    "ema200": round(float(d[12] or 0.0), 2),
                    "close_m5": round(float(d[13] or d[0] or 0.0), 2),
                    "close_m15": round(float(d[14] or d[0] or 0.0), 2),
                    "close_h1": round(float(d[15] or d[0] or 0.0), 2),
                    "close_h4": round(float(d[16] or d[0] or 0.0), 2),
                    "tv_rating": round(float(d[17] or 0.0), 3),
                }

        xau = parsed.get("OANDA:XAUUSD", {})
        xag = parsed.get("OANDA:XAGUSD", {})
        if xau.get("close", 0.0) > 0:
            smt_note = "NEUTRAL_SMT"
            if xag.get("close", 0.0) > 0:
                if xau["change_pct"] < 0 and xag["change_pct"] > 0:
                    smt_note = "BULLISH_SMT (XAU turun tapi XAG bertahan hijau)"
                elif xau["change_pct"] > 0 and xag["change_pct"] < 0:
                    smt_note = "BEARISH_SMT (XAU naik tapi XAG melemah)"
                else:
                    smt_note = "CORRELATED_NORMAL (XAU & XAG searah)"

            return {
                "source": "TradingView OANDA:XAUUSD (FBS Spot Sync)",
                "symbol": "OANDA:XAUUSD",
                "price": round(xau["close"], 3),
                "bid": xau["bid"],
                "ask": xau["ask"],
                "spread": xau["spread"],
                "spread_is_live": bool(xau["spread_is_live"]),
                "spread_source": xau["spread_source"],
                "bid_ask_synthetic": False,
                "open": round(xau["open"], 2),
                "high": round(xau["high"], 2),
                "low": round(xau["low"], 2),
                "volume": xau["volume"],
                "change_pct": xau["change_pct"],
                "rsi_14": xau["rsi_14"],
                "adx_14": xau["adx_14"],
                "ema20": xau["ema20"],
                "ema50": xau["ema50"],
                "ema200": xau["ema200"],
                "tv_rating": xau["tv_rating"],
                "xau_xag_smt": smt_note,
            }
    except Exception as e:
        pass

    # Fallback ke TwelveData XAU/USD jika endpoint TradingView sedang sibuk
    td_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
    if td_key:
        try:
            r_td = requests.get(
                "https://api.twelvedata.com/price",
                params={"symbol": "XAU/USD", "apikey": td_key},
                timeout=6,
            )
            px = float(r_td.json().get("price", 0.0))
            if px > 0:
                return {
                    "source": "TwelveData XAU/USD (Fallback OANDA Sync)",
                    "symbol": "OANDA:XAUUSD",
                    "price": round(px, 3),
                    "bid": None,
                    "ask": None,
                    "spread": None,
                    "spread_is_live": False,
                    "spread_source": "MISSING_TWELVEDATA_PRICE_ONLY",
                    "bid_ask_synthetic": False,
                }
        except Exception:
            pass

    return {
        "symbol": "OANDA:XAUUSD",
        "price": 0.0,
        "bid": None,
        "ask": None,
        "spread": None,
        "spread_is_live": False,
        "spread_source": "MISSING_OANDA_FEED",
        "bid_ask_synthetic": False,
        "error": "Feed OANDA:XAUUSD sementara tidak tersedia",
    }


def get_fused_oanda_tradexyz_gold(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Menggabungkan:
    1) Chart, struktur teknikal, & harga eksekusi FBS dari OANDA:XAUUSD
    2) Orderflow Footprint, L2 Liquidity Walls, OI, & Liquidation Heatmap dari GOLD-USD tradeXYZ
    3) Kalibrasi otomatis level likuiditas tradeXYZ ke skala harga OANDA:XAUUSD (FBS).
    """
    now = time.time()
    with _CACHE_LOCK:
        if not force_refresh and _CACHE["data"] and (now - _CACHE["ts"] < 20):
            return _CACHE["data"]

    oanda = fetch_oanda_xauusd_tv()
    txyz = {}
    try:
        from macro_calendar_liquidity_hub import MacroCalendarLiquidityHub
        txyz = MacroCalendarLiquidityHub().get_tradexyz_gold_orderflow_heatmap()
    except Exception as e:
        txyz = {"error": str(e)[:80]}

    raw_oanda_px = _to_finite_float(oanda.get("price"))
    raw_oanda_px = raw_oanda_px if (raw_oanda_px is not None and raw_oanda_px > 0.0) else 0.0
    oanda_is_live = raw_oanda_px > 0.0

    raw_txyz_mark = _to_finite_float(txyz.get("mark_price"))
    txyz_mark = raw_txyz_mark if (raw_txyz_mark is not None and raw_txyz_mark > 0.0) else 0.0
    txyz_is_live = txyz_mark > 0.0

    oanda_px = raw_oanda_px if oanda_is_live else (txyz_mark if txyz_is_live else 0.0)
    basis_is_live = bool(oanda_is_live and txyz_is_live)
    basis_spread = round(raw_oanda_px - txyz_mark, 2) if basis_is_live else None
    cal_offset = basis_spread if basis_spread is not None else 0.0

    # Kalibrasi Liquidity Walls & Liquidation Cluster tradeXYZ ke harga OANDA:XAUUSD (FBS)
    raw_bids = txyz.get("liquidity_heatmap_bid_walls", [])
    raw_asks = txyz.get("liquidity_heatmap_ask_walls", [])
    raw_liq = txyz.get("hyperliquid_liquidation_heatmap", {})

    cal_bid_walls = [
        {
            "oanda_fbs_price": round(float(b["price"]) + cal_offset, 2),
            "tradexyz_price": float(b["price"]),
            "liquidity_usd": b["liquidity_usd"],
        }
        for b in raw_bids[:3]
    ]
    cal_ask_walls = [
        {
            "oanda_fbs_price": round(float(a["price"]) + cal_offset, 2),
            "tradexyz_price": float(a["price"]),
            "liquidity_usd": a["liquidity_usd"],
        }
        for a in raw_asks[:3]
    ]

    cal_liq = {}
    for k, v in raw_liq.items():
        if isinstance(v, (int, float)) and v > 0:
            cal_liq[k] = round(float(v) + cal_offset, 2)

    of = txyz.get("orderflow_footprint", {})
    net_delta = float(of.get("net_orderflow_delta_usd", 0.0))
    ob_imb = float(of.get("orderbook_bid_ask_imbalance_pct", 0.0))
    ema20 = float(oanda.get("ema20") or oanda_px)
    ema50 = float(oanda.get("ema50") or oanda_px)
    ema200 = float(oanda.get("ema200") or 0.0)
    adx = float(oanda.get("adx_14") or 0.0)

    # Sintesis Bias Gabungan (Chart OANDA EMA20/50/200 + Orderflow tradeXYZ)
    bull_pts, bear_pts = 0, 0
    if ema200 > 0.0:
        if oanda_px > ema20 > ema50 > ema200:
            bull_pts += 2
        elif oanda_px < ema20 < ema50 < ema200:
            bear_pts += 2
        elif oanda_px > ema200:
            bull_pts += 1
        elif oanda_px < ema200:
            bear_pts += 1
    else:
        if oanda_px > ema20 > ema50:
            bull_pts += 2
        elif oanda_px < ema20 < ema50:
            bear_pts += 2
    if net_delta > 3000 or ob_imb > 12:
        bull_pts += 1
    elif net_delta < -3000 or ob_imb < -12:
        bear_pts += 1

    if adx < 15:
        fusion_regime = f"CHOPPY / RANGE (ADX {adx})"
    else:
        fusion_regime = f"TRENDING (ADX {adx})"

    if bull_pts > bear_pts:
        fusion_bias = "BULLISH CONFLUENCE (OANDA Chart + tradeXYZ Orderflow)"
    elif bear_pts > bull_pts:
        fusion_bias = "BEARISH CONFLUENCE (OANDA Chart + tradeXYZ Orderflow)"
    else:
        fusion_bias = "NEUTRAL / MIXED (Tunggu Sweep & Displacement di Zona Likuiditas)"

    # Kalkulasi Sniper Execution Plan (MT4/MT5 Pending-Order Safe + Min SL 2.20 pts)
    spread_buf = 0.20
    sl_buf = 0.85
    min_sl_pts = 2.20
    min_dist_from_live = 0.35
    is_bear = "BEARISH" in fusion_bias
    is_bull = "BULLISH" in fusion_bias

    sell_plan = {"status": "NO_ASK_WALL"}
    if cal_ask_walls and oanda_px > 0:
        valid_asks = [w["oanda_fbs_price"] for w in cal_ask_walls if (w["oanda_fbs_price"] - spread_buf) >= (oanda_px + min_dist_from_live)]
        ask_w_top = max(w["oanda_fbs_price"] for w in cal_ask_walls)
        if valid_asks:
            s_entry = round(min(valid_asks) - spread_buf, 2)
        else:
            s_entry = round(max(ask_w_top, oanda_px) + 0.50, 2)
        raw_s_sl = round(max(ask_w_top, s_entry) + sl_buf, 2)
        risk_pts = round(max(min_sl_pts, raw_s_sl - s_entry), 2)
        s_sl = round(s_entry + risk_pts, 2)
        sell_plan = {
            "priority": "UTAMA (SEARAH TREND)" if is_bear else "COUNTER-TREND (TUNGGU REJECTION M1)",
            "order_type": "SELL LIMIT",
            "entry_fbs": s_entry,
            "stop_loss_fbs": s_sl,
            "tp1_bep_fbs": round(s_entry - (risk_pts * 1.5), 2),
            "tp2_target_fbs": round(s_entry - (risk_pts * 3.0), 2),
            "risk_pts": risk_pts,
        }

    buy_plan = {"status": "NO_BID_WALL"}
    if cal_bid_walls and oanda_px > 0:
        valid_bids = [w["oanda_fbs_price"] for w in cal_bid_walls if (w["oanda_fbs_price"] + spread_buf) <= (oanda_px - min_dist_from_live)]
        bid_w_bot = min(w["oanda_fbs_price"] for w in cal_bid_walls)
        if valid_bids:
            b_entry = round(max(valid_bids) + spread_buf, 2)
        else:
            b_entry = round(min(bid_w_bot, oanda_px) - 0.50, 2)
        raw_b_sl = round(min(bid_w_bot, b_entry) - sl_buf, 2)
        risk_pts = round(max(min_sl_pts, b_entry - raw_b_sl), 2)
        b_sl = round(b_entry - risk_pts, 2)
        buy_plan = {
            "priority": "UTAMA (SEARAH TREND)" if is_bull else "COUNTER-TREND (WAJIB SWEEP + ABSORPTION M1)",
            "order_type": "BUY LIMIT",
            "entry_fbs": b_entry,
            "stop_loss_fbs": b_sl,
            "tp1_bep_fbs": round(b_entry + (risk_pts * 1.5), 2),
            "tp2_target_fbs": round(b_entry + (risk_pts * 3.0), 2),
            "risk_pts": risk_pts,
        }

    result = {
        "execution_broker_profile": "FBS (Synced 1:1 with TradingView OANDA:XAUUSD)",
        "sniper_execution_plan": {
            "sell_setup": sell_plan,
            "buy_setup": buy_plan,
        },
        "oanda_xauusd": oanda,
        "oanda_is_live": oanda_is_live,
        "tradexyz_gold": {
            "mark_price": txyz_mark,
            "is_live": txyz_is_live,
            "open_interest_usd": txyz.get("open_interest_usd", 0),
            "funding_hourly_pct": txyz.get("funding_rate_hourly_pct", 0),
            "orderflow": of,
        },
        "basis_oanda_minus_tradexyz": basis_spread,
        "basis_is_live": basis_is_live,
        "calibrated_fbs_oanda_levels": {
            "nearest_bid_support_walls": cal_bid_walls,
            "nearest_ask_resistance_walls": cal_ask_walls,
            "calibrated_liquidation_clusters": cal_liq,
        },
        "fusion_verdict": {
            "bias": fusion_bias,
            "regime": fusion_regime,
            "recommended_execution_reference": f"Gunakan harga OANDA:XAUUSD ({oanda_px}) untuk Limit/SL/TP di FBS",
        },
    }
    with _CACHE_LOCK:
        _CACHE["ts"] = time.time()
        _CACHE["data"] = result
    return result
