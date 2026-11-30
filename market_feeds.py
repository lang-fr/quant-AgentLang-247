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
    def __init__(self):
        self.twelvedata_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
        self.fred_key = os.getenv("FRED_API_KEY", "").strip()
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

        for ticker in ("GC=F", "XAUUSD=X"):
            try:
                df = yf.Ticker(ticker).history(period="2d", interval="1m")
                if df is not None and not df.empty:
                    px = float(df["Close"].iloc[-1])
                    if px > 0:
                        return {"price": round(px, 2), "source": f"Yahoo {ticker}", "realtime": True}
            except Exception:
                continue
        return {"price": 0.0, "source": "Offline", "realtime": False}

    def get_orderbook_liquidity_heatmap(self, symbol: str = "BTCUSDT") -> dict:
        """Menarik kedalaman L2 Orderbook untuk membaca Bid/Ask Liquidity Walls & Imbalance."""
        if "BTC" not in symbol.upper():
            return {"available": False, "detail": "XAUUSD menggunakan proxy volume futures"}

        # 1. Binance Futures Depth
        try:
            r = requests.get("https://fapi.binance.com/fapi/v1/depth", params={"symbol": "BTCUSDT", "limit": 20}, timeout=5)
            if r.status_code == 200:
                d = r.json()
                bids = [(float(p), float(q)) for p, q in d.get("bids", [])]
                asks = [(float(p), float(q)) for p, q in d.get("asks", [])]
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
            r = requests.get("https://www.okx.com/api/v5/market/books", params={"instId": "BTC-USDT-SWAP", "sz": "20"}, timeout=5)
            if r.status_code == 200:
                rows = r.json().get("data", [])
                if rows:
                    bids = [(float(x[0]), float(x[1])) for x in rows[0].get("bids", [])]
                    asks = [(float(x[0]), float(x[1])) for x in rows[0].get("asks", [])]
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
        walcl = self._fetch_fred_latest("WALCL") / 1000.0
        tga = self._fetch_fred_latest("WTREGEN")
        rrp = self._fetch_fred_latest("RRPONTSYD")
        net_liq = round(walcl - tga - rrp, 2) if walcl > 0 else 0.0

        dxy_q = self._fetch_yf_quote("DX-Y.NYB")
        us10y_q = self._fetch_yf_quote("^TNX")
        us02y_q = self._fetch_yf_quote("^IRX")
        if dgs2 > 0:
            us02y_q["price"] = round(dgs2, 2)
        vix_q = self._fetch_yf_quote("^VIX")
        sp500_q = self._fetch_yf_quote("^GSPC")
        nasdaq_q = self._fetch_yf_quote("^IXIC")
        xagusd = self._fetch_yf_last("SI=F")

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

        ob_heatmap = self.get_orderbook_liquidity_heatmap("BTCUSDT")

        telemetry_summary = (
            f"XAU:{xau_meta['price']} | BTC:{btc_meta['price']} | DXY:{dxy_q['price']} | "
            f"US02Y:{us02y_q['price']} | US10Y:{us10y_q['price']} | VIX:{vix_q['price']} | "
            f"SP500:{sp500_q['price']} | NDX:{nasdaq_q['price']} | DFII10:{dfii10} | "
            f"NetLiq:{net_liq}B | Stable7d:{stable_7d_b}B | TakerBS:{taker_ratio} | Funding:{funding_pct}%"
        )

        return {
            "xau_meta": xau_meta,
            "btc_meta": btc_meta,
            "macro": {"fedfunds": fedfunds, "dfii10": dfii10, "net_liquidity_b": net_liq},
            "matrix": {
                "DXY": dxy_q,
                "US02Y": us02y_q,
                "US10Y": us10y_q,
                "VIX": vix_q,
                "SP500": sp500_q,
                "NASDAQ": nasdaq_q,
                "NASDAQ100": nasdaq_q,
            },
            "crypto_dom": {"USDT_D": 5.2},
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
            events = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=6).json()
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
            else (self._fetch_fred_latest("FEDFUNDS") > 0, "FEDFUNDS / DFII10 / NetLiq")
        ))
        probe("Crypto Market Data (Binance / OKX)", lambda: (
            (requests.get("https://api.binance.com/api/v3/ping", timeout=4).status_code == 200)
            or (requests.get("https://www.okx.com/api/v5/public/time", timeout=4).status_code == 200),
            "Kline M1-1MON + Orderbook L2 + OI/Funding",
        ))
        probe("Yahoo Finance (GC=F/DXY)", lambda: (
            self._fetch_yf_last("GC=F") > 0,
            "Multi-TF & Intermarket Matrix",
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
