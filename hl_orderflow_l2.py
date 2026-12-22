#!/usr/bin/env python3
"""
Hyperliquid HIP-3 Real-Time Orderflow Module (xyz:GOLD / xyz:SILVER):
- l2Book (20 level Bid/Ask): spread riil, imbalance Top-5 & 20-level, liquidity walls.
- recentTrades (10 print terakhir, taker side B=Buy / A=Sell):
  dipisahkan transparan antara last10_snapshot dan rolling_tape (dedup by tid).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List

import requests

HL_INFO_URL = "https://api.hyperliquid.xyz/info"


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        fv = float(val)
        return fv if fv == fv else default
    except Exception:
        return default


def _tape_path(coin: str) -> Path:
    safe = "".join(ch if ch.isalnum() else "_" for ch in coin.lower())
    return Path(f"/tmp/hl_{safe}_tape.json")


def _load_tape(path: Path) -> List[Dict[str, Any]]:
    try:
        if not path.exists():
            return []
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, list) else []
    except Exception:
        return []


def _save_tape(path: Path, trades: List[Dict[str, Any]]) -> None:
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(json.dumps(trades), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass


def fetch_l2_orderbook(coin: str = "xyz:GOLD", timeout: int = 8) -> Dict[str, Any]:
    try:
        r = requests.post(
            HL_INFO_URL,
            json={"type": "l2Book", "coin": coin},
            timeout=timeout,
        )
        if r.status_code != 200:
            return {"status": f"HTTP_{r.status_code}", "coin": coin}
        data = r.json() if r.content else {}
        levels = data.get("levels") if isinstance(data, dict) else None
        if not (isinstance(levels, list) and len(levels) >= 2):
            return {"status": "EMPTY_BOOK", "coin": coin}

        def _parse_side(rows: Any) -> List[Dict[str, Any]]:
            out: List[Dict[str, Any]] = []
            for row in (rows or []):
                if not isinstance(row, dict):
                    continue
                px = _safe_float(row.get("px"))
                sz = _safe_float(row.get("sz"))
                if px > 0.0 and sz > 0.0:
                    out.append({"px": px, "sz": sz, "n": int(row.get("n") or 0)})
            return out

        bids = _parse_side(levels[0])
        asks = _parse_side(levels[1])
        if not bids or not asks:
            return {"status": "EMPTY_SIDE", "coin": coin}

        best_bid = bids[0]["px"]
        best_ask = asks[0]["px"]
        mid = (best_bid + best_ask) / 2.0
        hl_spread_usd = max(0.0, best_ask - best_bid)

        def _imbalance(b_rows: List[Dict[str, Any]], a_rows: List[Dict[str, Any]]) -> tuple[float, float, float]:
            b_ntl = sum(x["px"] * x["sz"] for x in b_rows)
            a_ntl = sum(x["px"] * x["sz"] for x in a_rows)
            denom = b_ntl + a_ntl
            pct = round(((b_ntl - a_ntl) / denom) * 100.0, 2) if denom > 0 else 0.0
            return round(b_ntl, 2), round(a_ntl, 2), pct

        bid_ntl_20, ask_ntl_20, imb_20 = _imbalance(bids, asks)
        bid_ntl_5, ask_ntl_5, imb_5 = _imbalance(bids[:5], asks[:5])

        top_bid_wall = max(bids, key=lambda x: x["sz"])
        top_ask_wall = max(asks, key=lambda x: x["sz"])

        book_ts_ms = int(data.get("time") or 0)
        age_sec = round(max(0.0, time.time() - (book_ts_ms / 1000.0)), 1) if book_ts_ms > 0 else None

        if imb_20 >= 15.0:
            wall_bias = "BID_SUPPORT_DOMINANT"
        elif imb_20 <= -15.0:
            wall_bias = "ASK_RESISTANCE_DOMINANT"
        else:
            wall_bias = "BALANCED"

        return {
            "status": "OK_HL_L2_BOOK",
            "coin": coin,
            "book_age_sec": age_sec,
            "mid_price": round(mid, 3),
            "best_bid": round(best_bid, 3),
            "best_ask": round(best_ask, 3),
            "hl_spread_usd": round(hl_spread_usd, 3),
            "bid_notional_20_usd": bid_ntl_20,
            "ask_notional_20_usd": ask_ntl_20,
            "ob_imbalance_pct_20": imb_20,
            "bid_notional_5_usd": bid_ntl_5,
            "ask_notional_5_usd": ask_ntl_5,
            "ob_imbalance_pct_top5": imb_5,
            "largest_bid_wall": {
                "px": top_bid_wall["px"],
                "sz": round(top_bid_wall["sz"], 4),
                "notional_usd": round(top_bid_wall["px"] * top_bid_wall["sz"], 2),
                "orders": top_bid_wall["n"],
                "dist_usd": round(max(0.0, mid - top_bid_wall["px"]), 2),
            },
            "largest_ask_wall": {
                "px": top_ask_wall["px"],
                "sz": round(top_ask_wall["sz"], 4),
                "notional_usd": round(top_ask_wall["px"] * top_ask_wall["sz"], 2),
                "orders": top_ask_wall["n"],
                "dist_usd": round(max(0.0, top_ask_wall["px"] - mid), 2),
            },
            "wall_bias": wall_bias,
        }
    except Exception as exc:
        return {"status": f"ERR:{exc}", "coin": coin}


def _summarize_trades(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    buy_sz = sum(t["sz"] for t in trades if t["side"] == "B")
    sell_sz = sum(t["sz"] for t in trades if t["side"] == "A")
    buy_usd = sum(t["px"] * t["sz"] for t in trades if t["side"] == "B")
    sell_usd = sum(t["px"] * t["sz"] for t in trades if t["side"] == "A")
    net_delta_usd = buy_usd - sell_usd
    total_usd = buy_usd + sell_usd
    delta_pct = round((net_delta_usd / total_usd) * 100.0, 2) if total_usd > 0 else 0.0
    if delta_pct >= 20.0:
        bias = "TAKER_BUY"
    elif delta_pct <= -20.0:
        bias = "TAKER_SELL"
    else:
        bias = "BALANCED"
    return {
        "count": len(trades),
        "buy_sz": round(buy_sz, 4),
        "sell_sz": round(sell_sz, 4),
        "buy_usd": round(buy_usd, 2),
        "sell_usd": round(sell_usd, 2),
        "net_delta_usd": round(net_delta_usd, 2),
        "delta_pct": delta_pct,
        "bias": bias,
    }


def fetch_recent_trades_snapshot(
    coin: str = "xyz:GOLD",
    window_sec: int = 1800,
    max_keep: int = 300,
    timeout: int = 8,
) -> Dict[str, Any]:
    try:
        r = requests.post(
            HL_INFO_URL,
            json={"type": "recentTrades", "coin": coin},
            timeout=timeout,
        )
        if r.status_code != 200:
            return {"status": f"HTTP_{r.status_code}", "coin": coin}
        raw = r.json() if r.content else []
        if not isinstance(raw, list) or not raw:
            return {"status": "EMPTY_TRADES", "coin": coin}

        latest_norm: List[Dict[str, Any]] = []
        for row in raw:
            if not isinstance(row, dict):
                continue
            side = str(row.get("side") or "").upper()
            px = _safe_float(row.get("px"))
            sz = _safe_float(row.get("sz"))
            ts_ms = int(row.get("time") or 0)
            tid = str(row.get("tid") or "")
            if side in ("B", "A") and px > 0.0 and sz > 0.0 and ts_ms > 0:
                latest_norm.append({"tid": tid, "side": side, "px": px, "sz": sz, "time": ts_ms})

        if not latest_norm:
            return {"status": "NO_VALID_TRADES", "coin": coin}

        latest_norm.sort(key=lambda x: x["time"])
        now_ms = int(time.time() * 1000)
        cutoff_ms = now_ms - int(window_sec * 1000)

        tpath = _tape_path(coin)
        existing = _load_tape(tpath)
        by_key: Dict[str, Dict[str, Any]] = {}
        for item in existing + latest_norm:
            if not isinstance(item, dict):
                continue
            ts_item = int(item.get("time") or 0)
            if ts_item < cutoff_ms:
                continue
            key = str(item.get("tid") or f"{ts_item}:{item.get('px')}:{item.get('sz')}:{item.get('side')}")
            by_key[key] = item

        merged = sorted(by_key.values(), key=lambda x: int(x.get("time") or 0))[-max_keep:]
        _save_tape(tpath, merged)

        newest_ms = latest_norm[-1]["time"]
        oldest_merged_ms = merged[0]["time"] if merged else newest_ms
        newest_merged_ms = merged[-1]["time"] if merged else newest_ms

        return {
            "status": "OK_HL_RECENT_TRADES",
            "coin": coin,
            "latest_trade_age_sec": round(max(0.0, (now_ms - newest_ms) / 1000.0), 1),
            "last10_snapshot": _summarize_trades(latest_norm),
            "rolling_tape": {
                **_summarize_trades(merged),
                "span_sec": round(max(0.0, (newest_merged_ms - oldest_merged_ms) / 1000.0), 1),
            },
            "note": "API recentTrades mengembalikan maks 10 transaksi terakhir; rolling_tape bertambah seiring polling.",
        }
    except Exception as exc:
        return {"status": f"ERR:{exc}", "coin": coin}


def get_hl_orderflow_bundle(coin: str = "xyz:GOLD") -> Dict[str, Any]:
    l2 = fetch_l2_orderbook(coin=coin)
    tr = fetch_recent_trades_snapshot(coin=coin)

    l2_ok = l2.get("status") == "OK_HL_L2_BOOK"
    tr_ok = tr.get("status") == "OK_HL_RECENT_TRADES"

    if not l2_ok and not tr_ok:
        sig = "DATA_UNAVAILABLE"
    elif l2_ok and tr_ok:
        wb = l2.get("wall_bias")
        tb = (tr.get("last10_snapshot") or {}).get("bias")
        if wb == "BID_SUPPORT_DOMINANT" and tb == "TAKER_BUY":
            sig = "BULLISH_ORDERFLOW_CONFLUENCE"
        elif wb == "ASK_RESISTANCE_DOMINANT" and tb == "TAKER_SELL":
            sig = "BEARISH_ORDERFLOW_CONFLUENCE"
        elif wb == "BID_SUPPORT_DOMINANT" and tb == "TAKER_SELL":
            sig = "ABSORPTION_WATCH_BID_WALL"
        elif wb == "ASK_RESISTANCE_DOMINANT" and tb == "TAKER_BUY":
            sig = "ABSORPTION_WATCH_ASK_WALL"
        else:
            sig = "NEUTRAL_MIXED"
    else:
        sig = "PARTIAL_DATA"

    return {
        "coin": coin,
        "combined_signal": sig,
        "l2_orderbook": l2,
        "recent_trades": tr,
    }
