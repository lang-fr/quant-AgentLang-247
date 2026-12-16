import datetime
import hashlib
import html
import json
import os
import re
import sqlite3
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import pytz
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

BASE_DIR = "/root/quant-AgentLang-247"
ROOT_DIR = Path(BASE_DIR)
load_dotenv(os.path.join(BASE_DIR, ".env"))

DB_PATH = Path(os.getenv("DB_PATH", os.path.join(BASE_DIR, "quant_agentlang_247.db")))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
FRED_API_KEY = os.getenv("FRED_API_KEY", "").strip()
WIB = pytz.timezone("Asia/Jakarta")

ALL_TIMEFRAMES = ["MON1", "W1", "D1", "H4", "H1", "M30", "M15", "M5", "M1"]
HTF_LIST = ["MON1", "W1", "D1", "H4"]
MTF_LIST = ["H1", "M30", "M15"]
LTF_LIST = ["M5", "M1"]


def now_wib_str() -> str:
    return datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


class _CleanHTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._skip = False
        self.chunks: List[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg", "nav", "footer", "header"):
            self._skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "nav", "footer", "header"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            txt = " ".join(data.split()).strip()
            if len(txt) >= 3:
                self.chunks.append(txt)


class OfficialNewsFilter:
    """Menyaring berita resmi institusional vs rumor/noise agar AI tidak termakan clickbait."""

    OFFICIAL_DOMAINS = {
        "federalreserve.gov": ("Federal Reserve", 100),
        "bls.gov": ("US Bureau of Labor Statistics", 100),
        "bea.gov": ("US Bureau of Economic Analysis", 100),
        "treasury.gov": ("US Department of the Treasury", 100),
        "whitehouse.gov": ("The White House", 95),
        "ecb.europa.eu": ("European Central Bank", 100),
        "snb.ch": ("Swiss National Bank", 100),
        "boj.or.jp": ("Bank of Japan", 100),
        "bankofengland.co.uk": ("Bank of England", 100),
        "cmegroup.com": ("CME Group / FedWatch", 95),
        "cftc.gov": ("CFTC COT Institutional Report", 95),
        "imf.org": ("International Monetary Fund", 95),
        "bis.org": ("Bank for International Settlements", 95),
        "gold.org": ("World Gold Council", 90),
        "reuters.com": ("Reuters Institutional Wire", 90),
        "bloomberg.com": ("Bloomberg Terminal/Web", 90),
        "forexlive.com": ("ForexLive Desk", 85),
        "financialjuice.com": ("FinancialJuice Squawk", 85),
        "blockworks.co": ("Blockworks Institutional Crypto", 85),
        "coinglass.com": ("CoinGlass Derivatives Data", 85),
        "defillama.com": ("DeFiLlama On-Chain Flow", 85),
    }

    NOISE_PATTERNS = (
        "price prediction", "to the moon", "100x", "meme coin", "airdrop claim",
        "giveaway", "sponsored", "press release", "rumor has it", "unconfirmed"
    )

    MACRO_KEYWORDS = (
        "fomc", "fed", "warsh", "kevin warsh", "nvidia", "jensen huang", "cpi", "pce", "nfp", "payroll", "unemployment",
        "interest rate", "rate decision", "yield", "treasury", "dxy", "inflation",
        "gdp", "ecb", "boe", "boj", "snb", "gold", "xau", "bitcoin", "btc", "etf",
        "liquidity", "qt", "qe", "tariff", "sanction", "opec", "oil", "cot"
    )

    @classmethod
    def evaluate_item(cls, title: str, source: str = "", url: str = "") -> Dict[str, Any]:
        t_clean = (title or "").strip()
        s_clean = (source or "").strip()
        u_clean = (url or "").strip().lower()
        combined = f"{t_clean} {s_clean} {u_clean}".lower()

        score = 50
        tier = "SECONDARY_MEDIA"
        matched_official = ""

        domain = ""
        if u_clean.startswith("http"):
            try:
                domain = urlparse(u_clean).netloc.replace("www.", "")
            except Exception:
                domain = ""

        for dom, (label, dom_score) in cls.OFFICIAL_DOMAINS.items():
            if dom in domain or dom.split(".")[0] in s_clean.lower():
                score = dom_score
                tier = "OFFICIAL_INSTITUTIONAL"
                matched_official = label
                break

        if len(t_clean) < 28 or t_clean.endswith("- FJElite"):
            score = min(score, 40)
            tier = "TRUNCATED_HEADLINE"

        if any(nw in combined for nw in cls.NOISE_PATTERNS):
            score = min(score, 20)
            tier = "UNVERIFIED_NOISE"

        hits = [kw.upper() for kw in cls.MACRO_KEYWORDS if kw in combined]
        if hits and tier != "UNVERIFIED_NOISE":
            score = min(100, score + min(15, len(hits) * 3))

        is_valid = score >= 65 and tier in ("OFFICIAL_INSTITUTIONAL", "SECONDARY_MEDIA")
        return {
            "valid_for_decision": is_valid,
            "credibility_score": score,
            "tier": tier,
            "official_source": matched_official or s_clean or domain or "Web",
            "macro_tags": hits[:6],
        }

    @classmethod
    def filter_news_batch(cls, items: List[Dict[str, Any]], limit: int = 8) -> List[Dict[str, Any]]:
        verified = []
        for it in items or []:
            title = str(it.get("title") or it.get("headline") or "").strip()
            source = str(it.get("source") or it.get("publisher") or "").strip()
            url = str(it.get("url") or it.get("link") or "").strip()
            if not title:
                continue
            ev = cls.evaluate_item(title, source, url)
            if ev["valid_for_decision"]:
                enriched = dict(it)
                enriched["_audit"] = ev
                verified.append(enriched)
        verified.sort(key=lambda x: x["_audit"]["credibility_score"], reverse=True)
        return verified[:limit]


class LongTermMemoryStore:
    """Memori jangka panjang berbasis SQLite untuk SOP, kebiasaan trader, dan hasil riset."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_tables()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self):
        try:
            with self._conn() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS agent_long_term_memory (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        created_wib TEXT NOT NULL,
                        category TEXT NOT NULL,
                        symbol TEXT DEFAULT 'GLOBAL',
                        topic TEXT NOT NULL,
                        content TEXT NOT NULL,
                        source_url TEXT DEFAULT '',
                        credibility_score INTEGER DEFAULT 80,
                        content_hash TEXT UNIQUE
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS research_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        mode TEXT NOT NULL,
                        query TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.commit()
        except Exception:
            pass

    def remember(
        self,
        topic: str,
        content: str,
        category: str = "TRADER_LESSON",
        symbol: str = "GLOBAL",
        source_url: str = "",
        credibility_score: int = 85,
    ) -> bool:
        now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        raw_key = f"{category}|{symbol}|{topic.strip().lower()}|{content.strip()[:180].lower()}"
        h = hashlib.sha256(raw_key.encode("utf-8", errors="ignore")).hexdigest()
        try:
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO agent_long_term_memory
                    (created_wib, category, symbol, topic, content, source_url, credibility_score, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now_wib,
                        category.upper(),
                        symbol.upper(),
                        topic.strip()[:160],
                        content.strip()[:2500],
                        source_url.strip()[:400],
                        int(credibility_score),
                        h,
                    ),
                )
                conn.commit()
            return True
        except Exception:
            return False

    def recall(self, query: str = "", limit: int = 6) -> List[Dict[str, Any]]:
        tokens = [
            w for w in re.findall(r"[a-z0-9]{3,}", (query or "").lower())
            if w not in ("yang", "dan", "untuk", "dari", "hari", "ini", "apa", "bro")
        ]
        try:
            with self._conn() as conn:
                rows = conn.execute(
                    """
                    SELECT created_wib, category, symbol, topic, content, source_url, credibility_score
                    FROM agent_long_term_memory
                    ORDER BY id DESC LIMIT 50
                    """
                ).fetchall()
            scored: List[Tuple[int, Dict[str, Any]]] = []
            for r in rows:
                d = dict(r)
                hay = f"{d['category']} {d['symbol']} {d['topic']} {d['content']}".lower()
                match_hits = sum(2 for tk in tokens if tk in hay)
                if d["category"] in ("TRADER_HABIT", "PRE_NEWS_RULE", "SOP_ANTI_KEBALIK"):
                    match_hits += 3
                scored.append((match_hits, d))
            scored.sort(key=lambda x: x[0], reverse=True)
            return [item[1] for item in scored[:limit]]
        except Exception:
            return []


class GlobalRotationRadar:
    """Melacak arus perpindahan likuiditas & rotasi modal global lintas aset."""

    HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    def _yf_quote(self, ticker: str) -> Optional[Tuple[float, float]]:
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d"
            r = requests.get(url, headers=self.HEADERS, timeout=5)
            if r.status_code != 200:
                return None
            res = (r.json().get("chart", {}).get("result") or [{}])[0]
            meta = res.get("meta", {})
            px = float(meta.get("regularMarketPrice") or 0)
            prev = float(meta.get("previousClose") or meta.get("chartPreviousClose") or px)
            if px <= 0:
                return None
            chg_pct = ((px - prev) / prev * 100.0) if prev else 0.0
            return px, chg_pct
        except Exception:
            return None

    def get_stablecoin_liquidity_flow(self) -> Dict[str, Any]:
        try:
            r = requests.get("https://stablecoins.llama.fi/stablecoins?includePrices=false", timeout=6)
            if r.status_code != 200:
                return {}
            assets = r.json().get("peggedAssets") or []
            total_now = 0.0
            total_7d = 0.0
            for a in assets[:6]:
                circ = a.get("circulating", {}).get("peggedUSD") or 0
                prev_w = a.get("circulatingPrevWeek", {}).get("peggedUSD") or circ
                total_now += float(circ)
                total_7d += float(prev_w)
            diff_7d_b = (total_now - total_7d) / 1e9
            return {
                "total_top6_stablecoin_usd_b": round(total_now / 1e9, 2),
                "net_flow_7d_usd_b": round(diff_7d_b, 3),
                "regime": "LIQUIDITY_INFLOW_EXPANSION" if diff_7d_b > 0.2 else ("LIQUIDITY_OUTFLOW_CONTRACTION" if diff_7d_b < -0.2 else "STABLE_SIDEWAYS"),
            }
        except Exception:
            return {}

    def scan_rotation(self) -> Dict[str, Any]:
        tickers = {
            "DXY": "DX-Y.NYB",
            "US10Y": "^TNX",
            "SP500": "^GSPC",
            "NASDAQ100": "^NDX",
            "VIX": "^VIX",
            "SILVER": "SI=F",
            "USOIL": "CL=F",
            "USDJPY": "JPY=X",
        }
        quotes: Dict[str, Dict[str, float]] = {}
        for label, sym in tickers.items():
            q = self._yf_quote(sym)
            if q:
                quotes[label] = {"price": round(q[0], 3), "chg_pct": round(q[1], 2)}

        stable_flow = self.get_stablecoin_liquidity_flow()

        crypto_dom: Dict[str, Any] = {}
        try:
            cg = requests.get("https://api.coingecko.com/api/v3/global", timeout=5)
            if cg.status_code == 200:
                gd = cg.json().get("data", {})
                mcap_pct = gd.get("market_cap_percentage") or {}
                crypto_dom = {
                    "btc_d_pct": round(float(mcap_pct.get("btc") or 0), 2),
                    "eth_d_pct": round(float(mcap_pct.get("eth") or 0), 2),
                    "usdt_d_pct": round(float(mcap_pct.get("usdt") or 0), 2),
                    "total_mcap_chg_24h_pct": round(float(gd.get("market_cap_change_percentage_24h_usd") or 0), 2),
                }
        except Exception:
            pass

        dxy_chg = quotes.get("DXY", {}).get("chg_pct", 0.0)
        us10y_chg = quotes.get("US10Y", {}).get("chg_pct", 0.0)
        ndx_chg = quotes.get("NASDAQ100", {}).get("chg_pct", 0.0)
        vix_px = quotes.get("VIX", {}).get("price", 16.0)
        st_flow_b = stable_flow.get("net_flow_7d_usd_b", 0.0)

        signals = []
        if dxy_chg > 0.15 and us10y_chg > 0.5:
            signals.append("Uang mengalir ke USD & US Treasuries (tekanan Bearish ke XAUUSD & BTCUSDT)")
        elif dxy_chg < -0.15 and us10y_chg < -0.5:
            signals.append("Rotasi keluar dari USD/Yield (dorongan Bullish untuk XAUUSD & BTCUSDT)")

        if ndx_chg > 0.3 and vix_px < 18:
            signals.append("Selera Risk-On saham teknologi AS aktif (mendukung momentum kripto)")
        elif vix_px >= 20:
            signals.append("VIX meningkat: institusi melakukan hedging volatilitas")

        if st_flow_b > 0.25:
            signals.append(f"Inflow stablecoin 7D +${st_flow_b:.2f}B (bahan bakar likuiditas kripto bertambah)")
        elif st_flow_b < -0.25:
            signals.append(f"Outflow stablecoin 7D ${st_flow_b:.2f}B (likuiditas kripto menyusut)")

        if not signals:
            signals.append("Rotasi lintas aset seimbang / menunggu katalis makro berikutnya")

        return {
            "timestamp_wib": now_wib_str(),
            "tradfi_macro": quotes,
            "stablecoin_flow": stable_flow,
            "crypto_dominance": crypto_dom,
            "rotation_verdict": signals,
        }


class WebArticleReader:
    """Membaca & merangkum isi artikel web dari link yang dikirim user."""

    def __init__(self, memory: LongTermMemoryStore):
        self.memory = memory

    def read_and_digest(self, url: str, save_to_memory: bool = True) -> Dict[str, Any]:
        clean_url = url.strip()
        try:
            r = requests.get(
                clean_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                timeout=10,
            )
            r.raise_for_status()
            raw_html = r.text[:180000]
            title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
            title = html.unescape(" ".join(title_m.group(1).split())).strip() if title_m else clean_url

            parser = _CleanHTMLTextExtractor()
            parser.feed(raw_html)
            body_text = re.sub(r"\s+", " ", " ".join(parser.chunks)).strip()

            audit = OfficialNewsFilter.evaluate_item(title=title, url=clean_url)
            excerpt = body_text[:2400]

            if save_to_memory and excerpt:
                self.memory.remember(
                    topic=title[:140],
                    content=f"Sumber: {audit['official_source']} ({audit['tier']}, skor {audit['credibility_score']}/100). Ringkasan isi: {excerpt[:900]}",
                    category="WEB_RESEARCH",
                    source_url=clean_url,
                    credibility_score=audit["credibility_score"],
                )

            return {
                "ok": True,
                "url": clean_url,
                "title": title,
                "audit": audit,
                "excerpt": excerpt,
            }
        except Exception as e:
            return {"ok": False, "url": clean_url, "error": str(e)[:180]}


def get_macro_history_trajectory() -> str:
    if not FRED_API_KEY:
        return "FRED_API_KEY kosong di .env — jalur historis makro dilewati."

    series_map = {
        "CPIAUCSL": ("US CPI (Inflasi Konsumen)", "NAIK = Hawkish (Bearish Gold/BTC) | TURUN = Dovish (Bullish Gold/BTC)"),
        "UNRATE": ("US Unemployment Rate (%)", "NAIK = Pasar Kerja Lemah/Dovish (Bullish Gold/BTC) | TURUN = Hawkish (Bearish Gold/BTC)"),
        "PAYEMS": ("Nonfarm Payrolls (NFP Ribuan)", "NAIK = Ekonomi Kuat/Hawkish (Bearish Gold/BTC) | TURUN = Dovish (Bullish Gold/BTC)"),
        "DGS2": ("US 2Y Treasury Yield (%)", "NAIK = Hawkish (Bearish Gold/BTC) | TURUN = Dovish (Bullish Gold/BTC)"),
        "DGS10": ("US 10Y Treasury Yield (%)", "NAIK = Tekanan Bearish Gold/BTC | TURUN = Angin Segar Bullish Gold/BTC"),
        "DFII10": ("US 10Y Real Yield / TIPS (%)", "INVERS EMAS: NAIK = Bearish XAUUSD | TURUN = Sangat Bullish XAUUSD"),
        "DTWEXBGS": ("US Dollar Index Broad (DXY Proxy)", "INVERS ASET: NAIK = Bearish XAUUSD & BTC | TURUN = Bullish XAUUSD & BTC"),
    }
    report_lines = []
    for series_id, (label, impact_rule) in series_map.items():
        url = (
            f"https://api.stlouisfed.org/fred/series/observations"
            f"?series_id={series_id}&api_key={FRED_API_KEY}&file_type=json&sort_order=desc&limit=5"
        )
        try:
            r = requests.get(url, timeout=8)
            data = r.json().get("observations", [])
            vals = [(obs["date"], float(obs["value"])) for obs in data if obs.get("value") not in (None, ".")]
            if len(vals) >= 3:
                latest_dt, latest_v = vals[0]
                prev_dt, prev_v = vals[1]
                old_dt, old_v = vals[-1]
                diff_prev = latest_v - prev_v
                diff_trend = latest_v - old_v
                arah = "NAIK" if diff_prev > 0 else ("TURUN" if diff_prev < 0 else "FLAT")
                chrono_vals = list(reversed(vals[:4]))
                hist_str = " -> ".join([f"{d}:{v:.2f}" for d, v in chrono_vals])
                report_lines.append(
                    f"• {label} [{series_id}]: Jejak (Lama->Baru) {hist_str} | "
                    f"Terakhir={latest_v:.2f} ({latest_dt}) | ΔPrev={diff_prev:+.2f} ({arah}) | Δ4P={diff_trend:+.2f} | {impact_rule}"
                )
        except Exception as e:
            report_lines.append(f"• {label} [{series_id}]: error ({e})")
    return "\n".join(report_lines) if report_lines else "Data historis FRED belum terbaca."


def get_recent_setups_history(limit: int = 8) -> str:
    if not DB_PATH.exists():
        return "Belum ada database riwayat setup/analisa."
    conn = get_db()
    cur = conn.cursor()
    sections = []

    for tbl in ("setups_store", "trade_journal", "audit_logs"):
        try:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tbl,))
            if cur.fetchone():
                cur.execute(f"SELECT * FROM {tbl} ORDER BY rowid DESC LIMIT ?", (limit,))
                rows = cur.fetchall()
                if rows:
                    lines = [f"[Tabel {tbl} - {len(rows)} entri terakhir]:"]
                    for r in rows:
                        d = dict(r)
                        keep_keys = [
                            k for k in d.keys()
                            if any(x in k.lower() for x in ("sym", "dir", "side", "bias", "entry", "sl", "tp", "score", "status", "outcome", "pnl", "time", "created"))
                        ]
                        chosen = keep_keys[:10] if keep_keys else list(d.keys())[:8]
                        lines.append("  • " + " | ".join(f"{k}={d[k]}" for k in chosen))
                    sections.append("\n".join(lines))
        except Exception as e:
            sections.append(f"[Info {tbl}: {e}]")

    try:
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='research_logs'")
        if cur.fetchone():
            cur.execute("SELECT id, mode, query, summary, created_at FROM research_logs ORDER BY id DESC LIMIT 3")
            r_rows = cur.fetchall()
            if r_rows:
                lines = ["[Jejak Analisa Riset Sebelumnya (research_logs)]:"]
                for r in r_rows:
                    snippet = re.sub(r"\s+", " ", r["summary"])[:220]
                    lines.append(f"  • (#{r['id']} | {r['created_at']} | {r['mode']}) Q: {r['query'][:70]} -> {snippet}...")
                sections.append("\n".join(lines))
    except Exception:
        pass

    conn.close()
    return "\n\n".join(sections) if sections else "Riwayat setup & riset di database masih kosong."


def _ema(values: list, period: int) -> float:
    if not values:
        return 0.0
    if len(values) < period:
        return sum(values) / len(values)
    k = 2.0 / (period + 1)
    ema_val = sum(values[:period]) / period
    for v in values[period:]:
        ema_val = (v * k) + (ema_val * (1.0 - k))
    return ema_val


def _rsi(closes: list, period: int = 14) -> float:
    if len(closes) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(closes)):
        chg = closes[i] - closes[i - 1]
        gains.append(max(chg, 0.0))
        losses.append(max(-chg, 0.0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _analyze_ohlcv_candles(candles: list, tf_label: str) -> dict:
    if len(candles) < 12:
        return {"tf": tf_label, "status": "NO_DATA", "bias": "NEUTRAL"}

    highs = [c[1] for c in candles]
    lows = [c[2] for c in candles]
    closes = [c[3] for c in candles]
    curr = closes[-1]

    lookback = min(20, len(candles))
    rng_high = max(highs[-lookback:])
    rng_low = min(lows[-lookback:])
    eq_50 = (rng_high + rng_low) / 2.0
    zone_pd = "PREMIUM (Area Sell)" if curr > eq_50 else "DISCOUNT (Area Buy)"

    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    rsi14 = _rsi(closes, 14)

    prev_swing_high = max(highs[-12:-2])
    prev_swing_low = min(lows[-12:-2])
    recent_high = max(highs[-3:])
    recent_low = min(lows[-3:])

    sweep_note = "Normal"
    if recent_high > prev_swing_high and curr < prev_swing_high:
        sweep_note = "BSL_SWEPT (Potensi Reversal Turun)"
    elif recent_low < prev_swing_low and curr > prev_swing_low:
        sweep_note = "SSL_SWEPT (Potensi Reversal Naik)"
    elif curr > prev_swing_high:
        sweep_note = "BULLISH_BOS"
    elif curr < prev_swing_low:
        sweep_note = "BEARISH_BOS"

    bull_pts = 0
    if curr > ema20:
        bull_pts += 1
    if ema20 > ema50:
        bull_pts += 1
    if rsi14 > 52:
        bull_pts += 1
    if sweep_note in ("BULLISH_BOS", "SSL_SWEPT (Potensi Reversal Naik)"):
        bull_pts += 1

    if bull_pts >= 3:
        bias = "BULLISH"
    elif bull_pts <= 1:
        bias = "BEARISH"
    else:
        bias = "RANGING/TRANSISI"

    return {
        "tf": tf_label,
        "close": curr,
        "bias": bias,
        "ema20": ema20,
        "ema50": ema50,
        "rsi": rsi14,
        "eq_50": eq_50,
        "rng_high": rng_high,
        "rng_low": rng_low,
        "zone_pd": zone_pd,
        "structure": sweep_note,
    }


def _fetch_btc_9tf() -> dict:
    tf_map = {
        "MON1": "1M", "W1": "1w", "D1": "1d",
        "H4": "4h", "H1": "1h", "M30": "30m",
        "M15": "15m", "M5": "5m", "M1": "1m",
    }
    out = {}
    for tf_name, interval in tf_map.items():
        url = f"https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval={interval}&limit=60"
        try:
            r = requests.get(url, timeout=6)
            raw = r.json()
            if isinstance(raw, list) and len(raw) >= 12:
                candles = [[float(k[1]), float(k[2]), float(k[3]), float(k[4])] for k in raw]
                out[tf_name] = _analyze_ohlcv_candles(candles, tf_name)
            else:
                out[tf_name] = {"tf": tf_name, "status": "EMPTY", "bias": "NEUTRAL"}
        except Exception as e:
            out[tf_name] = {"tf": tf_name, "status": f"ERR:{e}", "bias": "NEUTRAL"}
    return out


def _fetch_yahoo_candles(ticker: str, interval: str, range_str: str) -> list:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?interval={interval}&range={range_str}"
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
    data = r.json()
    res = data.get("chart", {}).get("result", [])
    if not res:
        return []
    quote = res[0].get("indicators", {}).get("quote", [{}])[0]
    candles = []
    for o, h, l, c in zip(quote.get("open", []), quote.get("high", []), quote.get("low", []), quote.get("close", [])):
        if None not in (o, h, l, c):
            candles.append([float(o), float(h), float(l), float(c)])
    return candles


def _resample_h1_to_h4(h1_candles: list) -> list:
    if len(h1_candles) < 8:
        return []
    h4 = []
    for i in range(0, len(h1_candles) - 3, 4):
        chunk = h1_candles[i:i + 4]
        h4.append([chunk[0][0], max(x[1] for x in chunk), min(x[2] for x in chunk), chunk[-1][3]])
    return h4


def _fetch_xau_9tf() -> dict:
    specs = {
        "MON1": ("1mo", "5y"), "W1": ("1wk", "2y"), "D1": ("1d", "6mo"),
        "H1": ("60m", "1mo"), "M30": ("30m", "10d"), "M15": ("15m", "5d"),
        "M5": ("5m", "2d"), "M1": ("1m", "1d"),
    }
    raw_cache = {}
    for tf_name, (iv, rng) in specs.items():
        try:
            c = _fetch_yahoo_candles("GC=F", iv, rng)
            if len(c) < 12:
                c = _fetch_yahoo_candles("XAUUSD=X", iv, rng)
            raw_cache[tf_name] = c
        except Exception:
            raw_cache[tf_name] = []

    raw_cache["H4"] = _resample_h1_to_h4(raw_cache.get("H1", []))

    out = {}
    for tf_name in ALL_TIMEFRAMES:
        candles = raw_cache.get(tf_name, [])
        if len(candles) >= 12:
            out[tf_name] = _analyze_ohlcv_candles(candles, tf_name)
        else:
            out[tf_name] = {"tf": tf_name, "status": "EMPTY", "bias": "NEUTRAL"}
    return out


def format_9tf_topdown_report(symbol: str, tf_data: dict) -> str:
    htf_bull = sum(1 for tf in HTF_LIST if tf_data.get(tf, {}).get("bias") == "BULLISH")
    htf_bear = sum(1 for tf in HTF_LIST if tf_data.get(tf, {}).get("bias") == "BEARISH")

    if htf_bull >= 3:
        htf_verdict = "BULLISH DOMINAN (Cari Buy di Discount)"
    elif htf_bear >= 3:
        htf_verdict = "BEARISH DOMINAN (Cari Sell di Premium)"
    elif htf_bull > htf_bear:
        htf_verdict = "CONDONG BULLISH (HTF Transisi)"
    elif htf_bear > htf_bull:
        htf_verdict = "CONDONG BEARISH (HTF Transisi)"
    else:
        htf_verdict = "NETRAL / KONSOLIDASI HTF"

    m1_bias = tf_data.get("M1", {}).get("bias", "NEUTRAL")

    if "BULLISH" in htf_verdict and m1_bias == "BEARISH":
        sync_alert = "AWAS KEBALIK! HTF BULLISH tapi Mikro M1 masih BEARISH -> JANGAN SELL lawan HTF, tunggu M1 sweep SSL & MSS Bullish!"
    elif "BEARISH" in htf_verdict and m1_bias == "BULLISH":
        sync_alert = "AWAS KEBALIK! HTF BEARISH tapi Mikro M1 masih BULLISH -> JANGAN BUY lawan HTF, tunggu M1 sweep BSL & MSS Bearish!"
    elif ("BULLISH" in htf_verdict and m1_bias == "BULLISH") or ("BEARISH" in htf_verdict and m1_bias == "BEARISH"):
        sync_alert = "ALIGNED (SEARAH): Mikro M1 sudah sinkron dengan arah HTF (siap validasi FVG/OB untuk entry)."
    else:
        sync_alert = "WAIT KONFIRMASI: Tunggu penyelarasan M15 -> M5 -> M1 di Killzone."

    lines = [
        f"--- TEKNIKAL TOP-DOWN 9 TIMEFRAME: {symbol} ---",
        f"Kesimpulan HTF (MON1-H4): {htf_verdict}",
        f"Status Sinkronisasi M1 Mikro: {sync_alert}",
    ]
    for tf in ALL_TIMEFRAMES:
        d = tf_data.get(tf, {})
        if "close" not in d:
            lines.append(f"• {tf:<4}: Data belum tersedia ({d.get('status', '-')})")
            continue
        role = "HTF-BIAS" if tf in HTF_LIST else ("MTF-ZONE" if tf in MTF_LIST else "LTF-ENTRY")
        lines.append(
            f"• {tf:<4} [{role}]: Close={d['close']:.2f} | Bias={d['bias']} | Struct={d['structure']} | "
            f"Zona={d['zone_pd']} (EQ50={d['eq_50']:.2f}) | RSI={d['rsi']:.1f}"
        )
    return "\n".join(lines)


def get_all_timeframes_snapshot() -> str:
    btc_tf = _fetch_btc_9tf()
    xau_tf = _fetch_xau_9tf()
    return format_9tf_topdown_report("XAUUSD", xau_tf) + "\n\n" + format_9tf_topdown_report("BTCUSDT", btc_tf)


def search_realtime_web(query: str, max_items: int = 6) -> str:
    encoded = urllib.parse.quote_plus(query)
    rss_url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = requests.get(rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        items = root.findall(".//item")[:max_items]
        if not items:
            return "Nggak ada headline baru ditemukan untuk query ini."
        results = []
        for idx, item in enumerate(items, 1):
            title = item.findtext("title", default="").strip()
            pub_date = item.findtext("pubDate", default="").strip()
            source = item.findtext("source", default="News").strip()
            audit = OfficialNewsFilter.evaluate_item(title=title, source=source)
            results.append(f"{idx}. [{source} | {audit['tier']} {audit['credibility_score']}/100 | {pub_date}] {title}")
        return "\n".join(results)
    except Exception as e:
        return f"Gagal tarik berita realtime: {e}"


def call_gemini_brain(system_prompt: str, user_prompt: str) -> str:
    try:
        from ai_router import FlagshipAIRouter
        router = FlagshipAIRouter()
        ans = router.generate(
            prompt=user_prompt,
            system_instruction=system_prompt,
            prefer_deep_reasoning=True,
            role="analysis",
        )
        if ans and "Setup divalidasi oleh konfluensi MTF" not in ans:
            return ans.strip()
    except Exception:
        pass

    if GEMINI_API_KEY:
        for mdl in ("gemini-3.5-flash-lite", "gemini-2.5-pro"):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={GEMINI_API_KEY}"
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 3000},
            }
            try:
                resp = requests.post(url, json=payload, timeout=35)
                data = resp.json()
                if "candidates" in data:
                    return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception:
                continue

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-120b",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 2500,
                },
                timeout=35,
            )
            d = r.json()
            if "choices" in d:
                return d["choices"][0]["message"]["content"].strip()
        except Exception as e:
            return f"Koneksi AI cadangan gagal: {e}"

    return "Semua jalur AI sedang limit atau API key belum terpasang."


class AgentBrain:
    """Otak utama AgentLang-247: Riset Web + Penyaring Berita Resmi + Rotasi Likuiditas + Audit Histori-Realtime + 9TF Top-Down."""

    def __init__(self):
        self.memory = LongTermMemoryStore()
        self.rotation = GlobalRotationRadar()
        self.reader = WebArticleReader(self.memory)
        self._seed_default_habits()

    def _seed_default_habits(self):
        self.memory.remember(
            topic="SOP Utama Eksekusi, 9TF Top-Down & Anti-Kebalik XAUUSD / BTCUSDT",
            content=(
                "Wajib Top-Down 9 Timeframe MON1 -> W1 -> D1 -> H4 -> H1 -> M30 -> M15 -> M5 -> M1 (Mikro Entry). "
                "MON1-H4 menentukan BIAS UTAMA; M5 & M1 HANYA untuk mikro entry setelah Sweep + MSS + FVG yang SEARAH HTF (dilarang lawan HTF). "
                "Korelasi: Real Yield (DFII10), US02Y, US10Y & DXY TURUN = Bullish XAUUSD & BTCUSDT; UNRATE naik = Dovish = Bullish. "
                "Risk 0.5%-2% per trade (maks 5% A+), 1-3 layer, 3 TP + geser SL ke BEP+1 setelah TP1 kena, maksimal 3x/sesi, skor min 75/100."
            ),
            category="TRADER_HABIT",
            symbol="XAUUSD,BTCUSDT",
            credibility_score=100,
        )

    def build_brain_context(self, user_query: str, detected_urls: Optional[List[str]] = None) -> str:
        sections: List[str] = []

        # 1. Baca URL jika dikirim user
        urls = detected_urls or re.findall(r"https?://[^\s<>\"']+", user_query or "")
        for u in urls[:2]:
            dig = self.reader.read_and_digest(u, save_to_memory=True)
            if dig.get("ok"):
                au = dig["audit"]
                sections.append(
                    f"[ARTIKEL_WEB_DIBACA]:\n"
                    f"- Judul: {dig['title']}\n"
                    f"- Validasi Sumber: {au['official_source']} | Status: {au['tier']} | Skor: {au['credibility_score']}/100\n"
                    f"- Isi Teks Bersih: {dig['excerpt'][:1200]}"
                )

        # 2. Peta Teknikal Top-Down 9 Timeframe (MON1 -> M1 Mikro Entry) + Status Anti-Kebalik
        try:
            mtf_9 = get_all_timeframes_snapshot()
            if mtf_9:
                sections.append("[TEKNIKAL_TOP_DOWN_9_TIMEFRAME_MON1_SAMPAI_M1]:\n" + mtf_9[:2400])
        except Exception:
            pass

        # 3. Jejak Data Historis Makro (Kronologis Lama -> Terbaru) & Riwayat Setup DB
        try:
            macro_hist = get_macro_history_trajectory()
            recent_db = get_recent_setups_history(limit=5)
            sections.append(
                "[JEJAK_HISTORI_MAKRO_KRONOLOGIS_LAMA_KE_BARU]:\n"
                + macro_hist[:1400]
                + "\n\n[RIWAYAT_SETUP_&_ANALISA_DATABASE]:\n"
                + recent_db[:900]
            )
        except Exception:
            pass

        # 4. Global Capital & Liquidity Rotation
        try:
            rot = self.rotation.scan_rotation()
            if rot:
                sections.append("[GLOBAL_CAPITAL_&_LIQUIDITY_ROTATION]:\n" + json.dumps(rot, default=str)[:1100])
        except Exception:
            pass

        # 5. Memori Jangka Panjang & Kebiasaan Trader
        recalled = self.memory.recall(user_query, limit=5)
        if recalled:
            mem_lines = [
                f"- [{m['created_wib']} | {m['category']} | {m['symbol']}] {m['topic']}: {m['content'][:260]}"
                for m in recalled
            ]
            sections.append("[MEMORI_JANGKA_PANJANG_&_HABIT_TRADER]:\n" + "\n".join(mem_lines))

        # 6. Protokol Keras Anti-Kebalik
        sections.append(
            "[PROTOKOL_KERAS_ANTI_KEBALIK_&_PEMBACAAN_DATA]:\n"
            "- Bandingkan data historis dari periode terlama ke terbaru + riwayat setup sebelumnya untuk melihat arah condong saat ini (Continuation vs Reversal).\n"
            "- Pastikan korelasi makro tidak terbalik: Yield & DXY turun = Bullish XAUUSD & BTC; Yield & DXY naik = Bearish XAUUSD & BTC.\n"
            "- Hierarki 9 TF: MON1-H4 adalah kompas utama; H1-M15 zona POI/OB/FVG; M5-M1 HANYA untuk mikro entry yang SEARAH HTF. Jika M1 berlawanan dengan HTF, wajib berstatus WAIT / BELUM SINKRON."
        )

        return "\n\n".join(sections)[:6800]


_BRAIN_SINGLETON: Optional[AgentBrain] = None


def get_agent_brain() -> AgentBrain:
    global _BRAIN_SINGLETON
    if _BRAIN_SINGLETON is None:
        _BRAIN_SINGLETON = AgentBrain()
    return _BRAIN_SINGLETON


def research_and_analyze(user_query: str, mode: str = "general") -> str:
    br = get_agent_brain()
    ts = now_wib_str()
    ctx = br.build_brain_context(user_query)
    clean_q = re.sub(r"https?://[^\s<>\"']+", "", user_query).strip() or "XAUUSD BTCUSD gold bitcoin macro news"
    search_query = f"{clean_q} gold XAUUSD bitcoin macro Fed" if mode == "pre_data" else clean_q
    realtime_news = search_realtime_web(search_query, max_items=6)

    sys_prompt = (
        "Kamu adalah otak analitis utama QUANT AGENT LANG-247 (fokus XAUUSD dan BTCUSDT). "
        "Gaya bahasa Indonesia santai, lugas, tajam seperti partner meja quant/prop trader. "
        "Wajib patuhi aturan anti-kebalik: baca data kronologis lama->terbaru, validasi korelasi makro, "
        "dan bedah Top-Down 9 Timeframe MON1 -> W1 -> D1 -> H4 -> H1 -> M30 -> M15 -> M5 -> M1 Mikro Entry."
    )
    user_prompt = (
        f"WAKTU SAAT INI: {ts}\nMODE: {mode.upper()}\nFOKUS TRADER: {user_query}\n\n"
        f"{ctx}\n\n=== BERITA REALTIME TERVERIFIKASI ===\n{realtime_news}\n\n"
        "Berikan ringkasan padat: (1) Audit Arah Histori->Realtime & Validasi Korelasi, "
        "(2) Peta 9 TF & Skenario XAUUSD, (3) Peta 9 TF & Skenario BTCUSDT, "
        "(4) Keputusan Tegas Eksekusi / Rem SOP (skor >= 75, Sweep+MSS+FVG di Killzone, risk 0.5-2%, 3 TP + BEP+1)."
    )
    res = call_gemini_brain(sys_prompt, user_prompt)
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO research_logs (mode, query, summary, created_at) VALUES (?, ?, ?, ?)",
                (mode, user_query[:300], res[:4000], ts),
            )
            conn.commit()
    except Exception:
        pass
    return res


if __name__ == "__main__":
    br = get_agent_brain()
    print("=== VERIFIKASI INTEGRASI TELEGRAM + 9TF + HISTORI ===")
    sample_ctx = br.build_brain_context("Audit histori ke realtime dan analisa 9 timeframe MON1 sampai M1 XAUUSD BTCUSDT")
    print(f"Panjang Konteks Terintegrasi: {len(sample_ctx)} karakter")
    print(sample_ctx[:1800])
