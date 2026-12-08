import os
import time
import datetime
from typing import Dict, Any, List
import pytz
import requests
from dotenv import load_dotenv

load_dotenv()

FRED_API_KEY = os.getenv("FRED_API_KEY", "").strip()
COINGLASS_API_KEY = os.getenv("COINGLASS_API_KEY", "").strip()
WIB = pytz.timezone("Asia/Jakarta")


class MacroCalendarLiquidityHub:
    """
    Integrasi 4 pilar intelijen institusional:
    1. CME FedWatch Implied Rate Probabilities
    2. US Macro Economic Indicators (Trading Economics style via FRED)
    3. Economic Calendar Actual/Forecast/Previous (Investing style)
    4. Liquidation Cluster & Orderbook Liquidity Heatmap (CoinGlass style)
    """

    FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
    FF_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

    def _fetch_fred_obs(self, series_id: str, limit: int = 2) -> List[Dict[str, Any]]:
        if not FRED_API_KEY:
            return []
        try:
            r = requests.get(
                self.FRED_OBS_URL,
                params={
                    "series_id": series_id,
                    "api_key": FRED_API_KEY,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": limit,
                },
                timeout=8,
            )
            r.raise_for_status()
            rows = []
            for item in r.json().get("observations", []):
                val = item.get("value", ".")
                if val != ".":
                    rows.append({"date": item.get("date"), "value": float(val)})
            return list(reversed(rows))
        except Exception:
            return []

    def get_cme_fedwatch_probabilities(self) -> Dict[str, Any]:
        """Menghitung probabilitas FedWatch FOMC dari kontrak ZQ=F & target rate FRED."""
        try:
            zq_resp = requests.get(
                "https://query1.finance.yahoo.com/v8/finance/chart/ZQ=F",
                params={"interval": "1d", "range": "5d"},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=8,
            )
            zq_resp.raise_for_status()
            closes = (
                zq_resp.json()
                .get("chart", {})
                .get("result", [{}])[0]
                .get("indicators", {})
                .get("quote", [{}])[0]
                .get("close", [])
            )
            valid_closes = [float(c) for c in closes if c is not None]
            if not valid_closes:
                return {"status": "ZQ_DATA_UNAVAILABLE"}

            zq_price = round(valid_closes[-1], 4)
            implied_rate = round(100.0 - zq_price, 4)

            low_obs = self._fetch_fred_obs("DFEDTARL", limit=1)
            high_obs = self._fetch_fred_obs("DFEDTARU", limit=1)
            curr_low = low_obs[-1]["value"] if low_obs else 3.75
            curr_high = high_obs[-1]["value"] if high_obs else 4.00
            curr_mid = (curr_low + curr_high) / 2.0

            diff_bps = round((implied_rate - curr_mid) * 100.0, 1)
            if diff_bps > 0:
                hike_25_prob = min(100.0, max(0.0, round((diff_bps / 25.0) * 100.0, 1)))
                hold_prob = round(100.0 - hike_25_prob, 1)
                cut_25_prob = 0.0
                dominant_outcome = f"HIKE +25bps ({hike_25_prob}%)" if hike_25_prob > hold_prob else f"HOLD ({hold_prob}%)"
            elif diff_bps < 0:
                cut_25_prob = min(100.0, max(0.0, round((abs(diff_bps) / 25.0) * 100.0, 1)))
                hold_prob = round(100.0 - cut_25_prob, 1)
                hike_25_prob = 0.0
                dominant_outcome = f"CUT -25bps ({cut_25_prob}%)" if cut_25_prob > hold_prob else f"HOLD ({hold_prob}%)"
            else:
                hold_prob, hike_25_prob, cut_25_prob = 100.0, 0.0, 0.0
                dominant_outcome = "HOLD (100.0%)"

            return {
                "current_target_bps": f"{int(curr_low * 100)}-{int(curr_high * 100)}",
                "zq_futures_price": zq_price,
                "implied_fed_rate_pct": implied_rate,
                "probabilities_pct": {
                    "hold_current": hold_prob,
                    "hike_25bps": hike_25_prob,
                    "cut_25bps": cut_25_prob,
                },
                "market_pricing_verdict": dominant_outcome,
            }
        except Exception as e:
            return {"status": f"FEDWATCH_ERROR: {str(e)[:80]}"}

    def get_us_economic_indicators(self) -> Dict[str, Any]:
        """Menarik tabel indikator makro AS lengkap dengan nilai Last & Previous."""
        series_map = {
            "gdp_growth_qoq_pct": ("A191RL1Q225SBEA", 2),
            "unemployment_rate_pct": ("UNRATE", 2),
            "interest_rate_pct": ("DFEDTARU", 2),
            "balance_of_trade_musd": ("BOPGSTB", 2),
            "consumer_sentiment": ("UMCSENT", 2),
            "building_permits_k": ("PERMIT", 2),
        }
        snapshot: Dict[str, Any] = {}
        for label, (sid, lim) in series_map.items():
            obs = self._fetch_fred_obs(sid, limit=lim)
            if obs:
                snapshot[label] = {
                    "last": obs[-1]["value"],
                    "previous": obs[-2]["value"] if len(obs) >= 2 else None,
                    "date": obs[-1]["date"],
                }

        payems = self._fetch_fred_obs("PAYEMS", limit=3)
        if len(payems) >= 3:
            snapshot["non_farm_payrolls_k"] = {
                "last": round(payems[-1]["value"] - payems[-2]["value"], 1),
                "previous": round(payems[-2]["value"] - payems[-3]["value"], 1),
                "date": payems[-1]["date"],
            }

        cpi = self._fetch_fred_obs("CPIAUCSL", limit=14)
        if len(cpi) >= 14:
            last_yoy = ((cpi[-1]["value"] - cpi[-13]["value"]) / cpi[-13]["value"]) * 100.0
            prev_yoy = ((cpi[-2]["value"] - cpi[-14]["value"]) / cpi[-14]["value"]) * 100.0
            snapshot["inflation_cpi_yoy_pct"] = {
                "last": round(last_yoy, 2),
                "previous": round(prev_yoy, 2),
                "date": cpi[-1]["date"],
            }

        return snapshot

    def get_economic_calendar_today(self, limit: int = 12) -> List[Dict[str, Any]]:
        """Menarik jadwal kalender ekonomi hari ini beserta Actual, Forecast, dan Previous."""
        try:
            r = requests.get(self.FF_CALENDAR_URL, timeout=8)
            r.raise_for_status()
            now_wib = datetime.datetime.now(WIB)
            today_str = now_wib.strftime("%Y-%m-%d")
            tomorrow_str = (now_wib + datetime.timedelta(days=1)).strftime("%Y-%m-%d")

            events: List[Dict[str, Any]] = []
            for ev in r.json():
                impact = str(ev.get("impact", ""))
                if impact not in ("High", "Medium"):
                    continue
                raw_date = str(ev.get("date", ""))
                try:
                    dt_parsed = datetime.datetime.fromisoformat(raw_date).astimezone(WIB)
                    date_ymd = dt_parsed.strftime("%Y-%m-%d")
                    time_wib = dt_parsed.strftime("%Y-%m-%d %H:%M WIB")
                except Exception:
                    date_ymd = raw_date[:10]
                    time_wib = raw_date

                if date_ymd in (today_str, tomorrow_str):
                    events.append(
                        {
                            "time_wib": time_wib,
                            "currency": ev.get("country", ""),
                            "impact": impact,
                            "event": ev.get("title", ""),
                            "actual": ev.get("actual") or "-",
                            "forecast": ev.get("forecast") or "-",
                            "previous": ev.get("previous") or "-",
                        }
                    )
            return events[:limit]
        except Exception:
            return []

    def get_liquidation_and_liquidity_heatmap(self, symbol: str = "BTCUSDT") -> Dict[str, Any]:
        """
        Menghitung klaster likuidasi 25x/50x/100x dan dinding likuiditas L2 Orderbook
        untuk BTCUSDT serta proksi emas on-chain PAXGUSDT/XAUTUSDT.
        """
        clean_sym = symbol.upper().strip()
        target_pair = "PAXGUSDT" if "XAU" in clean_sym or "GOLD" in clean_sym else "BTCUSDT"

        try:
            px_res = requests.get(
                "https://fapi.binance.com/fapi/v1/ticker/price",
                params={"symbol": target_pair},
                timeout=6,
            )
            px_res.raise_for_status()
            live_px = float(px_res.json()["price"])

            oi_res = requests.get(
                "https://fapi.binance.com/fapi/v1/openInterest",
                params={"symbol": target_pair},
                timeout=6,
            )
            oi_qty = float(oi_res.json().get("openInterest", 0.0)) if oi_res.status_code == 200 else 0.0
            oi_usd_m = round((oi_qty * live_px) / 1e6, 2)

            depth_res = requests.get(
                "https://fapi.binance.com/fapi/v1/depth",
                params={"symbol": target_pair, "limit": 100},
                timeout=6,
            )
            bid_walls = []
            ask_walls = []
            if depth_res.status_code == 200:
                book = depth_res.json()
                bids = sorted(
                    [(float(p), float(q), round(float(p) * float(q), 0)) for p, q in book.get("bids", []) if float(p) < live_px],
                    key=lambda x: x[2],
                    reverse=True,
                )
                asks = sorted(
                    [(float(p), float(q), round(float(p) * float(q), 0)) for p, q in book.get("asks", []) if float(p) > live_px],
                    key=lambda x: x[2],
                    reverse=True,
                )
                bid_walls = [{"price": b[0], "notional_usd": b[2]} for b in bids[:3]]
                ask_walls = [{"price": a[0], "notional_usd": a[2]} for a in asks[:3]]

            liq_clusters = {
                "short_liq_100x_above": round(live_px * 1.009, 2),
                "short_liq_50x_above": round(live_px * 1.018, 2),
                "short_liq_25x_above": round(live_px * 1.036, 2),
                "long_liq_100x_below": round(live_px * 0.991, 2),
                "long_liq_50x_below": round(live_px * 0.982, 2),
                "long_liq_25x_below": round(live_px * 0.964, 2),
            }

            return {
                "proxy_pair": target_pair,
                "live_price": live_px,
                "open_interest_usd_m": oi_usd_m,
                "top_bid_liquidity_walls": bid_walls,
                "top_ask_liquidity_walls": ask_walls,
                "estimated_liquidation_heatmap": liq_clusters,
            }
        except Exception as e:
            return {"proxy_pair": target_pair, "error": str(e)[:80]}

    def collect_full_macro_liquidity_bundle(self) -> Dict[str, Any]:
        return {
            "cme_fedwatch": self.get_cme_fedwatch_probabilities(),
            "us_economic_indicators": self.get_us_economic_indicators(),
            "economic_calendar_24h": self.get_economic_calendar_today(limit=10),
            "btc_liquidation_heatmap": self.get_liquidation_and_liquidity_heatmap("BTCUSDT"),
            "gold_proxy_liquidation_heatmap": self.get_liquidation_and_liquidity_heatmap("XAUUSD"),
        }


if __name__ == "__main__":
    import json
    hub = MacroCalendarLiquidityHub()
    print(json.dumps(hub.collect_full_macro_liquidity_bundle(), indent=2))
