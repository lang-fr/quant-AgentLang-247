
_FF_CACHE_FILE = '/tmp/ff_calendar_thisweek_cache.json'
def _fetch_ff_calendar_cached(url: str = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json', timeout: int = 8, ttl_sec: int = 1200):
    import json as _j, os as _o, time as _t, requests as _r
    now = _t.time()
    if _o.path.exists(_FF_CACHE_FILE):
        try:
            d = _j.loads(open(_FF_CACHE_FILE, 'r', encoding='utf-8').read())
            if isinstance(d.get('events'), list) and d.get('events') and (now - float(d.get('ts', 0))) < ttl_sec:
                return d['events']
        except Exception:
            pass
    try:
        resp = _r.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=timeout)
        resp.raise_for_status()
        evs = resp.json()
        if isinstance(evs, list) and evs:
            try:
                open(_FF_CACHE_FILE, 'w', encoding='utf-8').write(_j.dumps({'ts': now, 'events': evs}))
            except Exception:
                pass
            return evs
    except Exception:
        if _o.path.exists(_FF_CACHE_FILE):
            try:
                d = _j.loads(open(_FF_CACHE_FILE, 'r', encoding='utf-8').read())
                if isinstance(d.get('events'), list) and d.get('events'):
                    return d['events']
            except Exception:
                pass
        raise
    return []

import os
import re
import time
import hashlib
import datetime
import pytz
import requests
import feedparser
import yfinance as yf
from youtube_transcript_api import YouTubeTranscriptApi


class InstitutionalMarketFeeds:
    def get_oanda_xauusd_live(self) -> float:
        try:
            from oanda_tradexyz_fusion import fetch_oanda_xauusd_tv
            px = float(fetch_oanda_xauusd_tv().get("price") or 0.0)
            if px > 0:
                return px
        except Exception:
            pass
        return 0.0

    def __init__(self):
        self.twelvedata_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
        self.fred_key = os.getenv("FRED_API_KEY", "").strip()
        self.cmc_key = os.getenv("CMC_API_KEY", "").strip()
        self.blockworks_key = os.getenv("BLOCKWORKS_API_KEY", "").strip()
        self.metaapi_token = os.getenv("METAAPI_TOKEN", "").strip()
        self.metaapi_account_id = os.getenv("METAAPI_ACCOUNT_ID", "").strip()
        self.wib = pytz.timezone("Asia/Jakarta")

    def get_live_price_with_meta(self, symbol: str) -> dict:
        sym = symbol.upper()
        if "BTC" in sym:
            btc_endpoints = [
                ("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", "Binance Spot Live", lambda d: float(d["price"])),
                ("https://fapi.binance.com/fapi/v1/ticker/price?symbol=BTCUSDT", "Binance Futures Live", lambda d: float(d["price"])),
                ("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT", "OKX Spot Live", lambda d: float(d["data"][0]["last"])),
                ("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT-SWAP", "OKX Perp Live", lambda d: float(d["data"][0]["last"])),
            ]
            for url, label, parser in btc_endpoints:
                try:
                    r = requests.get(url, timeout=5)
                    if r.status_code == 200:
                        px = parser(r.json())
                        if px > 0:
                            return {"price": round(px, 2), "source": label, "realtime": True}
                except Exception:
                    continue
            try:
                df = yf.Ticker("BTC-USD").history(period="1d", interval="1m")
                if df is not None and not df.empty:
                    return {"price": round(float(df["Close"].iloc[-1]), 2), "source": "Yahoo BTC-USD", "realtime": True}
            except Exception:
                pass
            return {"price": 0.0, "source": "Offline", "realtime": False}

        if self.twelvedata_key:
            try:
                r = requests.get(
                    "https://api.twelvedata.com/price",
                    params={"symbol": "XAU/USD", "apikey": self.twelvedata_key},
                    timeout=6,
                )
                if r.status_code == 200 and "price" in r.json():
                    px = float(r.json()["price"])
                    if px > 0:
                        return {"price": round(px, 2), "source": "TwelveData Spot Live", "realtime": True}
            except Exception:
                pass

        for ticker in ("XAUUSD=X", "GC=F"):
            try:
                df = yf.Ticker(ticker).history(period="2d", interval="1m")
                if df is not None and not df.empty:
                    px = float(df["Close"].iloc[-1])
                    if px > 0:
                        return {"price": round(px, 2), "source": f"Yahoo {ticker}", "realtime": True}
            except Exception:
                continue
        return {"price": 0.0, "source": "Offline", "realtime": False}

    def get_orderbook_liquidity_heatmap(self, symbol: str = "BTCUSDT", live_px_ref: float = 0.0) -> dict:
        """Menarik kedalaman L2 Orderbook tervalidasi (buy_wall < live_px < sell_wall)."""
        if "BTC" not in symbol.upper():
            return {"available": False, "detail": "XAUUSD menggunakan proxy volume futures"}

        if live_px_ref <= 0:
            live_px_ref = self.get_live_price_with_meta("BTCUSDT").get("price", 0.0)

        # 1. Binance Futures Depth Mainnet
        try:
            r = requests.get("https://fapi.binance.com/fapi/v1/depth", params={"symbol": "BTCUSDT", "limit": 50}, timeout=5)
            if r.status_code == 200:
                d = r.json()
                raw_bids = [(float(p), float(q)) for p, q in d.get("bids", [])]
                raw_asks = [(float(p), float(q)) for p, q in d.get("asks", [])]
                bids = [x for x in raw_bids if live_px_ref <= 0 or x[0] < live_px_ref]
                asks = [x for x in raw_asks if live_px_ref <= 0 or x[0] > live_px_ref]
                if bids and asks:
                    bid_vol = sum(q for _, q in bids)
                    ask_vol = sum(q for _, q in asks)
                    obi = round((bid_vol - ask_vol) / max(bid_vol + ask_vol, 1e-9), 3)
                    buy_wall = max(bids, key=lambda x: x[1])
                    sell_wall = max(asks, key=lambda x: x[1])
                    return {
                        "available": True,
                        "source": "Binance Futures L2",
                        "obi": obi,
                        "buy_wall_px": buy_wall[0],
                        "buy_wall_qty": round(buy_wall[1], 2),
                        "sell_wall_px": sell_wall[0],
                        "sell_wall_qty": round(sell_wall[1], 2),
                    }
        except Exception:
            pass

        # 2. Fallback OKX Orderbook L2
        try:
            r = requests.get("https://www.okx.com/api/v5/market/books", params={"instId": "BTC-USDT-SWAP", "sz": "50"}, timeout=5)
            if r.status_code == 200:
                rows = r.json().get("data", [])
                if rows:
                    raw_bids = [(float(x[0]), float(x[1])) for x in rows[0].get("bids", [])]
                    raw_asks = [(float(x[0]), float(x[1])) for x in rows[0].get("asks", [])]
                    bids = [x for x in raw_bids if live_px_ref <= 0 or x[0] < live_px_ref]
                    asks = [x for x in raw_asks if live_px_ref <= 0 or x[0] > live_px_ref]
                    if bids and asks:
                        bid_vol = sum(q for _, q in bids)
                        ask_vol = sum(q for _, q in asks)
                        obi = round((bid_vol - ask_vol) / max(bid_vol + ask_vol, 1e-9), 3)
                        buy_wall = max(bids, key=lambda x: x[1])
                        sell_wall = max(asks, key=lambda x: x[1])
                        return {
                            "available": True,
                            "source": "OKX Perp L2",
                            "obi": obi,
                            "buy_wall_px": buy_wall[0],
                            "buy_wall_qty": round(buy_wall[1], 2),
                            "sell_wall_px": sell_wall[0],
                            "sell_wall_qty": round(sell_wall[1], 2),
                        }
        except Exception:
            pass

        return {"available": False, "detail": "Orderbook L2 offline"}

    def _fetch_fred_latest(self, series_id: str) -> float:
        if not self.fred_key:
            return 0.0
        try:
            url = (
                f"https://api.stlouisfed.org/fred/series/observations"
                f"?series_id={series_id}&api_key={self.fred_key}&file_type=json&sort_order=desc&limit=2"
            )
            r = requests.get(url, timeout=6)
            if r.status_code == 200:
                for obs in r.json().get("observations", []):
                    val = obs.get("value", ".")
                    if val != ".":
                        return float(val)
        except Exception:
            pass
        return 0.0

    def fetch_fred_series_history(self, series_id: str, limit: int = 6) -> list[dict]:
        """Menarik deret waktu historis FRED dalam urutan kronologis (lama -> terbaru)."""
        if not self.fred_key:
            return []
        try:
            url = "https://api.stlouisfed.org/fred/series/observations"
            params = {
                "series_id": series_id,
                "api_key": self.fred_key,
                "file_type": "json",
                "sort_order": "desc",
                "limit": limit,
            }
            r = requests.get(url, params=params, timeout=8)
            if r.status_code == 200:
                rows = []
                for obs in r.json().get("observations", []):
                    val = obs.get("value", ".")
                    if val != ".":
                        rows.append({"date": obs.get("date"), "value": float(val)})
                return list(reversed(rows))
        except Exception:
            pass
        return []

    def get_fomc_nfp_history_to_realtime(self) -> dict:
        """Menyusun kronologi historis FOMC, Inflasi PCE, NFP, Pengangguran, Yields & Net Liquidity."""
        fedfunds = self.fetch_fred_series_history("FEDFUNDS", limit=6)
        pcepi = self.fetch_fred_series_history("PCEPI", limit=15)
        payems = self.fetch_fred_series_history("PAYEMS", limit=5)
        unrate = self.fetch_fred_series_history("UNRATE", limit=5)
        dfii10 = self.fetch_fred_series_history("DFII10", limit=4)
        dgs2 = self.fetch_fred_series_history("DGS2", limit=4)
        dgs10 = self.fetch_fred_series_history("DGS10", limit=4)
        t10y2y = self.fetch_fred_series_history("T10Y2Y", limit=4)
        walcl = self.fetch_fred_series_history("WALCL", limit=2)
        wtregen = self.fetch_fred_series_history("WTREGEN", limit=2)
        rrp = self.fetch_fred_series_history("RRPONTSYD", limit=2)

        nfp_mom = []
        for i in range(1, len(payems)):
            nfp_mom.append({
                "date": payems[i]["date"],
                "nfp_change_k": round(payems[i]["value"] - payems[i - 1]["value"], 1),
            })

        pce_yoy = []
        if len(pcepi) >= 15:
            for idx in (-3, -2, -1):
                yoy = ((pcepi[idx]["value"] - pcepi[idx - 12]["value"]) / pcepi[idx - 12]["value"]) * 100.0
                pce_yoy.append({"date": pcepi[idx]["date"], "pce_yoy_pct": round(yoy, 2)})

        net_liq_b = 0.0
        if walcl and wtregen and rrp:
            net_liq_b = round(
                (walcl[-1]["value"] / 1000.0) - (wtregen[-1]["value"] / 1000.0) - rrp[-1]["value"],
                2,
            )

        return {
            "fedfunds_history": fedfunds,
            "pce_inflation_yoy_history": pce_yoy,
            "nfp_mom_history": nfp_mom,
            "unemployment_history": unrate,
            "us02y_history": dgs2,
            "us10y_history": dgs10,
            "real_yield_10y_dfii10": dfii10,
            "yield_curve_t10y2y": t10y2y,
            "fed_net_liquidity_b": net_liq_b,
        }

    def get_cmc_global_dominance(self) -> dict:
        """Menarik BTC.D, ETH.D, USDT.D, dan TOTAL1/2/3 dari CoinMarketCap API."""
        fallback = {"BTC_D": 0.0, "ETH_D": 0.0, "USDT_D": 5.2, "TOTAL_B": 0.0, "TOTAL2_B": 0.0, "TOTAL3_B": 0.0}
        if not self.cmc_key:
            return fallback
        try:
            r = requests.get(
                "https://pro-api.coinmarketcap.com/v1/global-metrics/quotes/latest",
                headers={"X-CMC_PRO_API_KEY": self.cmc_key},
                timeout=6,
            )
            if r.status_code == 200:
                data = r.json().get("data", {})
                q_usd = data.get("quote", {}).get("USD", {})
                total_mcap = float(q_usd.get("total_market_cap", 0.0))
                stable_mcap = float(q_usd.get("stablecoin_market_cap", 0.0))
                btc_d = round(float(data.get("btc_dominance", 0.0)), 2)
                eth_d = round(float(data.get("eth_dominance", 0.0)), 2)
                usdt_d = round((stable_mcap / total_mcap) * 100.0, 2) if total_mcap > 0 else 5.2
                total_b = round(total_mcap / 1e9, 2)
                total2_b = round(total_b * (1.0 - (btc_d / 100.0)), 2)
                total3_b = round(total_b * (1.0 - ((btc_d + eth_d) / 100.0)), 2)
                return {
                    "BTC_D": btc_d,
                    "ETH_D": eth_d,
                    "USDT_D": usdt_d,
                    "TOTAL_B": total_b,
                    "TOTAL2_B": total2_b,
                    "TOTAL3_B": total3_b,
                }
        except Exception:
            pass
        return fallback

    def _fetch_yf_quote(self, ticker: str) -> dict:
        try:
            df = yf.Ticker(ticker).history(period="5d", interval="1d")
            if df is not None and not df.empty:
                last_px = round(float(df["Close"].iloc[-1]), 2)
                if len(df) >= 2 and float(df["Close"].iloc[-2]) > 0:
                    prev_px = float(df["Close"].iloc[-2])
                    chg = round(((last_px - prev_px) / prev_px) * 100.0, 2)
                else:
                    chg = 0.0
                return {"price": last_px, "change_pct": chg}
        except Exception:
            pass
        return {"price": 0.0, "change_pct": 0.0}

    def _fetch_yf_last(self, ticker: str) -> float:
        return self._fetch_yf_quote(ticker)["price"]

    def collect_all_8_pillars(self) -> dict:
        xau_meta = self.get_live_price_with_meta("XAUUSD")
        btc_meta = self.get_live_price_with_meta("BTCUSDT")

        fedfunds = self._fetch_fred_latest("FEDFUNDS")
        dfii10 = self._fetch_fred_latest("DFII10")
        dgs2 = self._fetch_fred_latest("DGS2")
        t10y2y = self._fetch_fred_latest("T10Y2Y")
        walcl = self._fetch_fred_latest("WALCL") / 1000.0
        tga = self._fetch_fred_latest("WTREGEN") / 1000.0  # FIX: Satuan Miliar USD (sebelumnya Juta USD)
        rrp = self._fetch_fred_latest("RRPONTSYD")
        net_liq = round(walcl - tga - rrp, 2) if walcl > 0 else 0.0

        dxy_q = self._fetch_yf_quote("DX-Y.NYB")
        us10y_q = self._fetch_yf_quote("^TNX")
        if us10y_q["price"] > 20.0:
            us10y_q["price"] = round(us10y_q["price"] / 10.0, 3)
        us02y_q = self._fetch_yf_quote("^IRX")
        if dgs2 > 0:
            us02y_q["price"] = round(dgs2, 3)
        usdjpy_q = self._fetch_yf_quote("JPY=X")
        vix_q = self._fetch_yf_quote("^VIX")
        sp500_q = self._fetch_yf_quote("^GSPC")
        nasdaq_q = self._fetch_yf_quote("^IXIC")
        usoil_q = self._fetch_yf_quote("CL=F")
        xagusd = self._fetch_yf_last("SI=F")

        cb_premium_pct = 0.0
        try:
            r_cb = requests.get("https://api.exchange.coinbase.com/products/BTC-USD/ticker", timeout=5)
            if r_cb.status_code == 200 and btc_meta["price"] > 0:
                cb_px = float(r_cb.json().get("price", 0.0))
                if cb_px > 0:
                    cb_premium_pct = round(((cb_px - btc_meta["price"]) / btc_meta["price"]) * 100.0, 4)
        except Exception:
            pass

        cmc_dom = self.get_cmc_global_dominance()

        stable_7d_b = 0.0
        try:
            sc = requests.get("https://stablecoins.llama.fi/stablecoincharts/all", timeout=6).json()
            if len(sc) >= 8:
                now_usd = float(sc[-1]["totalCirculatingUSD"]["peggedUSD"])
                old_usd = float(sc[-8]["totalCirculatingUSD"]["peggedUSD"])
                stable_7d_b = round((now_usd - old_usd) / 1e9, 2)
        except Exception:
            pass

        taker_ratio = 1.0
        funding_pct = 0.0
        tk_ok = False
        fr_ok = False
        try:
            r_tk = requests.get(
                "https://fapi.binance.com/futures/data/takerlongshortRatio?symbol=BTCUSDT&period=15m&limit=1",
                timeout=5,
            )
            if r_tk.status_code == 200 and r_tk.json():
                taker_ratio = round(float(r_tk.json()[-1].get("buySellRatio", 1.0)), 3)
                tk_ok = True
        except Exception:
            pass

        if not tk_ok:
            try:
                r_okx_tk = requests.get(
                    "https://www.okx.com/api/v5/rubik/stat/taker-volume?ccy=BTC&instType=CONTRACTS&period=15m",
                    timeout=5,
                )
                if r_okx_tk.status_code == 200:
                    rows = r_okx_tk.json().get("data", [])
                    if rows and float(rows[0][1]) > 0:
                        taker_ratio = round(float(rows[0][2]) / float(rows[0][1]), 3)
            except Exception:
                pass

        try:
            r_fr = requests.get("https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT", timeout=5)
            if r_fr.status_code == 200:
                funding_pct = round(float(r_fr.json().get("lastFundingRate", 0.0)) * 100.0, 4)
                fr_ok = True
        except Exception:
            pass

        if not fr_ok:
            try:
                r_okx_fr = requests.get(
                    "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP",
                    timeout=5,
                )
                if r_okx_fr.status_code == 200:
                    fr_data = (r_okx_fr.json().get("data") or [{}])[0]
                    if fr_data.get("fundingRate") is not None:
                        funding_pct = round(float(fr_data["fundingRate"]) * 100.0, 4)
            except Exception:
                pass

        ob_heatmap = self.get_orderbook_liquidity_heatmap("BTCUSDT", live_px_ref=float(btc_meta.get("price", 0.0)))

        telemetry_summary = (
            f"XAU:{xau_meta['price']} | BTC:{btc_meta['price']} | DXY:{dxy_q['price']} | "
            f"US02Y:{us02y_q['price']} | US10Y:{us10y_q['price']} | T10Y2Y:{t10y2y} | VIX:{vix_q['price']} | "
            f"SP500:{sp500_q['price']} | NDX:{nasdaq_q['price']} | USOIL:{usoil_q['price']} | DFII10:{dfii10} | "
            f"NetLiq:{net_liq}B | BTC.D:{cmc_dom['BTC_D']}% | USDT.D:{cmc_dom['USDT_D']}% | "
            f"Stable7d:{stable_7d_b}B | TakerBS:{taker_ratio} | Funding:{funding_pct}%"
        )

        return {
            "xau_meta": xau_meta,
            "btc_meta": btc_meta,
            "macro": {"fedfunds": fedfunds, "dfii10": dfii10, "t10y2y": t10y2y, "net_liquidity_b": net_liq},
            "matrix": {
                "DXY": dxy_q,
                "US02Y": us02y_q,
                "US10Y": us10y_q,
                "VIX": vix_q,
                "SP500": sp500_q,
                "NASDAQ": nasdaq_q,
                "NASDAQ100": nasdaq_q,
                "USOIL": usoil_q,
            },
            "crypto_dom": cmc_dom,
            "deriv_onchain": {"stablecoin_7d_flow_b": stable_7d_b, "funding_rate_pct": funding_pct},
            "extended": {
                "xagusd": xagusd,
                "taker_buy_sell_ratio": taker_ratio,
                "coinbase_premium_pct": 0.0,
                "btc_orderbook_heatmap": ob_heatmap,
            },
            "telemetry_summary": telemetry_summary,
        }

    def check_usd_news_blackout(self) -> tuple[bool, list[str]]:
        try:
            events = _fetch_ff_calendar_cached(timeout=6)
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            warnings = []
            for ev in events:
                if ev.get("country") == "USD" and ev.get("impact") == "High" and ev.get("date"):
                    ev_dt = datetime.datetime.fromisoformat(ev["date"]).astimezone(datetime.timezone.utc)
                    diff_min = abs((ev_dt - now_utc).total_seconds()) / 60.0
                    if diff_min <= 45:
                        warnings.append(f"{ev.get('title')} ({int(diff_min)}m)")
            return len(warnings) > 0, warnings
        except Exception:
            return False, []

    def fetch_realtime_breaking_news(self, limit: int = 10) -> list[dict]:
        """
        Radar Breaking News Institusional Real-Time:
        Financial Juice, ForexLive, Federal Reserve, White House, CNBC Markets, & Investing Macro.
        """
        feeds = [
            ("FinancialJuice", "https://www.financialjuice.com/feed.ashx?xy=rss"),
            ("ForexLive", "https://www.forexlive.com/feed/news"),
            ("FederalReserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
            ("WhiteHouse", "https://www.whitehouse.gov/news/feed/"),
            ("CNBC_Markets", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"),
            ("Investing_Macro", "https://www.investing.com/rss/news_25.rss"),
        ]
        keywords = (
            "fed", "powell", "fomc", "rate", "inflation", "cpi", "ppi", "nfp", "payroll",
            "trump", "tariff", "treasury", "yield", "dollar", "dxy", "gold", "xau",
            "bitcoin", "btc", "crypto", "sec", "etf", "war", "oil", "recession", "jerome",
            "bessent", "cut", "hike", "emergency", "breaking",
        )
        headlines = []
        seen = set()
        for src_name, url in feeds:
            try:
                parsed = feedparser.parse(url)
                for entry in parsed.entries[:5]:
                    title = getattr(entry, "title", "").strip()
                    if not title:
                        continue
                    norm_key = re.sub(r"\W+", "", title.lower())[:70]
                    if norm_key in seen:
                        continue
                    low = title.lower()
                    is_priority = any(k in low for k in keywords)
                    if is_priority or src_name in ("FinancialJuice", "FederalReserve", "WhiteHouse"):
                        seen.add(norm_key)
                        news_hash = hashlib.md5(norm_key.encode("utf-8")).hexdigest()
                        headlines.append(
                            {
                                "hash": news_hash,
                                "source": src_name,
                                "title": title,
                                "published": getattr(entry, "published", "Baru saja"),
                            }
                        )
                    if len(headlines) >= limit:
                        return headlines
            except Exception:
                continue
        return headlines

    def fetch_live_speech_transcript(self, youtube_url_or_id: str, tail_count: int = 50) -> tuple[str, str]:
        """Menarik transkrip teks real-time dari siaran YouTube Live (The Fed FOMC / Pidato Trump)."""
        match = re.search(r"(?:v=|youtu\.be/|live/)([A-Za-z0-9_-]{11})", youtube_url_or_id)
        vid_id = match.group(1) if match else youtube_url_or_id.strip()
        if len(vid_id) != 11:
            return "", ""
        try:
            if hasattr(YouTubeTranscriptApi, "get_transcript"):
                transcript_list = YouTubeTranscriptApi.get_transcript(vid_id, languages=["en", "id"])
                tail_segments = transcript_list[-tail_count:]
                joined = " ".join(seg.get("text", "") for seg in tail_segments)
            else:
                ytt_api = YouTubeTranscriptApi()
                fetched = ytt_api.fetch(vid_id, languages=["en", "id"])
                tail_segments = list(fetched)[-tail_count:]
                joined = " ".join(getattr(seg, "text", "") for seg in tail_segments)
            clean_text = re.sub(r"\s+", " ", joined).strip()
            return vid_id, clean_text
        except Exception:
            return vid_id, ""

    def check_all_api_statuses(self, ai_router, exec_engine=None) -> list[dict]:
        results = []

        def probe(name: str, fn):
            t0 = time.time()
            try:
                ok, detail = fn()
                ms = int((time.time() - t0) * 1000)
                results.append(
                    {
                        "name": name,
                        "status": "✅ AKTIF" if ok else "⚠️ TERBATAS/KOSONG",
                        "latency": f"{ms}ms",
                        "detail": detail,
                    }
                )
            except Exception as e:
                ms = int((time.time() - t0) * 1000)
                results.append(
                    {
                        "name": name,
                        "status": "❌ ERROR",
                        "latency": f"{ms}ms",
                        "detail": str(e)[:70],
                    }
                )

        probe("Gemini AI (Flagship Cascade)", lambda: ai_router.probe_gemini())
        probe("Anthropic Claude (Sonnet/Opus)", lambda: ai_router.probe_anthropic())
        probe("Groq AI Backup (Llama 3.3 70B)", lambda: ai_router.probe_groq())

        if exec_engine is not None and hasattr(exec_engine, "get_binance_usdt_balance"):
            def _probe_binance_exec():
                b = exec_engine.get_binance_usdt_balance()
                if b.get("connected"):
                    return True, f"{b['mode']} | Saldo: ${b['usdt_balance']:.2f} (Avail: ${b['available_balance']:.2f})"
                return False, str(b.get("detail", "Belum terhubung"))
            probe("Binance Futures Execution", _probe_binance_exec)

        probe("Twelve Data (XAU/USD Spot)", lambda: (
            (False, "TWELVEDATA_API_KEY kosong")
            if not self.twelvedata_key
            else (
                "price" in requests.get(
                    "https://api.twelvedata.com/price",
                    params={"symbol": "XAU/USD", "apikey": self.twelvedata_key},
                    timeout=5,
                ).json(),
                "XAU/USD Real-Time Feed",
            )
        ))
        probe("FRED St. Louis Fed", lambda: (
            (False, "FRED_API_KEY kosong")
            if not self.fred_key
            else (self._fetch_fred_latest("FEDFUNDS") > 0, "FEDFUNDS / PCE / NFP / DFII10 / NetLiq")
        ))
        probe("CoinMarketCap Global Metrics", lambda: (
            (False, "CMC_API_KEY kosong (Fallback aktif)")
            if not self.cmc_key
            else (self.get_cmc_global_dominance().get("BTC_D", 0) > 0, "BTC.D / USDT.D / TOTAL1-3")
        ))
        probe("Crypto Market Data (Binance / OKX)", lambda: (
            (requests.get("https://api.binance.com/api/v3/ping", timeout=4).status_code == 200)
            or (requests.get("https://www.okx.com/api/v5/public/time", timeout=4).status_code == 200),
            "Kline M1-1MON + Orderbook L2 + OI/Funding",
        ))
        probe("Yahoo Finance (DXY/Yields/Oil)", lambda: (
            self._fetch_yf_last("DX-Y.NYB") > 0,
            "DXY / US10Y / SP500 / NDX / USOIL / VIX",
        ))
        probe("DeFiLlama Stablecoin Flow", lambda: (
            requests.get("https://stablecoins.llama.fi/stablecoincharts/all", timeout=5).status_code == 200,
            "On-Chain Liquidity 7D",
        ))
        probe("Auto Breaking News & FF Calendar", lambda: (
            len(self.fetch_realtime_breaking_news(limit=2)) > 0,
            "FinancialJuice / ForexLive / Fed / WhiteHouse (Push 60s)",
        ))
        probe("MetaApi MT5 Demo Bridge", lambda: (
            (False, "Token/AccountID belum diisi (Mode Simulasi Aktif)")
            if not (self.metaapi_token and self.metaapi_account_id)
            else (
                requests.get(
                    f"https://mt-client-api-v1.agiliumtrade.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}",
                    headers={"auth-token": self.metaapi_token},
                    timeout=5,
                ).status_code == 200,
                "Koneksi Eksekusi Demo MT5",
            )
        ))
        return results


# --- AUTO GMT/UTC TO WIB NORMALIZER ---
def _convert_gmt_text_to_wib(raw_val: str) -> str:
    import re as _re
    from datetime import datetime as _dt, timezone as _tz, timedelta as _td
    from email.utils import parsedate_to_datetime as _parse_rfc

    if not raw_val or not isinstance(raw_val, str):
        return raw_val
    wib_tz = _tz(_td(hours=7))

    # 1. Coba parse langsung jika seluruh string adalah timestamp RFC-2822 / ISO
    s = raw_val.strip()
    try:
        dt_obj = _parse_rfc(s)
        if dt_obj is not None:
            if dt_obj.tzinfo is None:
                dt_obj = dt_obj.replace(tzinfo=_tz.utc)
            return dt_obj.astimezone(wib_tz).strftime("%d %b %Y %H:%M:%S WIB")
    except Exception:
        pass

    try:
        iso_s = s.replace("Z", "+00:00")
        if "T" in iso_s and len(iso_s) >= 16:
            dt_obj = _dt.fromisoformat(iso_s)
            if dt_obj.tzinfo is None:
                dt_obj = dt_obj.replace(tzinfo=_tz.utc)
            return dt_obj.astimezone(wib_tz).strftime("%d %b %Y %H:%M:%S WIB")
    except Exception:
        pass

    # 2. Ganti pola timestamp GMT/UTC di dalam teks panjang
    rfc_pat = _re.compile(
        r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s+\d{1,2}\s+[A-Za-z]{3}\s+\d{4}\s+\d{2}:\d{2}(?::\d{2})?\s+(?:GMT|UTC|[+-]\d{4})"
    )

    def _repl(m):
        try:
            d = _parse_rfc(m.group(0))
            if d is not None:
                if d.tzinfo is None:
                    d = d.replace(tzinfo=_tz.utc)
                return d.astimezone(wib_tz).strftime("%d %b %Y %H:%M:%S WIB")
        except Exception:
            pass
        return m.group(0)

    return rfc_pat.sub(_repl, raw_val)


if "InstitutionalMarketFeeds" in globals() and hasattr(InstitutionalMarketFeeds, "fetch_realtime_breaking_news"):
    _orig_fetch_news = InstitutionalMarketFeeds.fetch_realtime_breaking_news

    def _wrapped_fetch_realtime_breaking_news(self, *args, **kwargs):
        items = _orig_fetch_news(self, *args, **kwargs)
        if not isinstance(items, list):
            return items
        normalized = []
        for it in items:
            if isinstance(it, dict):
                cp = dict(it)
                for k in ("published", "pubDate", "date", "time", "timestamp"):
                    if k in cp and isinstance(cp[k], str):
                        cp[k] = _convert_gmt_text_to_wib(cp[k])
                if "title" in cp and isinstance(cp["title"], str):
                    cp["title"] = _convert_gmt_text_to_wib(cp["title"])
                normalized.append(cp)
            elif isinstance(it, str):
                normalized.append(_convert_gmt_text_to_wib(it))
            else:
                normalized.append(it)
        return normalized

    InstitutionalMarketFeeds.fetch_realtime_breaking_news = _wrapped_fetch_realtime_breaking_news
