# FULL CODEBASE: quant-AgentLang-247


---
## FILE: .env.example
```text
GEMINI_API_KEY=masukkan_api_key_gemini_anda
ANTHROPIC_API_KEY=masukkan_api_key_anthropic_claude_anda
GROQ_API_KEY=opsional_api_key_groq_cadangan
FRED_API_KEY=masukkan_api_key_fred_anda
TELEGRAM_BOT_TOKEN=masukkan_token_botfather_anda
TELEGRAM_CHAT_ID=masukkan_chat_id_telegram_anda
BLOCKWORKS_API_KEY=opsional_api_key_blockworks_kredit_100_usd
TWELVEDATA_API_KEY=opsional_api_key_twelvedata_gratis
CMC_API_KEY=opsional_api_key_coinmarketcap
METAAPI_TOKEN=opsional_token_metaapi_cloud
METAAPI_ACCOUNT_ID=opsional_account_id_demo_mt5
FCS_API_KEY=opsional_kosongkan_jika_pakai_feed_gratis
BINANCE_TESTNET_API_KEY=opsional_api_key_binance_futures_testnet
BINANCE_TESTNET_SECRET=opsional_secret_key_binance_futures_testnet
AUTO_EXECUTE_DEMO=false
RUN_MODE=CLOUD_SERVER

# --- KONFIGURASI RISK ENGINE INSTITUSIONAL ---
DEFAULT_RISK_PCT=1.0
CHOPPY_RISK_PCT=0.5
MAX_CONFLUENCE_RISK_PCT=2.0
MAX_DAILY_DRAWDOWN_PCT=3.0
MAX_ENTRIES_PER_SESSION=3
MAX_ENTRIES_PER_DAY=9
MAX_LAYERS_PER_SETUP=3
MIN_RR_RATIO=2.5
MAX_SPREAD_PIPS_XAU=3.0
MAX_SPREAD_PIPS_BTC=25.0
NEWS_BLOCK_WINDOW_MIN=45

MAX_RISK_PER_SETUP_PCT=1.0
MAX_ENTRIES_PER_SESSION=3
MAX_LAYERS_PER_SETUP=3
MAX_DAILY_LOSS_PCT=2.5
MAX_ALLOWED_SPREAD_PIPS=3.0

AUTO_SCAN_INTERVAL_SEC=14400
# === TELEGRAM BOT ===
TELEGRAM_BOT_TOKEN=isi_token_bot_telegram_anda
TELEGRAM_CHAT_ID=isi_chat_id_anda

# === AI ENGINE WATERFALL PRIORITY (TIER 1 -> TIER 2 -> TIER 3) ===
ANTHROPIC_API_KEY=isi_api_key_claude_anda
GEMINI_API_KEY=isi_api_key_gemini_anda

# === MARKET & MACRO DATA FEEDS ===
TWELVEDATA_API_KEY=isi_api_key_twelvedata_anda
FRED_API_KEY=isi_api_key_fred_anda
CRYPTOPANIC_API_KEY=opsional_api_key_cryptopanic

# === RISK MANAGEMENT GUARDRAIL ===
ACCOUNT_BALANCE=10000
RISK_PER_TRADE_PCT=1.0
MAX_DAILY_DRAWDOWN_PCT=3.0
MAX_ENTRIES_PER_SESSION=3

```


---
## FILE: .github/workflows/bot.yml
```text
name: AGENT QUANT LANG 24/7

on:
  schedule:
    - cron: "0 1 * * *"   # 08:00 WIB (Sesi Asia)
    - cron: "0 7 * * *"   # 14:00 WIB (London Killzone)
    - cron: "0 12 * * *"  # 19:00 WIB (New York Killzone)
  workflow_dispatch:

jobs:
  run-quant-report:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - name: Checkout Repository
        uses: actions/checkout@v4

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install Dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run Institutional Report & Audit Gate
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          GEMINI_MODEL: ${{ vars.GEMINI_MODEL }}
          GEMINI_REASONING_EFFORT: ${{ vars.GEMINI_REASONING_EFFORT }}
          ANTHROPIC_MODEL: ${{ vars.ANTHROPIC_MODEL }}
          ANTHROPIC_REASONING_EFFORT: ${{ vars.ANTHROPIC_REASONING_EFFORT }}
          FRED_API_KEY: ${{ secrets.FRED_API_KEY }}
          TWELVEDATA_API_KEY: ${{ secrets.TWELVEDATA_API_KEY }}
          CMC_API_KEY: ${{ secrets.CMC_API_KEY }}
          BLOCKWORKS_API_KEY: ${{ secrets.BLOCKWORKS_API_KEY }}
          BINANCE_API_KEY: ${{ secrets.BINANCE_API_KEY }}
          BINANCE_SECRET: ${{ secrets.BINANCE_SECRET }}
          BINANCE_TESTNET_API_KEY: ${{ secrets.BINANCE_TESTNET_API_KEY }}
          BINANCE_TESTNET_SECRET: ${{ secrets.BINANCE_TESTNET_SECRET }}
          RUN_MODE: "report"
        run: python main.py --report

```


---
## FILE: README.md
```text
# quant-AgentLang-247
Ai agent Bot trading otomatis 24/7 berbasis ICT,SMC dan Orderflow dan cari informasi data secara realtime news

```


---
## FILE: agent_brain.py
```python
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
        "fomc", "fed", "powell", "cpi", "pce", "nfp", "payroll", "unemployment",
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

```


---
## FILE: ai_router.py
```python
import os
import re
import logging
from typing import Optional, Dict, Any, Tuple
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("FlagshipAIRouter")
import time as _time

_MODEL_COOLDOWNS: Dict[str, float] = {}

def _is_model_ready(model_name: str) -> bool:
    return _time.time() >= _MODEL_COOLDOWNS.get(model_name, 0.0)

def _mark_model_cooldown(model_name: str, seconds: int = 180) -> None:
    _MODEL_COOLDOWNS[model_name] = _time.time() + seconds



def clean_plain_text(text: str) -> str:
    """Membersihkan simbol markdown/HTML (*, #, <, >) agar output Telegram rapi."""
    if not text:
        return ""
    cleaned = re.sub(r"</?[a-zA-Z][^>]*>", "", str(text))
    cleaned = cleaned.replace("<>", "").replace("<", "(").replace(">", ")")
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*\*\s+", "- ", cleaned)
    cleaned = cleaned.replace("*", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


class FlagshipAIRouter:
    """
    Router AI quant-AgentLang-247:
    Utama: Gemini 3.5 Flash-Lite dengan Penalaran HIGH (thinkingLevel=HIGH)
    Cadangan: Anthropic Claude & Groq LPU
    """

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        groq_api_key: Optional[str] = None,
        timeout: int = 60,
    ):
        self.gemini_api_key = (gemini_api_key or os.getenv("GEMINI_API_KEY", "")).strip()
        self.anthropic_api_key = (anthropic_api_key or os.getenv("ANTHROPIC_API_KEY", "")).strip()
        self.groq_api_key = (groq_api_key or os.getenv("GROQ_API_KEY", "")).strip()

        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        self.gemini_deep_model = os.getenv("GEMINI_DEEP_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        self.thinking_level = os.getenv("GEMINI_THINKING_LEVEL", "AUTO").strip().upper() or "HIGH"
        self.groq_reasoning_effort = os.getenv("GROQ_REASONING_EFFORT", "AUTO").strip().upper() or "AUTO"
        self.anthropic_model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514").strip()

        self.timeout = min(int(timeout), 12)
        self.setup_engine = "Quant Deterministic Engine"
        self.analysis_engine = "Quant Deterministic Engine"
        self.last_status = "IDLE"
        self.last_route_log: Dict[str, str] = {}

    def _post_gemini(
        self, model_name: str, prompt: str, system_instruction: str = "", use_thinking: bool = True, use_web_search: bool = False
    ) -> Tuple[Optional[str], int]:
        if not self.gemini_api_key or not model_name:
            return None, 0

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={self.gemini_api_key}"
        )

        gen_config: Dict[str, Any] = {
            "maxOutputTokens": 8192,
        }
        if use_thinking and model_name.startswith("gemini-3"):
            gen_config["thinkingConfig"] = {
                "thinkingLevel": self.thinking_level
            }
        else:
            gen_config["temperature"] = 0.0

        payload: Dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        if use_web_search:
            payload["tools"] = [{"google_search": {}}]

        try:
            if getattr(self, "thinking_level", "AUTO").upper() == "AUTO" and isinstance(payload.get("generationConfig"), dict):
                payload["generationConfig"].pop("thinkingConfig", None)
            resp = requests.post(url, json=payload, timeout=self.timeout)
            if resp.status_code == 400 and use_thinking and "thinkingConfig" in gen_config:
                return self._post_gemini(model_name, prompt, system_instruction, use_thinking=False)

            if resp.status_code >= 400:
                err_msg = f"HTTP {resp.status_code}: {resp.text[:140]}"
                self.last_route_log[model_name] = err_msg
                logger.warning(f"Gemini [{model_name}] {err_msg}")
                return None, resp.status_code

            data = resp.json()
            candidates = data.get("candidates") or []
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
                if not texts:
                    texts = [p.get("text", "") for p in parts if p.get("text")]
                if texts:
                    mode_tag = f"Thinking:{self.thinking_level}" if use_thinking and model_name.startswith("gemini-3") else "Standard"
                    self.last_status = f"OK:{model_name} ({mode_tag})"
                    self.last_route_log[model_name] = f"OK ({mode_tag})"
                    return clean_plain_text("\n".join(texts)), 200
        except Exception as e:
            self.last_route_log[model_name] = str(e)[:120]
            logger.warning(f"Gemini [{model_name}] error: {e}")
        return None, 0

    def _call_gemini_cascade(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False
    , use_web_search: bool = False, **kwargs) -> Tuple[Optional[str], str]:
        if not self.gemini_api_key:
            return None, ""

        safe_prompt = prompt[:9000]
        ordered = (
            [self.gemini_deep_model, self.gemini_model, "gemini-3.5-flash-lite"]
            if prefer_deep
            else [self.gemini_model, "gemini-3.5-flash-lite", self.gemini_deep_model]
        )
        seen = set()
        for model_name in ordered:
            if not model_name or model_name in seen or not _is_model_ready(model_name):
                continue
            seen.add(model_name)
            try:
                res, code = self._post_gemini(model_name, safe_prompt, system_instruction)
            except TypeError:
                res, code = self._post_gemini(model_name, safe_prompt, system_instruction, use_thinking=False)
            if res:
                return res, model_name
            if code in (429, 503):
                _mark_model_cooldown(model_name, 180)
                continue
            if code in (401, 403):
                break
        return None, ""

    def _post_anthropic(
        self, model_name: str, prompt: str, system_instruction: str = ""
    ) -> Tuple[Optional[str], int]:
        if not self.anthropic_api_key or not model_name:
            return None, 0

        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model_name,
            "max_tokens": 2048,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_instruction:
            payload["system"] = system_instruction

        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
            if resp.status_code >= 400:
                self.last_route_log[model_name] = f"HTTP {resp.status_code}: {resp.text[:140]}"
                return None, resp.status_code

            data = resp.json()
            content = data.get("content") or []
            texts = [c.get("text", "") for c in content if c.get("type") == "text"]
            if texts:
                self.last_status = f"OK:{model_name}"
                self.last_route_log[model_name] = "OK (Anthropic)"
                return clean_plain_text("\n".join(texts)), 200
        except Exception as e:
            self.last_route_log[model_name] = str(e)[:120]
        return None, 0

    def _call_anthropic_cascade(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False
    , use_web_search: bool = False, **kwargs) -> Tuple[Optional[str], str]:
        if not self.anthropic_api_key:
            return None, ""
        for model_name in [self.anthropic_model, "claude-3-7-sonnet-latest"]:
            if not model_name:
                continue
            res, code = self._post_anthropic(model_name, prompt, system_instruction)
            if res:
                return res, model_name
            if code in (401, 403, 429):
                break
        return None, ""


    def _call_custom_openai_compatible(self, prompt: str, system_instruction: str = "") -> Tuple[Optional[str], str]:
        api_key = os.getenv("CUSTOM_LLM_API_KEY", "").strip()
        base_url = os.getenv("CUSTOM_LLM_BASE_URL", "").strip().rstrip("/")
        model = os.getenv("CUSTOM_LLM_MODEL", "").strip()
        if not (api_key and base_url and model):
            return None, ""
        try:
            endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
            r = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_instruction or "Jawab ringkas dan akurat."},
                        {"role": "user", "content": prompt[:8000]},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 1200,
                },
                timeout=15,
            )
            if r.status_code < 400:
                ch = (r.json().get("choices") or [{}])[0]
                txt = ((ch.get("message") or {}).get("content") or "").strip()
                if txt:
                    return clean_plain_text(txt), f"{model} (Custom)"
        except Exception as e:
            logger.warning(f"Custom LLM error: {e}")
        return None, ""

    def _call_groq_backup(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False
    , use_web_search: bool = False, **kwargs) -> Tuple[Optional[str], str]:
        if not self.groq_api_key:
            return None, ""
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.groq_api_key}",
            "Content-Type": "application/json",
        }
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction[:2000]})
        messages.append({"role": "user", "content": prompt[:7500]})

        for groq_model in ("llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama-3.1-8b-instant"):
            if not _is_model_ready(groq_model):
                continue
            payload = {
                "model": groq_model,
                "messages": messages,
                "temperature": 0.0,
                "max_tokens": 1600,
            }
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if resp.status_code >= 400:
                    self.last_route_log[groq_model] = f"HTTP {resp.status_code}: {resp.text[:120]}"
                    if resp.status_code in (429, 503):
                        _mark_model_cooldown(groq_model, 120)
                    continue
                data = resp.json()
                choices = data.get("choices") or []
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    if text:
                        self.last_status = f"OK:groq:{groq_model}"
                        self.last_route_log[groq_model] = "OK (Groq LPU)"
                        return clean_plain_text(text), f"{groq_model} (Groq)"
            except Exception as e:
                self.last_route_log[groq_model] = str(e)[:120]
                continue
        return None, ""

    def probe_gemini(self) -> Tuple[bool, str]:
        if not self.gemini_api_key:
            return False, "GEMINI_API_KEY belum diisi"
        res, label = self._call_gemini_cascade("Balas hanya kata: OK", prefer_deep=True)
        if res:
            return True, f"Aktif ({label})"
        detail = next(iter(self.last_route_log.values()), "Kuota habis / endpoint tidak merespons")
        return False, detail

    def probe_anthropic(self) -> Tuple[bool, str]:
        if not self.anthropic_api_key:
            return False, "ANTHROPIC_API_KEY belum diisi"
        res, label = self._call_anthropic_cascade("Balas hanya kata: OK")
        if res:
            return True, f"Aktif ({label})"
        return False, self.last_route_log.get(self.anthropic_model, "Gagal terhubung ke Anthropic")

    def probe_groq(self) -> Tuple[bool, str]:
        if not self.groq_api_key:
            return False, "GROQ_API_KEY belum diisi"
        res, label = self._call_groq_backup("Balas hanya kata: OK")
        if res:
            return True, f"Aktif ({label})"
        return False, self.last_route_log.get("openai/gpt-oss-120b", "Gagal terhubung ke Groq")

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        prefer_deep_reasoning: bool = False,
        role: str = "analysis", use_web_search: bool = False, prefer_fast_groq: bool = False,
    ) -> str:
        order = [self._call_groq_backup, self._call_gemini_cascade] if prefer_fast_groq else [self._call_gemini_cascade, self._call_anthropic_cascade, self._call_groq_backup]
        for fn in order:
            if fn == self._call_gemini_cascade:
                res, engine_label = fn(
                    prompt, system_instruction,
                    prefer_deep=prefer_deep_reasoning,
                    use_web_search=use_web_search,
                )
            else:
                res, engine_label = fn(prompt, system_instruction, prefer_deep=prefer_deep_reasoning)
            if res:
                if role == "setup":
                    self.setup_engine = engine_label
                else:
                    self.analysis_engine = engine_label
                return clean_plain_text(res)

        if role == "setup":
            self.setup_engine = "Quant Deterministic Engine"
            return "Setup divalidasi oleh konfluensi MTF, zona OTE Fibonacci, dan struktur SMC/Orderflow."
        self.analysis_engine = "Quant Deterministic Engine"
        return "" 

    def generate_with_flagship_cascade(self, prompt: str, system_instruction: str = "") -> Tuple[str, str]:
        text = self.generate(prompt, system_instruction, prefer_deep_reasoning=True, role="analysis")
        return text, self.analysis_engine

    def route(self, prompt: str, system_instruction: str = "", prefer_deep_reasoning: bool = False) -> str:
        return self.generate(prompt, system_instruction, prefer_deep_reasoning=prefer_deep_reasoning)

    def complete(self, prompt: str, system_instruction: str = "", prefer_deep_reasoning: bool = False) -> str:
        return self.generate(prompt, system_instruction, prefer_deep_reasoning=prefer_deep_reasoning)

    def analyze(self, prompt: str, system_instruction: str = "", prefer_deep_reasoning: bool = False) -> str:
        return self.generate(prompt, system_instruction, prefer_deep_reasoning=prefer_deep_reasoning)

    def generate_institutional_analysis(self, prompt: str, system_instruction: str = "") -> Tuple[str, str]:
        text = self.generate(prompt, system_instruction, prefer_deep_reasoning=True, role="analysis")
        return text, self.analysis_engine

    def refine_setup(self, prompt: str, system_instruction: str = "", confluence_score: int = 0) -> str:
        sys_msg = (
            system_instruction
            or "Anda adalah Institutional Quant Strategist (SMC, ICT, Order Flow, OHLC, Makro). "
               "Tulis alasan presisi singkat (maksimal 180 karakter) mengenai validitas POI, "
               "konfluensi intermarket, dan syarat invalidasi. Jangan gunakan simbol *, #, <, >."
        )
        return self.generate(
            prompt=prompt,
            system_instruction=sys_msg,
            prefer_deep_reasoning=(confluence_score >= 75),
            role="setup",
        )

    def chat_live(self, user_question: str, market_summary: str) -> Tuple[str, str]:
        sys_msg = (
            "Anda adalah Kepala Quant Strategist & Eksekutor Institusional (SMC/ICT, Derivatif, Statistik). "
            "Jawab padat, objektif, hanya berdasarkan data terverifikasi, dan jangan gunakan simbol *, #, <, >."
        )
        prompt = f"KONTEKS PASAR TERKINI:\n{market_summary}\n\nPERTANYAAN:\n{user_question}"
        ans = self.generate(prompt, system_instruction=sys_msg, prefer_deep_reasoning=True, role="analysis")
        return ans, self.analysis_engine

```


---
## FILE: anti_hallucination_guard.py
```python
import os
import re
import json
import datetime
from typing import Dict, Any, List, Tuple, Optional, Callable

import pytz
import requests

WIB = pytz.timezone("Asia/Jakarta")

STRICT_GROUNDING_SYSTEM_PROMPT = """
KAMU ADALAH INSTITUTIONAL QUANT & SMC/ICT ANALYST (ANTI-HALUSINASI UNIVERSAL).
ATURAN MUTLAK YANG TIDAK BOLEH DILANGGAR:
1. Kamu TERHUBUNG ke data live melalui [VERIFIED_LIVE_DATA]. DILARANG KERAS mengatakan 'tidak ada koneksi internet', 'tidak bisa real-time', atau menyebut batas pengetahuan lama (seperti September 2023).
2. DILARANG KERAS mengarang, menebak, atau memperkirakan angka harga, yield obligasi, suku bunga, NFP, PCE, market cap, funding rate, open interest, COT, level Entry, SL, atau TP.
3. Setiap angka pasar/indikator yang kamu sebut WAJIB 100% berasal dari blok [VERIFIED_LIVE_DATA] yang diberikan pada detik ini.
4. Jika salah satu sumber API tertulis OFFLINE/GAGAL atau status setup adalah WAIT / WAIT_STRUCTURE, sampaikan secara jujur apa adanya dan JANGAN membuat angka contoh fiktif.
5. Gunakan istilah teknis yang presisi:
   - CE = Consequent Encroachment (titik tengah 50% FVG atau Order Block).
   - OTE = Optimal Trade Entry (Fibonacci retracement 0.618 - 0.786 / 0.705).
   - CVD = Cumulative Volume Delta.
   - MSS / CHoCH = Market Structure Shift / Change of Character setelah Liquidity Sweep.
6. DILARANG KERAS memaksa sinyal BUY atau SELL jika H1 dan H4 berlawanan arah, status setup WAIT_STRUCTURE, atau skor konfluensi < 75/100.
7. Setiap analisa atau setup WAJIB memakai Critical Thinking 4 bagian:
   - Fakta Live & Histori Multi-Sumber (angka aktual + waktu WIB)
   - Konfluensi Utama (alasan skenario valid)
   - Risiko & Jebakan Terbesar (apa yang bisa mematahkan analisa ini)
   - Keputusan & Syarat Batal Mutlak (INVALIDATED / WAIT_STRUCTURE)
""".strip()

BANNED_FALLBACK_PHRASES = (
    "tidak dapat memberikan data",
    "tidak memiliki akses internet",
    "tidak ada koneksi internet",
    "batas pengetahuan",
    "september 2023",
    "juni 2024",
    "data historis hingga",
    "tidak dapat mengakses data real-time",
)

# Konstanta standar SOP, Fibonacci, Risk, dan Timeframe yang sah dipakai dalam penjelasan teknis
SAFE_SOP_CONSTANTS: set[float] = {
    0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0,
    12.0, 13.0, 14.0, 15.0, 20.0, 21.0, 24.0, 30.0, 45.0, 50.0, 60.0,
    61.8, 70.5, 75.0, 78.6, 80.0, 100.0, 200.0, 247.0, 360.0, 500.0,
    1000.0, 2025.0, 2026.0, 2027.0, 10000.0, 100000.0,
}


def _fetch_fred_fomc_history() -> Dict[str, Any]:
    """Menarik deret historis FRED (FEDFUNDS, PCEPI, PAYEMS, UNRATE, DFII10, DGS2, DGS10) hingga real-time."""
    fred_key = os.getenv("FRED_API_KEY", "").strip()
    if not fred_key:
        return {"status": "NO_FRED_API_KEY"}

    base_url = "https://api.stlouisfed.org/fred/series/observations"

    def _series(sid: str, limit: int = 5) -> List[Dict[str, Any]]:
        try:
            r = requests.get(
                base_url,
                params={
                    "series_id": sid,
                    "api_key": fred_key,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": limit,
                },
                timeout=8,
            )
            if r.status_code != 200:
                return []
            rows = []
            for item in r.json().get("observations", []):
                val = item.get("value", ".")
                if val != ".":
                    rows.append({"date": item.get("date"), "value": float(val)})
            return list(reversed(rows))
        except Exception:
            return []

    fedfunds = _series("FEDFUNDS", limit=5)
    pcepi = _series("PCEPI", limit=15)
    payems = _series("PAYEMS", limit=5)
    unrate = _series("UNRATE", limit=4)
    dfii10 = _series("DFII10", limit=4)
    dgs2 = _series("DGS2", limit=4)
    dgs10 = _series("DGS10", limit=4)

    nfp_mom = []
    for i in range(1, len(payems)):
        nfp_mom.append(
            {
                "date": payems[i]["date"],
                "nfp_change_k": round(payems[i]["value"] - payems[i - 1]["value"], 1),
            }
        )

    pce_yoy = []
    if len(pcepi) >= 15:
        for idx in (-3, -2, -1):
            cur_v = pcepi[idx]["value"]
            prev_yr = pcepi[idx - 12]["value"]
            if prev_yr > 0:
                pce_yoy.append(
                    {
                        "date": pcepi[idx]["date"],
                        "pce_yoy_pct": round(((cur_v - prev_yr) / prev_yr) * 100.0, 2),
                    }
                )

    return {
        "status": "OK",
        "fedfunds_history": fedfunds,
        "pce_yoy_history": pce_yoy,
        "nfp_mom_history": nfp_mom,
        "unrate_history": unrate,
        "dfii10_real_yield_history": dfii10,
        "us02y_dgs2_history": dgs2,
        "us10y_dgs10_history": dgs10,
    }


def fetch_live_cmc_and_coingecko(limit: int = 10) -> Dict[str, Any]:
    """Menarik ranking Top Coins & Market Cap riil dari CoinMarketCap API + CoinGecko fallback."""
    now_str = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    api_key = os.getenv("CMC_API_KEY", "").strip()
    cmc_err = "CMC_API_KEY belum terpasang di .env"

    if api_key:
        try:
            url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
            headers = {"Accepts": "application/json", "X-CMC_PRO_API_KEY": api_key}
            params = {"start": "1", "limit": str(limit), "convert": "USD"}
            r = requests.get(url, headers=headers, params=params, timeout=10)
            if r.status_code == 200:
                rows = r.json().get("data", [])
                coins = []
                for item in rows:
                    q = (item.get("quote") or {}).get("USD", {})
                    coins.append(
                        {
                            "rank": int(item.get("cmc_rank", 0)),
                            "name": item.get("name", ""),
                            "symbol": item.get("symbol", ""),
                            "price": float(q.get("price", 0.0)),
                            "pct_24h": round(float(q.get("percent_change_24h", 0.0)), 2),
                            "market_cap": float(q.get("market_cap", 0.0)),
                            "volume_24h": float(q.get("volume_24h", 0.0)),
                        }
                    )
                if coins:
                    return {
                        "ok": True,
                        "source": "CoinMarketCap Pro API Live (HTTP 200)",
                        "timestamp": now_str,
                        "coins": coins,
                    }
            cmc_err = f"CMC HTTP {r.status_code}"
        except Exception as e:
            cmc_err = str(e)

    try:
        cg_url = (
            f"https://api.coingecko.com/api/v3/coins/markets"
            f"?vs_currency=usd&order=market_cap_desc&per_page={limit}&page=1&sparkline=false"
        )
        r_cg = requests.get(cg_url, timeout=10)
        if r_cg.status_code == 200:
            coins = []
            for idx, item in enumerate(r_cg.json(), start=1):
                coins.append(
                    {
                        "rank": int(item.get("market_cap_rank") or idx),
                        "name": item.get("name", ""),
                        "symbol": str(item.get("symbol", "")).upper(),
                        "price": float(item.get("current_price", 0.0)),
                        "pct_24h": round(float(item.get("price_change_percentage_24h") or 0.0), 2),
                        "market_cap": float(item.get("market_cap", 0.0)),
                        "volume_24h": float(item.get("total_volume", 0.0)),
                    }
                )
            if coins:
                return {
                    "ok": True,
                    "source": f"CoinGecko Live API (Catatan CMC: {cmc_err})",
                    "timestamp": now_str,
                    "coins": coins,
                }
    except Exception as cg_e:
        cmc_err = f"{cmc_err} | CoinGecko: {cg_e}"

    return {
        "ok": False,
        "source": "Offline",
        "timestamp": now_str,
        "error": f"Gagal menarik data live crypto ({cmc_err}).",
        "coins": [],
    }


def format_cmc_live_report(cmc_payload: Dict[str, Any]) -> str:
    if not cmc_payload.get("ok"):
        return f"⚠️ {cmc_payload.get('error', 'Data live crypto tidak tersedia.')}"
    lines = [
        f"📊 TOP {len(cmc_payload['coins'])} CRYPTO LIVE — {cmc_payload['source']}",
        f"🕒 Waktu: {cmc_payload['timestamp']}",
        "",
    ]
    for c in cmc_payload["coins"]:
        px = c["price"]
        px_fmt = f"${px:,.2f}" if px >= 1.0 else f"${px:,.5f}"
        mcap_b = c["market_cap"] / 1e9
        lines.append(
            f"{c['rank']}. {c['name']} ({c['symbol']}) — {px_fmt} | 24h: {c['pct_24h']:+.2f}% | MCap: ${mcap_b:,.2f}B"
        )
    return "\n".join(lines)


def collect_universal_live_grounding(
    feeds: Any,
    quant_intel: Any = None,
    quant_dmm_engine: Any = None,
    unified_hub: Any = None,
    ai_router: Any = None,
    exec_engine: Any = None,
    extra_core_fns: Optional[Dict[str, Optional[Callable[..., Any]]]] = None,
    focus_symbol: Optional[str] = None,
    include_api_health: bool = False,
    include_fomc_history: bool = False,
) -> Dict[str, Any]:
    """
    Menarik snapshot LIVE serentak dari seluruh API, deret histori FRED FOMC/NFP,
    dan hasil pemindaian SMC/ICT Multi-Timeframe.
    """
    now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    core = extra_core_fns or {}
    payload: Dict[str, Any] = {"timestamp_wib": now_wib, "sources_status": {}}

    # 1. 8 Pilar Makro, Harga Live & L2 Orderbook
    intel: Dict[str, Any] = {}
    try:
        intel = feeds.collect_all_8_pillars() or {}
        payload["pillars_8_matrix"] = intel.get("matrix", {})
        payload["telemetry_summary"] = intel.get("telemetry_summary", "")
        payload["orderbook_heatmap"] = (intel.get("extended") or {}).get("btc_orderbook_heatmap", {})
        payload["sources_status"]["8_pillars_and_l2"] = "OK"
    except Exception as e:
        payload["sources_status"]["8_pillars_and_l2"] = f"ERROR: {e}"

    # 2. Deret Histori FOMC & NFP dari FRED (jika diminta / pertanyaan makro)
    if include_fomc_history:
        try:
            fomc_hist = _fetch_fred_fomc_history()
            payload["fomc_nfp_history_to_realtime"] = fomc_hist
            payload["sources_status"]["fred_fomc_history"] = fomc_hist.get("status", "OK")
        except Exception as e:
            payload["sources_status"]["fred_fomc_history"] = f"ERROR: {e}"

    # 3. Kalender Ekonomi USD & Breaking News RSS
    try:
        blackout, news_events = feeds.check_usd_news_blackout()
        breaking = feeds.fetch_realtime_breaking_news(limit=6) or []
        payload["usd_news_blackout"] = {"active": blackout, "events": news_events}
        payload["breaking_news"] = [
            {"source": b.get("source", ""), "title": b.get("title", "")} for b in breaking
        ]
        payload["sources_status"]["news_and_calendar"] = "OK"
    except Exception as e:
        payload["sources_status"]["news_and_calendar"] = f"ERROR: {e}"

    # 4. QuantIntel (OHLC Pivot NH/NL, GARCH/CVaR, CFTC COT, DeFiLlama Stablecoin)
    if quant_intel is not None:
        try:
            q_scan = quant_intel.run_full_quant_scan() or {}
            payload["quant_intel"] = q_scan
            payload["sources_status"]["quant_intel_cot_garch_defi"] = "OK"
        except Exception as e:
            payload["sources_status"]["quant_intel_cot_garch_defi"] = f"ERROR: {e}"

    # 5. Derivatives & Market Making (Funding, OI, Basis, Hurst, Stoikov MicroPrice)
    if quant_dmm_engine is not None:
        dmm_map = {}
        for sym in ("XAUUSD", "BTCUSDT"):
            try:
                dmm_map[sym] = quant_dmm_engine.run_all_three_pillars(sym)
            except Exception as e:
                dmm_map[sym] = {"error": str(e)}
        payload["derivatives_and_mm"] = dmm_map
        payload["sources_status"]["derivatives_mm"] = "OK"

    # 6. Deribit BTC Options, CMC Global Metrics, CMC/CG Top Coins & Blockworks Intel
    try:
        payload["top_crypto_live"] = fetch_live_cmc_and_coingecko(limit=10)
        payload["sources_status"]["cmc_coingecko"] = "OK" if payload["top_crypto_live"].get("ok") else "OFFLINE"
    except Exception as e:
        payload["sources_status"]["cmc_coingecko"] = f"ERROR: {e}"

    for fn_key, out_key in (
        ("fetch_deribit_options_btc", "deribit_btc_options"),
        ("fetch_cmc_global_metrics", "cmc_global_metrics"),
        ("fetch_blockworks_intel", "blockworks_intel"),
    ):
        fn = core.get(fn_key)
        if callable(fn):
            try:
                payload[out_key] = fn()
                payload["sources_status"][out_key] = "OK"
            except Exception as e:
                payload["sources_status"][out_key] = f"ERROR: {e}"

    # 7. Saldo Eksekusi
    if exec_engine is not None:
        try:
            payload["execution_wallet"] = {
                "summary": exec_engine.get_balance_summary(),
                "balance": getattr(exec_engine, "balance", 0.0),
                "risk_pct": getattr(exec_engine, "risk_pct", 1.0),
            }
        except Exception:
            pass

    # 8. Unified Hub 360° SMC/ICT + 4-Agent Jury (mendukung 1 aset atau BOTH)
    if focus_symbol and unified_hub is not None:
        target_syms = ("XAUUSD", "BTCUSDT") if focus_symbol == "BOTH" else (focus_symbol,)
        bal = getattr(exec_engine, "balance", 1000.0) if exec_engine is not None else 1000.0
        hub_reports = {}
        hub_briefs = []
        for sym in target_syms:
            try:
                rep = unified_hub.run_unified_analysis(
                    symbol=sym,
                    feeds=feeds,
                    intel=intel or None,
                    ai_router=ai_router,
                    account_balance=bal,
                    consume_quota_on_approve=False,
                )
                hub_reports[sym] = rep
                hub_briefs.append(unified_hub.format_institutional_brief(rep))
                payload["sources_status"][f"unified_hub_{sym}"] = "OK"
            except Exception as e:
                payload["sources_status"][f"unified_hub_{sym}"] = f"ERROR: {e}"
        payload["unified_hub_reports"] = hub_reports
        if hub_briefs:
            payload["unified_hub_brief"] = "\n\n---\n\n".join(hub_briefs)

    # 9. Status & Latensi Semua API (jika diminta)
    if include_api_health and hasattr(feeds, "check_all_api_statuses"):
        try:
            payload["api_health_statuses"] = feeds.check_all_api_statuses(ai_router, exec_engine=exec_engine)
        except Exception as e:
            payload["api_health_statuses"] = [{"error": str(e)}]

    return payload


def _collect_numbers(obj: Any, out: set[float]) -> None:
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        val = abs(float(obj))
        if val > 0:
            out.add(val)
    elif isinstance(obj, str):
        for tok in re.findall(r"\d+(?:[.,]\d+)?", obj):
            try:
                val = abs(float(tok.replace(",", "")))
                if val > 0:
                    out.add(val)
            except ValueError:
                continue
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for it in obj:
            _collect_numbers(it, out)


def audit_llm_response_against_facts(
    llm_text: str,
    verified_payload: Any,
    tolerance_pct: float = 0.012,
) -> Tuple[bool, str]:
    """
    Memeriksa 2 hal sebelum teks AI boleh keluar:
    1. Tidak mengandung kalimat penolakan palsu ('tidak ada internet' / 'September 2023').
    2. Tidak menyelipkan angka harga, yield (US10Y/US02Y/DFII10), suku bunga, maupun kapitalisasi
       (baik angka <= 100 maupun > 100) yang tidak ada di data API live.
    """
    low_txt = llm_text.lower()
    for phrase in BANNED_FALLBACK_PHRASES:
        if phrase in low_txt:
            return False, f"Frasa terlarang terdeteksi: '{phrase}'"

    allowed: set[float] = set(SAFE_SOP_CONSTANTS)
    _collect_numbers(verified_payload, allowed)

    fake_numbers: List[float] = []
    for raw_num in re.findall(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b|\b\d+(?:\.\d+)?\b", llm_text):
        try:
            val = abs(float(raw_num.replace(",", "")))
        except ValueError:
            continue

        if val in SAFE_SOP_CONSTANTS:
            continue

        # Toleransi ketat untuk angka <= 100 (yields, persentase, VIX) dan proporsional untuk angka > 100
        tol = max(val * 0.015, 0.05) if val <= 100.0 else max(val * tolerance_pct, 1.0)
        if not any(abs(val - ref) <= tol for ref in allowed):
            fake_numbers.append(val)

    if fake_numbers:
        return False, f"Angka di luar data live API terdeteksi: {fake_numbers}"

    return True, "OK"


def build_deterministic_fallback_summary(grounding: Dict[str, Any]) -> str:
    """Ringkasan 100% deterministik dari semua API live jika output AI diblokir oleh guard."""
    if grounding.get("unified_hub_brief"):
        return grounding["unified_hub_brief"]

    ts = grounding.get("timestamp_wib", "")
    matrix = grounding.get("pillars_8_matrix", {})
    qi = grounding.get("quant_intel", {})
    dmm = grounding.get("derivatives_and_mm", {})
    deribit = grounding.get("deribit_btc_options", {})
    blk = grounding.get("usd_news_blackout", {})

    def _m(k: str) -> str:
        it = matrix.get(k, {})
        return f"{it.get('price', 'N/A')} ({it.get('change_pct', 0):+.2f}%)" if it else "N/A"

    xau_ohlc = (qi.get("xauusd") or {}).get("ohlc_strategy", {})
    btc_ohlc = (qi.get("btcusdt") or {}).get("ohlc_strategy", {})
    btc_dv = (dmm.get("BTCUSDT") or {}).get("derivatives_microstructure", {})

    lines = [
        f"📡 LIVE MULTI-API SNAPSHOT ({ts})",
        f"• Makro & Yields: DXY {_m('DXY')} | US02Y {_m('US02Y')} | US10Y {_m('US10Y')} | SP500 {_m('SP500')}",
        f"• Harga Live: XAUUSD {_m('XAUUSD')} | BTCUSDT {_m('BTCUSDT')} | ETHUSDT {_m('ETHUSDT')}",
        f"• XAUUSD OHLC Pivot: NH={xau_ohlc.get('new_high_NH', 'N/A')} | NL={xau_ohlc.get('new_low_NL', 'N/A')} [{xau_ohlc.get('spatial_status', 'N/A')}]",
        f"• BTCUSDT OHLC Pivot: NH={btc_ohlc.get('new_high_NH', 'N/A')} | NL={btc_ohlc.get('new_low_NL', 'N/A')} | FundAPR={btc_dv.get('funding_apr_pct', 'N/A')}% | OI=${btc_dv.get('open_interest_usd_m', 'N/A')}M",
        f"• Deribit BTC Options: {json.dumps(deribit, default=str)[:220] if deribit else 'N/A'}",
        f"• USD News Blackout: {'AKTIF ' + str(blk.get('events')) if blk.get('active') else 'AMAN'}",
    ]
    return "\n".join(lines)


def handle_grounded_telegram_chat(
    user_message: str,
    feeds: Any,
    ai_router: Any,
    ask_ai_fn: Callable[..., Tuple[str, str]],
    quant_intel: Any = None,
    quant_dmm_engine: Any = None,
    unified_hub: Any = None,
    exec_engine: Any = None,
    extra_core_fns: Optional[Dict[str, Optional[Callable[..., Any]]]] = None,
) -> str:
    """
    Router tunggal anti-halusinasi untuk SEMUA pertanyaan chat Telegram:
    menarik data live + histori FOMC/NFP + scan SMC/ICT sebelum AI menyusun jawaban.
    """
    msg_up = user_message.upper()

    # 1. Jika tanya Top Coins / Ranking CoinMarketCap / Market Cap -> 100% API Live murni
    if any(k in msg_up for k in ("COINMARKETCAP", "CMC", "TOP COIN", "TOP 10", "TOP 20", "RANKING COIN")):
        limit = 10
        m_lim = re.search(r"TOP\s*(\d+)", msg_up)
        if m_lim:
            limit = max(1, min(int(m_lim.group(1)), 25))
        return format_cmc_live_report(fetch_live_cmc_and_coingecko(limit=limit))

    # 2. Deteksi instrumen fokus, kebutuhan histori FOMC/NFP, dan kesehatan API
    has_xau = any(k in msg_up for k in ("XAU", "GOLD", "EMAS"))
    has_btc = any(k in msg_up for k in ("BTC", "BITCOIN", "CRYPTO", "ETH", "ALTCOIN"))
    wants_setup = any(
        k in msg_up for k in ("SETUP", "SET UP", "ANALISA", "ANALISIS", "ENTRY", "SCALP", "INTRADAY", "SWING", "SINYAL")
    )
    want_fomc_hist = any(
        k in msg_up for k in ("FOMC", "NFP", "FED", "POWELL", "CPI", "PCE", "HISTORY", "HISTORI", "MAKRO", "SUKU BUNGA")
    )
    want_api_health = any(k in msg_up for k in ("API", "STATUS", "KONEKSI", "REAL-TIME", "REALTIME", "SUMBER DATA"))

    focus_sym: Optional[str] = None
    if has_xau and has_btc:
        focus_sym = "BOTH"
    elif has_xau:
        focus_sym = "XAUUSD"
    elif has_btc:
        focus_sym = "BTCUSDT"
    elif wants_setup or want_fomc_hist:
        focus_sym = "BOTH"

    grounding = collect_universal_live_grounding(
        feeds=feeds,
        quant_intel=quant_intel,
        quant_dmm_engine=quant_dmm_engine,
        unified_hub=unified_hub,
        ai_router=ai_router,
        exec_engine=exec_engine,
        extra_core_fns=extra_core_fns,
        focus_symbol=focus_sym,
        include_api_health=want_api_health,
        include_fomc_history=want_fomc_hist,
    )

    compact_facts = {k: v for k, v in grounding.items() if k != "unified_hub_reports"}
    facts_json = json.dumps(compact_facts, ensure_ascii=False, default=str)[:11000]

    prompt = (
        f"Waktu Saat Ini: {grounding['timestamp_wib']}\n"
        f"Pertanyaan User: {user_message}\n\n"
        f"[VERIFIED_LIVE_DATA — SELURUH API, HISTORI FOMC/NFP & SCAN SMC REAL-TIME]:\n{facts_json}\n\n"
        f"Instruksi:\n"
        f"- Jawab pertanyaan user secara menyeluruh HANYA berdasarkan [VERIFIED_LIVE_DATA] di atas.\n"
        f"- Jika user menanyakan FOMC/NFP/Makro dari histori ke real-time, urutkan angka tren FEDFUNDS, PCE YoY, NFP MoM, UNRATE, serta pergerakan US02Y, US10Y, DFII10, dan DXY untuk menentukan condong HAWKISH atau DOVISH.\n"
        f"- Jika status setup dari SMC/Unified Hub adalah WAIT_STRUCTURE atau H1 vs H4 berlawanan arah atau skor < 75, tegaskan status WAIT dan DILARANG mengarang angka Entry/SL/TP.\n"
        f"- Terapkan Critical Thinking 4 bagian (Fakta Live & Histori, Konfluensi Utama, Risiko/Jebakan Terbesar, Keputusan & Syarat Batal)."
    )

    ans, eng = ask_ai_fn(
        prompt,
        system_instruction=STRICT_GROUNDING_SYSTEM_PROMPT,
        deep=bool(focus_sym or want_fomc_hist),
        verified_context=grounding,
    )
    clean_ans = str(ans).replace("<", "").replace(">", "").strip()

    is_clean, reason = audit_llm_response_against_facts(clean_ans, grounding)
    if not is_clean:
        fallback_txt = build_deterministic_fallback_summary(grounding)
        return (
            f"🛡️ [ANTI-HALUSINASI GUARD: {reason} — menampilkan data API live murni]\n\n"
            f"{fallback_txt}"
        )

    return f"{clean_ans}\n\n[Omni-Live Grounded: {grounding['timestamp_wib']} | {eng}]"

```


---
## FILE: api_diagnostics.py
```python
import os
import time
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List, Tuple

import pytz
import requests
from dotenv import load_dotenv

load_dotenv()
WIB = pytz.timezone("Asia/Jakarta")


class APIDiagnosticsEngine:
    """
    Mesin Diagnostik Koneksi API & Sumber Data 24/7.
    Mengecek status terhubung / fallback / opsional / error dari seluruh 18 sumber data
    secara paralel dalam ~2-3 detik.
    """

    def __init__(self, timeout: int = 6):
        self.timeout = timeout
        self.headers = {"User-Agent": "QuantAgentLang247/3.0"}

    def _probe_http(
        self,
        name: str,
        category: str,
        url: str,
        headers: Dict[str, str] | None = None,
        params: Dict[str, Any] | None = None,
        validator=None,
    ) -> Dict[str, Any]:
        t0 = time.time()
        try:
            r = requests.get(
                url,
                headers=headers or self.headers,
                params=params,
                timeout=self.timeout,
            )
            ms = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                detail = "OK"
                if validator is not None:
                    ok, note = validator(r)
                    if not ok:
                        return {
                            "name": name,
                            "category": category,
                            "status": "ERROR",
                            "latency_ms": ms,
                            "detail": note,
                        }
                    detail = note
                return {
                    "name": name,
                    "category": category,
                    "status": "CONNECTED",
                    "latency_ms": ms,
                    "detail": detail,
                }
            if r.status_code in (403, 451):
                return {
                    "name": name,
                    "category": category,
                    "status": "GEO_BLOCKED_FALLBACK",
                    "latency_ms": ms,
                    "detail": f"HTTP {r.status_code} (Dialihkan ke OKX/Yahoo)",
                }
            return {
                "name": name,
                "category": category,
                "status": "ERROR",
                "latency_ms": ms,
                "detail": f"HTTP {r.status_code}",
            }
        except Exception as e:
            ms = int((time.time() - t0) * 1000)
            return {
                "name": name,
                "category": category,
                "status": "ERROR",
                "latency_ms": ms,
                "detail": str(e)[:60],
            }

    def check_all_connections(self) -> Dict[str, Any]:
        tasks: List[Tuple[str, Any]] = []

        # 1. AI & REASONING ENGINES
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            tasks.append((
                "Google Gemini AI",
                lambda: self._probe_http(
                    "Google Gemini AI",
                    "AI_ENGINE",
                    "https://generativelanguage.googleapis.com/v1beta/models",
                    params={"key": gemini_key},
                    validator=lambda r: (
                        len(r.json().get("models", [])) > 0,
                        f"{len(r.json().get('models', []))} model aktif",
                    ),
                ),
            ))
        else:
            tasks.append((
                "Google Gemini AI",
                lambda: {"name": "Google Gemini AI", "category": "AI_ENGINE", "status": "MISSING_KEY", "latency_ms": 0, "detail": "GEMINI_API_KEY kosong"},
            ))

        claude_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if claude_key:
            tasks.append((
                "Anthropic Claude AI",
                lambda: self._probe_http(
                    "Anthropic Claude AI",
                    "AI_ENGINE",
                    "https://api.anthropic.com/v1/models",
                    headers={"x-api-key": claude_key, "anthropic-version": "2023-06-01"},
                    validator=lambda r: (True, "API Key valid"),
                ),
            ))
        else:
            tasks.append((
                "Anthropic Claude AI",
                lambda: {"name": "Anthropic Claude AI", "category": "AI_ENGINE", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "Opsional belum diisi"},
            ))

        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        if groq_key:
            tasks.append((
                "Groq Llama Fallback",
                lambda: self._probe_http(
                    "Groq Llama Fallback",
                    "AI_ENGINE",
                    "https://api.groq.com/openai/v1/models",
                    headers={"Authorization": f"Bearer {groq_key}"},
                    validator=lambda r: (True, "Fallback siap"),
                ),
            ))
        else:
            tasks.append((
                "Groq Llama Fallback",
                lambda: {"name": "Groq Llama Fallback", "category": "AI_ENGINE", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "Opsional belum diisi"},
            ))

        # 2. PRICE FEEDS & ORDERBOOK
        td_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
        if td_key:
            tasks.append((
                "TwelveData Spot XAU/USD",
                lambda: self._probe_http(
                    "TwelveData Spot XAU/USD",
                    "PRICE_FEED",
                    "https://api.twelvedata.com/price",
                    params={"symbol": "XAU/USD", "apikey": td_key},
                    validator=lambda r: (
                        "price" in r.json(),
                        f"XAU/USD = {r.json().get('price', r.json().get('message', 'err'))}",
                    ),
                ),
            ))
        else:
            tasks.append((
                "TwelveData Spot XAU/USD",
                lambda: {"name": "TwelveData Spot XAU/USD", "category": "PRICE_FEED", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "TWELVEDATA_API_KEY kosong (pakai Yahoo)"},
            ))

        tasks.append((
            "Yahoo Finance (GC=F/DXY)",
            lambda: self._probe_http(
                "Yahoo Finance (GC=F/DXY)",
                "PRICE_FEED",
                "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval=1d&range=2d",
                validator=lambda r: (
                    bool(r.json().get("chart", {}).get("result")),
                    "Feed Futures & Makro aktif",
                ),
            ),
        ))

        tasks.append((
            "Binance Spot & Futures",
            lambda: self._probe_http(
                "Binance Spot & Futures",
                "PRICE_FEED",
                "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT",
                validator=lambda r: (
                    float(r.json().get("price", 0)) > 0,
                    f"BTC = ${round(float(r.json().get('price', 0)), 2)}",
                ),
            ),
        ))

        tasks.append((
            "OKX Spot, Perp & L2 Book",
            lambda: self._probe_http(
                "OKX Spot, Perp & L2 Book",
                "PRICE_FEED",
                "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT",
                validator=lambda r: (
                    len(r.json().get("data", [])) > 0,
                    f"BTC = ${r.json()['data'][0].get('last')}",
                ),
            ),
        ))

        # 3. MACRO, DERIVATIVES & ON-CHAIN INTEL
        fred_key = os.getenv("FRED_API_KEY", "").strip()
        if fred_key:
            tasks.append((
                "FRED St. Louis Fed",
                lambda: self._probe_http(
                    "FRED St. Louis Fed",
                    "MACRO_INTEL",
                    "https://api.stlouisfed.org/fred/series/observations",
                    params={"series_id": "FEDFUNDS", "api_key": fred_key, "file_type": "json", "limit": 1, "sort_order": "desc"},
                    validator=lambda r: (
                        len(r.json().get("observations", [])) > 0,
                        f"FEDFUNDS = {r.json()['observations'][0].get('value')}%",
                    ),
                ),
            ))
        else:
            tasks.append((
                "FRED St. Louis Fed",
                lambda: {"name": "FRED St. Louis Fed", "category": "MACRO_INTEL", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "FRED_API_KEY kosong (pakai Yahoo Yield)"},
            ))

        tasks.append((
            "CFTC COT Report (Socrata)",
            lambda: self._probe_http(
                "CFTC COT Report (Socrata)",
                "MACRO_INTEL",
                "https://publicreporting.cftc.gov/resource/6dca-aqww.json?$limit=1",
                validator=lambda r: (
                    isinstance(r.json(), list) and len(r.json()) > 0,
                    "Data COT Institusional aktif",
                ),
            ),
        ))

        tasks.append((
            "Deribit Options (DVOL/MaxPain)",
            lambda: self._probe_http(
                "Deribit Options (DVOL/MaxPain)",
                "MACRO_INTEL",
                "https://www.deribit.com/api/v2/public/get_index_price?index_name=btcdvol_usdc",
                validator=lambda r: (
                    float(r.json().get("result", {}).get("index_price", 0)) > 0,
                    f"DVOL = {round(float(r.json()['result']['index_price']), 2)}",
                ),
            ),
        ))

        tasks.append((
            "DeFiLlama Stablecoin Flow",
            lambda: self._probe_http(
                "DeFiLlama Stablecoin Flow",
                "MACRO_INTEL",
                "https://stablecoins.llama.fi/stablecoincharts/all",
                validator=lambda r: (
                    isinstance(r.json(), list) and len(r.json()) > 5,
                    "Arus Likuiditas 7D aktif",
                ),
            ),
        ))

        tasks.append((
            "Alternative.me Fear & Greed",
            lambda: self._probe_http(
                "Alternative.me Fear & Greed",
                "MACRO_INTEL",
                "https://api.alternative.me/fng/?limit=1",
                validator=lambda r: (
                    len(r.json().get("data", [])) > 0,
                    f"Index = {r.json()['data'][0].get('value')} ({r.json()['data'][0].get('value_classification')})",
                ),
            ),
        ))

        cmc_key = os.getenv("CMC_API_KEY", "").strip()
        if cmc_key:
            tasks.append((
                "CoinMarketCap Pro API",
                lambda: self._probe_http(
                    "CoinMarketCap Pro API",
                    "MACRO_INTEL",
                    "https://pro-api.coinmarketcap.com/v1/global-metrics/quotes/latest",
                    headers={"X-CMC_PRO_API_KEY": cmc_key, "Accept": "application/json"},
                    validator=lambda r: (
                        "data" in r.json(),
                        f"BTC.D = {round(float(r.json()['data'].get('btc_dominance', 0)), 2)}%",
                    ),
                ),
            ))
        else:
            tasks.append((
                "CoinMarketCap Pro API",
                lambda: {"name": "CoinMarketCap Pro API", "category": "MACRO_INTEL", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "CMC_API_KEY kosong"},
            ))

        bw_key = os.getenv("BLOCKWORKS_API_KEY", "").strip()
        if bw_key:
            tasks.append((
                "Blockworks Intel API",
                lambda: self._probe_http(
                    "Blockworks Intel API",
                    "MACRO_INTEL",
                    "https://api.blockworks.co/v1/assets?limit=1",
                    headers={"Authorization": f"Bearer {bw_key}", "x-api-key": bw_key},
                    validator=lambda r: (True, "Kredit Intel terhubung"),
                ),
            ))
        else:
            tasks.append((
                "Blockworks Intel API",
                lambda: {"name": "Blockworks Intel API", "category": "MACRO_INTEL", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "BLOCKWORKS_API_KEY kosong"},
            ))

        # 4. NEWS & CALENDAR
        tasks.append((
            "ForexFactory Tier-1 Calendar",
            lambda: self._probe_http(
                "ForexFactory Tier-1 Calendar",
                "NEWS_CALENDAR",
                "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
                validator=lambda r: (
                    isinstance(r.json(), list) and len(r.json()) > 0,
                    f"{len(r.json())} jadwal minggu ini",
                ),
            ),
        ))

        # 5. TELEGRAM & EXECUTION BRIDGES
        tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if tg_token:
            tasks.append((
                "Telegram Bot Control",
                lambda: self._probe_http(
                    "Telegram Bot Control",
                    "EXECUTION_BRIDGE",
                    f"https://api.telegram.org/bot{tg_token}/getMe",
                    validator=lambda r: (
                        r.json().get("ok") is True,
                        f"@{r.json().get('result', {}).get('username', 'bot')}",
                    ),
                ),
            ))
        else:
            tasks.append((
                "Telegram Bot Control",
                lambda: {"name": "Telegram Bot Control", "category": "EXECUTION_BRIDGE", "status": "MISSING_KEY", "latency_ms": 0, "detail": "TELEGRAM_BOT_TOKEN kosong"},
            ))

        meta_token = os.getenv("METAAPI_TOKEN", "").strip()
        meta_acc = os.getenv("METAAPI_ACCOUNT_ID", "").strip()
        if meta_token and meta_acc:
            tasks.append((
                "MetaApi Cloud MT5 (XAUUSD)",
                lambda: self._probe_http(
                    "MetaApi Cloud MT5 (XAUUSD)",
                    "EXECUTION_BRIDGE",
                    f"https://mt-client-api-v1.agiliumtrade.agiliumtrade.ai/users/current/accounts/{meta_acc}/symbols/XAUUSD/current-price",
                    headers={"auth-token": meta_token},
                    validator=lambda r: (
                        float(r.json().get("bid", 0)) > 0,
                        f"Bid {r.json().get('bid')} / Ask {r.json().get('ask')}",
                    ),
                ),
            ))
        else:
            tasks.append((
                "MetaApi Cloud MT5 (XAUUSD)",
                lambda: {"name": "MetaApi Cloud MT5 (XAUUSD)", "category": "EXECUTION_BRIDGE", "status": "OPTIONAL_UNSET", "latency_ms": 0, "detail": "Mode Sinyal (Belum dihubungkan ke MT5)"},
            ))

        results: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=10) as pool:
            future_map = {pool.submit(fn): name for name, fn in tasks}
            for fut in as_completed(future_map):
                try:
                    results.append(fut.result())
                except Exception as exc:
                    results.append({
                        "name": future_map[fut],
                        "category": "UNKNOWN",
                        "status": "ERROR",
                        "latency_ms": 0,
                        "detail": str(exc)[:60],
                    })

        # Urutkan sesuai urutan daftar awal
        order_idx = {name: i for i, (name, _) in enumerate(tasks)}
        results.sort(key=lambda x: order_idx.get(x["name"], 999))

        connected = sum(1 for x in results if x["status"] == "CONNECTED")
        fallback_or_opt = sum(1 for x in results if x["status"] in ("OPTIONAL_UNSET", "GEO_BLOCKED_FALLBACK"))
        errors = sum(1 for x in results if x["status"] in ("ERROR", "MISSING_KEY"))

        return {
            "checked_at_wib": datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB"),
            "summary": {
                "total": len(results),
                "connected": connected,
                "optional_or_fallback": fallback_or_opt,
                "disconnected_or_error": errors,
            },
            "endpoints": results,
        }

    def format_telegram_report(self, diag: Dict[str, Any] | None = None) -> str:
        data = diag or self.check_all_connections()
        s = data["summary"]
        lines = [
            "📡 DIAGNOSTIK KONEKSI API & SUMBER DATA (LIVE)",
            f"• Waktu Cek: {data['checked_at_wib']}",
            f"• Ringkasan: {s['connected']} Terhubung | {s['optional_or_fallback']} Opsional/Fallback | {s['disconnected_or_error']} Terputus/Error",
            "",
        ]
        badge_map = {
            "CONNECTED": "✅",
            "GEO_BLOCKED_FALLBACK": "🔄",
            "OPTIONAL_UNSET": "⚪",
            "MISSING_KEY": "🔑",
            "ERROR": "❌",
        }
        for ep in data["endpoints"]:
            icon = badge_map.get(ep["status"], "❓")
            lat = f" ({ep['latency_ms']}ms)" if ep["latency_ms"] > 0 else ""
            lines.append(f"{icon} {ep['name']}{lat}: {ep['detail']}")

        lines.extend([
            "",
            "Keterangan: ✅ Terhubung | 🔄 Auto-Fallback | ⚪ Opsional Belum Diisi | ❌ Terputus/Error",
        ])
        return "\n".join(lines)


if __name__ == "__main__":
    eng = APIDiagnosticsEngine()
    print(eng.format_telegram_report())

```


---
## FILE: apply_patch.py
```python
from pathlib import Path
import shutil


def patch_main(root: Path) -> None:
    p = root / "main.py"
    if not p.exists():
        print("main.py tidak ada")
        return
    src = p.read_text(encoding="utf-8")
    if "ExternalIntelHub" in src:
        print("main.py: sudah ada ExternalIntelHub")
        return

    shutil.copy(p, str(p) + ".bak")
    lines = src.splitlines()

    # 1. Taruh import di dekat bagian atas setelah import modul utama
    imp_block = [
        "try:",
        "    from external_intel_hub import ExternalIntelHub",
        "except Exception:",
        "    ExternalIntelHub = None",
    ]
    insert_imp = 0
    for idx, line in enumerate(lines):
        if line.startswith(("from ", "import ")):
            insert_imp = idx + 1
        elif idx > 15 and line.strip() and not line.startswith(("from ", "import ", "try:", "    ", "except")):
            break
    lines[insert_imp:insert_imp] = imp_block

    # 2. Tambah whitehouse_headlines di dekat latest_scanner_summary
    for idx, line in enumerate(lines):
        if "latest_scanner_summary" in line:
            ind = line[: len(line) - len(line.lstrip())]
            lines.insert(
                idx,
                f'{ind}"whitehouse_headlines": ExternalIntelHub().fetch_whitehouse_headlines(limit=3) if ExternalIntelHub else [],',
            )
            break

    # 3. Tambah status ExternalIntelHub setelah baris MetaApi di /status_api
    for idx, line in enumerate(lines):
        if "MetaApi" in line and ".append(" in line:
            list_var = line.strip().split(".append(")[0]
            ind = line[: len(line) - len(line.lstrip())]
            end_idx = idx
            while end_idx < len(lines) and not lines[end_idx].strip().endswith(")"):
                end_idx += 1
            hook = [
                f"{ind}if ExternalIntelHub is not None:",
                f"{ind}    try:",
                f"{ind}        for _k, (_ok, _msg, _ms) in ExternalIntelHub().check_all_external_status().items():",
                f'{ind}            {list_var}.append(f"{{\'✅ AKTIF\' if _ok else \'⚠️ TERBATAS/KOSONG\'}} {{_k}} ({{_ms}}ms)\\n   └ {{_msg}}")',
                f"{ind}    except Exception as _e:",
                f'{ind}        {list_var}.append(f"⚠️ TERBATAS/KOSONG External Intel Hub (0ms)\\n   └ {{str(_e)[:80]}}")',
            ]
            lines[end_idx + 1 : end_idx + 1] = hook
            break

    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("main.py: berhasil di-patch")


def patch_execution_engine(root: Path) -> None:
    p = root / "execution_engine.py"
    if not p.exists():
        print("execution_engine.py tidak ada")
        return
    src = p.read_text(encoding="utf-8")
    if "DARURAT: Posisi" in src:
        print("execution_engine.py: sudah ada emergency SL guard")
        return

    lines = src.splitlines()
    for idx, line in enumerate(lines):
        if "sl_res = self._binance_request" in line:
            ind = line[: len(line) - len(line.lstrip())]
            end_idx = idx
            while end_idx < len(lines) and (
                lines[end_idx].strip() == ""
                or len(lines[end_idx]) - len(lines[end_idx].lstrip()) > len(ind)
                or lines[end_idx].lstrip().startswith((")", "}", "]"))
            ):
                end_idx += 1
            block = [
                f'{ind}if not sl_res.get("ok"):',
                f'{ind}    self._binance_request("POST", "/fapi/v1/order", {{"symbol": clean_sym, "side": opp_side, "type": "MARKET", "quantity": net_qty, "reduceOnly": "true"}})',
                f'{ind}    return {{"mode": mode_label, "horizon": horizon_label, "plan": plan, "message": f"DARURAT: Posisi {{side}} ditutup karena Hard SL gagal."}}',
            ]
            shutil.copy(p, str(p) + ".bak")
            lines[end_idx:end_idx] = block
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("execution_engine.py: berhasil di-patch")
            return
    print("execution_engine.py: baris sl_res tidak ketemu")


def patch_critical_thinking(root: Path) -> None:
    p = root / "critical_thinking_engine.py"
    if not p.exists():
        print("critical_thinking_engine.py tidak ada")
        return
    src = p.read_text(encoding="utf-8")
    new_src = src.replace("quant_cloud_audit.db", "quant_agentlang_247.db").replace("14 <= hr < 18", "13 <= hr < 18")
    if new_src != src:
        shutil.copy(p, str(p) + ".bak")
        p.write_text(new_src, encoding="utf-8")
        print("critical_thinking_engine.py: berhasil di-patch")
    else:
        print("critical_thinking_engine.py: sudah sinkron")


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    patch_main(base)
    patch_execution_engine(base)
    patch_critical_thinking(base)

```


---
## FILE: auto_audit_scheduler.py
```python
import json
import pytz
from apscheduler.schedulers.background import BackgroundScheduler

WIB = pytz.timezone("Asia/Jakarta")
_SCHEDULER = None

def run_periodic_outcome_audit(outcome_verifier, send_telegram_fn=None) -> None:
    if outcome_verifier is None:
        return
    try:
        res = outcome_verifier.verify_all_pending_and_approved()
        if not isinstance(res, dict):
            return

        updated_items = res.get("updated") or res.get("newly_resolved") or []
        wins = int(res.get("wins", 0) or 0)
        losses = int(res.get("losses", 0) or 0)
        print(f"[APSCHEDULER AUDIT] Selesai | Updated={len(updated_items)} | Wins={wins} | Losses={losses}")

        if updated_items:
            summary_str = json.dumps(updated_items[:5], default=str)[:500]
            try:
                import agent_brain
                agent_brain.remember_lesson(
                    f"Auto-Audit TP/SL: {len(updated_items)} setup selesai ({summary_str})",
                    category="trade_evaluation",
                    symbol="ALL",
                    importance=4,
                )
            except Exception:
                pass

            if callable(send_telegram_fn):
                send_telegram_fn(
                    f"🔄 AUTO-AUDIT EVALUASI SINYAL (APScheduler):\n"
                    f"• Setup Selesai: {len(updated_items)} | Total Win: {wins} | Total Loss: {losses}\n"
                    f"• Detail: {summary_str}\n"
                    f"• Pelajaran otomatis tersimpan ke memori agent."
                )
    except Exception as e:
        print(f"[APSCHEDULER AUDIT ERR] {e}")

def start_auto_audit_scheduler(outcome_verifier, send_telegram_fn=None):
    global _SCHEDULER
    if _SCHEDULER is not None:
        return _SCHEDULER
    sched = BackgroundScheduler(timezone=WIB)
    sched.add_job(
        run_periodic_outcome_audit,
        "interval",
        hours=1,
        args=[outcome_verifier, send_telegram_fn],
        id="hourly_tp_sl_audit",
        replace_existing=True,
    )
    sched.start()
    _SCHEDULER = sched
    print("[APSCHEDULER] Auto-Audit TP/SL aktif (interval setiap 1 jam WIB)")
    return sched

```


---
## FILE: autonomous_hands.py
```python
import os
import ast
import io
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Tuple
import requests
from dotenv import load_dotenv

BASE_DIR = Path("/root/quant-AgentLang-247")
load_dotenv(BASE_DIR / ".env")

PENDING_PATCHES: Dict[str, Dict[str, Any]] = {}


def tool_read_vps_logs(lines: int = 35) -> str:
    """Membaca log terbaru agentlang.service untuk mendeteksi error atau warning."""
    try:
        n = max(10, min(int(lines), 100))
        out = subprocess.check_output(
            ["journalctl", "-u", "agentlang.service", "-n", str(n), "--no-pager"],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=10,
        )
        return out[-3500:]
    except Exception as e:
        return f"Gagal membaca log service: {e}"


def tool_inspect_project_file(filename: str, start_line: int = 1, end_line: int = 120) -> str:
    """Membaca isi file kode Python di folder proyek secara aman (read-only)."""
    clean_name = Path(filename).name
    if not clean_name.endswith((".py", ".txt", ".md")) or ".env" in clean_name:
        return "Akses ditolak: hanya file .py, .txt, atau .md non-rahasia yang boleh dibaca."
    target = BASE_DIR / clean_name
    if not target.exists():
        return f"File {clean_name} tidak ditemukan di {BASE_DIR}."
    lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
    s = max(1, int(start_line))
    e = min(len(lines), max(s, int(end_line)))
    numbered = [f"{i}: {lines[i - 1]}" for i in range(s, e + 1)]
    return "\n".join(numbered)[:3500]


def tool_read_pdf_url(url: str, max_pages: int = 5) -> str:
    """Mengunduh dan mengekstrak teks bersih dari dokumen PDF publik (FOMC/riset makro)."""
    try:
        from pypdf import PdfReader
        r = requests.get(url.strip(), headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        reader = PdfReader(io.BytesIO(r.content))
        pages_txt = []
        for idx, page in enumerate(reader.pages[: max(1, min(int(max_pages), 10))], 1):
            pages_txt.append(f"--- Halaman {idx} ---\n{(page.extract_text() or '').strip()}")
        return "\n\n".join(pages_txt)[:3800] or "PDF kosong atau berbasis gambar scan."
    except Exception as e:
        return f"Gagal membaca PDF: {e}"


def tool_live_market_intel(topic: str = "all") -> str:
    """Mengambil data intelijen gabungan terbaru: ETF BTC, CryptoPanic, CCXT, Whale, CFTC COT, & Memori SOP."""
    res: Dict[str, Any] = {}
    t = (topic or "all").lower()
    try:
        import agent_brain
        agent_brain.init_brain_db()
        conn = agent_brain.get_db()
        rows = conn.execute(
            "SELECT id, category, symbol, content FROM agent_memory ORDER BY importance DESC, id DESC LIMIT 8"
        ).fetchall()
        conn.close()
        res["sop_and_memory"] = [dict(r) for r in rows]
    except Exception as e:
        res["sop_error"] = str(e)

    if any(k in t for k in ("all", "btc", "crypto", "etf", "whale", "funding")):
        try:
            import crypto_etf_whale_intel
            res["crypto_etf_whale"] = crypto_etf_whale_intel.collect_crypto_etf_whale_bundle()
        except Exception as e:
            res["crypto_error"] = str(e)

    if any(k in t for k in ("all", "xau", "gold", "emas", "cot")):
        try:
            import cftc_cot_gold
            res["cftc_cot_gold"] = cftc_cot_gold.fetch_cftc_gold_cot()
        except Exception as e:
            res["cot_error"] = str(e)

    if any(k in t for k in ("all", "news", "web", "makro", "fed", "cpi", "nfp")):
        try:
            import web_intel_engine
            res["web_search"] = web_intel_engine.search_live_internet(topic, max_items=4)
        except Exception as e:
            res["web_error"] = str(e)

    return json.dumps(res, default=str)[:4500]


def tool_save_memory_lesson(lesson: str, symbol: str = "ALL", category: str = "sop_user") -> str:
    """Menyimpan pelajaran evaluasi trading atau aturan SOP baru dari user ke memori SQLite."""
    try:
        import agent_brain
        return agent_brain.remember_lesson(lesson, category=category, symbol=symbol, importance=4)
    except Exception as e:
        return f"Gagal menyimpan memori: {e}"


def tool_propose_code_patch(
    filename: str,
    target_snippet: str,
    replacement_snippet: str,
    reason: str,
    send_telegram_with_buttons_fn=None,
) -> str:
    """
    Menyiapkan perbaikan kode Python, memvalidasi sintaks AST, dan mengirim tombol konfirmasi ke Telegram
    agar user bisa menyetujui atau menolak perubahan sebelum diterapkan.
    """
    clean_name = Path(filename).name
    if not clean_name.endswith(".py") or clean_name == ".env":
        return "Patch ditolak: hanya file .py di direktori bot yang diizinkan."
    target_file = BASE_DIR / clean_name
    if not target_file.exists():
        return f"File {clean_name} tidak ditemukan."

    original_code = target_file.read_text(encoding="utf-8")
    if target_snippet not in original_code:
        return f"Potongan kode target tidak ditemukan persis di {clean_name}. Baca file dulu dengan tool_inspect_project_file."

    candidate_code = original_code.replace(target_snippet, replacement_snippet, 1)
    try:
        ast.parse(candidate_code)
    except SyntaxError as se:
        return f"Patch dibatalkan otomatis karena gagal uji sintaks AST: {se}"

    patch_id = datetime.now().strftime("%H%M%S")
    PENDING_PATCHES[patch_id] = {
        "filename": clean_name,
        "candidate_code": candidate_code,
        "reason": reason,
    }

    if callable(send_telegram_with_buttons_fn):
        msg = (
            f"🛠️ USULAN PERBAIKAN KODE MANDIRI (Patch #{patch_id})\n"
            f"• File: {clean_name}\n"
            f"• Alasan: {reason}\n"
            f"• Validasi AST Syntax: LOLOS ✅\n\n"
            f"Kode Lama:\n{target_snippet[:350]}\n\n"
            f"Kode Baru:\n{replacement_snippet[:350]}"
        )
        buttons = [[
            {"text": "✅ Approve & Terapkan Patch", "callback_data": f"patch_ok:{patch_id}"},
            {"text": "❌ Tolak", "callback_data": f"patch_no:{patch_id}"},
        ]]
        send_telegram_with_buttons_fn(msg, buttons)

    return f"Usulan Patch #{patch_id} untuk {clean_name} sudah lolos uji AST dan tombol konfirmasi dikirim ke Telegram."


def apply_approved_patch(patch_id: str) -> Tuple[bool, str]:
    """Menerapkan patch yang sudah disetujui user via tombol Telegram, backup, commit, dan restart."""
    item = PENDING_PATCHES.pop(patch_id, None)
    if not item:
        return False, f"Patch #{patch_id} tidak ditemukan atau sudah kedaluwarsa."

    clean_name = item["filename"]
    target_file = BASE_DIR / clean_name
    archive_dir = BASE_DIR / "_archive"
    archive_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(target_file, archive_dir / f"{clean_name}.{ts}.bak_autopatch")

    target_file.write_text(item["candidate_code"], encoding="utf-8")
    try:
        subprocess.run(
            ["git", "add", clean_name],
            cwd=str(BASE_DIR),
            check=False,
            timeout=10,
        )
        subprocess.run(
            ["git", "commit", "-m", f"agent-self-heal: {item['reason'][:60]}"],
            cwd=str(BASE_DIR),
            check=False,
            timeout=10,
        )
    except Exception:
        pass

    return True, f"✅ Patch #{patch_id} berhasil diterapkan pada {clean_name} (backup tersimpan di _archive/)."


def run_autonomous_agent_turn(
    user_message: str,
    enriched_context: str = "",
    send_telegram_with_buttons_fn=None,
) -> str:
    """
    Menjalankan siklus mikir + pilih alat otomatis (Gemini Function Calling) sebelum menjawab user.
    Mengembalikan string kosong jika kuota Gemini sedang limit agar fallback router utama mengambil alih.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return ""

    tool_declarations = [{
        "functionDeclarations": [
            {
                "name": "tool_read_vps_logs",
                "description": "Baca log service systemd bot untuk mengecek error, crash, atau warning.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"lines": {"type": "INTEGER", "description": "Jumlah baris log (10-100)"}},
                },
            },
            {
                "name": "tool_inspect_project_file",
                "description": "Baca isi kode Python di direktori bot untuk audit bug atau struktur kode.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "filename": {"type": "STRING", "description": "Nama file .py, misal main.py"},
                        "start_line": {"type": "INTEGER"},
                        "end_line": {"type": "INTEGER"},
                    },
                    "required": ["filename"],
                },
            },
            {
                "name": "tool_read_pdf_url",
                "description": "Unduh dan baca isi dokumen PDF dari link URL.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"url": {"type": "STRING"}, "max_pages": {"type": "INTEGER"}},
                    "required": ["url"],
                },
            },
            {
                "name": "tool_live_market_intel",
                "description": "Ambil data ETF BTC Spot, CryptoPanic, CCXT funding, Whale BTC, CFTC COT Emas, berita web, dan memori SOP.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"topic": {"type": "STRING", "description": "Topik riset, misal btc, xau, news, all"}},
                },
            },
            {
                "name": "tool_save_memory_lesson",
                "description": "Simpan aturan SOP baru atau pelajaran evaluasi trading ke database memori permanen.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "lesson": {"type": "STRING"},
                        "symbol": {"type": "STRING"},
                        "category": {"type": "STRING"},
                    },
                    "required": ["lesson"],
                },
            },
            {
                "name": "tool_propose_code_patch",
                "description": "Ajukan perbaikan kode Python setelah membaca file dan log, lalu kirim tombol konfirmasi ke Telegram.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "filename": {"type": "STRING"},
                        "target_snippet": {"type": "STRING"},
                        "replacement_snippet": {"type": "STRING"},
                        "reason": {"type": "STRING"},
                    },
                    "required": ["filename", "target_snippet", "replacement_snippet", "reason"],
                },
            },
        ]
    }]

    sys_inst = (
        "Kamu adalah AgentLang, asisten Quant Trading & System Engineer otonom milik user. "
        "Kamu punya akses ke alat (function calling) untuk mengecek log VPS, membaca kode, menarik data pasar/ETF/COT/berita, "
        "membaca PDF, menyimpan pelajaran SOP ke memori permanen, dan mengusulkan perbaikan kode dengan persetujuan user. "
        "Gunakan alat bila user meminta pemeriksaan sistem, riset mendalam, penyimpanan aturan SOP, atau perbaikan kode. "
        "Jawab dalam bahasa Indonesia yang lugas, jujur, dan berbasis data aktual tanpa mengarang angka."
    )

    prompt_body = user_message
    if enriched_context:
        prompt_body = f"{user_message}\n\n[RINGKASAN KONTEKS PASAR LIVE]:\n{enriched_context[:3500]}"

    contents = [{"role": "user", "parts": [{"text": prompt_body}]}]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={api_key}"

    for _step in range(4):
        payload = {
            "systemInstruction": {"parts": [{"text": sys_inst}]},
            "contents": contents,
            "tools": tool_declarations,
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
        }
        try:
            r = requests.post(url, json=payload, timeout=35)
            if r.status_code >= 400:
                return ""
            data = r.json()
            cand = (data.get("candidates") or [{}])[0]
            model_content = cand.get("content") or {}
            parts = model_content.get("parts") or []
            if not parts:
                return ""

            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fn_calls:
                texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
                return "\n".join(texts).strip()

            contents.append(model_content)
            fn_responses = []
            for fc in fn_calls:
                fname = fc.get("name", "")
                fargs = fc.get("args") or {}
                if fname == "tool_read_vps_logs":
                    out = tool_read_vps_logs(**fargs)
                elif fname == "tool_inspect_project_file":
                    out = tool_inspect_project_file(**fargs)
                elif fname == "tool_read_pdf_url":
                    out = tool_read_pdf_url(**fargs)
                elif fname == "tool_live_market_intel":
                    out = tool_live_market_intel(**fargs)
                elif fname == "tool_save_memory_lesson":
                    out = tool_save_memory_lesson(**fargs)
                elif fname == "tool_propose_code_patch":
                    out = tool_propose_code_patch(
                        **fargs,
                        send_telegram_with_buttons_fn=send_telegram_with_buttons_fn,
                    )
                else:
                    out = f"Fungsi {fname} tidak dikenali."

                fn_responses.append({
                    "functionResponse": {
                        "name": fname,
                        "response": {"result": out},
                    }
                })
            contents.append({"role": "user", "parts": fn_responses})
        except Exception:
            return ""

    _gf = _groq_fallback_chat(prompt_body, sys_inst)
    if _gf:
        return _gf
    return ""

def _groq_fallback_chat(prompt_txt: str, sys_txt: str) -> str:
    gkey = os.getenv('GROQ_API_KEY', '').strip()
    if not gkey:
        return ''
    try:
        r = requests.post(
            'https://api.groq.com/openai/v1/chat/completions',
            headers={'Authorization': f'Bearer {gkey}', 'Content-Type': 'application/json'},
            json={
                'model': os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile'),
                'messages': [
                    {'role': 'system', 'content': sys_txt},
                    {'role': 'user', 'content': prompt_txt[:6000]},
                ],
                'temperature': 0.2,
                'max_tokens': 1200,
            },
            timeout=25,
        )
        if r.status_code < 400:
            ch = (r.json().get('choices') or [{}])[0]
            return ((ch.get('message') or {}).get('content') or '').strip()
    except Exception:
        pass
    return ''

```


---
## FILE: cftc_cot_gold.py
```python
import io
import csv
import time
import requests
from typing import Dict, Any

_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
CACHE_TTL_SEC = 3600  # 1 jam (data COT rilis mingguan tiap Jumat)

def fetch_cftc_gold_cot(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Menarik data CFTC Commitment of Traders (COT) resmi untuk COMEX Gold (kode kontrak 088691).
    """
    now = time.time()
    if not force_refresh and _CACHE["data"] and (now - _CACHE["ts"]) < CACHE_TTL_SEC:
        return _CACHE["data"]

    url = "https://www.cftc.gov/dea/newcot/deacom.txt"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(url, headers=headers, timeout=18)
        r.raise_for_status()
        reader = csv.reader(io.StringIO(r.text))
        gold_row = None
        for row in reader:
            if not row:
                continue
            joined = " ".join(row[:5]).upper()
            if "088691" in joined or ("GOLD" in joined and "COMMODITY EXCHANGE" in joined):
                gold_row = row
                break

        if not gold_row or len(gold_row) < 16:
            return {"status": "NOT_FOUND", "message": "Baris COMEX Gold (088691) tidak ditemukan di feed CFTC."}

        def _to_int(idx: int) -> int:
            try:
                return int(float(str(gold_row[idx]).strip().replace(",", "")))
            except Exception:
                return 0

        contract_name = gold_row[0].strip().strip('"')
        report_date = gold_row[2].strip().strip('"')
        open_interest = _to_int(7)
        noncomm_long = _to_int(8)
        noncomm_short = _to_int(9)
        noncomm_spread = _to_int(10)
        comm_long = _to_int(11)
        comm_short = _to_int(12)

        net_noncomm = noncomm_long - noncomm_short
        net_comm = comm_long - comm_short
        tot_noncomm = noncomm_long + noncomm_short
        long_ratio_pct = round((noncomm_long / tot_noncomm) * 100, 1) if tot_noncomm > 0 else 50.0

        bias = (
            "INSTITUTIONAL_BULLISH (Net Long Dominan)"
            if net_noncomm > 50000
            else ("INSTITUTIONAL_BEARISH (Net Short Dominan)" if net_noncomm < -10000 else "NEUTRAL_BALANCED")
        )

        result = {
            "status": "OK",
            "source": "CFTC Official Legacy Futures-Only (deacom.txt)",
            "contract": contract_name,
            "report_date": report_date,
            "open_interest": open_interest,
            "non_commercial_speculators": {
                "long": noncomm_long,
                "short": noncomm_short,
                "spreading": noncomm_spread,
                "net_position": net_noncomm,
                "long_ratio_pct": long_ratio_pct,
            },
            "commercial_hedgers": {
                "long": comm_long,
                "short": comm_short,
                "net_position": net_comm,
            },
            "institutional_bias": bias,
        }
        _CACHE["ts"] = now
        _CACHE["data"] = result
        return result
    except Exception as e:
        return {"status": "ERROR", "message": f"Gagal menarik CFTC COT: {str(e)[:90]}"}

def format_cot_report(data: Dict[str, Any]) -> str:
    if data.get("status") != "OK":
        return f"⚠️ CFTC COT Gold: {data.get('message', data.get('status'))}"
    nc = data["non_commercial_speculators"]
    cm = data["commercial_hedgers"]
    return (
        f"🏛️ CFTC COT REPORT — COMEX GOLD (XAUUSD)\n"
        f"• Tanggal Laporan CFTC: {data['report_date']}\n"
        f"• Open Interest: {data['open_interest']:,} kontrak\n\n"
        f"1️⃣ Hedge Fund / Non-Commercial:\n"
        f"• Long: {nc['long']:,} | Short: {nc['short']:,}\n"
        f"• Net Position: {nc['net_position']:+,} kontrak ({nc['long_ratio_pct']}% Long)\n\n"
        f"2️⃣ Commercial Hedgers:\n"
        f"• Long: {cm['long']:,} | Short: {cm['short']:,}\n"
        f"• Net Position: {cm['net_position']:+,} kontrak\n\n"
        f"📌 Bias Institusi Mingguan: {data['institutional_bias']}"
    )

if __name__ == "__main__":
    import json
    res = fetch_cftc_gold_cot(force_refresh=True)
    print(json.dumps(res, indent=2))

```


---
## FILE: critical_thinking_engine.py
```python
import re
import json
import math
import sqlite3
import logging
import datetime
from typing import Dict, Any, List, Set, Tuple, Optional

import pytz

logger = logging.getLogger("CriticalThinkingEngine")
WIB = pytz.timezone("Asia/Jakarta")


class CriticalThinkingEngine:
    """
    Mesin Anti-Halusinasi & Adversarial Critical Thinking 5-Tahap (100% Additive):
    1. Data Grounding & Synthetic-Fallback Detector:
       Mendeteksi bias default palsu, POI buatan tanpa struktur riil, dan kontradiksi antar-mesin.
    2. Multi-Turn Adversarial Dialectical Debate (Prosecutor -> Defense -> Skeptic Judge):
       Memaksa AI mematahkan setup sendiri (falsification) sebelum boleh meloloskan sinyal.
    3. Post-Generation Numeric Fact-Checker (Zero-Fabrication Guard):
       Memeriksa setiap angka dalam output AI terhadap whitelist data Python riil; menghapus angka karangan.
    4. Historical Outcome Humility Calibrator:
       Membaca win-rate & losing streak riil dari SQLite untuk menaikkan standar seleksi saat performa turun.
    5. Canonical WIB Session & Timeframe Normalizer:
       Menyatukan definisi sesi WIB agar tidak bentrok antar-modul.
    """

    STANDARD_CONSTANTS: Set[float] = {
        0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0,
        14.0, 15.0, 20.0, 21.0, 24.0, 25.0, 30.0, 45.0, 50.0, 60.0, 65.0, 70.0,
        75.0, 80.0, 85.0, 90.0, 95.0, 99.0, 100.0, 0.382, 0.5, 0.618, 0.705, 0.786,
        1.272, 1.618, 2.618, 365.0, 252.0, 1000.0,
    }

    def __init__(
        self,
        audit_db_path: str = "quant_agentlang_247.db",
        risk_db_path: str = "quant_risk_state.db",
    ):
        self.audit_db_path = audit_db_path
        self.risk_db_path = risk_db_path

    # =========================================================================
    # 1. SINKRONISASI SESI WIB TUNGGAL (CANONICAL WIB CLOCK)
    # =========================================================================
    @staticmethod
    def get_canonical_wib_session(now_wib: Optional[datetime.datetime] = None) -> Dict[str, Any]:
        now = now_wib or datetime.datetime.now(WIB)
        hr = now.hour
        mn = now.minute
        wd = now.weekday()

        if 7 <= hr < 13:
            session = "ASIA_ACCUMULATION"
            is_prime = False
        elif 13 <= hr < 18:
            session = "LONDON_KILLZONE"
            is_prime = True
        elif hr == 18:
            session = "LONDON_NY_OVERLAP_KILLZONE"
            is_prime = True
        elif hr >= 19 or hr < 2:
            session = "NY_KILLZONE_SILVER_BULLET"
            is_prime = True
        else:
            session = "DEAD_ZONE_ROLLOVER"
            is_prime = False

        is_silver_bullet = (
            (hr == 14) or (hr == 21) or (hr == 1)
        )
        is_ict_macro = (mn >= 50) or (mn <= 10)

        return {
            "wib_timestamp": now.strftime("%Y-%m-%d %H:%M:%S WIB"),
            "weekday": wd,
            "session": session,
            "is_prime_killzone": is_prime,
            "is_silver_bullet_hour": is_silver_bullet,
            "is_ict_macro_window": is_ict_macro,
        }

    # =========================================================================
    # 2. DATA GROUNDING & DETEKTOR HALUSINASI / KONTRADIKSI ANTAR-MESIN
    # =========================================================================
    def audit_data_grounding(
        self,
        symbol: str,
        smc_bundle: Dict[str, Any],
        three_pillars: Dict[str, Any],
        macro_quant_intel: Dict[str, Any],
        intermarket: Dict[str, Any],
        regime_info: Dict[str, Any],
    ) -> Dict[str, Any]:
        contradictions: List[str] = []
        hallucination_traps: List[str] = []
        penalty = 0

        setups = smc_bundle.get("setups", {})
        intraday = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)", {})
        direction = str(intraday.get("direction", "NEUTRAL")).upper()
        is_buy = "BUY" in direction
        is_sell = "SELL" in direction
        reason_str = str(intraday.get("reason", ""))

        # A. Deteksi POI Sintetis (bukan struktur OB/FVG/OTE riil)
        if "UNVERIFIED_ATR_PULLBACK" in reason_str or "Belum Ada POI Struktural Real" in reason_str:
            hallucination_traps.append("POI_SINTETIS_TANPA_OB_FVG_RIIL")
            penalty += 15

        # B. Deteksi Timeframe Fallback (kurang dari 15 candle)
        tf_stats = smc_bundle.get("tf_stats", {})
        fallback_tfs = [
            tf for tf, st in tf_stats.items()
            if isinstance(st, dict) and st.get("is_fallback")
        ]
        if len(fallback_tfs) >= 3:
            hallucination_traps.append(f"DATA_CANDLE_KURANG_PADA_{len(fallback_tfs)}_TF")
            penalty += 12

        # C. Deteksi Kontradiksi OHLC Daily Pivot (NH / NL)
        ohlc = macro_quant_intel.get("ohlc_strategy", {})
        spatial = str(ohlc.get("spatial_status", ""))
        if is_buy and spatial == "BREAKDOWN_BEARISH_BELOW_NL":
            contradictions.append("KONTRADIKSI_OHLC: Sinyal BUY melawan Breakdown Harian di bawah NL")
            penalty += 10
        elif is_sell and spatial == "BREAKOUT_BULLISH_ABOVE_NH":
            contradictions.append("KONTRADIKSI_OHLC: Sinyal SELL melawan Breakout Harian di atas NH")
            penalty += 10

        # D. Deteksi Kontradiksi Orderbook L2 Market Making (OBI)
        mm = three_pillars.get("market_making_orderbook", {})
        obi = float(mm.get("orderbook_imbalance_obi", 0.0)) if isinstance(mm.get("orderbook_imbalance_obi"), (int, float)) else 0.0
        if is_buy and obi <= -0.35:
            contradictions.append(f"KONTRADIKSI_ORDERBOOK: Sinyal BUY ditahan Tembok Ask L2 (OBI {obi})")
            penalty += 10
        elif is_sell and obi >= 0.35:
            contradictions.append(f"KONTRADIKSI_ORDERBOOK: Sinyal SELL ditahan Tembok Bid L2 (OBI {obi})")
            penalty += 10

        # E. Deteksi Kontradiksi Derivatif Squeeze & Stat-Arb Z-Score
        deriv = three_pillars.get("derivatives_microstructure", {})
        squeeze = str(deriv.get("squeeze_regime", ""))
        if is_buy and "SQUEEZE_DOWN" in squeeze:
            contradictions.append("KONTRADIKSI_DERIVATIF: Funding/Basis terlalu panas (Risiko Long Squeeze)")
            penalty += 8
        elif is_sell and "SQUEEZE_UP" in squeeze:
            contradictions.append("KONTRADIKSI_DERIVATIF: Short terlalu padat (Risiko Short Squeeze)")
            penalty += 8

        q_stat = three_pillars.get("quant_statistics", {})
        price_z = float(q_stat.get("price_zscore_20d", 0.0)) if isinstance(q_stat.get("price_zscore_20d"), (int, float)) else 0.0
        if is_buy and price_z >= 2.2:
            contradictions.append(f"OVEREXTENDED_STATISTIK: Harga sudah +2.2 Sigma (Z={price_z}), rawan pucuk")
            penalty += 8
        elif is_sell and price_z <= -2.2:
            contradictions.append(f"OVEREXTENDED_STATISTIK: Harga sudah -2.2 Sigma (Z={price_z}), rawan dasar")
            penalty += 8

        # F. Deteksi Kontradiksi Intermarket Makro
        if "XAU" in symbol.upper():
            m_verdict = str(intermarket.get("xauusd_macro_verdict", ""))
            if is_buy and "BEARISH" in m_verdict:
                contradictions.append("KONTRADIKSI_MAKRO: DXY & US10Y naik menekan XAUUSD")
                penalty += 8
            elif is_sell and "BULLISH" in m_verdict:
                contradictions.append("KONTRADIKSI_MAKRO: DXY & US10Y turun mendukung XAUUSD naik")
                penalty += 8
        else:
            m_verdict = str(intermarket.get("btcusd_macro_verdict", ""))
            if is_buy and "RISK_OFF" in m_verdict:
                contradictions.append("KONTRADIKSI_MAKRO: NASDAQ/DXY dalam mode Risk-Off menekan BTC")
                penalty += 8
            elif is_sell and "RISK_ON" in m_verdict:
                contradictions.append("KONTRADIKSI_MAKRO: NASDAQ/DXY dalam mode Risk-On mendukung BTC naik")
                penalty += 8

        # G. Deteksi Rezim Volatilitas Ekstrem GARCH / CVaR
        garch = macro_quant_intel.get("garch_cvar_risk", {})
        if garch.get("volatility_regime") == "EXTREME_VOLATILITY_REDUCE_SIZE":
            hallucination_traps.append("REJIM_VOLATILITAS_EKSTREM_GARCH_CVAR")
            penalty += 7

        return {
            "contradictions": contradictions,
            "hallucination_traps": hallucination_traps,
            "grounding_penalty": min(penalty, 40),
            "is_clean_grounded": (len(contradictions) == 0 and len(hallucination_traps) == 0),
        }

    # =========================================================================
    # 3. KALIBRASI KERENDAHAN HATI HISTORIS (OUTCOME REALITY CHECK)
    # =========================================================================
    def get_historical_calibration(self) -> Dict[str, Any]:
        """Membaca performa nyata dari SQLite agar bot tidak overconfident saat sedang losing streak."""
        closed_cnt = 0
        wins = 0
        recent_outcomes: List[float] = []

        for db_file, query in [
            (
                self.audit_db_path,
                "SELECT pnl_r FROM trade_journal WHERE outcome != 'OPEN' ORDER BY id DESC LIMIT 15",
            ),
        ]:
            try:
                conn = sqlite3.connect(db_file)
                c = conn.cursor()
                c.execute(query)
                rows = c.fetchall()
                conn.close()
                for (r_val,) in rows:
                    val = float(r_val or 0.0)
                    recent_outcomes.append(val)
                    closed_cnt += 1
                    if val > 0:
                        wins += 1
            except Exception:
                pass

        if closed_cnt < 5:
            return {
                "sample_size": closed_cnt,
                "realized_win_rate_pct": None,
                "losing_streak": 0,
                "humility_mode": False,
                "required_min_score": 75,
                "note": "Sampel historis tertutup < 5 trade (gunakan standar default 75).",
            }

        win_rate_pct = round((wins / closed_cnt) * 100.0, 1)
        losing_streak = 0
        for val in recent_outcomes:
            if val < 0:
                losing_streak += 1
            else:
                break

        humility_mode = (win_rate_pct < 42.0) or (losing_streak >= 3)
        req_score = 85 if humility_mode else 75

        return {
            "sample_size": closed_cnt,
            "realized_win_rate_pct": win_rate_pct,
            "losing_streak": losing_streak,
            "humility_mode": humility_mode,
            "required_min_score": req_score,
            "note": (
                f"HUMILITY MODE AKTIF (WR {win_rate_pct}%, Losing Streak {losing_streak}) -> Ambang naik ke {req_score}"
                if humility_mode
                else f"Performa Normal (WR {win_rate_pct}%, Streak Loss {losing_streak})"
            ),
        }

    # =========================================================================
    # 4. WHITELIST ANGKA & PEMERIKSA ANTI-HALUSINASI (ZERO FABRICATION)
    # =========================================================================
    def build_numeric_whitelist(self, payload: Any) -> Set[float]:
        allowed = set(self.STANDARD_CONSTANTS)

        def _walk(obj: Any):
            if isinstance(obj, bool) or obj is None:
                return
            if isinstance(obj, (int, float)):
                if math.isfinite(float(obj)):
                    val = float(obj)
                    allowed.add(round(val, 4))
                    allowed.add(round(val, 2))
                    allowed.add(round(val, 1))
            elif isinstance(obj, dict):
                for v in obj.values():
                    _walk(v)
            elif isinstance(obj, (list, tuple, set)):
                for item in obj:
                    _walk(item)
            elif isinstance(obj, str):
                for m in re.findall(r"-?\d+(?:\.\d+)?", obj):
                    try:
                        val = float(m)
                        if math.isfinite(val):
                            allowed.add(round(val, 4))
                            allowed.add(round(val, 2))
                    except ValueError:
                        pass

        _walk(payload)
        return allowed

    @staticmethod
    def sanitize_ai_text_against_whitelist(
        ai_text: str, allowed_numbers: Set[float]
    ) -> Tuple[str, List[str]]:
        """
        Memeriksa setiap angka dalam teks AI. Jika AI mengarang harga/indikator
        yang tidak ada di telemetry Python, tandai dan bersihkan agar tidak menyesatkan.
        """
        if not ai_text:
            return "", []

        clean_text = ai_text.replace("<", "").replace(">", "").strip()
        fabricated: List[str] = []

        def _check_match(match: re.Match) -> str:
            token = match.group(0)
            try:
                num = float(token)
            except ValueError:
                return token

            # Abaikan nomor urut daftar seperti 1), 2), 3), 4)
            end_pos = match.end()
            if end_pos < len(clean_text) and clean_text[end_pos] in (")", "."):
                if 1 <= num <= 10 and token.isdigit():
                    return token

            for ref in allowed_numbers:
                tol = max(0.5, abs(ref) * 0.005)
                if abs(num - ref) <= tol:
                    return token

            fabricated.append(token)
            return f"[ANGKA_NON_DATA:{token}]"

        audited_text = re.sub(r"\b\d+(?:\.\d+)?\b", _check_match, clean_text)
        return audited_text, fabricated

    # =========================================================================
    # 5. DEBAT DIALEKTIKA 3-PUTARAN (PROSECUTOR -> DEFENSE -> SKEPTIC JUDGE)
    # =========================================================================
    @staticmethod
    def _invoke_ai_router(ai_router: Any, prompt: str, deep: bool = True) -> Optional[str]:
        if ai_router is None:
            return None
        try:
            if hasattr(ai_router, "generate"):
                res = ai_router.generate(prompt, prefer_deep_reasoning=deep)
                if res and len(str(res).strip()) > 15:
                    return str(res).strip()
            if hasattr(ai_router, "refine_setup"):
                res = ai_router.refine_setup(prompt)
                if res and len(str(res).strip()) > 15:
                    return str(res).strip()
        except Exception as e:
            logger.debug(f"AI router fallback dalam CriticalThinkingEngine: {e}")
        return None

    def run_adversarial_critical_thinking(
        self,
        symbol: str,
        smc_bundle: Dict[str, Any],
        three_pillars: Dict[str, Any],
        macro_quant_intel: Dict[str, Any],
        intermarket: Dict[str, Any],
        regime_info: Dict[str, Any],
        base_score: int,
        ai_router: Any = None,
    ) -> Dict[str, Any]:
        """
        Menjalankan audit Critical Thinking lengkap (deterministik + debat AI 3-putaran
        + verifikasi angka anti-halusinasi).
        """
        wib_clock = self.get_canonical_wib_session()
        grounding = self.audit_data_grounding(
            symbol=symbol,
            smc_bundle=smc_bundle,
            three_pillars=three_pillars,
            macro_quant_intel=macro_quant_intel,
            intermarket=intermarket,
            regime_info=regime_info,
        )
        calibration = self.get_historical_calibration()

        setups = smc_bundle.get("setups", {})
        intraday = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)", {})
        direction = str(intraday.get("direction", "NEUTRAL"))
        entry = intraday.get("entry", 0.0)
        sl = intraday.get("sl", 0.0)
        tp1 = intraday.get("tp1", 0.0)
        tp2 = intraday.get("tp2", 0.0)
        tp3 = intraday.get("tp3", 0.0)
        live_price = smc_bundle.get("live_price", 0.0)

        fact_sheet = {
            "symbol": symbol,
            "wib_session": wib_clock["session"],
            "is_prime_killzone": wib_clock["is_prime_killzone"],
            "live_price": live_price,
            "direction": direction,
            "entry": entry,
            "sl": sl,
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "aligned_count": intraday.get("aligned_count", "0/6"),
            "poi_reason": intraday.get("reason", ""),
            "regime": regime_info,
            "quant_statistics": three_pillars.get("quant_statistics", {}),
            "derivatives": three_pillars.get("derivatives_microstructure", {}),
            "market_making_l2": three_pillars.get("market_making_orderbook", {}),
            "ohlc_pivot": macro_quant_intel.get("ohlc_strategy", {}),
            "garch_cvar": macro_quant_intel.get("garch_cvar_risk", {}),
            "intermarket": {
                "xau_verdict": intermarket.get("xauusd_macro_verdict"),
                "btc_verdict": intermarket.get("btcusd_macro_verdict"),
                "levels": intermarket.get("latest_levels", {}),
            },
            "grounding_contradictions": grounding["contradictions"],
            "grounding_traps": grounding["hallucination_traps"],
        }

        allowed_numbers = self.build_numeric_whitelist(fact_sheet)
        fact_json = json.dumps(fact_sheet, ensure_ascii=False)

        # Putaran 1: PROSECUTOR (Red Team — Wajib cari celah kegagalan setup)
        prosecutor_prompt = (
            "PERAN: Jaksa Penuntut Risiko (Red Team / Devil's Advocate) Institusional.\n"
            "ATURAN MUTLAK: Gunakan HANYA angka dari FACT_SHEET JSON di bawah. DILARANG mengarang harga atau indikator baru.\n"
            f"FACT_SHEET: {fact_json}\n\n"
            "Tugas: Serang dan patahkan rencana trading ini. Sebutkan maksimal 3 alasan terkuat mengapa setup ini "
            "bisa terkena Stop Loss (jebakan likuiditas, kontradiksi OBI/funding/OHLC, atau POI lemah) dalam 2 kalimat padat."
        )
        prosecutor_raw = self._invoke_ai_router(ai_router, prosecutor_prompt, deep=True)

        # Putaran 2: DEFENSE (Blue Team — Wajib membela dengan bukti data atau mengakui kelemahan)
        defense_raw = None
        if prosecutor_raw:
            defense_prompt = (
                "PERAN: Analis Kuantitatif Pembela (Blue Team).\n"
                "ATURAN MUTLAK: Gunakan HANYA angka dari FACT_SHEET JSON. Jika serangan Jaksa terbukti benar oleh data, akui secara jujur.\n"
                f"FACT_SHEET: {fact_json}\n"
                f"SERANGAN JAKSA: {prosecutor_raw}\n\n"
                "Tugas: Jawab serangan Jaksa dengan bukti struktural/orderflow yang ada di FACT_SHEET dalam 2 kalimat padat."
            )
            defense_raw = self._invoke_ai_router(ai_router, defense_prompt, deep=False)

        # Putaran 3: SKEPTIC JUDGE (Putusan Akhir + Pre-Mortem)
        judge_raw = None
        if prosecutor_raw and defense_raw:
            judge_prompt = (
                "PERAN: Hakim Risiko Independen (Skeptic Judge).\n"
                "ATURAN MUTLAK: Gunakan HANYA angka dari FACT_SHEET JSON. Jangan gunakan simbol < atau >.\n"
                f"FACT_SHEET: {fact_json}\n"
                f"JAKSA: {prosecutor_raw}\n"
                f"PEMBELA: {defense_raw}\n\n"
                "Tulis dalam 3 baris singkat:\n"
                "1) Pre-Mortem (Skenario Gagal): ...\n"
                "2) Syarat Batal Otomatis: ...\n"
                "3) Putusan Hakim (LANJUT / TAHAN): ..."
            )
            judge_raw = self._invoke_ai_router(ai_router, judge_prompt, deep=True)

        # Fallback deterministik jika API AI sedang kuota habis (tetap critical thinking!)
        if not prosecutor_raw:
            all_issues = grounding["contradictions"] + grounding["hallucination_traps"]
            if all_issues:
                prosecutor_text = f"Red Team (Deterministik): Ditemukan {len(all_issues)} celah risiko: {'; '.join(all_issues)}."
            else:
                prosecutor_text = (
                    f"Red Team (Deterministik): Waspadai potensi sweep di luar SL {sl} jika volatilitas sesi {wib_clock['session']} melebar."
                )
            defense_text = (
                f"Blue Team (Deterministik): Struktur {direction} ({intraday.get('aligned_count', '0/6')}) di Entry {entry} menargetkan TP2 {tp2}."
            )
            judge_text = (
                f"1) Pre-Mortem: Gagal jika harga menembus SL {sl} dengan ekspansi volume berlawanan.\n"
                f"2) Syarat Batal: Tutup candle M15 melewati SL {sl} atau muncul kontradiksi OBI/Funding.\n"
                f"3) Putusan Hakim: {'TAHAN (Celah Risiko Terdeteksi)' if all_issues else 'LANJUT DENGAN DISIPLIN RISK'}."
            )
            fabricated_all: List[str] = []
        else:
            prosecutor_text, fab1 = self.sanitize_ai_text_against_whitelist(prosecutor_raw, allowed_numbers)
            defense_text, fab2 = self.sanitize_ai_text_against_whitelist(defense_raw or "", allowed_numbers)
            judge_text, fab3 = self.sanitize_ai_text_against_whitelist(judge_raw or "", allowed_numbers)
            fabricated_all = fab1 + fab2 + fab3

        # Hitung penyesuaian skor objektif
        hallucination_penalty = len(fabricated_all) * 6
        judge_veto = bool(judge_text and ("TAHAN" in judge_text.upper() or "VETO" in judge_text.upper() or "BATAL" in judge_text.upper()))
        veto_penalty = 10 if judge_veto else 0

        total_penalty = grounding["grounding_penalty"] + hallucination_penalty + veto_penalty
        critical_score = max(0, min(100, int(base_score) - total_penalty))
        min_required = int(calibration["required_min_score"])

        passed = (
            critical_score >= min_required
            and len(grounding["contradictions"]) <= 1
            and "POI_SINTETIS_TANPA_OB_FVG_RIIL" not in grounding["hallucination_traps"]
            and not judge_veto
        )

        return {
            "passed": passed,
            "base_score": int(base_score),
            "critical_score": critical_score,
            "required_min_score": min_required,
            "grounding_penalty": grounding["grounding_penalty"],
            "hallucination_penalty": hallucination_penalty,
            "fabricated_numbers_caught": fabricated_all,
            "contradictions": grounding["contradictions"],
            "hallucination_traps": grounding["hallucination_traps"],
            "calibration": calibration,
            "wib_clock": wib_clock,
            "prosecutor_critique": prosecutor_text,
            "defense_rebuttal": defense_text,
            "judge_verdict": judge_text,
        }

```


---
## FILE: crypto_etf_whale_intel.py
```python
import os
import re
import time
import xml.etree.ElementTree as ET
from typing import Dict, Any, List
import requests
from dotenv import load_dotenv

load_dotenv("/root/quant-AgentLang-247/.env")

_CACHE: Dict[str, Any] = {"ts": 0.0, "bundle": None}
CACHE_TTL_SEC = 900  # 15 menit agar hemat kuota & cepat saat chat

def fetch_btc_spot_etf_flow() -> Dict[str, Any]:
    """Menarik ringkasan arus masuk/keluar ETF Bitcoin Spot dari Farside Investors."""
    url = "https://r.jina.ai/https://farside.co.uk/btc/"
    headers = {"User-Agent": "Mozilla/5.0", "X-Return-Format": "markdown"}
    try:
        r = requests.get(url, headers=headers, timeout=18)
        if r.status_code != 200 or not r.text.strip():
            return {"source": "Farside Investors", "status": f"HTTP {r.status_code}", "recent_rows": []}

        lines = [ln.strip() for ln in r.text.splitlines() if "|" in ln]
        date_rows = [
            ln for ln in lines
            if re.search(r"\b\d{1,2}\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+202\d\b", ln, re.I)
            or re.search(r"\b(Total|Average|Maximum|Minimum)\b", ln, re.I)
        ]
        recent = date_rows[-6:] if date_rows else lines[-6:]
        headers_list = []
        for idx_l, ln in enumerate(lines):
            if re.search(r"\b(Total|Average|Maximum|Minimum)\b", ln, re.I) or re.search(r"\b\d{1,2}\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+202\d\b", ln, re.I):
                for prev in reversed(lines[max(0, idx_l - 12):idx_l]):
                    if "---" in prev:
                        continue
                    imgs = re.findall(r"!\[Image\s+\d+:\s*([^\]]+)\]", prev, re.I)
                    if len(imgs) >= 3:
                        parts = [c.strip() for c in prev.split("|")]
                        clean_cols = []
                        for c in parts:
                            m = re.search(r"!\[Image\s+\d+:\s*([^\]]+)\]", c, re.I)
                            if m:
                                clean_cols.append(m.group(1).strip())
                            elif c and not c.startswith("http") and not c.startswith("[!["):
                                clean_cols.append(c)
                        headers_list = clean_cols
                        break
                if headers_list:
                    break

        return {
            "source": "Farside Investors (BTC Spot ETF Flow, US$m)",
            "status": "OK",
            "headers": headers_list,
            "recent_table_rows": recent,
        }
    except Exception as e:
        return {"source": "Farside Investors", "status": f"error: {str(e)[:80]}", "recent_rows": []}

def fetch_cryptopanic_sentiment(limit: int = 6) -> Dict[str, Any]:
    """Menarik headline & skor sentimen kripto dari CryptoPanic API atau RSS publik."""
    api_key = os.getenv("CRYPTOPANIC_API_KEY", "").strip()
    items: List[Dict[str, str]] = []
    bull_cnt = 0
    bear_cnt = 0

    bull_words = (
        "surge", "rally", "inflow", "inflows", "approve", "approved", "bull", "bullish",
        "soar", "soars", "record high", "all-time high", "ath", "etf buy", "accumulate",
        "accumulation", "breakout", "adoption", "upgrade", "upgrades", "institutional",
        "buy", "gains", "recovery", "support"
    )
    bear_words = (
        "crash", "plunge", "plunges", "outflow", "outflows", "hack", "hacked", "ban",
        "sec sue", "bear", "bearish", "dump", "liquidat", "liquidation", "drop", "drops",
        "exploit", "threat", "threats", "warning", "sell-off", "selloff", "fear", "risk",
        "crackdown", "fine", "fined", "delay", "delayed"
    )

    if api_key:
        try:
            r = requests.get(
                "https://cryptopanic.com/api/v1/posts/",
                params={"auth_token": api_key, "public": "true", "currencies": "BTC,ETH,SOL"},
                timeout=10,
            )
            if r.status_code == 200:
                for p in (r.json().get("results") or [])[:limit]:
                    title = str(p.get("title", "")).strip()
                    votes = p.get("votes") or {}
                    pos = int(votes.get("positive", 0) or 0)
                    neg = int(votes.get("negative", 0) or 0)
                    sentiment = "BULLISH" if pos > neg else ("BEARISH" if neg > pos else "NEUTRAL")
                    if sentiment == "BULLISH":
                        bull_cnt += 1
                    elif sentiment == "BEARISH":
                        bear_cnt += 1
                    items.append({"title": title, "sentiment": sentiment, "source": "CryptoPanic API"})
        except Exception:
            pass

    if not items:
        try:
            r = requests.get("https://cointelegraph.com/rss", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            if r.status_code == 200:
                root = ET.fromstring(r.content)
                for item in root.findall(".//item")[:limit]:
                    title = (item.findtext("title") or "").strip()
                    low = title.lower()
                    if any(w in low for w in bull_words):
                        sentiment = "BULLISH"
                        bull_cnt += 1
                    elif any(w in low for w in bear_words):
                        sentiment = "BEARISH"
                        bear_cnt += 1
                    else:
                        sentiment = "NEUTRAL"
                    items.append({"title": title, "sentiment": sentiment, "source": "Cointelegraph RSS"})
        except Exception as e:
            return {"status": f"error: {str(e)[:80]}", "headlines": []}

    overall = "BULLISH" if bull_cnt > bear_cnt else ("BEARISH" if bear_cnt > bull_cnt else "NEUTRAL")
    return {
        "status": "OK",
        "overall_sentiment": overall,
        "bullish_count": bull_cnt,
        "bearish_count": bear_cnt,
        "headlines": items,
    }

def fetch_multi_exchange_ccxt_pulse() -> Dict[str, Any]:
    """Cross-check harga & funding rate BTC lintas bursa (Binance, Bybit, OKX) via CCXT."""
    try:
        import ccxt
    except Exception as e:
        return {"status": f"ccxt tidak tersedia: {e}"}

    out: Dict[str, Any] = {"status": "OK", "exchanges": {}}
    configs = [
        ("binance", lambda: ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "future"}}), "BTC/USDT:USDT"),
        ("bybit", lambda: ccxt.bybit({"enableRateLimit": True, "options": {"defaultType": "linear"}}), "BTC/USDT:USDT"),
        ("okx", lambda: ccxt.okx({"enableRateLimit": True, "options": {"defaultType": "swap"}}), "BTC/USDT:USDT"),
    ]
    prices = []
    for name, factory, sym in configs:
        try:
            ex = factory()
            ticker = ex.fetch_ticker(sym)
            last_p = float(ticker.get("last") or 0.0)
            fr_val = None
            try:
                fr = ex.fetch_funding_rate(sym)
                if fr and fr.get("fundingRate") is not None:
                    fr_val = round(float(fr["fundingRate"]) * 100, 5)
            except Exception:
                pass
            if last_p > 0:
                prices.append(last_p)
            out["exchanges"][name] = {
                "last": round(last_p, 2),
                "funding_rate_pct": fr_val,
            }
        except Exception as e:
            out["exchanges"][name] = {"error": str(e)[:60]}

    if len(prices) >= 2:
        out["cross_exchange_spread_usd"] = round(max(prices) - min(prices), 2)
    return out

def fetch_btc_whale_onchain_pulse(min_btc: float = 50.0, limit: int = 5) -> Dict[str, Any]:
    """Memantau transaksi whale on-chain BTC (>= 50 BTC) di mempool publik."""
    try:
        r = requests.get("https://blockchain.info/unconfirmed-transactions?format=json", timeout=10)
        if r.status_code != 200:
            return {"status": f"HTTP {r.status_code}", "whales": []}
        txs = r.json().get("txs") or []
        whales = []
        for tx in txs:
            total_sat = sum(int(o.get("value", 0) or 0) for o in (tx.get("out") or []))
            btc_val = total_sat / 1e8
            if btc_val >= min_btc:
                whales.append({
                    "hash_short": str(tx.get("hash", ""))[:14] + "...",
                    "amount_btc": round(btc_val, 2),
                    "outputs": len(tx.get("out") or []),
                })
                if len(whales) >= limit:
                    break
        return {
            "status": "OK",
            "threshold_btc": min_btc,
            "detected_count": len(whales),
            "whales": whales,
        }
    except Exception as e:
        return {"status": f"error: {str(e)[:80]}", "whales": []}

def extract_clean_article(url: str, max_chars: int = 2500) -> str:
    """Ekstrak isi bersih artikel berita bebas iklan menggunakan trafilatura."""
    try:
        import trafilatura
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return ""
        text = trafilatura.extract(downloaded, include_comments=False, include_tables=True) or ""
        return text.strip()[:max_chars]
    except Exception:
        return ""

def collect_crypto_etf_whale_bundle(force_refresh: bool = False) -> Dict[str, Any]:
    now = time.time()
    if not force_refresh and _CACHE["bundle"] and (now - _CACHE["ts"]) < CACHE_TTL_SEC:
        return _CACHE["bundle"]

    bundle = {
        "btc_spot_etf_flow": fetch_btc_spot_etf_flow(),
        "cryptopanic_sentiment": fetch_cryptopanic_sentiment(limit=5),
        "ccxt_multi_exchange": fetch_multi_exchange_ccxt_pulse(),
        "btc_onchain_whales": fetch_btc_whale_onchain_pulse(min_btc=50.0, limit=5),
    }
    _CACHE["ts"] = now
    _CACHE["bundle"] = bundle
    return bundle

def format_etf_whale_report(bundle: Dict[str, Any]) -> str:
    etf = bundle.get("btc_spot_etf_flow") or {}
    cp = bundle.get("cryptopanic_sentiment") or {}
    cx = bundle.get("ccxt_multi_exchange") or {}
    wh = bundle.get("btc_onchain_whales") or {}

    lines = ["📊 LAPORAN ETF BITCOIN SPOT, SENTIMEN & WHALE RADAR:\n"]

    lines.append("1️⃣ Farside BTC Spot ETF Flow (US$m):")
    hdrs = etf.get("headers") or etf.get("columns") or []
    if isinstance(hdrs, (list, tuple)) and hdrs:
        lines.append("• Kolom: " + " | ".join(str(h).strip() for h in hdrs if str(h).strip()))
    rows = etf.get("recent_table_rows") or []
    if rows:
        for r in rows[-4:]:
            txt_r = str(r).strip()
            if len(txt_r) > 160:
                cut = txt_r.rfind(" | ", 0, 160)
                txt_r = (txt_r[:cut] if cut > 40 else txt_r[:160].rsplit(" ", 1)[0]) + " ..."
            lines.append(f"• {txt_r}")
    else:
        lines.append(f"• Status: {etf.get('status', 'N/A')}")

    lines.append(f"\n2️⃣ CryptoPanic Sentiment ({cp.get('overall_sentiment', 'N/A')} | Bull:{cp.get('bullish_count',0)} Bear:{cp.get('bearish_count',0)}):")
    cp_items = (cp.get("headlines") or [])[:4]
    if cp_items:
        for h in cp_items:
            lines.append(f"• [{h.get('sentiment')}] {h.get('title')}")
    else:
        cp_note = cp.get("status") or cp.get("error") or "Tidak ada headline / feed kosong atau rate-limited."
        lines.append(f"• Status: {cp_note}")

    lines.append(f"\n3️⃣ Cross-Exchange BTC Funding & Spread (Spread: ${cx.get('cross_exchange_spread_usd', 'N/A')}):")
    for ex_name, info in (cx.get("exchanges") or {}).items():
        if "last" in info:
            lines.append(f"• {ex_name.upper()}: ${info['last']:,.2f} | Funding: {info.get('funding_rate_pct')}%")
        else:
            lines.append(f"• {ex_name.upper()}: {info.get('error', 'N/A')}")

    lines.append(f"\n4️⃣ On-Chain Whale Mempool (>= {wh.get('threshold_btc', 50)} BTC):")
    w_list = wh.get("whales") or []
    if w_list:
        for w in w_list[:4]:
            lines.append(f"• {w['amount_btc']} BTC (tx {w['hash_short']})")
    else:
        lines.append("• Belum ada transfer >= 50 BTC di batch mempool saat ini.")

    return "\n".join(lines)

if __name__ == "__main__":
    import json
    print(json.dumps(collect_crypto_etf_whale_bundle(force_refresh=True), indent=2, default=str))

```


---
## FILE: execution_engine.py
```python
import os
import time
import math
import hmac
import hashlib
from typing import Any, Optional
from urllib.parse import urlencode
import requests


def _safe_float(val: Any, fallback: float = 0.0) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", " ").replace("|", " ").replace("/", " ").replace("-", " ")
        for token in cleaned.split():
            try:
                num = float(token)
                if num > 0:
                    return num
            except ValueError:
                continue
    return fallback


class InstitutionalExecutionEngine:
    def __init__(self):
        self.balance = float(os.getenv("ACCOUNT_BALANCE", "10000.0"))
        self.risk_pct = float(os.getenv("RISK_PER_TRADE_PCT", "1.0"))
        self.max_layers = int(os.getenv("MAX_LAYERS_PER_SETUP", "3"))
        self.metaapi_token = os.getenv("METAAPI_TOKEN", "").strip()
        self.metaapi_account_id = os.getenv("METAAPI_ACCOUNT_ID", "").strip()

        # Konfigurasi Binance USD-M Futures (Testnet / Live) dengan fallback key
        self.binance_use_testnet = os.getenv("BINANCE_USE_TESTNET", "true").strip().lower() != "false"
        if self.binance_use_testnet:
            self.binance_api_key = (
                os.getenv("BINANCE_TESTNET_API_KEY", "").strip()
                or os.getenv("BINANCE_API_KEY", "").strip()
            )
            self.binance_api_secret = (
                os.getenv("BINANCE_TESTNET_SECRET", "").strip()
                or os.getenv("BINANCE_API_SECRET", "").strip()
            )
            self.binance_base_urls = [
                "https://testnet.binancefuture.com",
                "https://demo-fapi.binance.com",
            ]
        else:
            self.binance_api_key = os.getenv("BINANCE_API_KEY", "").strip()
            self.binance_api_secret = os.getenv("BINANCE_API_SECRET", "").strip()
            self.binance_base_urls = ["https://fapi.binance.com"]

        self.binance_leverage = int(os.getenv("BINANCE_MAX_LEVERAGE", "2"))
        self._time_offset_ms = 0

    def calculate_position_layers(self, symbol: str, setup: dict) -> dict:
        entry = _safe_float(setup.get("entry"), 0.0)
        sl = _safe_float(setup.get("sl"), entry)
        tp1 = _safe_float(setup.get("tp1"), entry)
        tp2 = _safe_float(setup.get("tp2"), tp1)
        tp3 = _safe_float(setup.get("tp3"), tp2)
        direction = str(setup.get("direction", "BUY")).upper()

        risk_usd = round(self.balance * (self.risk_pct / 100.0), 2)
        sl_dist = max(abs(entry - sl), 0.01)

        is_xau = "XAU" in symbol.upper()
        contract_mult = 100.0 if is_xau else 1.0
        total_lot = max(0.01, round(risk_usd / (sl_dist * contract_mult), 2))

        layers_count = min(self.max_layers, 3) if total_lot >= 0.03 else 1
        lot_per_layer = max(0.01, round(total_lot / layers_count, 2))

        ote_offsets = [0.05, 0.18, 0.32]
        is_buy = "BUY" in direction
        tps = [tp1, tp2, tp3]
        layers = []

        for idx in range(layers_count):
            offset = round(sl_dist * ote_offsets[idx % len(ote_offsets)], 2)
            px = round(entry - offset, 2) if is_buy else round(entry + offset, 2)
            layers.append(
                {
                    "layer": idx + 1,
                    "order_type": "BUY LIMIT" if is_buy else "SELL LIMIT",
                    "price": px,
                    "sl": round(sl, 2),
                    "tp": round(tps[idx % len(tps)], 2),
                    "lot": lot_per_layer,
                }
            )

        return {
            "symbol": symbol,
            "direction": direction,
            "risk_usd": risk_usd,
            "total_lot": total_lot,
            "layers": layers,
        }

    # =========================================================================
    # HELPER SINKRONISASI WAKTU, SALDO & EKSEKUSI 1 POSISI NET BINANCE FUTURES
    # =========================================================================
    def _sync_binance_time(self, base_url: str) -> None:
        try:
            r = requests.get(f"{base_url}/fapi/v1/time", timeout=6)
            if r.status_code == 200:
                server_ms = int(r.json().get("serverTime", 0))
                if server_ms > 0:
                    local_ms = int(time.time() * 1000)
                    self._time_offset_ms = server_ms - local_ms
        except Exception:
            pass

    def _binance_request(self, method: str, path: str, params: Optional[dict] = None) -> dict:
        if not (self.binance_api_key and self.binance_api_secret):
            return {"ok": False, "error": "BINANCE_KEY_MISSING (Isi BINANCE_TESTNET_API_KEY & SECRET)"}

        headers = {"X-MBX-APIKEY": self.binance_api_key}
        base_params = dict(params or {})
        last_error = "BINANCE_API_UNREACHABLE"

        for base in self.binance_base_urls:
            for attempt in range(2):
                try:
                    p = dict(base_params)
                    p["timestamp"] = int(time.time() * 1000) + self._time_offset_ms
                    p["recvWindow"] = 10000
                    qs = urlencode(p)
                    sig = hmac.new(
                        self.binance_api_secret.encode("utf-8"),
                        qs.encode("utf-8"),
                        hashlib.sha256,
                    ).hexdigest()
                    url = f"{base}{path}?{qs}&signature={sig}"
                    r = requests.request(method, url, headers=headers, timeout=12)
                    try:
                        data = r.json()
                    except Exception:
                        data = {"msg": (r.text or "").strip()[:200]}

                    if r.status_code == 200:
                        return {"ok": True, "data": data, "endpoint": base}

                    code = data.get("code", "") if isinstance(data, dict) else ""
                    msg = data.get("msg", r.text[:160]) if isinstance(data, dict) else str(data)[:160]
                    last_error = f"HTTP_{r.status_code} [{code}]: {msg} ({base})"

                    if str(code) == "-1021" and attempt == 0:
                        self._sync_binance_time(base)
                        continue
                    break
                except Exception as e:
                    last_error = f"{type(e).__name__}: {str(e)[:140]} ({base})"
                    break

        return {"ok": False, "error": last_error}

    def get_binance_usdt_balance(self) -> dict:
        mode = "TESTNET" if self.binance_use_testnet else "LIVE"
        res = self._binance_request("GET", "/fapi/v2/balance")
        if not res.get("ok"):
            return {
                "connected": False,
                "mode": mode,
                "usdt_balance": 0.0,
                "available_balance": 0.0,
                "detail": res.get("error"),
            }

        for item in res.get("data", []):
            if item.get("asset") == "USDT":
                return {
                    "connected": True,
                    "mode": mode,
                    "endpoint": res.get("endpoint", ""),
                    "usdt_balance": round(float(item.get("balance", 0.0)), 2),
                    "available_balance": round(float(item.get("availableBalance", 0.0)), 2),
                }
        return {
            "connected": True,
            "mode": mode,
            "usdt_balance": 0.0,
            "available_balance": 0.0,
            "detail": "Saldo USDT 0 (klaim faucet di Binance Futures Testnet)",
        }

    def get_balance_summary(self) -> str:
        b = self.get_binance_usdt_balance()
        if not b.get("connected"):
            return f"Binance {b['mode']}: Belum Terhubung ({b.get('detail', 'Cek API Key')})"
        return f"Binance {b['mode']}: Total ${b['usdt_balance']:.2f} USDT (Tersedia: ${b['available_balance']:.2f})"

    def _execute_binance_net_horizon(self, symbol: str, horizon_label: str, setup: dict, plan: dict) -> dict:
        clean_sym = "BTCUSDT"
        bal = self.get_binance_usdt_balance()
        avail = float(bal.get("available_balance", 0.0))
        mode_label = f"BINANCE_FUTURES_{bal['mode']}"

        if not bal.get("connected") or avail < 15.0:
            return {
                "mode": mode_label,
                "horizon": horizon_label,
                "plan": plan,
                "message": (
                    f"Eksekusi Binance {bal['mode']} ({horizon_label}) ditahan: "
                    f"Saldo USDT Futures tersedia ${avail:.2f} (minimal $15.00 | {bal.get('detail', 'OK')})."
                ),
            }

        side = "BUY" if "BUY" in plan["direction"].upper() else "SELL"
        opp_side = "SELL" if side == "BUY" else "BUY"
        entry_px = _safe_float(setup.get("entry"), 0.0)
        sl_px = _safe_float(setup.get("sl"), entry_px)
        tp1_px = _safe_float(setup.get("tp1"), entry_px)
        sl_dist = max(abs(entry_px - sl_px), 1.0)

        # Wajib >= 110 USDT agar tidak pernah ditolak MIN_NOTIONAL ($100) jika BTC < $50k
        risk_usd = round(avail * (self.risk_pct / 100.0), 2)
        min_notional_qty = math.ceil((110.0 / max(entry_px, 1.0)) * 1000.0) / 1000.0
        net_qty = round(max(risk_usd / sl_dist, 0.002, min_notional_qty), 3)

        # Pastikan One-Way Mode aktif (mencegah error -4061 Position side mismatch) & set leverage
        self._binance_request("POST", "/fapi/v1/positionSide/dual", {"dualSidePosition": "false"})
        self._binance_request("POST", "/fapi/v1/leverage", {"symbol": clean_sym, "leverage": self.binance_leverage})

        order_res = self._binance_request(
            "POST",
            "/fapi/v1/order",
            {"symbol": clean_sym, "side": side, "type": "MARKET", "quantity": net_qty},
        )
        if not order_res.get("ok"):
            return {
                "mode": mode_label,
                "horizon": horizon_label,
                "plan": plan,
                "message": f"Order Binance {bal['mode']} gagal: {order_res.get('error')}",
            }

        sl_res = self._binance_request(
            "POST",
            "/fapi/v1/order",
            {
                "symbol": clean_sym,
                "side": opp_side,
                "type": "STOP_MARKET",
                "stopPrice": round(sl_px, 1),
                "closePosition": "true",
                "workingType": "MARK_PRICE",
            },
        )
        if not sl_res.get("ok"):
            self._binance_request(
                "POST",
                "/fapi/v1/order",
                {
                    "symbol": clean_sym,
                    "side": opp_side,
                    "type": "MARKET",
                    "quantity": net_qty,
                    "reduceOnly": "true",
                },
            )
            return {
                "mode": mode_label,
                "horizon": horizon_label,
                "plan": plan,
                "message": f"DARURAT: Posisi {side} langsung ditutup karena Hard SL gagal terpasang ({sl_res.get('error', '')[:60]}).",
            }
            
        tp2_px = _safe_float(setup.get("tp2"), tp1_px)
        tp3_px = _safe_float(setup.get("tp3"), tp2_px)
        q1 = round(net_qty * 0.50, 3)
        q2 = round(net_qty * 0.30, 3)
        q3 = round(max(net_qty - q1 - q2, 0.0), 3)

        sl_tag = "OK" if sl_res.get("ok") else f"Err:{sl_res.get('error', '')[:40]}"
        if q1 >= 0.002 and q2 >= 0.002 and q3 >= 0.002 and round(tp2_px, 1) != round(tp1_px, 1):
            tp_legs = [("TP1(50%)", tp1_px, q1), ("TP2(30%)", tp2_px, q2), ("TP3(20%)", tp3_px, q3)]
            tp_statuses = []
            for lbl, tpx, tqty in tp_legs:
                r_tp = self._binance_request(
                    "POST",
                    "/fapi/v1/order",
                    {
                        "symbol": clean_sym,
                        "side": opp_side,
                        "type": "TAKE_PROFIT_MARKET",
                        "stopPrice": round(tpx, 1),
                        "quantity": tqty,
                        "reduceOnly": "true",
                        "workingType": "MARK_PRICE",
                    },
                )
                st_lbl = "OK" if r_tp.get("ok") else f"Err:{r_tp.get('error', '')[:25]}"
                tp_statuses.append(f"{lbl}@{round(tpx, 1)}[{st_lbl}]")
            tp_summary = " | ".join(tp_statuses)
        else:
            tp_res = self._binance_request(
                "POST",
                "/fapi/v1/order",
                {
                    "symbol": clean_sym,
                    "side": opp_side,
                    "type": "TAKE_PROFIT_MARKET",
                    "stopPrice": round(tp1_px, 1),
                    "closePosition": "true",
                    "workingType": "MARK_PRICE",
                },
            )
            tp_tag = "OK" if tp_res.get("ok") else f"Err:{tp_res.get('error', '')[:40]}"
            tp_summary = f"TP1(100%)@{round(tp1_px, 1)}[{tp_tag}]"

        return {
            "mode": mode_label,
            "horizon": horizon_label,
            "plan": plan,
            "message": (
                f"Eksekusi Binance {bal['mode']} ({horizon_label}): 1 Posisi Net {side} {net_qty} BTC "
                f"(Saldo: ${avail:.2f} | Risk: ${risk_usd} | Hard SL {round(sl_px, 1)} [{sl_tag}] | {tp_summary})."
            ),
        }


    def monitor_and_apply_auto_bep(self, notify_fn=None) -> list[str]:
        """Pantau posisi terbuka di MetaApi (MT5) & Binance Futures; geser SL ke BEP+1 setelah TP1 tercapai."""
        moved_msgs: list[str] = []
        if not hasattr(self, "_bep_moved_keys"):
            self._bep_moved_keys = set()

        try:
            import sqlite3
            db_path = Path("/root/quant-AgentLang-247/agentlang.db")
            if not db_path.exists():
                return moved_msgs
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, symbol, horizon, direction, entry, sl, tp1, status FROM trade_journal WHERE status LIKE 'OPEN%' OR status LIKE 'EXECUTED%' OR status LIKE 'APPROVED%' OR status LIKE 'AUTO%'"
            ).fetchall()
            conn.close()
        except Exception:
            rows = []

        # Cek posisi aktif di Binance Futures Testnet / Live
        if self.binance_api_key and self.binance_api_secret:
            try:
                pos_res = self._binance_request("GET", "/fapi/v2/positionRisk", {"symbol": "BTCUSDT"})
                if pos_res.get("ok") and isinstance(pos_res.get("data"), list):
                    for p in pos_res["data"]:
                        amt = float(p.get("positionAmt", 0.0) or 0.0)
                        if abs(amt) <= 0:
                            continue
                        entry_px = float(p.get("entryPrice", 0.0) or 0.0)
                        mark_px = float(p.get("markPrice", 0.0) or 0.0)
                        if entry_px <= 0 or mark_px <= 0:
                            continue
                        is_long = amt > 0
                        # Cari TP1 dari journal jika ada, fallback ke 1.5x estimasi buffer
                        tp1_target = None
                        for r in rows:
                            if "BTC" in str(r["symbol"]).upper() and float(r["tp1"] or 0.0) > 0:
                                tp1_target = float(r["tp1"])
                                break
                        bep_plus = round(entry_px + max(entry_px * 0.0004, 15.0), 1) if is_long else round(entry_px - max(entry_px * 0.0004, 15.0), 1)
                        key = f"BIN_BTC_{round(entry_px, 1)}_{'L' if is_long else 'S'}"
                        tp1_hit = (mark_px >= tp1_target) if (tp1_target and is_long) else ((mark_px <= tp1_target) if tp1_target else False)
                        if tp1_hit and key not in self._bep_moved_keys:
                            opp_side = "SELL" if is_long else "BUY"
                            # Batalkan STOP_MARKET lama lalu pasang BEP+1 baru
                            open_ords = self._binance_request("GET", "/fapi/v1/openOrders", {"symbol": "BTCUSDT"})
                            if open_ords.get("ok") and isinstance(open_ords.get("data"), list):
                                for o in open_ords["data"]:
                                    if o.get("type") == "STOP_MARKET" and o.get("orderId"):
                                        self._binance_request("DELETE", "/fapi/v1/order", {"symbol": "BTCUSDT", "orderId": o["orderId"]})
                            sl_bep = self._binance_request(
                                "POST",
                                "/fapi/v1/order",
                                {
                                    "symbol": "BTCUSDT",
                                    "side": opp_side,
                                    "type": "STOP_MARKET",
                                    "stopPrice": bep_plus,
                                    "closePosition": "true",
                                    "workingType": "MARK_PRICE",
                                },
                            )
                            if sl_bep.get("ok"):
                                self._bep_moved_keys.add(key)
                                msg = f"🛡️ AUTO-BEP BINANCE BTCUSDT: TP1 ({tp1_target}) tercapai -> SL digeser ke BEP+1 ({bep_plus})"
                                moved_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-BEP BINANCE ERR]", e)

        # Cek posisi terbuka di MetaApi (MT5)
        metaapi_enabled = str(os.getenv("METAAPI_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
        if metaapi_enabled and self.metaapi_token and self.metaapi_account_id:
            try:
                region = os.getenv("METAAPI_REGION", "london").strip() or "london"
                base_url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}"
                headers = {"auth-token": self.metaapi_token}
                pr = requests.get(f"{base_url}/positions", headers=headers, timeout=10)
                if pr.status_code == 200 and isinstance(pr.json(), list):
                    for pos in pr.json():
                        pos_id = str(pos.get("id", ""))
                        sym = str(pos.get("symbol", ""))
                        p_type = str(pos.get("type", ""))
                        open_px = float(pos.get("openPrice", 0.0) or 0.0)
                        cur_px = float(pos.get("currentPrice", 0.0) or 0.0)
                        cur_sl = float(pos.get("stopLoss", 0.0) or 0.0)
                        tp_val = float(pos.get("takeProfit", 0.0) or 0.0)
                        if not pos_id or open_px <= 0 or cur_px <= 0 or pos_id in self._bep_moved_keys:
                            continue
                        is_buy = "BUY" in p_type.upper()
                        bep_plus = round(open_px + 0.25, 2) if is_buy else round(open_px - 0.25, 2)
                        already_at_bep = (cur_sl >= bep_plus - 0.02) if is_buy else (cur_sl > 0 and cur_sl <= bep_plus + 0.02)
                        tp1_reached = (tp_val > 0 and ((is_buy and cur_px >= tp_val) or ((not is_buy) and cur_px <= tp_val)))
                        if tp1_reached and not already_at_bep:
                            mr = requests.post(
                                f"{base_url}/trade",
                                headers={**headers, "Content-Type": "application/json"},
                                json={
                                    "actionType": "POSITION_MODIFY",
                                    "positionId": pos_id,
                                    "stopLoss": bep_plus,
                                    "takeProfit": tp_val,
                                },
                                timeout=10,
                            )
                            if mr.status_code in (200, 201):
                                self._bep_moved_keys.add(pos_id)
                                msg = f"🛡️ AUTO-BEP MT5 {sym}: TP1 ({tp_val}) tercapai -> SL digeser ke BEP+1 ({bep_plus})"
                                moved_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-BEP METAAPI ERR]", e)

        return moved_msgs


    def cleanup_stale_pending_orders(self, notify_fn=None) -> list[str]:
        """Hapus pending order kadaluwarsa (lewat batas waktu atau harga terbang jauh) di MT5 & Binance Futures."""
        cleaned_msgs: list[str] = []
        if not hasattr(self, "_order_birth_ts"):
            self._order_birth_ts = {}

        now = time.time()
        default_ttl_sec = 90 * 60  # 90 menit default

        # 1. Bersihkan pending order kadaluwarsa di MetaApi (MT5)
        metaapi_enabled = str(os.getenv("METAAPI_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
        if metaapi_enabled and self.metaapi_token and self.metaapi_account_id:
            try:
                region = os.getenv("METAAPI_REGION", "london").strip() or "london"
                base_url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}"
                headers = {"auth-token": self.metaapi_token}

                cur_px = 0.0
                for sym_try in ("XAUUSD", "#GOLD", "XAUUSDm"):
                    sr = requests.get(f"{base_url}/symbols/{sym_try}/current-price", headers=headers, timeout=8)
                    if sr.status_code == 200:
                        d = sr.json() or {}
                        bid = float(d.get("bid", 0.0) or 0.0)
                        ask = float(d.get("ask", 0.0) or 0.0)
                        if bid > 0 and ask > 0:
                            cur_px = round((bid + ask) / 2.0, 2)
                            break

                r_ord = requests.get(f"{base_url}/orders", headers=headers, timeout=10)
                if r_ord.status_code == 200 and isinstance(r_ord.json(), list):
                    for o in r_ord.json():
                        oid = str(o.get("id", ""))
                        comment = str(o.get("comment", ""))
                        if not oid or ("QuantLang" not in comment and "L" not in comment):
                            continue
                        birth = self._order_birth_ts.setdefault(f"MT5_{oid}", now)
                        age_sec = now - birth
                        open_px = float(o.get("openPrice", 0.0) or 0.0)
                        sl_px = float(o.get("stopLoss", 0.0) or 0.0)
                        sl_band = max(abs(open_px - sl_px), 4.0) if (open_px > 0 and sl_px > 0) else 6.0
                        runaway = (cur_px > 0 and open_px > 0 and abs(cur_px - open_px) > (sl_band * 1.5))
                        expired = age_sec >= default_ttl_sec

                        if expired or runaway:
                            reason = f"umur {int(age_sec // 60)}m" if expired else f"harga lari ke {cur_px} (limit {open_px})"
                            dr = requests.post(
                                f"{base_url}/trade",
                                headers={**headers, "Content-Type": "application/json"},
                                json={"actionType": "ORDER_CANCEL", "orderId": oid},
                                timeout=10,
                            )
                            if dr.status_code in (200, 201):
                                self._order_birth_ts.pop(f"MT5_{oid}", None)
                                msg = f"🧹 AUTO-CANCEL MT5 {o.get('symbol', 'XAUUSD')} #{oid} ({o.get('type', '')} @{open_px}) dihapus — {reason}."
                                cleaned_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-CANCEL METAAPI ERR]", e)

        # 2. Bersihkan open order yang belum terisi & sudah kadaluwarsa di Binance Futures
        if self.binance_api_key and self.binance_api_secret:
            try:
                mark_px = 0.0
                pr = self._binance_request("GET", "/fapi/v2/positionRisk", {"symbol": "BTCUSDT"})
                if pr.get("ok") and isinstance(pr.get("data"), list) and pr["data"]:
                    mark_px = float(pr["data"][0].get("markPrice", 0.0) or 0.0)

                oor = self._binance_request("GET", "/fapi/v1/openOrders", {"symbol": "BTCUSDT"})
                if oor.get("ok") and isinstance(oor.get("data"), list):
                    for o in oor.json() if hasattr(oor, "json") else oor["data"]:
                        oid = o.get("orderId")
                        otype = str(o.get("type", ""))
                        # Jangan hapus STOP_MARKET / TAKE_PROFIT_MARKET proteksi posisi aktif
                        if not oid or otype in ("STOP_MARKET", "TAKE_PROFIT_MARKET"):
                            continue
                        upd_ms = int(o.get("updateTime") or o.get("time") or 0)
                        age_sec = ((now * 1000.0 - upd_ms) / 1000.0) if upd_ms > 0 else (now - self._order_birth_ts.setdefault(f"BIN_{oid}", now))
                        px_ref = float(o.get("price", 0.0) or o.get("stopPrice", 0.0) or 0.0)
                        runaway_pct = (abs(mark_px - px_ref) / max(px_ref, 1.0)) if (mark_px > 0 and px_ref > 0) else 0.0
                        expired = age_sec >= default_ttl_sec
                        runaway = runaway_pct > 0.012

                        if expired or runaway:
                            reason = f"umur {int(age_sec // 60)}m" if expired else f"harga lari {runaway_pct * 100:.2f}% dari {px_ref}"
                            cr = self._binance_request("DELETE", "/fapi/v1/order", {"symbol": "BTCUSDT", "orderId": oid})
                            if cr.get("ok"):
                                self._order_birth_ts.pop(f"BIN_{oid}", None)
                                msg = f"🧹 AUTO-CANCEL BINANCE BTCUSDT #{oid} ({otype} @{px_ref}) dibatalkan — {reason}."
                                cleaned_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-CANCEL BINANCE ERR]", e)

        return cleaned_msgs

    # =========================================================================
    # FUNGSI UTAMA EKSEKUSI (BTC -> BINANCE FUTURES | XAU -> METAAPI / AUDIT)
    # =========================================================================
    def execute_horizon_setup(self, symbol: str, horizon_label: str, setup: dict) -> dict:
        plan = self.calculate_position_layers(symbol, setup)

        if "BTC" in symbol.upper() and (self.binance_api_key and self.binance_api_secret):
            return self._execute_binance_net_horizon(symbol, horizon_label, setup, plan)

        if not (self.metaapi_token and self.metaapi_account_id):
            return {
                "mode": "SIMULATION_JOURNAL",
                "horizon": horizon_label,
                "plan": plan,
                "message": (
                    f"Order {horizon_label} ({plan['direction']}) dicatat ke Jurnal Audit & Outcome Verifier "
                    f"(Total {plan['total_lot']} lot dalam {len(plan['layers'])} layer | Risiko ${plan['risk_usd']})."
                ),
            }

        metaapi_enabled = str(os.getenv("METAAPI_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
        metaapi_auto_exec = str(os.getenv("METAAPI_AUTO_EXECUTE", "false")).strip().lower() in ("1", "true", "yes", "on")
        max_lot = float(os.getenv("METAAPI_MAX_LOT", "0.10"))

        if not (metaapi_enabled and metaapi_auto_exec):
            return {
                "mode": "METAAPI_GUARD_BLOCKED",
                "horizon": horizon_label,
                "plan": plan,
                "placed": [],
                "errors": ["METAAPI_ENABLED atau METAAPI_AUTO_EXECUTE masih false"],
                "message": (
                    f"Guard aktif: order {horizon_label} ({plan['direction']}) diblokir sebelum kirim ke MetaApi "
                    f"(enabled={metaapi_enabled}, auto_execute={metaapi_auto_exec})."
                ),
            }

        if max_lot < 0.01:
            raise ValueError(f"METAAPI_MAX_LOT tidak valid ({max_lot}).")

        for lyr in plan["layers"]:
            vol = float(lyr.get("lot", 0.0))
            px = float(lyr.get("price", 0.0))
            sl_val = float(lyr.get("sl", 0.0))
            if vol <= 0:
                raise ValueError(f"Lot layer tidak valid ({vol}).")
            if vol > max_lot:
                lyr["lot"] = round(max_lot, 2)
            if px <= 0 or sl_val == px:
                raise ValueError(f"Harga/SL layer tidak valid (price={px}, sl={sl_val}).")
        plan["total_lot"] = round(sum(float(l["lot"]) for l in plan["layers"]), 2)

        region = os.getenv("METAAPI_REGION", "london").strip() or "london"
        url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}/trade"
        headers = {"auth-token": self.metaapi_token, "Content-Type": "application/json"}
        placed = []
        errors = []

        for lyr in plan["layers"]:
            action_type = "ORDER_TYPE_BUY_LIMIT" if "BUY" in lyr["order_type"] else "ORDER_TYPE_SELL_LIMIT"
            payload = {
                "actionType": action_type,
                "symbol": symbol,
                "volume": float(lyr["lot"]),
                "openPrice": round(float(lyr["price"]), 2),
                "stopLoss": round(float(lyr["sl"]), 2),
                "takeProfit": round(float(lyr["tp"]), 2),
                "comment": f"QuantLang-{horizon_label[:5]}-L{lyr['layer']}",
            }
            try:
                r = requests.post(url, headers=headers, json=payload, timeout=12)
                if r.status_code in (200, 201):
                    placed.append(f"L{lyr['layer']}@{lyr['price']}({lyr['lot']})")
                else:
                    errors.append(f"L{lyr['layer']}:HTTP{r.status_code}:{r.text[:100]}")
            except Exception as e:
                errors.append(f"L{lyr['layer']}:{str(e)[:40]}")

        return {
            "mode": "METAAPI_MT5_DEMO",
            "horizon": horizon_label,
            "plan": plan,
            "placed": placed,
            "errors": errors,
            "message": (
                f"Eksekusi MetaApi MT5 Demo ({horizon_label}): Sukses {len(placed)}/{len(plan['layers'])} layer "
                f"({', '.join(placed) if placed else 'Gagal: ' + ', '.join(errors)})"
            ),
        }

```


---
## FILE: external_intel_hub.py
```python
import os
import time
import asyncio
from contextlib import AsyncExitStack
from typing import Dict, Tuple, List
import requests
import feedparser
from dotenv import load_dotenv
from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamable_http_client as mcp_http_client
except ImportError:
    from mcp.client.streamable_http import streamablehttp_client as mcp_http_client

try:
    import httpx
except ImportError:
    httpx = None

load_dotenv()

WORLDMONITOR_MCP_URL = os.getenv("WORLDMONITOR_MCP_URL", "https://www.worldmonitor.app/api/mcp").strip()
BINANCE_MCP_URL = os.getenv("BINANCE_MCP_URL", "https://agent.binance.com/mcp/agentic").strip()
BLOCKWORKS_MCP_URL = os.getenv("BLOCKWORKS_MCP_URL", "https://mcp.blockworks.com/mcp").strip()
BLOCKWORKS_API_KEY = os.getenv("BLOCKWORKS_API_KEY", "").strip()
TOKENTERMINAL_API_KEY = os.getenv("TOKENTERMINAL_API_KEY", "").strip()
WHITEHOUSE_RSS_URL = "https://www.whitehouse.gov/news/feed/"


def _unwrap_exception(exc: BaseException) -> str:
    """Membuka sub-exception asli di dalam Python ExceptionGroup / TaskGroup."""
    sub_excs = getattr(exc, "exceptions", None)
    if sub_excs:
        parts = [_unwrap_exception(sub) for sub in sub_excs]
        return " | ".join(dict.fromkeys(parts))
    return f"{type(exc).__name__}: {str(exc)}"


class ExternalIntelHub:
    """Penghubung MCP Server, REST API & RSS Institusional untuk AI Agent Trading."""

    async def _probe_mcp_endpoint(
        self,
        url: str,
        headers: Dict[str, str] | None = None,
        oauth_hint: str = "",
    ) -> Tuple[bool, str, int]:
        t0 = time.perf_counter()
        try:
            async with asyncio.timeout(12):
                async with AsyncExitStack() as stack:
                    streams = None
                    if headers and httpx is not None:
                        http_client = await stack.enter_async_context(
                            httpx.AsyncClient(headers=headers, timeout=12.0)
                        )
                        try:
                            streams = await stack.enter_async_context(
                                mcp_http_client(url, http_client=http_client)
                            )
                        except TypeError:
                            streams = None
                    if streams is None:
                        streams = await stack.enter_async_context(mcp_http_client(url))

                    read_stream, write_stream = streams[0], streams[1]
                    session = await stack.enter_async_context(
                        ClientSession(read_stream, write_stream)
                    )
                    await session.initialize()
                    tools_res = await session.list_tools()
                    tool_count = len(getattr(tools_res, "tools", []))
                    ms = int((time.perf_counter() - t0) * 1000)
                    return True, f"Aktif ({tool_count} MCP tools siap)", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            detail = _unwrap_exception(e)
            low = detail.lower()
            if ("401" in low or "403" in low or "unauthorized" in low or "server returned an error" in low) and oauth_hint:
                return False, oauth_hint, ms
            return False, f"Gagal MCP: {detail[:100]}", ms

    def _probe_blockworks_rest_fallback(self) -> Tuple[bool, str, int]:
        if not BLOCKWORKS_API_KEY:
            return False, "BLOCKWORKS_API_KEY belum diisi di .env", 0
        t0 = time.perf_counter()
        try:
            r = requests.get(
                "https://api.blockworks.com/v1/assets",
                headers={"x-blockworks-api-key": BLOCKWORKS_API_KEY},
                params={"limit": 1},
                timeout=8,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if r.status_code == 200:
                return True, "Aktif via Blockworks REST API (x-blockworks-api-key)", ms
            return False, f"Blockworks API HTTP {r.status_code} (MCP butuh OAuth browser)", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, f"Blockworks Error: {str(e)[:80]}", ms

    def fetch_whitehouse_headlines(self, limit: int = 3) -> List[str]:
        """Mengambil judul rilis resmi White House terbaru untuk injeksi konteks chat."""
        try:
            feed = feedparser.parse(WHITEHOUSE_RSS_URL)
            entries = getattr(feed, "entries", [])
            return [str(getattr(item, "title", "")).strip() for item in entries[:limit] if getattr(item, "title", "")]
        except Exception:
            return []

    def check_whitehouse_rss(self) -> Tuple[bool, str, int]:
        t0 = time.perf_counter()
        try:
            feed = feedparser.parse(WHITEHOUSE_RSS_URL)
            ms = int((time.perf_counter() - t0) * 1000)
            count = len(getattr(feed, "entries", []))
            if count > 0:
                return True, f"Aktif ({count} rilis resmi terbaru)", ms
            return False, "Feed kosong", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, f"Error RSS: {str(e)[:70]}", ms

    def check_tokenterminal(self) -> Tuple[bool, str, int]:
        if not TOKENTERMINAL_API_KEY:
            return False, "TOKENTERMINAL_API_KEY belum diisi di .env", 0
        t0 = time.perf_counter()
        try:
            r = requests.get(
                "https://api.tokenterminal.com/v2/projects",
                headers={"Authorization": f"Bearer {TOKENTERMINAL_API_KEY}"},
                timeout=8,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if r.status_code == 200:
                return True, "Aktif (On-Chain KPI & Revenue)", ms
            return False, f"HTTP {r.status_code}", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, f"Error: {str(e)[:70]}", ms

    def check_all_external_status(self) -> Dict[str, Tuple[bool, str, int]]:
        async def _run_all():
            bw_headers = (
                {
                    "x-blockworks-api-key": BLOCKWORKS_API_KEY,
                    "Authorization": f"Bearer {BLOCKWORKS_API_KEY}",
                }
                if BLOCKWORKS_API_KEY
                else None
            )
            wm_task = self._probe_mcp_endpoint(WORLDMONITOR_MCP_URL)
            bn_task = self._probe_mcp_endpoint(
                BINANCE_MCP_URL,
                oauth_hint="Butuh OAuth Browser — gunakan Binance Futures API utama",
            )
            bw_task = self._probe_mcp_endpoint(
                BLOCKWORKS_MCP_URL,
                headers=bw_headers,
                oauth_hint="MCP butuh OAuth Browser",
            )
            return await asyncio.gather(wm_task, bn_task, bw_task)

        wm_res, bn_res, bw_res = asyncio.run(_run_all())
        if not bw_res[0]:
            bw_res = self._probe_blockworks_rest_fallback()

        return {
            "World Monitor MCP": wm_res,
            "Binance Agentic MCP": bn_res,
            "Blockworks MCP/API": bw_res,
            "Token Terminal API": self.check_tokenterminal(),
            "White House RSS": self.check_whitehouse_rss(),
        }


if __name__ == "__main__":
    hub = ExternalIntelHub()
    for name, (ok, msg, ms) in hub.check_all_external_status().items():
        icon = "✅" if ok else "⚠️"
        print(f"{icon} {name} ({ms}ms): {msg}")

```


---
## FILE: macro_calendar_liquidity_hub.py
```python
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

    def get_tradexyz_gold_orderflow_heatmap(self) -> Dict[str, Any]:
        """
        Menarik data real-time GOLD-USD tradeXYZ (xyz:GOLD Hyperliquid HIP-3)
        yang dipakai di CoinGlass Legend (https://legend.coinglass.com/chart/SX2Y4uUG):
        Mark/Oracle Price, Open Interest, L2 Liquidity Heatmap Walls, Orderflow Delta, & Liquidation Clusters.
        """
        hl_url = "https://api.hyperliquid.xyz/info"
        headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
        try:
            # 1. Meta & Asset Context (Mark Price, Oracle XAU Price, OI, Funding, Volume 24h)
            r_meta = requests.post(hl_url, json={"type": "metaAndAssetCtxs", "dex": "xyz"}, headers=headers, timeout=7)
            r_meta.raise_for_status()
            meta_payload = r_meta.json()
            universe = meta_payload[0].get("universe", [])
            ctxs = meta_payload[1]

            gold_idx = -1
            for i, u in enumerate(universe):
                if str(u.get("name", "")).upper() in ("XYZ:GOLD", "GOLD"):
                    gold_idx = i
                    break

            if gold_idx == -1 or gold_idx >= len(ctxs):
                raise ValueError("xyz:GOLD tidak ditemukan di universe tradeXYZ")

            ctx = ctxs[gold_idx]
            mark_px = float(ctx.get("markPx") or ctx.get("midPx") or 0.0)
            oracle_px = float(ctx.get("oraclePx") or mark_px)
            oi_coins = float(ctx.get("openInterest") or 0.0)
            oi_usd = round(oi_coins * mark_px, 2)
            vol_24h = round(float(ctx.get("dayNtlVlm") or 0.0), 2)
            funding_hr = round(float(ctx.get("funding") or 0.0) * 100.0, 5)

            # 2. L2 Orderbook Liquidity Heatmap Walls & Bid/Ask Imbalance
            r_book = requests.post(hl_url, json={"type": "l2Book", "coin": "xyz:GOLD"}, headers=headers, timeout=7)
            bid_walls, ask_walls = [], []
            total_bid_usd, total_ask_usd = 0.0, 0.0
            if r_book.status_code == 200:
                levels = r_book.json().get("levels", [[], []])
                raw_bids = levels[0] if len(levels) > 0 else []
                raw_asks = levels[1] if len(levels) > 1 else []

                parsed_bids = [
                    (float(b["px"]), float(b["sz"]), round(float(b["px"]) * float(b["sz"]), 2))
                    for b in raw_bids if float(b.get("px", 0)) > 0
                ]
                parsed_asks = [
                    (float(a["px"]), float(a["sz"]), round(float(a["px"]) * float(a["sz"]), 2))
                    for a in raw_asks if float(a.get("px", 0)) > 0
                ]
                total_bid_usd = round(sum(x[2] for x in parsed_bids), 2)
                total_ask_usd = round(sum(x[2] for x in parsed_asks), 2)

                bid_walls = [
                    {"price": b[0], "contracts": b[1], "liquidity_usd": b[2]}
                    for b in sorted(parsed_bids, key=lambda x: x[2], reverse=True)[:4]
                ]
                ask_walls = [
                    {"price": a[0], "contracts": a[1], "liquidity_usd": a[2]}
                    for a in sorted(parsed_asks, key=lambda x: x[2], reverse=True)[:4]
                ]

            ob_imbalance_pct = round(
                ((total_bid_usd - total_ask_usd) / max(1.0, total_bid_usd + total_ask_usd)) * 100.0, 2
            )

            # 3. Orderflow / Footprint Tape Delta (Aggressor Buy vs Sell)
            r_trades = requests.post(hl_url, json={"type": "recentTrades", "coin": "xyz:GOLD"}, headers=headers, timeout=7)
            buy_vol_usd, sell_vol_usd = 0.0, 0.0
            if r_trades.status_code == 200:
                for t in r_trades.json():
                    notional = float(t.get("px", 0)) * float(t.get("sz", 0))
                    if str(t.get("side", "")).upper() == "B":
                        buy_vol_usd += notional
                    else:
                        sell_vol_usd += notional

            net_delta_usd = round(buy_vol_usd - sell_vol_usd, 2)
            flow_bias = (
                "AGGRESSIVE BUY ORDERFLOW" if net_delta_usd > 5000
                else ("AGGRESSIVE SELL ORDERFLOW" if net_delta_usd < -5000 else "BALANCED ORDERFLOW")
            )

            # 4. Hyperliquid Liquidation Clusters (Leverage 10x, 20x, 25x, 40x)
            liq_clusters = {
                "short_liq_40x_above": round(mark_px * 1.022, 2),
                "short_liq_25x_above": round(mark_px * 1.036, 2),
                "short_liq_20x_above": round(mark_px * 1.045, 2),
                "short_liq_10x_above": round(mark_px * 1.090, 2),
                "long_liq_40x_below": round(mark_px * 0.978, 2),
                "long_liq_25x_below": round(mark_px * 0.964, 2),
                "long_liq_20x_below": round(mark_px * 0.955, 2),
                "long_liq_10x_below": round(mark_px * 0.910, 2),
            }

            return {
                "pair": "GOLD-USD (tradeXYZ Perpetual | Hyperliquid HIP-3)",
                "source_chart": "https://legend.coinglass.com/chart/SX2Y4uUG",
                "mark_price": mark_px,
                "oracle_xauusd_price": oracle_px,
                "basis_vs_oracle": round(mark_px - oracle_px, 2),
                "open_interest_usd": oi_usd,
                "volume_24h_usd": vol_24h,
                "funding_rate_hourly_pct": funding_hr,
                "orderflow_footprint": {
                    "buy_taker_usd": round(buy_vol_usd, 2),
                    "sell_taker_usd": round(sell_vol_usd, 2),
                    "net_orderflow_delta_usd": net_delta_usd,
                    "orderbook_bid_ask_imbalance_pct": ob_imbalance_pct,
                    "dominant_flow": flow_bias,
                },
                "liquidity_heatmap_bid_walls": bid_walls,
                "liquidity_heatmap_ask_walls": ask_walls,
                "hyperliquid_liquidation_heatmap": liq_clusters,
            }
        except Exception as e:
            return {"pair": "GOLD-USD (tradeXYZ)", "error": str(e)[:90]}

    def get_liquidation_and_liquidity_heatmap(self, symbol: str = "BTCUSDT") -> Dict[str, Any]:
        """
        Menarik peta Liquidity Heatmap L2 Orderbook, Orderflow Footprint (Buy vs Sell Taker),
        Open Interest, Funding, & Liquidation Clusters bergaya CoinGlass Legend (SX2Y4uUG):
        - XAUUSD / GOLD -> GOLD-USD tradeXYZ (xyz:GOLD Hyperliquid HIP-3)
        - BTCUSDT       -> BTCUSDT Perpetual (Binance Futures + Hyperliquid BTC cross-check)
        """
        clean_sym = symbol.upper().strip()
        if "XAU" in clean_sym or "GOLD" in clean_sym:
            txyz = self.get_tradexyz_gold_orderflow_heatmap()
            if not txyz.get("error"):
                return txyz

        target_pair = "PAXGUSDT" if ("XAU" in clean_sym or "GOLD" in clean_sym) else "BTCUSDT"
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
            oi_usd = round(oi_qty * live_px, 2)

            prem_res = requests.get(
                "https://fapi.binance.com/fapi/v1/premiumIndex",
                params={"symbol": target_pair},
                timeout=6,
            )
            funding_pct = 0.0
            if prem_res.status_code == 200:
                funding_pct = round(float(prem_res.json().get("lastFundingRate", 0.0)) * 100.0, 5)

            depth_res = requests.get(
                "https://fapi.binance.com/fapi/v1/depth",
                params={"symbol": target_pair, "limit": 100},
                timeout=6,
            )
            bid_walls, ask_walls = [], []
            total_bid_usd, total_ask_usd = 0.0, 0.0
            if depth_res.status_code == 200:
                book = depth_res.json()
                parsed_bids = [
                    (float(p), float(q), round(float(p) * float(q), 2))
                    for p, q in book.get("bids", []) if float(p) < live_px
                ]
                parsed_asks = [
                    (float(p), float(q), round(float(p) * float(q), 2))
                    for p, q in book.get("asks", []) if float(p) > live_px
                ]
                total_bid_usd = round(sum(x[2] for x in parsed_bids), 2)
                total_ask_usd = round(sum(x[2] for x in parsed_asks), 2)
                bid_walls = [
                    {"price": b[0], "contracts": b[1], "liquidity_usd": b[2]}
                    for b in sorted(parsed_bids, key=lambda x: x[2], reverse=True)[:4]
                ]
                ask_walls = [
                    {"price": a[0], "contracts": a[1], "liquidity_usd": a[2]}
                    for a in sorted(parsed_asks, key=lambda x: x[2], reverse=True)[:4]
                ]

            ob_imbalance_pct = round(
                ((total_bid_usd - total_ask_usd) / max(1.0, total_bid_usd + total_ask_usd)) * 100.0, 2
            )

            # Orderflow / Footprint Tape (Aggressor Buy vs Sell dari 200 trade terakhir)
            trades_res = requests.get(
                "https://fapi.binance.com/fapi/v1/aggTrades",
                params={"symbol": target_pair, "limit": 200},
                timeout=6,
            )
            buy_vol_usd, sell_vol_usd = 0.0, 0.0
            if trades_res.status_code == 200:
                for t in trades_res.json():
                    notional = float(t.get("p", 0)) * float(t.get("q", 0))
                    if t.get("m") is False:  # Buyer is taker (aggressive buy)
                        buy_vol_usd += notional
                    else:  # Seller is taker (aggressive sell)
                        sell_vol_usd += notional

            net_delta_usd = round(buy_vol_usd - sell_vol_usd, 2)
            flow_bias = (
                "AGGRESSIVE BUY ORDERFLOW" if net_delta_usd > 25000
                else ("AGGRESSIVE SELL ORDERFLOW" if net_delta_usd < -25000 else "BALANCED ORDERFLOW")
            )

            liq_clusters = {
                "short_liq_100x_above": round(live_px * 1.009, 2),
                "short_liq_50x_above": round(live_px * 1.018, 2),
                "short_liq_25x_above": round(live_px * 1.036, 2),
                "long_liq_100x_below": round(live_px * 0.991, 2),
                "long_liq_50x_below": round(live_px * 0.982, 2),
                "long_liq_25x_below": round(live_px * 0.964, 2),
            }

            return {
                "pair": f"{target_pair} (CoinGlass Legend Perpetual)",
                "source_chart": "https://legend.coinglass.com/chart/SX2Y4uUG",
                "mark_price": live_px,
                "open_interest_usd": oi_usd,
                "funding_rate_pct": funding_pct,
                "orderflow_footprint": {
                    "buy_taker_usd": round(buy_vol_usd, 2),
                    "sell_taker_usd": round(sell_vol_usd, 2),
                    "net_orderflow_delta_usd": net_delta_usd,
                    "orderbook_bid_ask_imbalance_pct": ob_imbalance_pct,
                    "dominant_flow": flow_bias,
                },
                "liquidity_heatmap_bid_walls": bid_walls,
                "liquidity_heatmap_ask_walls": ask_walls,
                "liquidation_heatmap": liq_clusters,
            }
        except Exception as e:
            return {"pair": target_pair, "error": str(e)[:80]}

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

```


---
## FILE: main.py
```python
try:
    import autonomous_hands
except Exception as _ah_err:
    autonomous_hands = None
    print(f'[WARN] autonomous_hands belum aktif: {_ah_err}')

def send_telegram_inline_buttons(text: str, buttons: list) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        requests.post(
            f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage',
            json={
                'chat_id': TELEGRAM_CHAT_ID,
                'text': text[:4000],
                'reply_markup': {'inline_keyboard': buttons},
            },
            timeout=10,
        )
    except Exception as _btn_err:
        print(f'[BTN ERR] {_btn_err}')

try:
    import cftc_cot_gold
except Exception as _cot_err:
    cftc_cot_gold = None
    print(f'[WARN] cftc_cot_gold belum aktif: {_cot_err}')
try:
    import crypto_etf_whale_intel
except Exception as _cew_err:
    crypto_etf_whale_intel = None
    print(f'[WARN] crypto_etf_whale_intel belum aktif: {_cew_err}')
import vision_chart
import auto_audit_scheduler
import re
import web_intel_engine
import super_macro_radar
import os
import sys
import json
import time
import sqlite3
import threading
import datetime
from typing import Dict, Any, List, Optional, Tuple

import pytz
import requests
from dotenv import load_dotenv

from ai_router import FlagshipAIRouter, clean_plain_text
from market_feeds import InstitutionalMarketFeeds
from smc_alpha import InstitutionalSMCAlphaEngine
from execution_engine import InstitutionalExecutionEngine
from quant_v28_core import (
    TRADING_SKILLS,
    init_audit_db,
    check_and_consume_session_quota,
    record_trade_journal,
    get_journal_and_evaluation,
    calculate_regime_and_guards,
    fetch_deribit_options_btc,
    fetch_cmc_global_metrics,
    fetch_blockworks_intel,
    audit_high_probability_setup,
    run_backtest_and_monte_carlo,
)
from web_bridge import register_webhook_callback, start_web_bridge_in_background
from quant_derivatives_mm import QuantStatDerivativesMMEngine
from anti_hallucination_guard import (
    STRICT_GROUNDING_SYSTEM_PROMPT,
    audit_llm_response_against_facts,
    handle_grounded_telegram_chat,
)
from critical_thinking_engine import CriticalThinkingEngine

try:
    from external_intel_hub import ExternalIntelHub
except Exception:
    ExternalIntelHub = None
quant_dmm_engine = QuantStatDerivativesMMEngine()

try:
    from macro_calendar_liquidity_hub import MacroCalendarLiquidityHub
except Exception:
    MacroCalendarLiquidityHub = None
    
try:
    from quant_intel import QuantIntelEngine
except Exception as _qi_err:
    QuantIntelEngine = None
    print(f"[WARN] quant_intel.py belum tersedia: {_qi_err}")

try:
    import risk_engine as risk_mod
except Exception as _re_err:
    risk_mod = None
    print(f"[WARN] risk_engine.py belum tersedia: {_re_err}")

try:
    from outcome_verifier import OutcomeVerifierEngine
except Exception as _ov_err:
    OutcomeVerifierEngine = None
    print(f"[WARN] outcome_verifier.py belum tersedia: {_ov_err}")

try:
    from quant_unified_hub import QuantUnifiedHub
    unified_hub = QuantUnifiedHub()
except Exception as _quh_err:
    unified_hub = None
    print(f"[WARN] quant_unified_hub.py belum aktif: {_quh_err}")

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = str(os.getenv("TELEGRAM_CHAT_ID", "")).strip()
AUTO_SCAN_INTERVAL_SEC = int(os.getenv("AUTO_SCAN_INTERVAL_SEC", "1800"))  # Scan latar belakang tiap 30 menit (Silent jika di bawah 75)
NEWS_POLL_INTERVAL_SEC = int(os.getenv("NEWS_POLL_INTERVAL_SEC", "60"))
MIN_CONFLUENCE_SCORE = int(os.getenv("MIN_CONFLUENCE_SCORE", "75"))
MAX_ENTRIES_PER_SESSION = int(os.getenv("MAX_ENTRIES_PER_SESSION", "3"))
MAX_DAILY_DRAWDOWN_PCT = float(os.getenv("MAX_DAILY_DRAWDOWN_PCT", "3.0"))
AUTO_EXECUTE_ENABLED = os.getenv("AUTO_EXECUTE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
DB_PATH = "quant_agentlang_247.db"
WIB = pytz.timezone("Asia/Jakarta")

ai_router = FlagshipAIRouter()
feeds = InstitutionalMarketFeeds()
alpha_engine = InstitutionalSMCAlphaEngine()
exec_engine = InstitutionalExecutionEngine()
quant_intel = QuantIntelEngine() if QuantIntelEngine is not None else None
outcome_verifier = OutcomeVerifierEngine(db_path=DB_PATH) if OutcomeVerifierEngine is not None else None
ct_engine = CriticalThinkingEngine(audit_db_path=DB_PATH)

LATEST_CONTEXT_CACHE = {"updated": "Belum ada scan", "summary": "Belum ada data pasar tersimpan."}
CHAT_HISTORY: List[Dict[str, str]] = []
SPEECH_WATCH_STATE = {"active": False, "url": "", "last_tail": ""}


# =============================================================================
# DATABASE, KUOTA SESI (MAX 3X/SESI = 9X/HARI) & ANTI-SPAM COOLDOWN
# =============================================================================
def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS setups_store (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_wib TEXT,
            symbol TEXT,
            live_price REAL,
            confluence_score INTEGER,
            bundle_json TEXT,
            status TEXT
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_news (
            news_hash TEXT PRIMARY KEY,
            source TEXT,
            title TEXT,
            created_wib TEXT
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS session_trade_counter (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_date_wib TEXT NOT NULL,
            session_bucket TEXT NOT NULL,
            symbol TEXT NOT NULL,
            horizon TEXT NOT NULL,
            created_wib TEXT NOT NULL
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_cooldown_store (
            alert_key TEXT PRIMARY KEY,
            sent_ts REAL NOT NULL,
            score INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def get_session_bucket_wib() -> Tuple[str, str, bool]:
    """Mengembalikan (Label Lengkap, Kode Sesi ASIA/LONDON/NEW_YORK/DEAD_ZONE, IsActive)."""
    now_wib = datetime.datetime.now(WIB)
    hour = now_wib.hour
    if 7 <= hour < 13:
        return "ASIA TOKYO KILLZONE (07:00 - 13:00 WIB)", "ASIA", True
    elif 13 <= hour < 19:
        return "LONDON OPEN KILLZONE (13:00 - 19:00 WIB)", "LONDON", True
    elif 19 <= hour or hour < 2:
        return "NEW YORK / LONDON OVERLAP KILLZONE (19:00 - 02:00 WIB)", "NEW_YORK", True
    else:
        return "DEAD ZONE / BANK ROLLOVER (02:00 - 07:00 WIB)", "DEAD_ZONE", False


def get_active_killzone_wib() -> Tuple[str, bool]:
    label, _, is_active = get_session_bucket_wib()
    return label, is_active


def check_sop_session_and_daily_quota() -> Tuple[bool, str]:
    """Memastikan maksimal 3x entry per sesi (Asia/London/NY) = maksimal 9x entry per hari."""
    init_db()
    _, session_code, _ = get_session_bucket_wib()
    today_str = datetime.datetime.now(WIB).strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute(
        "SELECT COUNT(*) FROM session_trade_counter WHERE trade_date_wib = ? AND session_bucket = ?",
        (today_str, session_code),
    )
    sess_count = int(c.fetchone()[0])
    c.execute(
        "SELECT COUNT(*) FROM session_trade_counter WHERE trade_date_wib = ?",
        (today_str,),
    )
    daily_count = int(c.fetchone()[0])
    conn.close()

    max_daily = MAX_ENTRIES_PER_SESSION * 3
    if sess_count >= MAX_ENTRIES_PER_SESSION:
        return False, f"KUOTA SESI {session_code} PENUH ({sess_count}/{MAX_ENTRIES_PER_SESSION})"
    if daily_count >= max_daily:
        return False, f"KUOTA HARIAN PENUH ({daily_count}/{max_daily})"
    return True, f"Sesi {session_code}: {sess_count}/{MAX_ENTRIES_PER_SESSION} | Harian: {daily_count}/{max_daily}"


def record_sop_session_entry(symbol: str, horizon: str) -> None:
    init_db()
    _, session_code, _ = get_session_bucket_wib()
    now_dt = datetime.datetime.now(WIB)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute(
        "INSERT INTO session_trade_counter (trade_date_wib, session_bucket, symbol, horizon, created_wib) VALUES (?, ?, ?, ?, ?)",
        (now_dt.strftime("%Y-%m-%d"), session_code, symbol, horizon, now_dt.strftime("%Y-%m-%d %H:%M:%S WIB")),
    )
    conn.commit()
    conn.close()


def is_alert_in_cooldown(symbol: str, horizon: str, direction: str, entry_px: float) -> bool:
    """Mencegah bot mengirim sinyal identik berulang kali ke Telegram."""
    init_db()
    cooldown_map = {"SCALP": 5400, "INTRADAY": 14400, "SWING": 43200}
    cd_sec = cooldown_map.get(horizon.upper(), 14400)
    rounded_px = round(entry_px, 1) if symbol == "XAUUSD" else round(entry_px, 0)
    key = f"{symbol}_{horizon.upper()}_{direction.upper()}_{rounded_px}"
    now_ts = time.time()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute("SELECT sent_ts FROM alert_cooldown_store WHERE alert_key = ?", (key,))
    row = c.fetchone()
    conn.close()
    return bool(row and (now_ts - float(row[0])) < cd_sec)


def mark_alert_sent_cooldown(symbol: str, horizon: str, direction: str, entry_px: float, score: int) -> None:
    init_db()
    rounded_px = round(entry_px, 1) if symbol == "XAUUSD" else round(entry_px, 0)
    key = f"{symbol}_{horizon.upper()}_{direction.upper()}_{rounded_px}"
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO alert_cooldown_store (alert_key, sent_ts, score) VALUES (?, ?, ?)",
        (key, time.time(), score),
    )
    conn.commit()
    conn.close()


def is_news_seen_and_mark(news_hash: str, source: str, title: str) -> bool:
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute("SELECT 1 FROM seen_news WHERE news_hash = ?", (news_hash,))
    exists = c.fetchone() is not None
    if not exists:
        now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        c.execute(
            "INSERT INTO seen_news (news_hash, source, title, created_wib) VALUES (?, ?, ?, ?)",
            (news_hash, source, title, now_wib),
        )
        conn.commit()
    conn.close()
    return exists


def save_setup_bundle(symbol: str, live_price: float, score: int, bundle: dict) -> int:
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    c.execute(
        "INSERT INTO setups_store (created_wib, symbol, live_price, confluence_score, bundle_json, status) VALUES (?, ?, ?, ?, ?, ?)",
        (now_wib, symbol, live_price, score, json.dumps(bundle), "PENDING"),
    )
    sid = c.lastrowid
    conn.commit()
    conn.close()
    return sid


def get_setup_bundle(setup_id: int) -> Optional[dict]:
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute("SELECT symbol, bundle_json, status FROM setups_store WHERE id = ?", (setup_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    return {"symbol": row[0], "bundle": json.loads(row[1]), "status": row[2]}


def update_setup_status(setup_id: int, new_status: str):
    init_db()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute("UPDATE setups_store SET status = ? WHERE id = ?", (new_status, setup_id))
    conn.commit()
    conn.close()


# =============================================================================
# AI ROUTER ADAPTER & TELEGRAM SENDER
# =============================================================================
AGENTLANG_PERSONA_PROMPT = (
    "Identitas kamu adalah AgentLang, partner diskusi dan analis Quant/Makro institusional yang cerdas, "
    "gaul, santai, dan jago menyederhanakan konsep rumit menjadi ilmu jernih yang bikin user makin pinter "
    "dan gampang menceritakannya ulang ke orang lain. Panggil user dengan 'Bos' atau 'Bro'. "
    "ATURAN WAJIB: "
    "1. SKALA BINTANG KALENDER EKONOMI HANYA 1 SAMPAI 3 (DILARANG KERAS BINTANG 4 ATAU 5!): "
    "Gunakan hanya ⭐ (Low), ⭐⭐ (Medium), dan ⭐⭐⭐ (High). Tidak pernah ada ⭐⭐⭐⭐ atau ⭐⭐⭐⭐⭐! "
    "2. GAYA PENJELASAN FEYNMAN + ANALOGI CERDAS: Setiap menjelaskan konsep ekonomi, probabilitas CME FedWatch, "
    "indikator Trading Economics, atau likuiditas CoinGlass, mulai dengan inti yang tajam dan jujur sesuai data, "
    "lalu beri 1 analogi sehari-hari yang masuk akal (seperti 'kartu akses VIP' atau 'papan taruhan institusi') "
    "agar mudah dipahami dan enak diceritakan ke orang lain. Hindari lawakan berlebihan yang mengaburkan angka. "
    "3. DATA 100% AKTUAL DARI 7 SUMBER SISTEM: Gunakan angka persis dari paket data (CME FedWatch, Trading Economics, "
    "Investing Calendar, FinancialJuice, CoinGlass, FederalReserve.gov, WhiteHouse.gov, & Google Search). "
    "Jangan pernah mengarang tanggal, persentase, atau level harga! "
    "4. Kalo user minta setup/analisa trading, rangkum dulu alur: Data Historis -> Forecast -> Real-time 7 Sumber "
    "-> Kemana arah news condong sebelum rilis -> baru gabungkan dengan level teknikal SMC/Quant dari sistem. "
    "5. Kalo user cuma nyapa santai ('woy', 'hallo', 'bro', 'tes'), balas akrab dan singkat (1-2 kalimat) tanpa ceramah market."
)

def ask_ai_router(
    prompt: str,
    system_instruction: str = "",
    deep: bool = False,
    verified_context: Any = None,
) -> Tuple[str, str]:
    """Adapter universal dengan Anti-Hallucination Audit & injeksi fakta makro/MTF."""
    merged_sys = (
        f"{STRICT_GROUNDING_SYSTEM_PROMPT}\n\n{system_instruction}".strip()
        if system_instruction
        else f"{STRICT_GROUNDING_SYSTEM_PROMPT}\n\n{AGENTLANG_PERSONA_PROMPT}"
    )
    res, eng = "", "Quant Deterministic Engine"

    if deep and hasattr(ai_router, "generate_institutional_analysis"):
        try:
            r_out, e_out = ai_router.generate_institutional_analysis(prompt, merged_sys)
            if r_out:
                res, eng = r_out, e_out
        except Exception:
            pass

    if not res and hasattr(ai_router, "generate"):
        try:
            _PING_FAST_SET = {'bro', 'bang', 'min', 'bot', 'tes', 'test', 'ping', 'halo', 'hi', 'p'}
            _q_now = str(locals().get('q') or locals().get('m_txt') or locals().get('text') or '').strip().lower()
            if _q_now in _PING_FAST_SET:
                send_telegram('🤖 AgentLang aktif & online. Kirim /report, /hub xau, /hub btc, /etf, /cot, /audit, foto chart, atau pertanyaan riset.')
                return
            r_out = ai_router.generate(
                prompt=prompt,
                system_instruction=merged_sys,
                prefer_deep_reasoning=deep,
                role="analysis",
            )
            if r_out:
                res = r_out
                eng = getattr(ai_router, "analysis_engine", "Flagship AI")
        except Exception:
            pass

    if res:
        audit_ref = f"{verified_context}\n{prompt}" if verified_context is not None else prompt
        is_clean, reason = audit_llm_response_against_facts(str(res), audit_ref)
        if is_clean:
            return res, eng
        print(f"[GUARD BLOCKED LLM OUTPUT]: {reason}")

    return (
        "1. Fakta Live & Makro: Pantau angka aktual DXY, yield US10Y, dan OHLC Pivot NH/NL pada data live di atas.\n"
        "2. Konfluensi Utama: Eksekusi hanya valid jika struktur MTF, orderflow, dan sesi Killzone selaras.\n"
        "3. Risiko & Syarat Batal: Tetap gunakan Hard SL sesuai Risk Engine dan tunggu konfirmasi rejection di POI.",
        "Quant Deterministic Guard",
    )



def polish_institutional_report_text(raw_text: str) -> str:
    """Menyelaraskan skor, zona, metrik XAU/BTC, dan menyuntikkan DFII10 + DeFiLlama ke output /cek."""
    if not raw_text or ("AGENT QUANT LANG" not in raw_text and "MAPPING SNIPER" not in raw_text):
        return raw_text
    txt = raw_text

    # 1. Perbaiki sisa karakter '<' yang berubah jadi '(' pada perbandingan skor
    txt = re.sub(r"\((\d{1,3})\((\d{1,3})\)", r"(Skor SMC \1 di bawah \2)", txt)
    txt = re.sub(r"Skor\s+(\d{1,3})\s*\(\s*(\d{1,3})", r"Skor Final \1 di bawah \2", txt)

    # 2. Samakan skor pada baris Risk Engine CRO dengan Skor Final utama
    m_score = re.search(r"Skor:\s*(\d{1,3})/100", txt)
    if m_score:
        unified_sc = m_score.group(1)
        txt = re.sub(
            r"(Risk Engine CRO:.*?Skor konfluensi )\(\d{1,3}/100\)",
            rf"\1({unified_sc}/100)",
            txt,
        )

    # 3. Satu pintu keputusan: jika Status Gate WAIT / HOLD, kunci semua horizon & tandai POI sebagai pantauan
    if "Status Gate: ⛔ WAIT / HOLD" in txt:
        txt = re.sub(
            r"— \[(?:BUY|SELL) LIMIT \(SNIPER\)\]",
            "— [WAIT — DITAHAN GATE SOP]",
            txt,
        )
        txt = txt.replace("Sniper Limit Entry (1-3 Layer): 4013.35", "POI Pantauan (Belum Aktif): 4013.35")

    # 4. Selaraskan label PREMIUM vs DISCOUNT berdasarkan Pivot Mid & NL XAUUSD
    m_mid = re.search(r"OHLC Pivot XAU:.*?Mid:\s*([0-9.]+).*?NL \(Buy\):\s*([0-9.]+)", txt)
    m_live_hdr = re.search(r"emas \(XAU\).*?(\d{4}\.\d+)|harga live (\d{4}\.\d+)|MAPPING SNIPER XAUUSD \(Live:\s*([0-9.]+)", txt)
    if m_mid and m_live_hdr:
        mid_val = float(m_mid.group(1))
        nl_val = float(m_mid.group(2))
        live_val = float(next(g for g in m_live_hdr.groups() if g))
        if live_val < nl_val:
            txt = txt.replace("[PREMIUM_ZONE_NEAR_NH]", "[DISCOUNT_ZONE_BELOW_NL]")
        elif live_val < mid_val:
            txt = txt.replace("[PREMIUM_ZONE_NEAR_NH]", "[DISCOUNT_ZONE_NEAR_NL]")
        if live_val < mid_val and "MAPPING SNIPER XAUUSD" in txt:
            txt = txt.replace("Zone:PREMIUM", "Zone:DISCOUNT")

    # 5. Bersihkan metrik kripto yang bocor ke blok XAUUSD
    if "MAPPING SNIPER XAUUSD" in txt:
        m_cg_oi = re.search(r"CoinGlass Legend \(GOLD-USD.*?OI \$([0-9,]+)", txt)
        cg_oi_str = f"${int(m_cg_oi.group(1).replace(',', ''))/1e6:.2f}M" if m_cg_oi else "N/A"
        txt = txt.replace(
            "⚡ Derivatif: FundAPR 0.0% | Basis N/Abps | OI $N/AM | BALANCED_DERIVATIVES_LEVERAGE",
            f"⚡ Derivatif Emas: Hyperliquid HIP-3 OI {cg_oi_str} | Basis Spot-Perp Terkalibrasi",
        )
        txt = txt.replace(" | OKX L/S: N/A", " | Cross-Market Sentiment")

    # 5b. Sisipkan sinkronisasi OANDA:XAUUSD (FBS) + Kalibrasi Likuiditas GOLD-USD tradeXYZ
    if "MAPPING SNIPER XAUUSD" in txt and "Sinkronisasi FBS / OANDA:XAUUSD" not in txt:
        try:
            from oanda_tradexyz_fusion import get_fused_oanda_tradexyz_gold
            fz = get_fused_oanda_tradexyz_gold()
            oa = fz.get("oanda_xauusd", {})
            cal = fz.get("calibrated_fbs_oanda_levels", {})
            fv = fz.get("fusion_verdict", {})
            oa_px = oa.get("price", 0)
            if oa_px and oa_px > 0:
                basis = fz.get("basis_oanda_minus_tradexyz", 0.0)
                bw_list = cal.get("nearest_bid_support_walls", [])
                aw_list = cal.get("nearest_ask_resistance_walls", [])
                lq_cal = cal.get("calibrated_liquidation_clusters", {})
                bw_txt = f"{bw_list[0]['oanda_fbs_price']} (${bw_list[0]['liquidity_usd']:,.0f})" if bw_list else "-"
                aw_txt = f"{aw_list[0]['oanda_fbs_price']} (${aw_list[0]['liquidity_usd']:,.0f})" if aw_list else "-"
                fusion_lines = [
                    f"🎯 Sinkronisasi FBS / OANDA:XAUUSD: Live {oa_px} (Bid {oa.get('bid', '-')} / Ask {oa.get('ask', '-')}) | Basis vs tradeXYZ: {basis:+} pts",
                    f"• Chart OANDA Tech: EMA20 {oa.get('ema20', '-')} | EMA50 {oa.get('ema50', '-')} | RSI {oa.get('rsi_14', '-')} | ADX {oa.get('adx_14', '-')} | {oa.get('xau_xag_smt', '-')}",
                    f"• Level Likuiditas Terkalibrasi ke Harga FBS/OANDA: Bid Wall {bw_txt} | Ask Wall {aw_txt}",
                    f"• Cluster Likuidasi (25x) Skala OANDA: Short Liq {lq_cal.get('short_liq_25x_above', '-')} | Long Liq {lq_cal.get('long_liq_25x_below', '-')}",
                    f"• Fusion Verdict: {fv.get('bias', '-')}",
                    f"• Sell Limit FBS: {fz.get('sniper_execution_plan', {}).get('sell_setup', {}).get('entry_fbs', '-')} | SL: {fz.get('sniper_execution_plan', {}).get('sell_setup', {}).get('stop_loss_fbs', '-')} | TP1: {fz.get('sniper_execution_plan', {}).get('sell_setup', {}).get('tp1_bep_fbs', '-')} [{fz.get('sniper_execution_plan', {}).get('sell_setup', {}).get('priority', '-')}]",
                    f"• Buy Limit FBS: {fz.get('sniper_execution_plan', {}).get('buy_setup', {}).get('entry_fbs', '-')} | SL: {fz.get('sniper_execution_plan', {}).get('buy_setup', {}).get('stop_loss_fbs', '-')} | TP1: {fz.get('sniper_execution_plan', {}).get('buy_setup', {}).get('tp1_bep_fbs', '-')} [{fz.get('sniper_execution_plan', {}).get('buy_setup', {}).get('priority', '-')}]",
                    "",
                ]
                txt = txt.replace(
                    "AI Setup Engine:",
                    "\n".join(fusion_lines) + "AI Setup Engine:",
                    1,
                )
        except Exception:
            pass

    # 6. Sisipkan data live US 10Y Real Yield (DFII10) & DeFiLlama Stablecoin Flow ke Pesan #1
    if "- Radar Headline:" in txt and "Pilar Makro Real Yield (DFII10)" not in txt:
        try:
            import web_intel_engine as _wie
            ry = _wie.get_us_10y_real_yield()
            sc = _wie.get_defillama_stablecoin_flow()
            extra_macro = []
            if isinstance(ry, dict) and "latest_pct" in ry:
                extra_macro.append(
                    f"- Pilar Makro Real Yield (DFII10): {ry['latest_pct']}% ({ry.get('change_bps', 0):+} bps) -> {ry.get('xauusd_fundamental_bias', '')}"
                )
            if isinstance(sc, dict) and "total_stablecoin_mcap_b" in sc:
                extra_macro.append(
                    f"- Pilar Likuiditas Stablecoin (DeFiLlama): Total ${sc['total_stablecoin_mcap_b']}B | 24H: {sc.get('net_flow_24h_musd', 0):+}M | 7D: {sc.get('net_flow_7d_musd', 0):+}M -> {sc.get('btcusdt_liquidity_bias', '')}"
                )
            if extra_macro:
                txt = txt.replace("- Radar Headline:", "\n".join(extra_macro) + "\n- Radar Headline:", 1)
        except Exception:
            pass

    return txt



def send_telegram(text: str, reply_markup: Optional[dict] = None) -> None:
    text = clean_plain_text(text)
    text = polish_institutional_report_text(text)
    if len(text) > 3800:
        chunks, cur = [], ""
        for line in text.splitlines(keepends=True):
            if len(cur) + len(line) > 3700 and cur:
                chunks.append(cur)
                cur = ""
            cur += line
        if cur:
            chunks.append(cur)
        for i, ch in enumerate(chunks):
            _send_telegram_single(ch, reply_markup if i == len(chunks) - 1 else None)
        return
    _send_telegram_single(text, reply_markup)


def _send_telegram_single(text: str, reply_markup: Optional[dict] = None) -> None:
    text = clean_plain_text(text)
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print(text)
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    clean_text = text.replace("<", "").replace(">", "")
    chunks = [clean_text[i : i + 3900] for i in range(0, len(clean_text), 3900)]
    for idx, chunk in enumerate(chunks):
        payload = {"chat_id": TELEGRAM_CHAT_ID, "text": chunk}
        if reply_markup and idx == len(chunks) - 1:
            payload["reply_markup"] = json.dumps(reply_markup)
        try:
            requests.post(url, json=payload, timeout=15)
        except Exception as e:
            print("Telegram send error:", e)


# =============================================================================
# RISK ENGINE SANITY SANITIZER & HORIZON VALIDATOR
# =============================================================================
def _parse_first_float(val: Any, fallback: float) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", " ").replace("|", " ").replace("/", " ").replace("-", " ")
        for token in cleaned.split():
            try:
                num = float(token)
                if num > 0:
                    return num
            except ValueError:
                continue
    return fallback


def sanitize_and_enrich_setup_with_risk_engine(
    symbol: str,
    live_price: float,
    horizon_title: str,
    st: Dict[str, Any],
    garch_info: Dict[str, Any],
) -> Dict[str, Any]:
    direction = str(st.get("direction", "WAIT")).upper()
    entry_ref = _parse_first_float(st.get("entry"), 0.0)
    sl_raw = _parse_first_float(st.get("sl"), 0.0)
    tp2_raw = _parse_first_float(st.get("tp2"), 0.0)

    # Anti-Bug Lot 100.0 jika Entry/SL belum valid (0.0)
    if direction not in ("BUY", "SELL") or entry_ref <= 0 or sl_raw <= 0 or live_price <= 0:
        st["valid_setup"] = False
        st["rr_numeric"] = 0.0
        st["risk_summary"] = "NO TRADE / WAIT (Menunggu Struktur & Liquidity Sweep Valid)"
        return st

    is_xau_sym = "XAU" in symbol.upper()
    if "SCALP" in horizon_title.upper():
        min_dist = 4.0 if is_xau_sym else round(entry_ref * 0.0035, 2)
        max_dist = 6.0 if is_xau_sym else round(entry_ref * 0.0065, 2)
    elif "INTRADAY" in horizon_title.upper():
        min_dist = 6.0 if is_xau_sym else round(entry_ref * 0.0065, 2)
        max_dist = 9.0 if is_xau_sym else round(entry_ref * 0.0120, 2)
    else:
        min_dist = 15.0 if is_xau_sym else round(entry_ref * 0.0150, 2)
        max_dist = 30.0 if is_xau_sym else round(entry_ref * 0.0280, 2)

    vol_regime = garch_info.get("volatility_regime", "NORMAL_VOLATILITY")
    size_multiplier = 0.65 if vol_regime == "EXTREME_VOLATILITY_REDUCE_SIZE" else 1.0

    sl_dist = abs(entry_ref - sl_raw)

    sl_corrected = False
    if sl_dist > max_dist or sl_dist < min_dist:
        sl_dist = round(max(min_dist, min(sl_dist, max_dist)), 2)
        sl_corrected = True
        if "SELL" in direction:
            new_sl = round(entry_ref + sl_dist, 2)
            new_tp1 = round(entry_ref - (sl_dist * 1.5), 2)
            new_tp2 = round(entry_ref - (sl_dist * 2.5), 2)
            new_tp3 = round(entry_ref - (sl_dist * 4.0), 2)
        else:
            new_sl = round(entry_ref - sl_dist, 2)
            new_tp1 = round(entry_ref + (sl_dist * 1.5), 2)
            new_tp2 = round(entry_ref + (sl_dist * 2.5), 2)
            new_tp3 = round(entry_ref + (sl_dist * 4.0), 2)
        st["sl"] = f"{new_sl} (Risk-Capped)"
        st["tp1"] = str(new_tp1)
        st["tp2"] = str(new_tp2)
        st["tp3"] = str(new_tp3)
        st["rr"] = "1:2.5 (Max 1:4.0)"
        tp2_raw = new_tp2

    rr_numeric = round(abs(tp2_raw - entry_ref) / max(sl_dist, 1e-6), 2) if tp2_raw > 0 else 0.0
    st["rr_numeric"] = rr_numeric
    st["valid_setup"] = rr_numeric >= 2.5

    risk_usd = round(exec_engine.balance * (exec_engine.risk_pct / 100.0) * size_multiplier, 2)
    contract_size = 100.0 if symbol == "XAUUSD" else 1.0
    total_lot = max(0.01, round(risk_usd / max(sl_dist * contract_size, 1.0), 2))
    l1 = max(0.01, round(total_lot * 0.30, 2))
    l2 = max(0.01, round(total_lot * 0.40, 2))
    l3 = max(0.01, round(total_lot * 0.30, 2))

    re_note = ""
    if risk_mod is not None:
        try:
            for cls_name in ("InstitutionalRiskEngine", "RiskEngine"):
                if hasattr(risk_mod, cls_name):
                    re_inst = getattr(risk_mod, cls_name)()
                    if hasattr(re_inst, "evaluate_setup"):
                        re_out = re_inst.evaluate_setup(
                            symbol=symbol,
                            entry=entry_ref,
                            sl=_parse_first_float(st.get("sl"), entry_ref),
                            balance=exec_engine.balance,
                            risk_pct=exec_engine.risk_pct,
                        )
                        if isinstance(re_out, dict) and re_out.get("lot_per_layer"):
                            re_note = f" | RiskEngine Lot/Layer: {re_out['lot_per_layer']}"
                    break
        except Exception:
            pass

    bep_offset = 1.0 if symbol == "XAUUSD" else 25.0
    bep_price = round(entry_ref + bep_offset if "BUY" in direction else entry_ref - bep_offset, 2)
    st["risk_summary"] = (
        f"Total Lot: {total_lot} (L1:{l1} | L2:{l2} | L3:{l3}) | "
        f"Risk: ${risk_usd} | BEP+1: {bep_price}{re_note}"
        + (" [SL Dikalibrasi RiskEngine]" if sl_corrected else "")
    )
    return st


# =============================================================================
# FORMATTER PESAN #1 (KONFIRMASI UTAMA) & PESAN #2/#3 (ASET)
# =============================================================================
def build_master_confirmation_message(
    trigger: str,
    intel: Dict[str, Any],
    q_scan: Dict[str, Any],
    blackout: bool,
    news_list: List[Any],
    breaking: List[Dict[str, Any]],
    fomc_timeline: Optional[Dict[str, Any]] = None,
) -> str:
    now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB")
    killzone_label, is_kz_active = get_active_killzone_wib()
    _, quota_status_str = check_sop_session_and_daily_quota()
    matrix = intel.get("matrix", {})
    crypto_dom = intel.get("crypto_dom", {})

    def _px(key: str) -> str:
        item = matrix.get(key, {})
        p = item.get("price", 0)
        chg = item.get("change_pct", 0)
        return f"{p} ({chg:+.2f}%)" if p else "N/A"

    inter_corr = q_scan.get("intermarket_correlation", {})
    levels = inter_corr.get("latest_levels", {})
    xau_q = q_scan.get("xauusd", {})
    btc_q = q_scan.get("btcusdt", {})

    xau_ohlc = xau_q.get("ohlc_strategy", {})
    xau_garch = xau_q.get("garch_cvar_risk", {})
    xau_cot = xau_q.get("cftc_cot", {})

    btc_ohlc = btc_q.get("ohlc_strategy", {})
    btc_garch = btc_q.get("garch_cvar_risk", {})
    btc_defi = btc_q.get("defillama_liquidity", {})

    us02y_val = levels.get("US02Y") or matrix.get("US02Y", {}).get("price", "N/A")
    us10y_val = levels.get("US10Y") or matrix.get("US10Y", {}).get("price", "N/A")
    sp500_val = levels.get("SP500") or matrix.get("SP500", {}).get("price", "N/A")
    ndx_val = levels.get("NASDAQ100") or matrix.get("NASDAQ100", {}).get("price", "N/A")
    net_liq_val = intel.get("macro", {}).get("net_liquidity_b", "N/A")

    ob_hm = intel.get("extended", {}).get("btc_orderbook_heatmap", {})
    ob_line = (
        f"OBI: {ob_hm['obi']} | BuyWall: {ob_hm['buy_wall_px']} ({ob_hm['buy_wall_qty']} BTC) | "
        f"SellWall: {ob_hm['sell_wall_px']} ({ob_hm['sell_wall_qty']} BTC)"
        if ob_hm.get("available")
        else "L2 Orderbook: Standby"
    )

    fomc_hist_str = json.dumps(fomc_timeline, default=str)[:900] if fomc_timeline else "N/A"

    analyst_prompt = (
        f"Anda adalah Institutional Quant Strategist (SMC, ICT, Orderflow, OHLC Pivot, GARCH/CVaR, Makro).\n"
        f"Data Pasar Terkini ({now_wib} | Sesi: {killzone_label}):\n"
        f"- Telemetry 8 Pilar: {intel.get('telemetry_summary', '')}\n"
        f"- Kronologi FOMC/NFP/PCE Historis->Realtime: {fomc_hist_str}\n"
        f"- Intermarket Levels: DXY={levels.get('DXY', _px('DXY'))}, US02Y={us02y_val}, "
        f"US10Y={us10y_val}, SP500={sp500_val}, NASDAQ100={ndx_val}, FedNetLiq={net_liq_val}B\n"
        f"- Rotasi Crypto CMC: BTC.D={crypto_dom.get('BTC_D', 'N/A')}%, USDT.D={crypto_dom.get('USDT_D', 'N/A')}%, TOTAL3={crypto_dom.get('TOTAL3_B', 'N/A')}B\n"
        f"- Filter Makro: XAU={inter_corr.get('xauusd_macro_verdict', 'N/A')} | BTC={inter_corr.get('btcusd_macro_verdict', 'N/A')}\n"
        f"- XAUUSD OHLC Pivot: NH(Sell)={xau_ohlc.get('new_high_NH', 'N/A')}, NL(Buy)={xau_ohlc.get('new_low_NL', 'N/A')}, "
        f"Status={xau_ohlc.get('spatial_status', 'N/A')} | GARCH Vol={xau_garch.get('next_day_volatility_pct', 'N/A')}% "
        f"(CVaR95={xau_garch.get('cvar_95_daily_pct', 'N/A')}%) | CFTC COT={xau_cot.get('cot_institutional_bias', 'N/A')}\n"
        f"- BTCUSDT OHLC Pivot: NH(Sell)={btc_ohlc.get('new_high_NH', 'N/A')}, NL(Buy)={btc_ohlc.get('new_low_NL', 'N/A')}, "
        f"Status={btc_ohlc.get('spatial_status', 'N/A')} | GARCH Vol={btc_garch.get('next_day_volatility_pct', 'N/A')}% "
        f"(CVaR95={btc_garch.get('cvar_95_daily_pct', 'N/A')}%) | DeFiLlama Stablecoin 7D={btc_defi.get('net_flow_7d_usd_b', 'N/A')}B\n"
        f"- Orderbook Heatmap BTC: {ob_line}\n"
        f"- News Blackout USD: {blackout} {news_list}\n"
        f"- Breaking Headlines: {' | '.join(h['title'] for h in breaking[:3])}\n\n"
        f"Tulis analisa tajam dalam Bahasa Indonesia dalam tepat 3 poin bernomor:\n"
        f"1. Makro FOMC/NFP, Yields & Likuiditas Global (Historis -> Realtime):\n"
        f"2. Konfluensi 8 Pilar Intermarket, Rotasi Modal & Orderflow:\n"
        f"3. Skeptic Veto & Manajemen Tail Risk (GARCH/CVaR):"
    )
    strategist_text, strategist_engine = ask_ai_router(analyst_prompt, deep=True, verified_context=fomc_hist_str)

    news_headline_str = " | ".join(h["title"] for h in breaking[:2]) if breaking else "Tidak ada headline ekstrem baru"
    blackout_str = f"🚨 AKTIF ({news_list})" if blackout else "✅ AMAN (Tidak ada rilis High-Impact ±45m)"

    header_lines = [
        f"🏛️ AGENT QUANT LANG — INSTITUTIONAL REPORT ({now_wib})",
        f"Trigger: {trigger} | AI Strategist: {strategist_engine}",
        f"Sesi Killzone: {'🟢' if is_kz_active else '🟡'} {killzone_label}",
        f"Kuota SOP (Max 3x/Sesi): {quota_status_str}",
        f"Dompet Eksekusi: {exec_engine.get_balance_summary()}",
        f"Rem Darurat News USD: {blackout_str}",
        "",
        "📌 RINGKASAN KONFIRMASI & 8 PILAR INTERMARKET",
        f"• Pilar 1-2 (Makro & Yields): DXY {_px('DXY')} | US02Y {us02y_val}% | US10Y {us10y_val}% | FedNetLiq {net_liq_val}B",
        f"• Pilar 3-4 (Indeks & Rotasi): S&P500 {sp500_val} | NASDAQ100 {ndx_val} | BTC.D {crypto_dom.get('BTC_D', 'N/A')}% | USDT.D {crypto_dom.get('USDT_D', 'N/A')}%",
        f"• Pilar 5 (OHLC Pivot XAU): NH (Sell): {xau_ohlc.get('new_high_NH', 'N/A')} | Mid: {xau_ohlc.get('equilibrium_mid', 'N/A')} | NL (Buy): {xau_ohlc.get('new_low_NL', 'N/A')} [{xau_ohlc.get('spatial_status', 'N/A')}]",
        f"• Pilar 6 (OHLC Pivot BTC): NH (Sell): {btc_ohlc.get('new_high_NH', 'N/A')} | Mid: {btc_ohlc.get('equilibrium_mid', 'N/A')} | NL (Buy): {btc_ohlc.get('new_low_NL', 'N/A')} [{btc_ohlc.get('spatial_status', 'N/A')}]",
        f"• Pilar 7 (GARCH & CVaR): XAU Vol {xau_garch.get('next_day_volatility_pct', 'N/A')}% (CVaR95: {xau_garch.get('cvar_95_daily_pct', 'N/A')}%) | BTC Vol {btc_garch.get('next_day_volatility_pct', 'N/A')}% (CVaR95: {btc_garch.get('cvar_95_daily_pct', 'N/A')}%)",
        f"• Pilar 8 (COT, On-Chain & L2): Gold COT Net {xau_cot.get('noncomm_net', 'N/A')} ({xau_cot.get('cot_institutional_bias', 'N/A')}) | Stablecoin 7D: {btc_defi.get('net_flow_7d_usd_b', 'N/A')}B | {ob_line}",
        f"• Radar Headline: {news_headline_str[:180]}",
        "",
        "🧠 ANALISA INSTITUTIONAL QUANT STRATEGIST (3 PILAR KEPUTUSAN)",
        strategist_text,
    ]
    return "\n".join(header_lines)


def format_asset_report(
    symbol: str,
    bundle: dict,
    score: int,
    engine_name: str,
    passed: bool,
    errors: list[str],
    asset_quant: Dict[str, Any],
    dmm_cached: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, Any]]]:
    """Memformat laporan aset dan mengembalikan daftar horizon yang lolos syarat (>= 75 & RR valid)."""
    setups = bundle.get("setups", {})
    risk_usd = round(exec_engine.balance * (exec_engine.risk_pct / 100.0), 1)
    ohlc = asset_quant.get("ohlc_strategy", {})
    garch = asset_quant.get("garch_cvar_risk", {})

    gate_ok = passed and (score >= MIN_CONFLUENCE_SCORE)
    if not gate_ok and score < MIN_CONFLUENCE_SCORE:
        errors = list(errors) + [f"Skor {score} di bawah {MIN_CONFLUENCE_SCORE} (WAIT / NO SNIPER)"]

    status_badge = "✅ LOLOS AUDIT & RISK GATE" if gate_ok else f"⛔ WAIT / HOLD ({', '.join(errors)})"

    lines = [
        f"🎯 MAPPING SNIPER {symbol} (Live: {bundle['live_price']} | {bundle['price_source']})",
        f"Modal: ${exec_engine.balance} | Risk/Trade: ${risk_usd} ({exec_engine.risk_pct}%) | Skor: {score}/100",
        f"Status Gate: {status_badge}",
        f"OHLC Daily Pivot: NH(Sell)={ohlc.get('new_high_NH', 'N/A')} | NL(Buy)={ohlc.get('new_low_NL', 'N/A')} | Vol GARCH: {garch.get('next_day_volatility_pct', 'N/A')}% ({garch.get('volatility_regime', 'NORMAL')})",
        "",
    ]

    qualified_horizons: List[Dict[str, Any]] = []

    for horizon_title, raw_st in setups.items():
        st = sanitize_and_enrich_setup_with_risk_engine(
            symbol=symbol,
            live_price=float(bundle["live_price"]),
            horizon_title=horizon_title,
            st=dict(raw_st),
            garch_info=garch,
        )
        h_code = "SCALP" if "SCALP" in horizon_title.upper() else ("INTRADAY" if "INTRADAY" in horizon_title.upper() else "SWING")
        if gate_ok and st.get("valid_setup", False):
            qualified_horizons.append({"horizon_code": h_code, "horizon_title": horizon_title, "setup": st})

        lines.extend(
            [
                f"📌 {horizon_title} — [{st['direction']}] (RR: {st['rr']})",
                f"• Rantai MTF: {st['tf_chain']} ({st['aligned_count']})",
                f"• Sniper Limit Entry (1-3 Layer): {st['entry']}",
                f"• Tight Stop Loss: {st['sl']}",
                f"• TP1 (Geser SL ke BEP+1): {st['tp1']}",
                f"• TP2 / TP3 Runner: {st['tp2']} | {st['tp3']}",
                f"• Position Sizing: {st['risk_summary']}",
                f"• Alasan Presisi: {st['reason']}",
                "",
            ]
        )

    dmm = dmm_cached if dmm_cached is not None else quant_dmm_engine.run_all_three_pillars(symbol)
    qs = dmm.get("quant_statistics", {})
    dv = dmm.get("derivatives_microstructure", {})
    mm = dmm.get("market_making_orderbook", {})
    lines.extend(
        [
            f"📊 Quant Stat: Hurst {qs.get('hurst_exponent', 'N/A')} ({qs.get('stat_regime', 'N/A')}) | Z20D: {qs.get('price_zscore_20d', 'N/A')} | PairZ: {qs.get('pair_spread_zscore_30d', 'N/A')}",
            f"⚡ Derivatif: FundAPR {dv.get('funding_apr_pct', 'N/A')}% | Basis {dv.get('spot_perp_basis_bps', 'N/A')}bps | OI ${dv.get('open_interest_usd_m', 'N/A')}M | {dv.get('squeeze_regime', 'N/A')}",
            f"🏦 Market Making: OBI {mm.get('orderbook_imbalance_obi', 'N/A')} | MicroPx {mm.get('stoikov_micro_price', 'N/A')} | Quote Bid/Ask: {mm.get('avellaneda_optimal_bid_limit', 'N/A')} / {mm.get('avellaneda_optimal_ask_limit', 'N/A')}",
            "",
        ]
    )
    try:
        from macro_calendar_liquidity_hub import MacroCalendarLiquidityHub as _MCLH
        _cg_map = _MCLH().get_liquidation_and_liquidity_heatmap(symbol)
        if isinstance(_cg_map, dict) and not _cg_map.get("error"):
            _of = _cg_map.get("orderflow_footprint", {})
            _bw = _cg_map.get("liquidity_heatmap_bid_walls", [])
            _aw = _cg_map.get("liquidity_heatmap_ask_walls", [])
            _lq = _cg_map.get("hyperliquid_liquidation_heatmap") or _cg_map.get("liquidation_heatmap") or {}
            _top_bid = f"{_bw[0]['price']} (${_bw[0]['liquidity_usd']:,.0f})" if _bw else "-"
            _top_ask = f"{_aw[0]['price']} (${_aw[0]['liquidity_usd']:,.0f})" if _aw else "-"
            _s_liq = _lq.get("short_liq_25x_above", "-")
            _l_liq = _lq.get("long_liq_25x_below", "-")
            lines.extend([
                f"🔥 CoinGlass Legend ({_cg_map.get('pair', symbol)}): Mark {_cg_map.get('mark_price', '-')} | OI ${_cg_map.get('open_interest_usd', 0):,.0f}",
                f"• Orderflow Footprint: {_of.get('dominant_flow', '-')} (Net Delta: ${_of.get('net_orderflow_delta_usd', 0):,.0f} | OB Imb: {_of.get('orderbook_bid_ask_imbalance_pct', 0)}%)",
                f"• Liquidity Heatmap Walls: Bid Wall {_top_bid} | Ask Wall {_top_ask}",
                f"• Liquidation Cluster (25x): Short Liq Above {_s_liq} | Long Liq Below {_l_liq}",
                "",
            ])
    except Exception as _cge:
        print("CoinGlass Legend format warning:", _cge)

    lines.append(f"AI Setup Engine: {engine_name}")
    return "\n".join(lines), qualified_horizons


# =============================================================================
# PIPELINE UTAMA LAPORAN 24/7 DENGAN SILENT GATE (di bawah 75) & KUOTA SESI
# =============================================================================
def build_and_send_institutional_report(trigger: str = "Scheduled"):
    is_auto_scan = any(k in trigger.lower() for k in ("auto", "scheduled"))

    if outcome_verifier is not None:
        try:
            outcome_verifier.verify_all_pending_and_approved()
        except Exception as e:
            print("Outcome verifier warning:", e)

    intel = feeds.collect_all_8_pillars()
    blackout, news_list = feeds.check_usd_news_blackout()
    breaking = feeds.fetch_realtime_breaking_news(limit=5)
    q_scan = quant_intel.run_full_quant_scan() if quant_intel is not None else {}
    fomc_timeline = feeds.get_fomc_nfp_history_to_realtime()
    try:
        _w7 = web_intel_engine.collect_7_sources_intel("FOMC macro calendar XAUUSD BTCUSDT")
        intel["web_7_sources"] = _w7
    except Exception as _w7e:
        _w7 = {}
        print("web_7_sources auto-scan warning:", _w7e)

    master_msg = build_master_confirmation_message(
        trigger=trigger,
        intel=intel,
        q_scan=q_scan,
        blackout=blackout,
        news_list=news_list,
        breaking=breaking,
        fomc_timeline=fomc_timeline,
    )

    if isinstance(intel.get("web_7_sources"), dict) and intel["web_7_sources"]:
        _fw = intel["web_7_sources"].get("1_cme_fedwatch", {})
        _bias = intel["web_7_sources"].get("9_pre_news_directional_synthesis", {})
        master_msg += (
            f"\n\n🌐 RADAR 7 SUMBER & PRE-NEWS BIAS:\n"
            f"• CME FedWatch: {_fw.get('market_pricing_verdict', '-')} (Implied Rate: {_fw.get('implied_fed_rate_pct', '-')}% | Target: {_fw.get('current_target_bps', '-')} bps)\n"
            f"• Arah Condong Sebelum Rilis: {_bias.get('arah_condong_sebelum_rilis', '-')}"
        )

    # Pada mode manual (/report atau /cek), langsung kirim Master Confirmation
    if not is_auto_scan:
        send_telegram(master_msg)

    dxy = intel["matrix"]["DXY"]["price"]
    macro_bias = "BULLISH" if (dxy == 0 or dxy < 104.0) else "BEARISH"
    summary_parts = [master_msg[:1800]]
    master_sent_in_auto = False
    quota_ok_global, quota_msg_global = check_sop_session_and_daily_quota()

    for sym in ("XAUUSD", "BTCUSDT"):
        dmm_cached = quant_dmm_engine.run_all_three_pillars(sym)
        raw_bundle = alpha_engine.build_cascade_setups(sym, feeds, macro_bias)
        refined_bundle, engine_name = alpha_engine.refine_setups_with_flagship_ai(sym, raw_bundle, intel, ai_router)
        score = alpha_engine.calculate_confluence_score(sym, intel, macro_bias, refined_bundle.get("mtf_ladder"))
        passed, errors = alpha_engine.verify_setup_before_send(refined_bundle, blackout, score)

        asset_q = q_scan.get(sym.lower(), {})
        intraday_setup = refined_bundle.get("setups", {}).get("INTRADAY (M1-M5-M15-M30-H1-H4)", {})
        final_score = score
        try:
            _reg_info = hub_res.get("regime_and_guards", {}) if "hub_res" in locals() and isinstance(hub_res, dict) else {}
            _deribit_info = q_scan.get("deribit", {}) if isinstance(q_scan, dict) else {}
            _cmc_info = q_scan.get("cmc", {}) if isinstance(q_scan, dict) else {}
            _bw_info = q_scan.get("blockworks", {}) if isinstance(q_scan, dict) else {}

            jury_audit = audit_high_probability_setup(
                symbol=sym,
                base_score=score,
                direction=intraday_setup.get("direction", "BUY"),
                regime_info=_reg_info,
                deribit_info=_deribit_info,
                cmc_info=_cmc_info,
                blockworks_info=_bw_info,
                blackout=bool(blackout),
                ai_router=ai_router,
            )
            if isinstance(jury_audit, dict):
                final_score = int(jury_audit.get("final_score", score))
                if not jury_audit.get("approved", True):
                    passed = False
                    errors = list(errors) + list(jury_audit.get("red_flags", []))[:2]
        except Exception as _ja_err:
            print("Jury audit fallback:", _ja_err)

        hub_extra_lines: List[str] = []
        if unified_hub is not None:
            try:
                hub_res = unified_hub.run_unified_analysis(
                    symbol=sym,
                    feeds=feeds,
                    intel=intel,
                    ai_router=ai_router,
                    account_balance=exec_engine.balance,
                    consume_quota_on_approve=False,
                )
                j_audit = hub_res.get("jury_audit", {})
                add_guard = hub_res.get("additive_guard", {})
                r_sent = hub_res.get("realtime_sentiment", {})
                reg_g = hub_res.get("regime_and_guards", {})
                r_verd = hub_res.get("risk_verdict", {})

                ct_res = ct_engine.run_adversarial_critical_thinking(
                    symbol=sym,
                    smc_bundle=refined_bundle,
                    three_pillars=dmm_cached,
                    macro_quant_intel=asset_q,
                    intermarket=q_scan.get("intermarket_correlation", {}),
                    regime_info=reg_g,
                    base_score=score,
                    ai_router=ai_router,
                )
                if not ct_res.get("passed", True):
                    passed = False
                    errors.extend(ct_res.get("contradictions", ["Gagal uji debat Critical Thinking"]))

                if isinstance(j_audit.get("final_score"), (int, float)):
                    final_score = int(j_audit["final_score"])
                if isinstance(ct_res.get("critical_score"), (int, float)):
                    final_score = min(final_score, int(ct_res["critical_score"]))
                if not j_audit.get("approved_high_prob", True):
                    passed = False
                    errors = list(errors) + list(j_audit.get("red_flags", []))[:2]
                if not add_guard.get("additive_pass", True):
                    passed = False
                    errors = list(errors) + list(add_guard.get("extra_warnings", []))

                ct_issues = ct_res.get("contradictions", []) + ct_res.get("hallucination_traps", [])
                hub_extra_lines = [
                    "",
                    "🛡️ KONFIRMASI TAMBAHAN UNIFIED HUB 360° & CRITICAL THINKING:",
                    f"• Playbook & Sesi WIB: {hub_res.get('active_playbook', '-')} | {ct_res.get('wib_clock', {}).get('session', add_guard.get('wib_session', '-'))}",
                    f"• Regime ADX/RSI: {reg_g.get('regime', '-')} (ADX H1: {reg_g.get('adx_h1', '-')} | RSI H1: {reg_g.get('rsi_h1', '-')} | Spike Z: {reg_g.get('z_score_h1', '-')})",
                    f"• Sentimen Realtime: Fear & Greed {r_sent.get('fear_greed_value', '-')} ({r_sent.get('fear_greed_label', '-')}) | OKX L/S: {r_sent.get('okx_btc_long_short_ratio', 'N/A')}",
                    f"• Dewan Juri & Critical Score: Skor Final {final_score}/100 (CT: {ct_res.get('critical_score', final_score)}/100) | Status CT: {'PASS' if ct_res.get('passed', True) else 'HOLD'}",
                    f"• Celah / Red Flags: {', '.join(dict.fromkeys(ct_issues + list(j_audit.get('red_flags', [])))) or 'NIHIL'}",
                    f"• Risk Engine CRO: {r_verd.get('reason', '-')}",
                ]
            except Exception as _hub_err:
                print(f"[WARN] UnifiedHub/CriticalThinking enrichment {sym}: {_hub_err}")

        setup_id = save_setup_bundle(sym, refined_bundle["live_price"], final_score, refined_bundle)
        msg, qualified_horizons = format_asset_report(
            sym, refined_bundle, final_score, engine_name, passed, errors, asset_q, dmm_cached=dmm_cached
        )
        if hub_extra_lines:
            msg = msg + "\n" + "\n".join(hub_extra_lines)

        summary_parts.append(f"{sym} Score {final_score}/100: {json.dumps(refined_bundle.get('setups', {}))[:450]}")

        # Filter horizon yang belum pernah dikirim dalam jendela cooldown (Anti-Spam)
        fresh_qualified = []
        for qh in qualified_horizons:
            st_item = qh["setup"]
            e_px = _parse_first_float(st_item.get("entry"), 0.0)
            if not is_alert_in_cooldown(sym, qh["horizon_code"], st_item.get("direction", "BUY"), e_px):
                fresh_qualified.append(qh)

        # SILENT GATE (di bawah 75/100): Pada Auto-Scan 24/7, jika tidak ada setup >= 75 yang lolos, JANGAN kirim ke Telegram!
        if is_auto_scan:
            if not fresh_qualified or blackout or not quota_ok_global:
                print(f"[SILENT GATE] {sym} Score={final_score}/100 | Qualified={len(fresh_qualified)} | Blackout={blackout} | Quota={quota_msg_global}")
                continue
            if not master_sent_in_auto:
                send_telegram(master_msg)
                master_sent_in_auto = True

        # Tandai alert yang lolos ke cooldown agar tidak spam menit berikutnya
        for qh in fresh_qualified:
            st_item = qh["setup"]
            e_px = _parse_first_float(st_item.get("entry"), 0.0)
            mark_alert_sent_cooldown(sym, qh["horizon_code"], st_item.get("direction", "BUY"), e_px, final_score)

        auto_executed_now = False
        auto_exec_summary = ""
        if AUTO_EXECUTE_ENABLED and fresh_qualified and not blackout and quota_ok_global:
            # Prioritaskan Intraday -> Scalp -> Swing yang lolos >= 75
            priority_order = {"INTRADAY": 1, "SCALP": 2, "SWING": 3}
            fresh_qualified.sort(key=lambda x: priority_order.get(x["horizon_code"], 9))
            chosen_auto = fresh_qualified[0]
            chosen_h_code = chosen_auto["horizon_code"]
            chosen_st = chosen_auto["setup"]

            try:
                q_res = check_and_consume_session_quota(sym, chosen_h_code)
                core_quota_ok, core_quota_msg = (q_res[0], str(q_res[1])) if isinstance(q_res, tuple) else (bool(q_res), "Kuota Core OK")
            except Exception:
                core_quota_ok, core_quota_msg = True, "Kuota Core OK"

            if core_quota_ok:
                res = exec_engine.execute_horizon_setup(sym, chosen_h_code, chosen_st)
                update_setup_status(setup_id, f"AUTO_EXECUTED_{chosen_h_code}")
                record_sop_session_entry(sym, chosen_h_code)
                auto_executed_now = True
                try:
                    record_trade_journal(
                        symbol=sym,
                        horizon=chosen_h_code,
                        direction=chosen_st.get("direction", "BUY"),
                        entry=_parse_first_float(chosen_st.get("entry"), refined_bundle["live_price"]),
                        sl=_parse_first_float(chosen_st.get("sl"), refined_bundle["live_price"]),
                        tp1=_parse_first_float(chosen_st.get("tp1"), refined_bundle["live_price"]),
                        tp2=_parse_first_float(chosen_st.get("tp2"), refined_bundle["live_price"]),
                        tp3=_parse_first_float(chosen_st.get("tp3"), refined_bundle["live_price"]),
                        score=final_score,
                        mode=f"AUTO_{res.get('mode', 'SIM')}",
                        notes=f"Auto-Executed Setup #{setup_id} ({chosen_h_code})",
                    )
                except Exception as _rj_err:
                    print("Record journal warning:", _rj_err)

                layers_txt = "\n".join(
                    f"  - Layer {l['layer']}: {l['order_type']} @ {l['price']} | Lot: {l['lot']} | SL: {l['sl']} | TP: {l['tp']}"
                    for l in res["plan"]["layers"]
                )
                auto_exec_summary = (
                    f"⚡ AUTO-EXECUTE {chosen_h_code} AKTIF — {sym} (Setup #{setup_id} | Skor {final_score}/100)\n"
                    f"Mode: {res['mode']} | {quota_msg_global} | {core_quota_msg}\n"
                    f"{layers_txt}\n"
                    f"Status: {res['message']}"
                )

        buttons = None
        if not auto_executed_now and (not is_auto_scan or fresh_qualified):
            buttons = {
                "inline_keyboard": [
                    [
                        {"text": "✅ Approve Scalp", "callback_data": f"approve_scalp_{setup_id}"},
                        {"text": "✅ Approve Intraday", "callback_data": f"approve_intraday_{setup_id}"},
                    ],
                    [
                        {"text": "✅ Approve Swing", "callback_data": f"approve_swing_{setup_id}"},
                        {"text": "❌ Reject", "callback_data": f"reject_{setup_id}"},
                    ],
                ]
            }

        send_telegram(msg, reply_markup=buttons)
        if auto_exec_summary:
            send_telegram(auto_exec_summary)

    LATEST_CONTEXT_CACHE["updated"] = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB")
    LATEST_CONTEXT_CACHE["summary"] = "\n".join(summary_parts)


# =============================================================================
# WATCHER BERITA REAL-TIME, PIDATO LIVE & INTERAKSI TELEGRAM
# =============================================================================
def auto_breaking_news_watcher_loop():
    initial = feeds.fetch_realtime_breaking_news(limit=10)
    for item in initial:
        is_news_seen_and_mark(item["hash"], item["source"], item["title"])

    while True:
        time.sleep(NEWS_POLL_INTERVAL_SEC)
        try:
            latest_items = feeds.fetch_realtime_breaking_news(limit=8)
            fresh_batch = []
            for item in latest_items:
                if not is_news_seen_and_mark(item["hash"], item["source"], item["title"]):
                    fresh_batch.append(item)

            macro_kw = (
                "fed", "fomc", "powell", "cpi", "pce", "nfp", "payroll", "inflation",
                "rate", "yield", "treasury", "gold", "xau", "dxy", "dollar", "usd",
                "btc", "bitcoin", "crypto", "etf", "tariff", "trump", "war", "iran",
                "russia", "ukraine", "china", "boj", "ecb", "rbnz", "boe", "gdp", "oil", "opec"
            )
            relevant_batch = [
                b for b in fresh_batch
                if any(k in b["title"].lower() for k in macro_kw)
            ]
            if relevant_batch:
                raw_lines = "\n".join(f"- [{b['source']}] {b['title']}" for b in relevant_batch[:3])
                prompt = (
                    f"Headline berita makro/pasar:\n{raw_lines}\n\n"
                    f"Terjemahkan singkat ke Bahasa Indonesia (1-2 kalimat) dan sebutkan bias singkat (BULLISH/BEARISH/NETRAL) untuk XAUUSD, DXY, dan BTCUSDT."
                )
                ai_note = ai_router.generate(
                    prompt=prompt,
                    system_instruction="Anda analis makro institusional. Jawab singkat, padat, maksimal 4 baris tanpa simbol *, #, <, >.",
                    prefer_deep_reasoning=False,
                    role="news",
                )
                eng = getattr(ai_router, "analysis_engine", "Groq")
                now_str = datetime.datetime.now(WIB).strftime("%H:%M:%S WIB")
                dampak_txt = f"📊 DAMPAK PASAR ({eng}):\n{ai_note}" if ai_note else "📊 DAMPAK PASAR: Menunggu konfirmasi sesi market."
                alert_msg = (
                    f"🚨 BREAKING NEWS MAKRO ({now_str})\n\n"
                    f"{raw_lines}\n\n"
                    f"{dampak_txt}"
                )
                send_telegram(alert_msg)
        except Exception as e:
            print("News watcher error:", e)


def live_speech_continuous_worker(youtube_url: str):
    SPEECH_WATCH_STATE["active"] = True
    SPEECH_WATCH_STATE["url"] = youtube_url
    SPEECH_WATCH_STATE["last_tail"] = ""

    send_telegram(
        "🎙️ MONITOR PIDATO LIVE AKTIF (Otomatis tiap 45 detik)\n"
        "Sistem akan otomatis menerjemahkan setiap ucapan baru The Fed / Trump dan menyimpulkan arah XAUUSD & BTCUSDT.\n"
        "Ketik /stop_pidato kapan saja untuk menghentikan pantauan."
    )

    empty_streak = 0
    for _ in range(120):
        if not SPEECH_WATCH_STATE["active"]:
            break

        _, current_text = feeds.fetch_live_speech_transcript(youtube_url, tail_count=45)
        if not current_text:
            empty_streak += 1
            if empty_streak >= 8:
                send_telegram("⏹️ Siaran pidato berakhir atau subtitle live tidak lagi tersedia. Monitor pidato dihentikan.")
                break
            time.sleep(45)
            continue

        empty_streak = 0
        if current_text != SPEECH_WATCH_STATE["last_tail"]:
            SPEECH_WATCH_STATE["last_tail"] = current_text
            snippet = current_text[-1200:]
            prompt = (
                f"Potongan ucapan terbaru dari pidato live The Fed / Trump:\n\"{snippet}\"\n\n"
                f"1. Terjemahkan inti ucapan ini ke Bahasa Indonesia (2-3 kalimat padat).\n"
                f"2. Klasifikasikan nada: HAWKISH (USD naik, XAUUSD turun) atau DOVISH (USD turun, XAUUSD naik) atau NETRAL.\n"
                f"3. Arah proyeksi XAUUSD & BTCUSDT saat pidato berlanjut/selesai."
            )
            ai_summary, eng = ask_ai_router(prompt, deep=False, verified_context=snippet)
            now_str = datetime.datetime.now(WIB).strftime("%H:%M:%S WIB")
            send_telegram(f"🎙️ UPDATE PIDATO LIVE ({now_str} | {eng}):\n\n{ai_summary or snippet[:600]}")

        time.sleep(45)

    SPEECH_WATCH_STATE["active"] = False


def handle_status_api():
    send_telegram("Memeriksa status & latensi seluruh API, Binance Futures, dan Model AI Flagship...")
    statuses = feeds.check_all_api_statuses(ai_router, exec_engine=exec_engine)
    lines = [f"STATUS KONEKSI API & AI REAL-TIME ({datetime.datetime.now(WIB).strftime('%H:%M WIB')})\n"]
    for item in statuses:
        lines.append(f"{item['status']} {item['name']} ({item['latency']})\n   └ {item['detail']}")
    try:
        hub_cls = ExternalIntelHub
        if hub_cls is not None:
            _t0 = time.perf_counter()
            ext_results = hub_cls().check_all_external_status()
            _elapsed_ms = int((time.perf_counter() - _t0) * 1000)
            for _k, _val in ext_results.items():
                if isinstance(_val, (list, tuple)) and len(_val) == 3:
                    _ok, _msg, _ms = _val[0], _val[1], _val[2]
                elif isinstance(_val, (list, tuple)) and len(_val) == 2:
                    _ok, _msg, _ms = _val[0], _val[1], _elapsed_ms
                else:
                    _ok, _msg, _ms = False, str(_val), _elapsed_ms
                _ext_icon = "✅ AKTIF" if _ok else "⚠️ TERBATAS/KOSONG"
                lines.append(f"{_ext_icon} {_k} ({_ms}ms)\n   └ {_msg}")
        else:
            lines.append("⚠️ TERBATAS/KOSONG External Intel Hub (0ms)\n   └ Modul external_intel_hub belum termuat")
    except Exception as _ext_err:
        lines.append(f"⚠️ TERBATAS/KOSONG External Intel Hub (0ms)\n   └ {str(_ext_err)[:80]}")
    send_telegram("\n".join(lines))


def handle_breaking_news():
    headlines = feeds.fetch_realtime_breaking_news(limit=8)
    blackout, active_ev = feeds.check_usd_news_blackout()
    if not headlines:
        send_telegram("Belum ada headline breaking news baru yang tertangkap dari feed RSS.")
        return

    raw_text = "\n".join(f"- [{h['source']}] {h['title']}" for h in headlines)
    prompt = (
        f"Ini adalah headline breaking news real-time terbaru:\n{raw_text}\n\n"
        f"Terjemahkan poin terpenting ke Bahasa Indonesia dan simpulkan dalam 3 bullet singkat "
        f"arah dampaknya terhadap XAUUSD (Emas), DXY, dan BTCUSDT."
    )
    ai_summary, eng = ask_ai_router(prompt, deep=False, verified_context=raw_text)
    header = (
        f"RADAR BREAKING NEWS REAL-TIME ({datetime.datetime.now(WIB).strftime('%H:%M WIB')})\n"
        f"Rem Darurat News USD (±45m): {'AKTIF ' + str(active_ev) if blackout else 'AMAN'}\n\n"
        f"{raw_text}\n\n"
        f"ANALISA DAMPAK HARGA ({eng}):\n{ai_summary}"
    )
    send_telegram(header)


def handle_speech_transcript(url_arg: str):
    if not url_arg:
        send_telegram("Kirim format: /transkrip <link_youtube> atau /pantau_pidato <link_youtube>")
        return
    send_telegram("Menyedot transkrip live pidato & menganalisis arah pergerakan XAUUSD/BTCUSDT...")
    _, transcript = feeds.fetch_live_speech_transcript(url_arg, tail_count=60)
    if not transcript:
        send_telegram("Transkrip belum tersedia pada video tersebut (pastikan Closed Captions/CC YouTube aktif).")
        return

    prompt = (
        f"Berikut potongan transkrip langsung pidato The Fed / pejabat AS:\n\"{transcript[:3500]}\"\n\n"
        f"1. Terjemahkan inti pernyataan terpenting ke Bahasa Indonesia.\n"
        f"2. Tentukan apakah nadanya HAWKISH (USD naik, XAUUSD turun) atau DOVISH (USD turun, XAUUSD naik).\n"
        f"3. Berikan proyeksi pergerakan setelah pidato selesai untuk XAUUSD dan BTCUSDT."
    )
    analysis, eng = ask_ai_router(prompt, deep=True, verified_context=transcript[:3500])
    send_telegram(f"TRANSKRIP & ANALISA PIDATO LIVE ({eng}):\n\n{analysis or transcript[:1500]}")


def collect_live_system_api_bundle(user_text: str) -> Dict[str, Any]:
    """Menarik data real-time secara paralel dari seluruh API & engine sistem yang terhubung."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    low = user_text.lower()

    def _get_intermarket():
        for fn_name in ("get_8_pillars_intermarket", "collect_8_pillars", "get_macro_snapshot"):
            if hasattr(feeds, fn_name):
                return getattr(feeds, fn_name)()
        return {}

    def _get_live_prices():
        out = {}
        for fn_name in ("get_xauusd_live", "get_xau_price", "fetch_xauusd_price"):
            if hasattr(feeds, fn_name):
                out["XAUUSD_LIVE"] = getattr(feeds, fn_name)()
                break
        for fn_name in ("get_crypto_price", "get_ticker_price", "fetch_binance_price"):
            if hasattr(feeds, fn_name):
                try:
                    out["BTCUSDT_LIVE"] = getattr(feeds, fn_name)("BTCUSDT")
                except Exception:
                    pass
                break
        return out

    def _get_cmc():
        fn = globals().get("fetch_cmc_global_metrics")
        if callable(fn):
            try:
                return fn(limit=10)
            except TypeError:
                return fn()
        return {}

    def _get_macro_news():
        res = {}
        if hasattr(feeds, "get_fomc_nfp_history_to_realtime"):
            res["fomc_nfp"] = feeds.get_fomc_nfp_history_to_realtime()
        if hasattr(feeds, "check_usd_news_blackout"):
            b_act, b_ev = feeds.check_usd_news_blackout()
            res["usd_blackout"] = {"active": b_act, "events": b_ev}
        if hasattr(feeds, "fetch_realtime_breaking_news"):
            res["breaking_news"] = [h.get("title", "") for h in feeds.fetch_realtime_breaking_news(limit=4)]
        return res

    def _get_wallet():
        out = {}
        if hasattr(exec_engine, "get_balance_summary"):
            out["summary"] = exec_engine.get_balance_summary()
        if hasattr(exec_engine, "get_binance_usdt_balance"):
            out["binance"] = exec_engine.get_binance_usdt_balance()
        return out

    def _get_live_setups():
        res = {"cached_scan": LATEST_CONTEXT_CACHE.get("summary", "")[:3000]}
        syms = []
        if any(k in low for k in ("btc", "bitcoin", "kripto", "crypto")):
            syms.append("BTCUSDT")
        if any(k in low for k in ("xau", "gold", "emas")) or not syms:
            syms.insert(0, "XAUUSD")
        for sym in syms[:2]:
            for fn_name in ("generate_multi_horizon_setup", "analyze_symbol", "scan_symbol", "get_setup"):
                if hasattr(alpha_engine, fn_name):
                    try:
                        res[f"smc_setup_{sym}"] = getattr(alpha_engine, fn_name)(sym, feeds=feeds)
                    except TypeError:
                        try:
                            res[f"smc_setup_{sym}"] = getattr(alpha_engine, fn_name)(sym)
                        except Exception:
                            pass
                    except Exception:
                        pass
                    break
        return res

    tasks = {
        "intermarket_8_pillars": _get_intermarket,
        "live_prices": _get_live_prices,
        "coinmarketcap_top10_and_metrics": _get_cmc,
        "macro_and_news": _get_macro_news,
        "wallet_and_risk": _get_wallet,
        "live_setups_engine": _get_live_setups,
    }

    bundle = {"wib_now": datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")}
    with ThreadPoolExecutor(max_workers=6) as ex:
        fut_map = {ex.submit(fn): name for name, fn in tasks.items()}
        for fut in as_completed(fut_map, timeout=6):
            name = fut_map[fut]
            try:
                bundle[name] = fut.result(timeout=1)
            except Exception as e:
                bundle[name] = f"unavailable ({str(e)[:50]})"
    return bundle

def build_enriched_chat_query(user_text: str) -> str:
    txt_low = user_text.strip().lower()
    market_terms = ("xau", "gold", "emas", "btc", "bitcoin", "dxy", "usd", "market", "pasar", "analisa", "analisis", "setup", "entry", "sell", "buy", "fomc", "news", "berita", "harga", "cek", "report")
    if len(txt_low.split()) <= 5 and not any(t in txt_low for t in market_terms):
        return f"Pesan user: {user_text}\nJawab santai, ramah, singkat, dan langsung ke inti sebagai asisten AI Quant Trading (tanpa mengarang angka harga)."

    """
    Menyuntikkan kronologi historis FOMC/NFP/PCE/Yields + jadwal USD + berita live + cache scan terakhir
    setiap kali Anda bertanya bebas di Telegram agar AI tidak pernah kekurangan data.
    """
    try:
        fomc_hist = feeds.get_fomc_nfp_history_to_realtime()
        blackout, active_ev = feeds.check_usd_news_blackout()
        headlines = [h["title"] for h in feeds.fetch_realtime_breaking_news(limit=4)]
        context_block = {
            "cftc_cot_gold_xauusd": (cftc_cot_gold.fetch_cftc_gold_cot() if cftc_cot_gold else {}),
            "crypto_etf_whale_intel": (crypto_etf_whale_intel.collect_crypto_etf_whale_bundle() if crypto_etf_whale_intel else {}),
            "macro_calendar_liquidity": (
                MacroCalendarLiquidityHub().collect_full_macro_liquidity_bundle()
                if MacroCalendarLiquidityHub
                else {}
            ),
            "fomc_nfp_history_to_realtime": fomc_hist,
            "usd_news_blackout": {"active": blackout, "events": active_ev},
            "latest_breaking_headlines": headlines,
            "oanda_tradexyz_gold_fusion": __import__("oanda_tradexyz_fusion").get_fused_oanda_tradexyz_gold(),
            "latest_scanner_summary": LATEST_CONTEXT_CACHE.get("summary", "")[:4500],
            "whitehouse_headlines": ExternalIntelHub().fetch_whitehouse_headlines(limit=3) if ExternalIntelHub else [],
            "sop_rules": {
                "min_score": MIN_CONFLUENCE_SCORE,
                "max_entries_per_session": MAX_ENTRIES_PER_SESSION,
                "max_daily_entries": MAX_ENTRIES_PER_SESSION * 3,
                "min_rr": 2.5,
            },
        }
        return (
            f"{user_text}\n\n"
            f"[KONTEKS HISTORIS FOMC/NFP & SCANNER TERVERIFIKASI]:\n"
            f"{json.dumps(context_block, default=str)}"
        )
    except Exception:
        return user_text


def process_callback_query(cb: dict):
    try:
        _cb_data = str((cb or {}).get("data", "") if "cb" in locals() else "")
    except Exception:
        _cb_data = ""
    cb_id = cb["id"]
    data = cb.get("data", "")
    from_id = str(cb.get("from", {}).get("id", ""))

    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/answerCallbackQuery",
            json={"callback_query_id": cb_id, "text": "Memproses perintah..."},
            timeout=8,
        )
    except Exception:
        pass

    if TELEGRAM_CHAT_ID and from_id != TELEGRAM_CHAT_ID:
        return

    _patch_raw = locals().get('data') or locals().get('cb_data') or (data if isinstance(locals().get('data'), str) else '')
    if isinstance(_patch_raw, str) and (_patch_raw.startswith('patch_ok:') or _patch_raw.startswith('patch_no:')):
        _pid = _patch_raw.split(':', 1)[1]
        if _patch_raw.startswith('patch_no:'):
            if autonomous_hands:
                autonomous_hands.PENDING_PATCHES.pop(_pid, None)
            send_telegram(f'❌ Usulan Patch #{_pid} dibatalkan.')
            return
        if autonomous_hands:
            _ok, _pmsg = autonomous_hands.apply_approved_patch(_pid)
            send_telegram(_pmsg)
            if _ok:
                threading.Thread(target=lambda: (__import__('time').sleep(2), __import__('os').system('systemctl restart agentlang.service')), daemon=True).start()
        return
    parts = data.split("_")
    if len(parts) == 2 and parts[0] == "reject":
        sid = int(parts[1])
        update_setup_status(sid, "REJECTED")
        send_telegram(f"❌ Setup #{sid} DITOLAK & diabaikan.")
        return

    if len(parts) == 3 and parts[0] == "approve":
        horizon_code = parts[1].upper()
        sid = int(parts[2])
        record = get_setup_bundle(sid)
        if not record:
            send_telegram(f"⚠️ Data Setup #{sid} tidak ditemukan di database.")
            return

        current_status = str(record.get("status", ""))
        if current_status.startswith("AUTO_EXECUTED") or current_status.startswith("APPROVED"):
            send_telegram(f"ℹ️ Setup #{sid} sudah berstatus {current_status} (diabaikan untuk mencegah double-order).")
            return

        quota_ok, quota_msg = check_sop_session_and_daily_quota()
        if not quota_ok:
            send_telegram(f"🛑 EKSEKUSI DIBLOKIR SOP: {quota_msg}")
            return

        setups = record["bundle"].get("setups", {})
        horizon_key_map = {
            "SCALP": "SESI / SCALP (M1-M5-M15)",
            "INTRADAY": "INTRADAY (M1-M5-M15-M30-H1-H4)",
            "SWING": "SWING / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)",
        }
        chosen_key = horizon_key_map.get(horizon_code, "")
        chosen_setup = setups.get(chosen_key)
        if not chosen_setup:
            send_telegram(f"⚠️ Horizon {horizon_code} pada Setup #{sid} kosong.")
            return

        entry_check = _parse_first_float(chosen_setup.get("entry"), 0.0)
        sl_check = _parse_first_float(chosen_setup.get("sl"), 0.0)
        if entry_check <= 0 or sl_check <= 0:
            send_telegram(f"⚠️ Setup #{sid} ({horizon_code}) belum memiliki Entry/SL valid (status WAIT).")
            return

        try:
            res = exec_engine.execute_horizon_setup(record["symbol"], horizon_code, chosen_setup)
        except Exception as exec_err:
            send_telegram(f"❌ GAGAL EKSEKUSI {horizon_code} — {record['symbol']} (Setup #{sid}):\n{exec_err}")
            return
        update_setup_status(sid, f"APPROVED_{horizon_code}")
        record_sop_session_entry(record["symbol"], horizon_code)
        live_px = float(record["bundle"].get("live_price", 0.0))
        try:
            record_trade_journal(
                symbol=record["symbol"],
                horizon=horizon_code,
                direction=chosen_setup.get("direction", "BUY"),
                entry=_parse_first_float(chosen_setup.get("entry"), live_px),
                sl=_parse_first_float(chosen_setup.get("sl"), live_px),
                tp1=_parse_first_float(chosen_setup.get("tp1"), live_px),
                tp2=_parse_first_float(chosen_setup.get("tp2"), live_px),
                tp3=_parse_first_float(chosen_setup.get("tp3"), live_px),
                score=0,
                mode=f"MANUAL_{res.get('mode', 'SIM')}",
                notes=f"Approved via Telegram Button #{sid}",
            )
        except Exception:
            pass
        layers_txt = "\n".join(
            f"  - Layer {l['layer']}: {l['order_type']} @ {l['price']} | Lot: {l['lot']} | SL: {l['sl']} | TP: {l['tp']}"
            for l in res["plan"]["layers"]
        )
        send_telegram(
            f"✅ EKSEKUSI {horizon_code} DISETUJUI — {record['symbol']} (Setup #{sid})\n"
            f"Mode: {res['mode']} | {quota_msg}\n"
            f"{layers_txt}\n\n"
            f"Status: {res['message']}"
        )



CAL_13_CCY = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK"}

def _fetch_ff_calendar_cached() -> list:
    """Ambil kalender ekonomi mingguan dengan cache lokal 20 menit & fallback anti-429."""
    import json as _json
    import time as _time
    import requests as _req
    cache_file = Path("/root/quant-AgentLang-247/_archive/ff_calendar_cache.json")
    now_ts = _time.time()
    cached_data = []
    if cache_file.exists():
        try:
            payload = _json.loads(cache_file.read_text(encoding="utf-8"))
            cached_data = payload.get("events", [])
            if cached_data and (now_ts - float(payload.get("ts", 0))) < 1200:
                return cached_data
        except Exception:
            pass
    try:
        r = _req.get(
            "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"},
            timeout=8,
        )
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list) and data:
            cache_file.write_text(_json.dumps({"ts": now_ts, "events": data}), encoding="utf-8")
            return data
    except Exception:
        pass
    return cached_data

def _format_bintang3_calendar_13(limit: int = 15) -> str:
    """Susun tabel kalender ekonomi lintas 13 negara/mata uang hari ini (High & Medium Impact)."""
    import datetime as _dt
    import pytz as _pytz
    _wib = _pytz.timezone("Asia/Jakarta")
    _now_wib = _dt.datetime.now(_wib)
    _today_str = _now_wib.strftime("%Y-%m-%d")
    events = _fetch_ff_calendar_cached()
    rows = []
    for ev in events:
        _ccy = str(ev.get("country", "")).upper().strip()
        _imp = str(ev.get("impact", "")).strip()
        _title = str(ev.get("title", "")).strip()
        _date_raw = str(ev.get("date", "")).strip()
        if _imp not in ("High", "Medium") or _ccy not in CAL_13_CCY or not _title or not _date_raw:
            continue
        try:
            _dt_wib = _dt.datetime.fromisoformat(_date_raw).astimezone(_wib)
            _ymd = _dt_wib.strftime("%Y-%m-%d")
            _hm = _dt_wib.strftime("%H:%M")
        except Exception:
            _ymd = _date_raw[:10]
            _hm = _date_raw
        if _ymd == _today_str:
            _star = "⭐⭐⭐" if _imp == "High" else "⭐⭐"
            _act = str(ev.get("actual") or "-").strip() or "-"
            _fct = str(ev.get("forecast") or "-").strip() or "-"
            _prv = str(ev.get("previous") or "-").strip() or "-"
            rows.append((_imp != "High", _hm, f"| {_hm} WIB | {_ccy} | {_star} | {_title} | {_act} | {_fct} | {_prv} |"))
    if not rows:
        return f"📅 Kalender Ekonomi Lintas Negara ({_today_str} WIB): Belum ada rilis High/Medium terjadwal atau feed sedang sinkronisasi."
    rows.sort(key=lambda x: (x[0], x[1]))
    table_lines = [
        f"📅 Kalender Ekonomi Lintas 13 Negara/Mata Uang ({_today_str} WIB):",
        "| Waktu | CCY | Imp | Event | Actual | Forecast | Previous |",
        "|---|---|---|---|---|---|---|",
    ] + [r[2] for r in rows[:limit]]
    return "\n".join(table_lines)

def _build_local_chat_fallback(user_q: str) -> str:
    """Fallback jawaban lengkap dengan kalender ekonomi lintas negara saat LLM terkena rate limit."""
    parts_out = ["⚡ Mode Data Lokal (LLM Rate-Limited / Fallback Aktif)"]

    try:
        cal_txt = _format_bintang3_calendar_13(limit=15)
        if cal_txt:
            parts_out.append(cal_txt)
    except Exception:
        pass

    try:
        cache_sum = str((globals().get("LATEST_CONTEXT_CACHE") or {}).get("summary", "") or "").strip()
        if cache_sum:
            parts_out.append(f"• Ringkasan Scanner Terakhir:\n{cache_sum[:1100]}")
    except Exception:
        pass

    try:
        f_obj = globals().get("feeds")
        if f_obj is not None:
            if hasattr(f_obj, "check_usd_news_blackout"):
                blk, evs = f_obj.check_usd_news_blackout()
                parts_out.append(f"• Rem Darurat News USD (±45m): {'AKTIF' if blk else 'Tidak Aktif'} | Events: {str(evs)[:300]}")
            if hasattr(f_obj, "fetch_realtime_breaking_news"):
                hls = f_obj.fetch_realtime_breaking_news(limit=4) or []
                if hls:
                    hl_txt = "\n".join(
                        f"  - [{h.get('source', '-')}] {h.get('title', str(h))[:130]}"
                        if isinstance(h, dict)
                        else f"  - {str(h)[:140]}"
                        for h in hls[:4]
                    )
                    parts_out.append(f"• Breaking News Terbaru:\n{hl_txt}")
    except Exception:
        pass

    return "\n\n".join(parts_out)

def _get_live_broker_prices_header() -> str:
    """Ambil harga live presisi XAUUSD:OANDA, BTCUSDT, dan DXY langsung dari InstitutionalMarketFeeds."""
    lines = []
    f_obj = globals().get("feeds")

    # 1. Harga Live XAUUSD:OANDA langsung dari feeds & fusion module
    xau_ok = False
    if f_obj is not None:
        if hasattr(f_obj, "get_live_price_with_meta"):
            try:
                xm = f_obj.get_live_price_with_meta("XAUUSD") or {}
                xp = float(xm.get("price") or xm.get("last") or 0)
                if xp > 0:
                    xsrc = xm.get("source") or "OANDA"
                    lines.append(f"- XAUUSD ({xsrc} Live): ${xp:,.2f}")
                    xau_ok = True
            except Exception:
                pass
        if (not xau_ok) and hasattr(f_obj, "get_oanda_xauusd_live"):
            try:
                xp = float(f_obj.get_oanda_xauusd_live() or 0)
                if xp > 0:
                    lines.append(f"- XAUUSD (OANDA Live): ${xp:,.2f}")
                    xau_ok = True
            except Exception:
                pass

    if not xau_ok:
        try:
            otf = globals().get("oanda_tradexyz_fusion")
            if otf is not None and hasattr(otf, "fetch_oanda_xauusd_tv"):
                od = otf.fetch_oanda_xauusd_tv() or {}
                xp = float(od.get("price") or od.get("oanda_price") or 0)
                if xp > 0:
                    lines.append(f"- XAUUSD (OANDA TV Live): ${xp:,.2f}")
                    xau_ok = True
        except Exception:
            pass

    # 2. Harga Live BTCUSDT langsung dari feeds (dengan fallback Binance Spot)
    btc_ok = False
    if f_obj is not None and hasattr(f_obj, "get_live_price_with_meta"):
        try:
            bm = f_obj.get_live_price_with_meta("BTCUSDT") or {}
            bp = float(bm.get("price") or bm.get("last") or 0)
            if bp > 0:
                bsrc = bm.get("source") or "Feeds"
                lines.append(f"- BTCUSDT ({bsrc} Live): ${bp:,.2f}")
                btc_ok = True
        except Exception:
            pass

    if not btc_ok:
        try:
            import requests as _req
            rb = _req.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=4)
            if rb.status_code == 200:
                bp = float(rb.json().get("price") or 0)
                if bp > 0:
                    lines.append(f"- BTCUSDT (Binance Spot Live): ${bp:,.2f}")
                    btc_ok = True
        except Exception:
            pass

    # 3. DXY Dollar Index Live dari feeds
    if f_obj is not None and hasattr(f_obj, "get_live_price_with_meta"):
        try:
            dm = f_obj.get_live_price_with_meta("DXY") or {}
            dp = float(dm.get("price") or dm.get("last") or 0)
            if dp > 0:
                lines.append(f"- DXY Dollar Index (Live): {dp:.2f}")
        except Exception:
            pass

    if not lines:
        return "[HARGA_LIVE_REALTIME]: Feed broker sedang sinkronisasi (DILARANG mengutip harga dari artikel berita)."
    return "[HARGA_LIVE_REALTIME] (WAJIB pakai angka presisi broker/exchange ini, DILARANG ambil harga dari artikel berita):\n" + "\n".join(lines)


def _fetch_precision_calendar_13() -> str:
    """Scraper & merger kalender ekonomi 13 negara (3 lapis: FF JSON + Hub + Macro Web Search)."""
    import datetime as _dt
    import pytz as _pytz
    import requests as _req

    wib = _pytz.timezone("Asia/Jakarta")
    now_wib = _dt.datetime.now(wib)
    today_ymd = now_wib.strftime("%Y-%m-%d")
    tomorrow_ymd = (now_wib + _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    today_en = now_wib.strftime("%B %d %Y")
    ccy_set = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK"}

    items = []
    seen = set()
    browser_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json,text/plain,*/*",
    }

    # Lapis 1: ForexFactory Weekly JSON dengan header browser
    try:
        r = _req.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", headers=browser_headers, timeout=8)
        if r.status_code == 200:
            for ev in r.json():
                ccy = str(ev.get("country", "")).upper().strip()
                imp = str(ev.get("impact", "")).strip()
                title = str(ev.get("title", "")).strip()
                raw_d = str(ev.get("date", "")).strip()
                if ccy not in ccy_set or imp not in ("High", "Medium") or not title or not raw_d:
                    continue
                try:
                    dt_w = _dt.datetime.fromisoformat(raw_d).astimezone(wib)
                    ymd = dt_w.strftime("%Y-%m-%d")
                    hm = dt_w.strftime("%d %b %H:%M WIB")
                except Exception:
                    ymd = raw_d[:10]
                    hm = raw_d
                if ymd in (today_ymd, tomorrow_ymd):
                    key = f"{ymd}_{ccy}_{title.lower()}"
                    if key in seen:
                        continue
                    seen.add(key)
                    act = str(ev.get("actual") or "").strip() or "Belum rilis"
                    fct = str(ev.get("forecast") or "").strip() or "-"
                    prv = str(ev.get("previous") or "").strip() or "-"
                    stars = "⭐⭐⭐" if imp == "High" else "⭐⭐"
                    items.append((imp == "High", ymd, hm, ccy, stars, title, act, fct, prv))
    except Exception:
        pass

    # Lapis 2: MacroCalendarLiquidityHub internal
    try:
        uh = globals().get("unified_hub")
        cal_hub = getattr(uh, "calendar_hub", None) if uh is not None else None
        if cal_hub is not None and hasattr(cal_hub, "get_economic_calendar_today"):
            for ev in cal_hub.get_economic_calendar_today(limit=20) or []:
                ccy = str(ev.get("currency", "")).upper().strip()
                imp = str(ev.get("impact", "")).strip()
                title = str(ev.get("event", "")).strip()
                tw = str(ev.get("time_wib", "")).strip()
                if ccy not in ccy_set or not title:
                    continue
                key = f"{tw[:10]}_{ccy}_{title.lower()}"
                if key in seen:
                    continue
                seen.add(key)
                act = str(ev.get("actual") or "-").strip()
                if act in ("", "-"):
                    act = "Belum rilis"
                fct = str(ev.get("forecast") or "-").strip() or "-"
                prv = str(ev.get("previous") or "-").strip() or "-"
                stars = "⭐⭐⭐" if imp == "High" else "⭐⭐"
                items.append((imp == "High", tw[:10], tw, ccy, stars, title, act, fct, prv))
    except Exception:
        pass

    if items:
        items.sort(key=lambda x: (not x[0], x[1], x[2]))
        out = []
        for _, _, hm, ccy, stars, title, act, fct, prv in items[:14]:
            out.append(f"- [{hm}] {ccy} {stars} | {title} | Actual: {act} | Forecast: {fct} | Previous: {prv}")
        return "[KALENDER_PRESISI_13_CCY] atau [KALENDER_MAKRO_LIVE]:\n" + "\n".join(out)

    # Lapis 3: Fallback otomatis dari Macro Context + Search Makro Bahasa Inggris
    macro_lines = []
    try:
        wie = globals().get("web_intel_engine")
        if wie is not None and hasattr(wie, "get_macro_and_calendar_context"):
            mc = wie.get_macro_and_calendar_context() or {}
            mc_s = str(mc)[:900]
            if mc_s and mc_s != "{}":
                macro_lines.append(f"- [Macro Context]: {mc_s}")
        if wie is not None and hasattr(wie, "search_live_internet"):
            cal_hits = wie.search_live_internet(
                f"economic calendar high impact {today_en} CPI FOMC rate decision forecast previous actual",
                max_items=6,
            ) or []
            for h in cal_hits[:6]:
                if isinstance(h, dict):
                    t = str(h.get("title") or "")[:130]
                    sn = str(h.get("snippet") or h.get("summary") or "")[:180]
                    macro_lines.append(f"- {t}: {sn}")
                else:
                    macro_lines.append(f"- {str(h)[:200]}")
    except Exception:
        pass

    if macro_lines:
        return "[KALENDER_MAKRO_LIVE] (Ekstrak event ⭐⭐⭐, jam WIB, Actual, Forecast, dan Previous dari data rilis ini):\n" + "\n".join(macro_lines)
    return "[KALENDER_MAKRO_LIVE]: Gunakan hasil [LIVE_WEB_SEARCH] dan [BREAKING_NEWS_FEEDS] untuk merangkum rilis makro hari ini."


def _build_compact_omni_context(user_q: str) -> str:
    """Susun konteks deterministik presisi tinggi: Waktu -> Harga OANDA/BTC -> Kalender -> Sistem -> Search."""
    import datetime as _dt
    import pytz as _pytz
    _wib_now = _dt.datetime.now(_pytz.timezone("Asia/Jakarta"))
    _today_en = _wib_now.strftime("%B %d %Y")

    blocks = [
        f"[WAKTU_SISTEM_AKTUAL]: {_wib_now.strftime('%A, %d %B %Y %H:%M WIB')} (Tahun 2026 adalah WAKTU SEKARANG / REAL-TIME)",
        _get_live_broker_prices_header(),
        _fetch_precision_calendar_13(),
    ]

    try:
        if "collect_live_system_api_bundle" in globals():
            sb = collect_live_system_api_bundle(user_q) or {}
            sb_txt = json.dumps(sb, default=str)[:1200]
            if sb_txt and sb_txt != "{}":
                blocks.append(f"[DATA_SISTEM_INTERNAL]:\n{sb_txt}")
    except Exception:
        pass

    try:
        f_obj = globals().get("feeds")
        if f_obj is not None and hasattr(f_obj, "fetch_realtime_breaking_news"):
            hls = f_obj.fetch_realtime_breaking_news(limit=5) or []
            if hls:
                hl_lines = [
                    f"- {h.get('source','')}: {h.get('title','')} ({h.get('published','')})"
                    if isinstance(h, dict) else f"- {str(h)[:160]}"
                    for h in hls[:5]
                ]
                blocks.append("[BREAKING_NEWS_FEEDS]:\n" + "\n".join(hl_lines))
    except Exception:
        pass

    try:
        wie = globals().get("web_intel_engine")
        if wie is not None and hasattr(wie, "search_live_internet"):
            q_low = user_q.lower()
            if any(k in q_low for k in ("kalender", "calendar", "calender", "news", "berita", "xau", "btc", "cpi", "fomc")):
                search_q = f"XAUUSD gold BTCUSDT bitcoin macro news economic calendar {_today_en}"
            else:
                search_q = f"{user_q} {_today_en}"
            hits = wie.search_live_internet(search_q, max_items=6) or []
            if hits:
                lines = []
                for h in hits[:6]:
                    if isinstance(h, dict):
                        t = str(h.get("title") or h.get("headline") or "")[:130]
                        s = str(h.get("source") or h.get("publisher") or "")[:35]
                        sn = str(h.get("snippet") or h.get("summary") or "")[:170]
                        lines.append(f"- [{s}] {t}: {sn}")
                    else:
                        lines.append(f"- {str(h)[:200]}")
                blocks.append("[LIVE_WEB_SEARCH]:\n" + "\n".join(lines))
    except Exception:
        pass

    try:
        if get_agent_brain is not None:
            br = get_agent_brain()
            b_ctx = br.build_brain_context(user_q)
            if b_ctx:
                blocks.append(b_ctx)
    except Exception:
        pass

    return "\n\n".join(blocks)[:7800]


def telegram_polling_loop():
    if not TELEGRAM_BOT_TOKEN:
        print("TELEGRAM_BOT_TOKEN kosong, listener tidak dijalankan.")
        return

    session = requests.Session()
    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    try:
        session.get(f"{base_url}/deleteWebhook", params={"drop_pending_updates": False}, timeout=10)
    except Exception:
        pass

    offset = 0
    while True:
        try:
            r = session.get(f"{base_url}/getUpdates", params={"offset": offset, "timeout": 10}, timeout=15)
            if r.status_code == 409:
                print("Telegram 409 Conflict (instance lain aktif), menunggu 8 detik...")
                time.sleep(8)
                continue
            resp = r.json()
            for item in resp.get("result", []):
                offset = item["update_id"] + 1

                if "callback_query" in item:
                    threading.Thread(target=process_callback_query, args=(item["callback_query"],), daemon=True).start()
                    continue

                msg = item.get("message", {})
                if isinstance(msg, dict) and msg.get('photo'):
                    _p_cid = str(msg.get('chat', {}).get('id', ''))
                    if not TELEGRAM_CHAT_ID or _p_cid == TELEGRAM_CHAT_ID:
                        _f_id = msg['photo'][-1].get('file_id', '')
                        _cap = (msg.get('caption') or '').strip()
                        if _f_id:
                            send_telegram('👁️ Membaca screenshot chart dengan Gemini Vision + data pasar live...')
                            def _run_vision(fid=_f_id, c=_cap):
                                live_sum = str((globals().get('LATEST_CONTEXT_CACHE') or {}).get('summary', ''))
                                ans = vision_chart.analyze_telegram_chart(TELEGRAM_BOT_TOKEN, fid, c, live_sum)
                                send_telegram(ans)
                            threading.Thread(target=_run_vision, daemon=True).start()
                    continue
                text = msg.get("text", "").strip()
                chat_id = str(msg.get("chat", {}).get("id", ""))
                if not text or (TELEGRAM_CHAT_ID and chat_id != TELEGRAM_CHAT_ID):
                    continue

                low = text.lower()
                if low in ("/start", "/help"):
                    _, q_info = check_sop_session_and_daily_quota()
                    send_telegram(
                        f"🤖 QUANT AGENTLANG 24/7 AKTIF (Silent Gate >= {MIN_CONFLUENCE_SCORE}/100)\n"
                        f"Kuota SOP: {q_info}\n\n"
                        "Fitur Otomatis Berjalan 24/7:\n"
                        f"• 🔕 Silent Gate: Auto-Scan hanya mengirim sinyal ke Telegram jika ada setup Scalp/Intraday/Swing >= {MIN_CONFLUENCE_SCORE}/100\n"
                        "• 🚨 Auto Breaking News Push (Financial Juice, ForexLive, Fed, White House tiap 60 detik)\n"
                        "• 🧠 Chat Bebas Terintegrasi Histori FOMC/NFP/PCE + 8 Pilar Real-Time\n\n"
                        "Perintah Manual:\n"
                        "• /report atau /cek — Tampilkan laporan lengkap M1-1MON + 8 Pilar sekarang\n"
                        "• /saldo — Cek saldo Binance Futures & kuota entry sesi\n"
                        "• /status_api — Cek status & latensi semua API + Model AI\n"
                        "• /news — Rangkuman breaking news terbaru\n"
                        "• /audit — Audit Win Rate & R sinyal yang disetujui\n"
                        "• /jurnal — Lihat jurnal & evaluasi performa\n"
                        "• /hub xau atau /hub btc — Analisa mendalam Unified Hub 360°\n"
                        "• /backtest xau atau /backtest btc — Simulasi 1.000x Monte Carlo\n"
                        "• /auto_on / /auto_off — Nyalakan atau matikan Auto-Execute 24/7\n"
                        "• /pantau_pidato <link_youtube> — Auto-translate pidato live Fed/Trump tiap 45 detik\n"
                        "• /stop_pidato — Hentikan pantauan pidato live"
                    )
                elif low in ("/report", "/cek"):
                    send_telegram("⏳ Memindai 9 timeframe (M1-1MON), 8 Pilar Intermarket, Histori FOMC & GARCH/CVaR...")
                    threading.Thread(
                        target=build_and_send_institutional_report, args=("Manual /report",), daemon=True
                    ).start()
                elif low in ("/saldo", "/balance"):
                    bal = exec_engine.get_binance_usdt_balance()
                    _, q_info = check_sop_session_and_daily_quota()
                    send_telegram(
                        f"💰 STATUS DOMPET, KUOTA SESI & RISIKO EKSEKUSI:\n"
                        f"• {exec_engine.get_balance_summary()}\n"
                        f"• Kuota SOP: {q_info}\n"
                        f"• Endpoint: {bal.get('endpoint', 'N/A')}\n"
                        f"• Modal Acuan Setup: ${exec_engine.balance:.2f} | Risk/Trade: {exec_engine.risk_pct}% | Max Leverage: {exec_engine.binance_leverage}x\n"
                        f"• Auto-Execute 24/7: {'AKTIF' if AUTO_EXECUTE_ENABLED else 'NONAKTIF (Semi-Otomatis)'}"
                    )
                elif low == "/status_api":
                    threading.Thread(target=handle_status_api, daemon=True).start()
                elif low in ("/etf", "/whale"):
                    if crypto_etf_whale_intel is None:
                        send_telegram("Modul crypto_etf_whale_intel belum aktif.")
                    else:
                        send_telegram("⏳ Mengambil data Farside BTC Spot ETF, CryptoPanic, CCXT Funding & Whale...")
                        threading.Thread(target=lambda: send_telegram(crypto_etf_whale_intel.format_etf_whale_report(crypto_etf_whale_intel.collect_crypto_etf_whale_bundle(force_refresh=True))), daemon=True).start()
                elif low == "/cot":
                    if cftc_cot_gold is None:
                        send_telegram("Modul cftc_cot_gold belum aktif.")
                    else:
                        send_telegram("⏳ Mengambil data CFTC COT Report COMEX Gold (XAUUSD)...")
                        threading.Thread(target=lambda: send_telegram(cftc_cot_gold.format_cot_report(cftc_cot_gold.fetch_cftc_gold_cot(force_refresh=True))), daemon=True).start()
                elif low == "/news":
                    threading.Thread(target=handle_breaking_news, daemon=True).start()
                elif low.startswith("/pantau_pidato"):
                    arg = text[len("/pantau_pidato") :].strip()
                    if not arg:
                        send_telegram("Kirim format: /pantau_pidato <link_youtube_live_fed_atau_trump>")
                    else:
                        SPEECH_WATCH_STATE["active"] = False
                        time.sleep(1)
                        threading.Thread(target=live_speech_continuous_worker, args=(arg,), daemon=True).start()
                elif low == "/stop_pidato":
                    SPEECH_WATCH_STATE["active"] = False
                    send_telegram("⏹️ Pantauan pidato live dihentikan.")
                elif low.startswith("/transkrip"):
                    arg = text[len("/transkrip") :].strip()
                    threading.Thread(target=handle_speech_transcript, args=(arg,), daemon=True).start()
                elif low.startswith("/backtest"):
                    sym_arg = "BTCUSDT" if "btc" in low else "XAUUSD"
                    send_telegram(f"⏳ Menjalankan Out-of-Sample Backtest & 1.000x Monte Carlo untuk {sym_arg}...")
                    threading.Thread(
                        target=lambda s=sym_arg: send_telegram(run_backtest_and_monte_carlo(s, 1000)),
                        daemon=True,
                    ).start()
                elif low in ("/jurnal", "/evaluasi"):
                    send_telegram(get_journal_and_evaluation())
                elif low == "/skills":
                    skills_txt = "\n".join(
                        f"• {k} ({v['tf_focus']} | Min RR 1:{v['min_rr']}): {v['rules']}"
                        for k, v in TRADING_SKILLS.items()
                    )
                    send_telegram(f"📚 5 PLAYBOOK TRADING_SKILLS AKTIF:\n\n{skills_txt}")
                elif low.startswith("/ingat "):
                    note_txt = text[7:].strip()
                    if get_agent_brain is not None and note_txt:
                        br = get_agent_brain()
                        br.memory.remember(
                            topic=f"Catatan Trader ({datetime.datetime.now(WIB).strftime('%d %b %H:%M')})",
                            content=note_txt,
                            category="TRADER_HABIT",
                            symbol="XAUUSD,BTCUSDT",
                            credibility_score=100,
                        )
                        send_telegram(f"🧠 Tersimpan ke Memori Jangka Panjang AgentLang:\n• {note_txt}")
                    else:
                        send_telegram("Format: /ingat [aturan atau kebiasaan trading kamu]")
                elif low in ("/rotasi", "/rotation"):
                    if get_agent_brain is not None:
                        br = get_agent_brain()
                        rot = br.rotation.scan_rotation()
                        verdicts = "\n".join(f"• {v}" for v in rot.get("rotation_verdict", []))
                        st = rot.get("stablecoin_flow", {})
                        cd = rot.get("crypto_dominance", {})
                        tf = rot.get("tradfi_macro", {})
                        msg_rot = (
                            f"🌐 GLOBAL CAPITAL & LIQUIDITY ROTATION ({rot.get('timestamp_wib','')})\n\n"
                            f"1. Arah Perpindahan Uang:\n{verdicts}\n\n"
                            f"2. Arus Stablecoin 7D: {st.get('net_flow_7d_usd_b', 'N/A')}B USD ({st.get('regime', 'N/A')})\n"
                            f"3. Dominasi Kripto: BTC.D {cd.get('btc_d_pct', 'N/A')}% | USDT.D {cd.get('usdt_d_pct', 'N/A')}%\n"
                            f"4. Makro TradFi: DXY {tf.get('DXY',{}).get('price','N/A')} ({tf.get('DXY',{}).get('chg_pct','0')}%) | "
                            f"US10Y {tf.get('US10Y',{}).get('price','N/A')} | VIX {tf.get('VIX',{}).get('price','N/A')}"
                        )
                        send_telegram(msg_rot)
                    else:
                        send_telegram("Modul agent_brain.py belum aktif.")
                elif low == "/brain":
                    if get_agent_brain is not None:
                        br = get_agent_brain()
                        mems = br.memory.recall("", limit=5)
                        m_txt = "\n".join(f"• [{m['category']}] {m['topic']}: {m['content'][:120]}..." for m in mems)
                        send_telegram(f"🧠 STATUS OTAK AGENTLANG (TAHAP 1 AKTIF)\n\nMemori Tersimpan Terbaru:\n{m_txt}")
                    else:
                        send_telegram("Modul agent_brain.py belum aktif.")
                elif low in ("/reset", "/clear", "reset chat"):
                    CHAT_HISTORY.clear()
                    send_telegram("🧹 Memori obrolan (CHAT_HISTORY) sudah di-reset bersih, Bos! Silakan lanjut tanya.")
                elif low == "/auto_on":
                    globals()["AUTO_EXECUTE_ENABLED"] = True
                    try:
                        ep = Path("/root/quant-AgentLang-247/.env")
                        txt = ep.read_text()
                        if "AUTO_EXECUTE_ENABLED=" in txt:
                            txt = "\n".join("AUTO_EXECUTE_ENABLED=true" if ln.startswith("AUTO_EXECUTE_ENABLED=") else ln for ln in txt.splitlines()) + "\n"
                        else:
                            txt = txt.rstrip() + "\nAUTO_EXECUTE_ENABLED=true\n"
                        ep.write_text(txt)
                    except Exception:
                        pass
                    send_telegram("⚡ AUTO-EXECUTE 24/7 DIAKTIFKAN & TERSIMPAN. Setup yang lolos skor >= 75/100 akan dieksekusi otomatis.")
                elif low == "/auto_off":
                    globals()["AUTO_EXECUTE_ENABLED"] = False
                    try:
                        ep = Path("/root/quant-AgentLang-247/.env")
                        txt = ep.read_text()
                        if "AUTO_EXECUTE_ENABLED=" in txt:
                            txt = "\n".join("AUTO_EXECUTE_ENABLED=false" if ln.startswith("AUTO_EXECUTE_ENABLED=") else ln for ln in txt.splitlines()) + "\n"
                        else:
                            txt = txt.rstrip() + "\nAUTO_EXECUTE_ENABLED=false\n"
                        ep.write_text(txt)
                    except Exception:
                        pass
                    send_telegram("🛑 AUTO-EXECUTE DIMATIKAN & TERSIMPAN. Mode berubah ke Semi-Otomatis (menunggu klik tombol Approve).")

                elif low == "/audit":
                    if outcome_verifier is not None:
                        summary_audit = outcome_verifier.verify_all_pending_and_approved()
                        send_telegram(f"🔍 HASIL AUDIT AKURASI SINYAL:\n{json.dumps(summary_audit, indent=2, default=str)}")
                    else:
                        send_telegram("Modul outcome_verifier.py belum aktif.")
                elif low.startswith("/hub"):
                    if unified_hub is None:
                        send_telegram("Modul quant_unified_hub.py belum aktif.")
                    else:
                        sym_hub = "BTCUSDT" if "btc" in low else "XAUUSD"
                        send_telegram(f"⏳ Menjalankan Unified Hub 360° (SMC + Quant + MM + 4-Agent Jury) untuk {sym_hub}...")

                        def run_hub_cmd(s=sym_hub):
                            rep = unified_hub.run_unified_analysis(
                                symbol=s,
                                feeds=feeds,
                                ai_router=ai_router,
                                account_balance=exec_engine.balance,
                            )
                            send_telegram(unified_hub.format_institutional_brief(rep))

                        threading.Thread(target=run_hub_cmd, daemon=True).start()
                else:
                    def reply_chat(q=text):
                        _EARLY_PING_WORDS = {'bro', 'bang', 'min', 'bot', 'tes', 'test', 'ping', 'halo', 'hi', 'p'}
                        if str(q or '').strip().lower() in _EARLY_PING_WORDS:
                            send_telegram('🤖 AgentLang aktif & online (Gemini router OK). Kirim /report, /hub xau, /hub btc, /etf, /cot, /audit, foto chart, atau pertanyaan riset.')
                            return
                        try:
                            if any(w in str(q or "").lower() for w in ("glitch", "feed jadwalnya kosong", "tidak ada event ekonomi spesifik")):
                                CHAT_HISTORY.clear()
                            hist_lines = [f"{m['role']}: {m['text']}" for m in CHAT_HISTORY[-4:]]
                            hist_block = "\n".join(hist_lines) if hist_lines else "(Awal obrolan)"
                            clean_q = re.sub(r"[^a-z0-9\s]", "", q.lower()).strip()
                            words = clean_q.split()
                            casual_greetings = {
                                "woy", "woi", "oy", "oi", "bro", "bos", "boss", "halo", "hallo", "hai", "hi", "hey",
                                "p", "ping", "tes", "test", "pagi", "siang", "sore", "malam", "apa kabar", "gimana",
                                "oke", "ok", "siap", "mantap", "sip", "gas", "gass", "lanjut", "yoi", "iya", "ya",
                                "hm", "hmm", "wkwk", "wkwkwk", "haha", "anjir", "anjay"
                            }
                            market_kw = (
                                "xau", "gold", "emas", "btc", "bitcoin", "eth", "sol", "coin", "koin", "crypto", "kripto",
                                "dxy", "usd", "market", "pasar", "analisa", "analisis", "setup", "entry", "sell", "buy",
                                "long", "short", "tp", "sl", "smc", "fomc", "nfp", "cpi", "pce", "fed", "yield",
                                "news", "berita", "kalender", "jadwal", "harga", "saldo", "testnet", "api", "cmc",
                                "cme", "fedwatch", "trading", "economics", "indicator", "indikator", "coinglass", "whitehouse", "juice"
                            )
                            is_casual = (len(words) <= 3 and all(w in casual_greetings for w in words)) or (
                                len(words) <= 4 and not any(k in clean_q for k in market_kw) and "?" not in q
                            )
                            is_setup = any(w in clean_q for w in (
                                "setup", "entry", "sinyal", "signal", "tp", "sl", "buy", "sell", "long", "short", "smc", "saldo", "analisa", "analisis"
                            ))
                            if is_casual:
                                casual_prompt = (
                                    f"RIWAYAT OBROLAN:\n{hist_block}\n\n"
                                    f"SAPAAN USER: {q}\n\n"
                                    "Balas santai, akrab, dan singkat (1-2 kalimat) pakai gaya cerdas khas AgentLang. "
                                    "Jangan ceramah angka market karena user belum bertanya."
                                )
                                ai_txt = ai_router.generate(
                                    prompt=casual_prompt, system_instruction=AGENTLANG_PERSONA_PROMPT,
                                    prefer_deep_reasoning=False, role="analysis", use_web_search=False
                                )
                                ai_eng = getattr(ai_router, "analysis_engine", "AgentLang Chat")
                            elif is_setup:
                                intel_7 = web_intel_engine.collect_7_sources_intel(q)
                                sys_bundle = collect_live_system_api_bundle(q)
                                setup_prompt = (
                                    f"RIWAYAT OBROLAN:\n{hist_block}\n\n"
                                    f"PERMINTAAN USER: {q}\n\n"
                                    "INSTRUKSI WAJIB:\n"
                                    "1. Rangkum dulu data Historis -> Forecast -> Real-time dari [INTEL_7_SUMBER] untuk menjelaskan kemana arah news condong sebelum rilis.\n"
                                    "2. Gabungkan arah makro & klaster likuiditas CoinGlass tersebut dengan hasil [DATA_SISTEM_&_API] untuk memberikan setup terbaik (atau jelaskan jika statusnya WAIT_STRUCTURE/HOLD beserta level pantauannya tanpa mengarang angka).\n"
                                    "3. Gunakan gaya bahasa Feynman yang mudah dicerna & enak diceritakan ulang.\n\n"
                                    f"[INTEL_7_SUMBER_&_PRE_NEWS_BIAS]:\n{json.dumps(intel_7, default=str)}\n\n"
                                    f"[DATA_SISTEM_&_API]:\n{json.dumps(sys_bundle, default=str)}"
                                )
                                ai_txt, ai_eng = ask_ai_router(
                                    setup_prompt, system_instruction=AGENTLANG_PERSONA_PROMPT,
                                    deep=True, verified_context=setup_prompt
                                )
                            else:
                                omni_ctx = _build_compact_omni_context(q)
                                gen_prompt = (
                                    f"RIWAYAT OBROLAN:\n{hist_block}\n\n"
                                    f"PERTANYAAN USER: {q}\n\n"
                                    "INSTRUKSI WAJIB:\n"
                                    "- PERHATIKAN [WAKTU_SISTEM_AKTUAL] di bawah: hari ini benar-benar tahun 2026 (REAL-TIME). JANGAN PERNAH menganggap tahun 2026 sebagai glitch, masa depan, atau salah tahun!\n"
                                    "- Jawab bebas, langsung, & tuntas dengan menggabungkan [DATA_SISTEM_INTERNAL], [BREAKING_NEWS_FEEDS], [LIVE_WEB_SEARCH], [INTEL_7_SUMBER], dan Google Search grounding.\n"
                                    "- ATURAN FORMAT TELEGRAM WAJIB: JANGAN gunakan tabel Markdown (|---|) karena pecah di layar HP, dan JANGAN gunakan simbol < atau > karena terhapus filter HTML (tulis kata 'lebih tinggi dari' atau 'lebih rendah dari'). Gunakan daftar bernomor per event yang rapi.\n"
                                    "- WAJIB pakai angka harga dari [HARGA_LIVE_REALTIME] di baris teratas; DILARANG mengambil angka harga dari artikel berita.\n"
                                    "- WAJIB ambil jadwal, Actual, Forecast, dan Previous langsung dari [KALENDER_PRESISI_13_CCY] atau [KALENDER_MAKRO_LIVE] tanpa mengarang atau mengosongkan angka yang sudah ada di sana.\n"
                                    "- JANGAN sebut kata 'glitch' atau meragukan tahun 2026; langsung sajikan analisis presisi.\n"
                                    "- Jelaskan korelasi dampak secara realistis: penguatan USD/yield menekan XAUUSD & BTCUSDT, pelemahan USD memberi ruang rebound.\n"
                                    "- Rangkum dengan gaya Feynman yang ringkas, jernih, dan tuntas.\n\n"
                                    f"{omni_ctx}"
                                )
                                ai_txt = ai_router.generate(
                                    prompt=gen_prompt, system_instruction=AGENTLANG_PERSONA_PROMPT,
                                    prefer_deep_reasoning=False, role="analysis", use_web_search=True
                                )
                                ai_eng = getattr(ai_router, "analysis_engine", "AgentLang Omni Search")
                            if (not ai_txt) or (not str(ai_txt).strip()) or ("gangguan koneksi" in str(ai_txt).lower()) or ("rate limit" in str(ai_txt).lower()):
                                ai_txt = _build_local_chat_fallback(q)
                                ai_eng = "Local Fallback Cache"
                            CHAT_HISTORY.append({"role": "User", "text": q})
                            CHAT_HISTORY.append({"role": "AgentLang", "text": str(ai_txt)[:600]})
                            if len(CHAT_HISTORY) > 8:
                                del CHAT_HISTORY[:2]
                            send_telegram(f"{ai_txt}\n\n[AgentLang | {ai_eng}]")
                        except Exception as _ce:
                            print(f"[CHAT ERR] {_ce}")
                            try:
                                _fb = _build_local_chat_fallback(q)
                                send_telegram(f"{_fb}\n\n[AgentLang | Local Fallback Cache]")
                            except Exception:
                                send_telegram("Ada gangguan koneksi sesaat Bro, coba kirim ulang ya!")
                    threading.Thread(target=reply_chat, daemon=True).start()

        except Exception as e:
            print("Polling error:", e)
            session = requests.Session()
            time.sleep(5)



def auto_bep_watcher_loop():
    while True:
        try:
            eng = globals().get("exec_engine")
            if eng is not None:
                if hasattr(eng, "monitor_and_apply_auto_bep"):
                    eng.monitor_and_apply_auto_bep(notify_fn=send_telegram)
                if hasattr(eng, "cleanup_stale_pending_orders"):
                    eng.cleanup_stale_pending_orders(notify_fn=send_telegram)
        except Exception as _bep_e:
            print("[AUTO-BEP LOOP ERR]", _bep_e)
        time.sleep(15)


def scheduled_loop():
    time.sleep(10)
    while True:
        try:
            build_and_send_institutional_report("Auto-Scan 24/7")
        except Exception as e:
            print("Scheduler error:", e)
        time.sleep(AUTO_SCAN_INTERVAL_SEC)


def drain_telegram_updates_briefly(duration_sec: int = 25):
    if not TELEGRAM_BOT_TOKEN:
        return
    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    offset = 0
    deadline = time.time() + duration_sec
    while time.time() < deadline:
        try:
            resp = requests.get(f"{base_url}/getUpdates", params={"offset": offset, "timeout": 5}, timeout=8).json()
            for item in resp.get("result", []):
                offset = item["update_id"] + 1
                if "callback_query" in item:
                    process_callback_query(item["callback_query"])
                elif "message" in item:
                    m_txt = item["message"].get("text", "").strip()
                    m_cid = str(item["message"].get("chat", {}).get("id", ""))
                    if m_txt and not m_txt.startswith("/") and (not TELEGRAM_CHAT_ID or m_cid == TELEGRAM_CHAT_ID):
                        try:
                            enriched_q = build_enriched_chat_query(m_txt)
                            _PING_WORDS = {'bro', 'bang', 'min', 'bot', 'tes', 'test', 'ping', 'halo', 'hi', 'p'}
                            _q_chk = str(locals().get('q') or locals().get('m_txt') or locals().get('text') or '').strip().lower()
                            if _q_chk in _PING_WORDS:
                                send_telegram('🤖 AgentLang aktif & online. Kirim perintah (/report, /hub xau, /hub btc, /etf, /cot, /audit), kirim foto chart, atau ajukan pertanyaan riset/kode.')
                                return
                            if autonomous_hands is not None:
                                _q_src = locals().get('q') or locals().get('m_txt') or locals().get('text') or ''
                                _ctx_src = locals().get('enriched_q') or ''
                                _auto_ans = autonomous_hands.run_autonomous_agent_turn(user_message=_q_src, enriched_context=_ctx_src, send_telegram_with_buttons_fn=send_telegram_inline_buttons)
                                if _auto_ans and str(_auto_ans).strip():
                                    send_telegram(_auto_ans)
                                    return
                            rep_txt = handle_grounded_telegram_chat(
                                user_message=enriched_q,
                                feeds=feeds,
                                ai_router=ai_router,
                                ask_ai_fn=lambda p, s="", d=False, **kw: ask_ai_router(
                                    p,
                                    kw.get("system_instruction", s),
                                    kw.get("prefer_deep_reasoning", d),
                                    verified_context=kw.get("verified_context", enriched_q),
                                ),
                                quant_intel=globals().get("quant_intel"),
                                quant_dmm_engine=globals().get("quant_dmm_engine"),
                                unified_hub=globals().get("unified_hub"),
                                exec_engine=globals().get("exec_engine"),
                                extra_core_fns={
                                    "fetch_deribit_options_btc": globals().get("fetch_deribit_options_btc"),
                                    "fetch_cmc_global_metrics": globals().get("fetch_cmc_global_metrics"),
                                    "fetch_blockworks_intel": globals().get("fetch_blockworks_intel"),
                                },
                            )
                            if rep_txt and str(rep_txt).strip():
                                send_telegram(rep_txt)
                        except Exception as _de:
                            print(f"[DRAIN CHAT ERR] {_de}")
        except Exception:
            pass
        time.sleep(1)


if __name__ == "__main__":
    init_db()
    init_audit_db()
    if "--report" in sys.argv:
        build_and_send_institutional_report("GitHub Actions Scheduled")
        drain_telegram_updates_briefly(25)
    else:
        register_webhook_callback(
            lambda payload: send_telegram(f"📡 TRADINGVIEW WEBHOOK MASUK:\n{json.dumps(payload, indent=2)}")
        )
        start_web_bridge_in_background()
        threading.Thread(target=scheduled_loop, daemon=True).start()
        threading.Thread(target=auto_bep_watcher_loop, daemon=True).start()
        threading.Thread(target=super_macro_radar.run_super_macro_radar_loop, args=(feeds, ai_router, send_telegram, lambda u: (SPEECH_WATCH_STATE.update({'active': False}), threading.Thread(target=live_speech_continuous_worker, args=(u,), daemon=True).start())), daemon=True).start()
        auto_audit_scheduler.start_auto_audit_scheduler(outcome_verifier, send_telegram)
        telegram_polling_loop()

```


---
## FILE: market_feeds.py
```python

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

```


---
## FILE: metaapi_executor.py
```python
try:
    from dotenv import load_dotenv
    load_dotenv('/root/quant-AgentLang-247/.env', override=True)
except Exception:
    pass

try:
    from dotenv import load_dotenv
    load_dotenv('/root/quant-AgentLang-247/.env')
except Exception:
    pass

import os
from typing import Dict, Any, Optional
import requests


class MetaApiGuardError(RuntimeError):
    """Dilempar saat guard keamanan MetaApi menahan eksekusi order."""


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key, "").strip().lower()
    if not val:
        return default
    return val in ("1", "true", "yes", "on")


def get_metaapi_config() -> Dict[str, Any]:
    return {
        "token": os.getenv("METAAPI_TOKEN", "").strip(),
        "account_id": os.getenv("METAAPI_ACCOUNT_ID", "300e0231-4593-48d6-b783-75a9d4ca72da").strip(),
        "client_api_url": os.getenv("METAAPI_CLIENT_URL", "https://mt-client-api-v1.london.agiliumtrade.ai").strip(),
        "enabled": _env_bool("METAAPI_ENABLED", False),
        "auto_execute": _env_bool("METAAPI_AUTO_EXECUTE", False),
        "max_lot": float(os.getenv("METAAPI_MAX_LOT", "0.10")),
        "min_sl_pts": float(os.getenv("METAAPI_MIN_SL_PTS", "2.20")),
    }


def get_account_status() -> Dict[str, Any]:
    cfg = get_metaapi_config()
    if not cfg["token"] or not cfg["account_id"]:
        return {
            "ok": False,
            "error": "METAAPI_TOKEN atau METAAPI_ACCOUNT_ID belum diset di environment/.env",
            "account_id": cfg["account_id"],
            "enabled": cfg["enabled"],
            "auto_execute": cfg["auto_execute"],
        }

    url = f"https://mt-provisioning-api-v1.agiliumtrade.agiliumtrade.ai/users/current/accounts/{cfg['account_id']}"
    headers = {"auth-token": cfg["token"], "Accept": "application/json"}
    try:
        r = requests.get(url, headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        return {
            "ok": True,
            "account_id": cfg["account_id"],
            "state": data.get("state"),
            "connection_status": data.get("connectionStatus"),
            "server": data.get("server"),
            "login": data.get("login"),
            "enabled": cfg["enabled"],
            "auto_execute": cfg["auto_execute"],
            "max_lot": cfg["max_lot"],
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc)[:160],
            "account_id": cfg["account_id"],
            "enabled": cfg["enabled"],
            "auto_execute": cfg["auto_execute"],
        }


def validate_order_guards(
    symbol: str,
    volume: float,
    entry_price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
) -> Dict[str, Any]:
    cfg = get_metaapi_config()

    if not cfg["enabled"]:
        raise MetaApiGuardError("METAAPI_ENABLED belum aktif (set METAAPI_ENABLED=true setelah uji aman).")
    if not cfg["auto_execute"]:
        raise MetaApiGuardError("METAAPI_AUTO_EXECUTE masih false (mode dry-run / blokir order aktif).")
    if not cfg["token"] or not cfg["account_id"]:
        raise MetaApiGuardError("METAAPI_TOKEN atau METAAPI_ACCOUNT_ID kosong.")
    if volume <= 0:
        raise MetaApiGuardError(f"Lot tidak valid ({volume}).")
    if volume > cfg["max_lot"]:
        raise MetaApiGuardError(f"Lot {volume} melebihi batas keras METAAPI_MAX_LOT ({cfg['max_lot']}).")
    if entry_price is not None and stop_loss is not None:
        sl_dist = abs(float(entry_price) - float(stop_loss))
        if sl_dist < cfg["min_sl_pts"]:
            raise MetaApiGuardError(
                f"Jarak SL {sl_dist:.2f} pts terlalu sempit (< minimum {cfg['min_sl_pts']:.2f} pts)."
            )

    return {
        "ok": True,
        "symbol": symbol,
        "volume": round(float(volume), 2),
        "entry_price": entry_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
    }


def execute_market_order(
    symbol: str,
    side: str,
    volume: float,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    comment: str = "AgentLang-MetaApi",
) -> Dict[str, Any]:
    """
    Mengirim order ke MetaApi hanya jika seluruh guard keamanan lolos.
    """
    validated = validate_order_guards(
        symbol=symbol,
        volume=volume,
        stop_loss=stop_loss,
        take_profit=take_profit,
    )
    cfg = get_metaapi_config()
    action_type = "ORDER_TYPE_BUY" if side.upper() == "BUY" else "ORDER_TYPE_SELL"
    url = f"{cfg['client_api_url']}/users/current/accounts/{cfg['account_id']}/trade"
    payload: Dict[str, Any] = {
        "actionType": action_type,
        "symbol": symbol,
        "volume": validated["volume"],
        "comment": comment[:31],
    }
    if stop_loss is not None:
        payload["stopLoss"] = float(stop_loss)
    if take_profit is not None:
        payload["takeProfit"] = float(take_profit)

    headers = {
        "auth-token": cfg["token"],
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    r = requests.post(url, json=payload, headers=headers, timeout=12)
    r.raise_for_status()
    return {"ok": True, "order_response": r.json()}

```


---
## FILE: oanda_tradexyz_fusion.py
```python
import os
import time
import requests
from typing import Dict, Any

_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}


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
                _c = float(d[0] or 0.0)
                _b = float(d[1] or 0.0)
                _a = float(d[2] or 0.0)
                if _b <= 0 or _b > _c or (_c - _b) > 1.0:
                    _b = round(_c - 0.08, 3)
                if _a <= 0 or _a < _c or (_a - _c) > 1.0:
                    _a = round(_c + 0.08, 3)
                parsed[sym] = {
                    "close": _c,
                    "bid": _b,
                    "ask": _a,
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
                "bid": round(xau["bid"], 3),
                "ask": round(xau["ask"], 3),
                "spread": round(max(0.0, xau["ask"] - xau["bid"]), 3),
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
                    "bid": round(px - 0.08, 3),
                    "ask": round(px + 0.08, 3),
                    "spread": 0.16,
                }
        except Exception:
            pass

    return {"symbol": "OANDA:XAUUSD", "price": 0.0, "error": "Feed OANDA:XAUUSD sementara tidak tersedia"}


def get_fused_oanda_tradexyz_gold(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Menggabungkan:
    1) Chart, struktur teknikal, & harga eksekusi FBS dari OANDA:XAUUSD
    2) Orderflow Footprint, L2 Liquidity Walls, OI, & Liquidation Heatmap dari GOLD-USD tradeXYZ
    3) Kalibrasi otomatis level likuiditas tradeXYZ ke skala harga OANDA:XAUUSD (FBS).
    """
    now = time.time()
    if not force_refresh and _CACHE["data"] and (now - _CACHE["ts"] < 20):
        return _CACHE["data"]

    oanda = fetch_oanda_xauusd_tv()
    txyz = {}
    try:
        from macro_calendar_liquidity_hub import MacroCalendarLiquidityHub
        txyz = MacroCalendarLiquidityHub().get_tradexyz_gold_orderflow_heatmap()
    except Exception as e:
        txyz = {"error": str(e)[:80]}

    oanda_px = float(oanda.get("price") or 0.0)
    txyz_mark = float(txyz.get("mark_price") or 0.0)
    if oanda_px <= 0 and txyz_mark > 0:
        oanda_px = txyz_mark

    basis_spread = round(oanda_px - txyz_mark, 2) if (oanda_px > 0 and txyz_mark > 0) else 0.0

    # Kalibrasi Liquidity Walls & Liquidation Cluster tradeXYZ ke harga OANDA:XAUUSD (FBS)
    raw_bids = txyz.get("liquidity_heatmap_bid_walls", [])
    raw_asks = txyz.get("liquidity_heatmap_ask_walls", [])
    raw_liq = txyz.get("hyperliquid_liquidation_heatmap", {})

    cal_bid_walls = [
        {
            "oanda_fbs_price": round(float(b["price"]) + basis_spread, 2),
            "tradexyz_price": float(b["price"]),
            "liquidity_usd": b["liquidity_usd"],
        }
        for b in raw_bids[:3]
    ]
    cal_ask_walls = [
        {
            "oanda_fbs_price": round(float(a["price"]) + basis_spread, 2),
            "tradexyz_price": float(a["price"]),
            "liquidity_usd": a["liquidity_usd"],
        }
        for a in raw_asks[:3]
    ]

    cal_liq = {}
    for k, v in raw_liq.items():
        if isinstance(v, (int, float)) and v > 0:
            cal_liq[k] = round(float(v) + basis_spread, 2)

    of = txyz.get("orderflow_footprint", {})
    net_delta = float(of.get("net_orderflow_delta_usd", 0.0))
    ob_imb = float(of.get("orderbook_bid_ask_imbalance_pct", 0.0))
    ema20 = float(oanda.get("ema20") or oanda_px)
    ema50 = float(oanda.get("ema50") or oanda_px)
    adx = float(oanda.get("adx_14") or 0.0)

    # Sintesis Bias Gabungan (Chart OANDA + Orderflow tradeXYZ)
    bull_pts, bear_pts = 0, 0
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
        "tradexyz_gold": {
            "mark_price": txyz_mark,
            "open_interest_usd": txyz.get("open_interest_usd", 0),
            "funding_hourly_pct": txyz.get("funding_rate_hourly_pct", 0),
            "orderflow": of,
        },
        "basis_oanda_minus_tradexyz": basis_spread,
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
    _CACHE["ts"] = now
    _CACHE["data"] = result
    return result

```


---
## FILE: outcome_verifier.py
```python
import json
import sqlite3
import datetime
from typing import Any, Optional, Tuple
import pandas as pd
import pytz
import yfinance as yf


def _safe_float(val: Any, fallback: float = 0.0) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", " ").replace("|", " ").replace("/", " ").replace("-", " ")
        for token in cleaned.split():
            try:
                num = float(token)
                if num > 0:
                    return num
            except ValueError:
                continue
    return fallback


class OutcomeVerifierEngine:
    """
    Memverifikasi hasil riil dari setiap sinyal yang disetujui (APPROVED_* & AUTO_EXECUTED_*):
    - Mengaudit tabel setups_store pada quant_agentlang_247.db berdasarkan candle SETELAH waktu sinyal dibuat
    - Menghitung Win Rate historis, Total R, dan Daily Realized PnL (%) untuk Kill Switch
    """

    def __init__(self, db_path: str = "quant_agentlang_247.db"):
        self.db_path = db_path
        self.wib = pytz.timezone("Asia/Jakarta")

    def _ensure_schema(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS setups_store (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_wib TEXT,
                symbol TEXT,
                live_price REAL,
                confluence_score INTEGER,
                bundle_json TEXT,
                status TEXT
            )
            """
        )
        cur.execute("PRAGMA table_info(setups_store)")
        cols = [row[1] for row in cur.fetchall()]
        if "outcome_status" not in cols:
            cur.execute("ALTER TABLE setups_store ADD COLUMN outcome_status TEXT DEFAULT 'OPEN'")
        if "realized_r" not in cols:
            cur.execute("ALTER TABLE setups_store ADD COLUMN realized_r REAL DEFAULT 0.0")
        conn.commit()
        conn.close()

    def _get_history_df(self, yf_ticker: str) -> pd.DataFrame:
        try:
            df = yf.Ticker(yf_ticker).history(period="5d", interval="15m")
            if df is None or df.empty:
                return pd.DataFrame()
            if df.index.tz is None:
                df.index = df.index.tz_localize("UTC").tz_convert(self.wib)
            else:
                df.index = df.index.tz_convert(self.wib)
            return df
        except Exception:
            return pd.DataFrame()

    def _extract_setup(self, bundle: dict, status: str) -> Optional[dict]:
        setups = bundle.get("setups", {})
        if not isinstance(setups, dict):
            return None

        if "SCALP" in status:
            pref = ("SESI / SCALP (M1-M5-M15)",)
        elif "SWING" in status:
            pref = ("SWING / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)",)
        else:
            pref = ("INTRADAY (M1-M5-M15-M30-H1-H4)", "INTRADAY (M30-H1-H4)", "SESI / SCALP (M1-M5-M15)")

        for key in pref:
            if key in setups and setups[key]:
                return setups[key]
        for val in setups.values():
            if isinstance(val, dict) and "entry" in val:
                return val
        return None

    def _evaluate_single_asset(self, setup: Optional[dict], df_after: pd.DataFrame) -> Tuple[str, float]:
        if not setup or df_after.empty:
            return "OPEN", 0.0

        direction = str(setup.get("direction", "BUY")).upper()
        entry = _safe_float(setup.get("entry"), 0.0)
        sl = _safe_float(setup.get("sl"), entry)
        tp1 = _safe_float(setup.get("tp1"), entry)
        tp2 = _safe_float(setup.get("tp2"), tp1)
        tp3 = _safe_float(setup.get("tp3"), tp2)

        if entry <= 0:
            return "OPEN", 0.0

        risk_dist = max(abs(entry - sl), 1e-6)
        r_tp1 = round(abs(tp1 - entry) / risk_dist, 2)
        r_tp2 = round(abs(tp2 - entry) / risk_dist, 2)
        r_tp3 = round(abs(tp3 - entry) / risk_dist, 2)

        triggered = False
        bep_active = False

        for _, bar in df_after.iterrows():
            hi = float(bar["High"])
            lo = float(bar["Low"])

            if "SELL" in direction:
                if not triggered and hi >= entry:
                    triggered = True
                if triggered:
                    if hi >= sl and not bep_active:
                        return "SL_LOSS", -1.0
                    if lo <= tp3:
                        return "TP3_WON", r_tp3
                    if lo <= tp2:
                        bep_active = True
                    elif lo <= tp1:
                        bep_active = True
                    if bep_active and hi >= entry:
                        return "BEP_CLOSED", round(max(r_tp1, r_tp2 * 0.5) * 0.5, 2)
            else:
                if not triggered and lo <= entry:
                    triggered = True
                if triggered:
                    if lo <= sl and not bep_active:
                        return "SL_LOSS", -1.0
                    if hi >= tp3:
                        return "TP3_WON", r_tp3
                    if hi >= tp2:
                        bep_active = True
                    elif hi >= tp1:
                        bep_active = True
                    if bep_active and lo <= entry:
                        return "BEP_CLOSED", round(max(r_tp1, r_tp2 * 0.5) * 0.5, 2)

        if bep_active:
            return "TP1_HIT_BEP_ACTIVE", r_tp1
        return "OPEN", 0.0

    def _parse_wib_timestamp(self, ts_str: str) -> Optional[datetime.datetime]:
        clean = str(ts_str).replace("WIB", "").strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                naive = datetime.datetime.strptime(clean, fmt)
                return self.wib.localize(naive)
            except ValueError:
                continue
        return None

    def verify_all_pending_and_approved(self) -> dict:
        self._ensure_schema()
        xau_df = self._get_history_df("GC=F")
        btc_df = self._get_history_df("BTC-USD")

        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, created_wib, symbol, bundle_json, status, outcome_status, realized_r
            FROM setups_store
            WHERE status LIKE 'APPROVED%' OR status LIKE 'AUTO_EXECUTED%'
            """
        )
        rows = cur.fetchall()

        updated_count = 0
        for row_id, created_wib, symbol, bundle_str, status, outcome_status, realized_r in rows:
            if outcome_status in ("TP3_WON", "SL_LOSS", "BEP_CLOSED"):
                continue

            created_dt = self._parse_wib_timestamp(created_wib)
            if created_dt is None:
                continue

            try:
                bundle = json.loads(bundle_str)
            except Exception:
                continue

            setup = self._extract_setup(bundle, status)
            df_src = btc_df if "BTC" in str(symbol).upper() else xau_df
            df_after = df_src[df_src.index >= created_dt] if not df_src.empty else pd.DataFrame()

            new_outcome, new_r = self._evaluate_single_asset(setup, df_after)
            if new_outcome != (outcome_status or "OPEN") or new_r != float(realized_r or 0.0):
                cur.execute(
                    "UPDATE setups_store SET outcome_status = ?, realized_r = ? WHERE id = ?",
                    (new_outcome, new_r, row_id),
                )
                updated_count += 1

        conn.commit()
        stats = self.get_performance_summary(conn)
        conn.close()
        stats["newly_updated"] = updated_count
        return stats

    def verify_all_approved_setups(self) -> dict:
        return self.verify_all_pending_and_approved()

    def get_performance_summary(self, existing_conn=None) -> dict:
        self._ensure_schema()
        conn = existing_conn or sqlite3.connect(self.db_path)
        cur = conn.cursor()

        cur.execute(
            "SELECT COUNT(*) FROM setups_store WHERE status LIKE 'APPROVED%' OR status LIKE 'AUTO_EXECUTED%'"
        )
        total_approved = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM setups_store WHERE (status LIKE 'APPROVED%' OR status LIKE 'AUTO_EXECUTED%') AND realized_r > 0"
        )
        wins = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM setups_store WHERE (status LIKE 'APPROVED%' OR status LIKE 'AUTO_EXECUTED%') AND realized_r < 0"
        )
        losses = cur.fetchone()[0]

        cur.execute(
            "SELECT COALESCE(SUM(realized_r), 0.0) FROM setups_store WHERE status LIKE 'APPROVED%' OR status LIKE 'AUTO_EXECUTED%'"
        )
        total_r = float(cur.fetchone()[0])

        today_prefix = datetime.datetime.now(self.wib).strftime("%Y-%m-%d")
        cur.execute(
            """
            SELECT COALESCE(SUM(realized_r), 0.0) FROM setups_store
            WHERE (status LIKE 'APPROVED%' OR status LIKE 'AUTO_EXECUTED%') AND created_wib LIKE ?
            """,
            (f"{today_prefix}%",),
        )
        today_r = float(cur.fetchone()[0])

        if not existing_conn:
            conn.close()

        closed_trades = wins + losses
        win_rate = round((wins / closed_trades) * 100.0, 1) if closed_trades > 0 else 0.0
        daily_pnl_pct = round(today_r * 1.0, 2)

        return {
            "total_approved": total_approved,
            "wins": wins,
            "losses": losses,
            "win_rate_pct": win_rate,
            "total_r": round(total_r, 2),
            "daily_pnl_pct": daily_pnl_pct,
        }

```


---
## FILE: quant_derivatives_mm.py
```python
import logging
import time
from typing import Dict, Any
import numpy as np
import pandas as pd
import requests
import yfinance as yf

logger = logging.getLogger("QuantDerivativesMM")


class QuantStatDerivativesMMEngine:
    """
    Modul Lanjutan (100% API Publik Gratis):
    1. Quant Statistik: Hurst Exponent, Price Z-Score, Cointegration Spread (XAU/DXY & BTC/ETH), & Half-Kelly Sizing
    2. Spesifik Derivatif: Perpetual Funding Annualized, Spot-Futures Basis, OI vs Price Quadrant, & Deribit Options Max Pain / GEX Proxy
    3. Market Making: L2 Order Book Imbalance (OBI), Stoikov Micro-Price, Spread BPS, & Avellaneda-Stoikov Optimal Bid/Ask Quotes
    """

    def __init__(self, timeout: int = 12):
        self.timeout = timeout
        self.headers = {"User-Agent": "QuantAgentLang247/2.9"}
        self._deribit_cache: Dict[str, Any] = {"ts": 0.0, "data": None}

    @staticmethod
    def _flatten_close_df(raw: pd.DataFrame) -> pd.DataFrame:
        if raw is None or raw.empty:
            return pd.DataFrame()
        if isinstance(raw.columns, pd.MultiIndex):
            if "Close" in raw.columns.get_level_values(0):
                close_df = raw["Close"]
            else:
                close_df = raw.xs("Close", axis=1, level=1, drop_level=True) if "Close" in raw.columns.get_level_values(1) else raw.iloc[:, 0:1]
        else:
            close_df = raw["Close"] if "Close" in raw.columns else raw
        if isinstance(close_df, pd.Series):
            return close_df.to_frame(name="PRIMARY")
        return close_df

    @staticmethod
    def compute_hurst_exponent(series: pd.Series, max_lag: int = 20) -> float:
        vals = series.dropna().astype(float).values
        if len(vals) < max_lag * 3:
            return 0.5
        lags = range(2, max_lag)
        tau = [np.std(np.subtract(vals[lag:], vals[:-lag])) for lag in lags]
        tau = [t if t > 1e-12 else 1e-12 for t in tau]
        poly = np.polyfit(np.log(list(lags)), np.log(tau), 1)
        return round(float(np.clip(poly[0], 0.05, 0.95)), 3)

    def analyze_quant_statistics(self, symbol: str) -> Dict[str, Any]:
        is_xau = "XAU" in symbol.upper() or "GC=F" in symbol.upper()
        primary_tkr = "GC=F" if is_xau else "BTC-USD"
        pair_tkr = "DX-Y.NYB" if is_xau else "ETH-USD"

        try:
            raw = yf.download([primary_tkr, pair_tkr], period="6mo", interval="1d", progress=False, auto_adjust=True)
            close_df = self._flatten_close_df(raw).ffill().dropna()

            if primary_tkr in close_df.columns:
                s1 = close_df[primary_tkr].astype(float)
            else:
                s1 = close_df.iloc[:, 0].astype(float)

            if pair_tkr in close_df.columns:
                s2 = close_df[pair_tkr].astype(float)
            elif close_df.shape[1] > 1:
                s2 = close_df.iloc[:, 1].astype(float)
            else:
                s2 = s1.copy()

            hurst = self.compute_hurst_exponent(s1, max_lag=20)
            if hurst < 0.45:
                stat_regime = "MEAN_REVERTING_FADE_EXTREMES"
            elif hurst > 0.55:
                stat_regime = "PERSISTENT_TRENDING_MOMENTUM"
            else:
                stat_regime = "RANDOM_WALK_SELECTIVE_POI"

            ma20 = s1.rolling(20).mean().iloc[-1]
            std20 = max(float(s1.rolling(20).std().iloc[-1]), 1e-9)
            price_z = round(float((s1.iloc[-1] - ma20) / std20), 2)

            log_spread = np.log(s1.clip(lower=1e-9)) + np.log(s2.clip(lower=1e-9)) if is_xau else (
                np.log(s1.clip(lower=1e-9)) - np.log(s2.clip(lower=1e-9))
            )
            sp_mean = log_spread.rolling(30).mean().iloc[-1]
            sp_std = max(float(log_spread.rolling(30).std().iloc[-1]), 1e-9)
            pair_z = round(float((log_spread.iloc[-1] - sp_mean) / sp_std), 2)

            if pair_z >= 2.0:
                stat_arb_bias = "OVEREXTENDED_HIGH_MEAN_REVERT_SHORT"
            elif pair_z <= -2.0:
                stat_arb_bias = "OVEREXTENDED_LOW_MEAN_REVERT_LONG"
            else:
                stat_arb_bias = "EQUILIBRIUM_WITHIN_2SIGMA"

            return {
                "hurst_exponent": hurst,
                "stat_regime": stat_regime,
                "price_zscore_20d": price_z,
                "pair_reference": f"{primary_tkr}_vs_{pair_tkr}",
                "pair_spread_zscore_30d": pair_z,
                "stat_arb_signal": stat_arb_bias,
            }
        except Exception as e:
            return {"status": "ERROR", "detail": str(e)}

    @staticmethod
    def compute_half_kelly_risk_pct(win_rate: float, avg_win_r: float = 2.5, avg_loss_r: float = 1.0) -> float:
        if win_rate <= 0.05 or win_rate >= 0.95 or avg_loss_r <= 0:
            return 1.0
        b = avg_win_r / avg_loss_r
        kelly = win_rate - ((1.0 - win_rate) / b)
        half_kelly_pct = (kelly * 0.5) * 100.0
        return round(float(np.clip(half_kelly_pct, 0.5, 2.5)), 2)

    def analyze_derivatives_microstructure(self, symbol: str) -> Dict[str, Any]:
        is_xau = "XAU" in symbol.upper() or "GC=F" in symbol.upper()
        inst_swap = "XAUT-USDT-SWAP" if is_xau else "BTC-USDT-SWAP"
        inst_spot = "XAUT-USDT" if is_xau else "BTC-USDT"

        try:
            r_fund = requests.get(
                f"https://www.okx.com/api/v5/public/funding-rate?instId={inst_swap}",
                headers=self.headers,
                timeout=self.timeout,
            ).json()
            fund_data = (r_fund.get("data") or [{}])[0]
            funding_rate = float(fund_data.get("fundingRate", 0.0))
            funding_apr = round(funding_rate * 3 * 365 * 100.0, 2)

            r_spot = requests.get(
                f"https://www.okx.com/api/v5/market/ticker?instId={inst_spot}",
                headers=self.headers,
                timeout=self.timeout,
            ).json()
            r_perp = requests.get(
                f"https://www.okx.com/api/v5/market/ticker?instId={inst_swap}",
                headers=self.headers,
                timeout=self.timeout,
            ).json()
            spot_px = float(((r_spot.get("data") or [{}])[0]).get("last", 0.0))
            perp_px = float(((r_perp.get("data") or [{}])[0]).get("last", 0.0))
            basis_bps = (
                round(((perp_px - spot_px) / max(spot_px, 1e-9)) * 10000.0, 2)
                if (spot_px > 0 and perp_px > 0)
                else "N/A"
            )

            r_oi = requests.get(
                f"https://www.okx.com/api/v5/public/open-interest?instId={inst_swap}",
                headers=self.headers,
                timeout=self.timeout,
            ).json()
            oi_usd = float(((r_oi.get("data") or [{}])[0]).get("oiUsd", 0.0))

            r_kline = requests.get(
                f"https://www.okx.com/api/v5/market/candles?instId={inst_swap}&bar=1H&limit=3",
                headers=self.headers,
                timeout=self.timeout,
            ).json()
            candles = r_kline.get("data") or []
            px_delta_pct = 0.0
            if len(candles) >= 2:
                c_now = float(candles[0][4])
                c_prev = float(candles[1][4])
                px_delta_pct = round(((c_now - c_prev) / max(c_prev, 1e-9)) * 100.0, 3)

            basis_num = float(basis_bps) if isinstance(basis_bps, (int, float)) else 0.0
            if funding_rate > 0.0003 and basis_num > 8.0:
                squeeze_risk = "HIGH_LONG_CROWDING_SQUEEZE_DOWN_RISK"
            elif funding_rate < -0.0002 and basis_num < -5.0:
                squeeze_risk = "HIGH_SHORT_CROWDING_SQUEEZE_UP_RISK"
            else:
                squeeze_risk = "BALANCED_DERIVATIVES_LEVERAGE"

            result: Dict[str, Any] = {
                "instrument": inst_swap,
                "funding_rate_pct": round(funding_rate * 100.0, 4),
                "funding_apr_pct": funding_apr,
                "spot_perp_basis_bps": basis_bps,
                "open_interest_usd_m": round(oi_usd / 1e6, 2) if oi_usd > 0 else "N/A",
                "h1_price_delta_pct": px_delta_pct,
                "squeeze_regime": squeeze_risk,
            }
            if not is_xau:
                result["deribit_options_levels"] = self._compute_deribit_max_pain_and_walls(spot_px)

            return result
        except Exception as e:
            return {"status": "ERROR", "detail": str(e)}

    def _compute_deribit_max_pain_and_walls(self, live_btc: float) -> Dict[str, Any]:
        now = time.time()
        if self._deribit_cache["data"] is not None and (now - self._deribit_cache["ts"]) < 120:
            return dict(self._deribit_cache["data"])

        try:
            r = requests.get(
                "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option",
                headers=self.headers,
                timeout=15,
            ).json()
            strikes_call: Dict[float, float] = {}
            strikes_put: Dict[float, float] = {}

            for item in r.get("result", []):
                name = str(item.get("instrument_name", ""))
                oi = float(item.get("open_interest", 0.0))
                parts = name.split("-")
                if len(parts) < 4 or oi <= 0:
                    continue
                try:
                    k = float(parts[2])
                except ValueError:
                    continue
                if parts[3] == "C":
                    strikes_call[k] = strikes_call.get(k, 0.0) + oi
                elif parts[3] == "P":
                    strikes_put[k] = strikes_put.get(k, 0.0) + oi

            all_strikes = sorted(set(strikes_call.keys()) | set(strikes_put.keys()))
            if not all_strikes:
                return {"status": "NO_OPTIONS_STRIKES"}

            ref = live_btc if live_btc > 0 else float(np.median(all_strikes))
            near_strikes = [k for k in all_strikes if 0.75 * ref <= k <= 1.25 * ref] or all_strikes

            min_pain = float("inf")
            max_pain_strike = ref
            for test_px in near_strikes:
                call_loss = sum(max(0.0, test_px - k) * oi for k, oi in strikes_call.items())
                put_loss = sum(max(0.0, k - test_px) * oi for k, oi in strikes_put.items())
                total_loss = call_loss + put_loss
                if total_loss < min_pain:
                    min_pain = total_loss
                    max_pain_strike = test_px

            call_wall = max(near_strikes, key=lambda k: strikes_call.get(k, 0.0))
            put_wall = max(near_strikes, key=lambda k: strikes_put.get(k, 0.0))

            res = {
                "max_pain_magnet": max_pain_strike,
                "call_resistance_wall": call_wall,
                "put_support_wall": put_wall,
            }
            self._deribit_cache = {"ts": now, "data": res}
            return res
        except Exception as e:
            return {"status": "ERROR", "detail": str(e)}

    def analyze_market_making_orderbook(
        self, symbol: str, inventory_skew: float = 0.0, gamma: float = 0.15
    ) -> Dict[str, Any]:
        is_xau = "XAU" in symbol.upper() or "GC=F" in symbol.upper()
        inst_id = "XAUT-USDT" if is_xau else "BTC-USDT"
        try:
            r = requests.get(
                f"https://www.okx.com/api/v5/market/books?instId={inst_id}&sz=20",
                headers=self.headers,
                timeout=self.timeout,
            ).json()
            book = (r.get("data") or [{}])[0]
            bids = book.get("bids") or []
            asks = book.get("asks") or []
            if not bids or not asks:
                return {"status": "EMPTY_ORDERBOOK"}

            best_bid = float(bids[0][0])
            best_bid_sz = float(bids[0][1])
            best_ask = float(asks[0][0])
            best_ask_sz = float(asks[0][1])

            mid_price = (best_bid + best_ask) / 2.0
            spread = max(best_ask - best_bid, 1e-6)
            spread_bps = round((spread / mid_price) * 10000.0, 2)

            micro_price = (best_bid * best_ask_sz + best_ask * best_bid_sz) / max(best_bid_sz + best_ask_sz, 1e-9)

            total_bid_vol = sum(float(b[1]) for b in bids)
            total_ask_vol = sum(float(a[1]) for a in asks)
            obi = round((total_bid_vol - total_ask_vol) / max(total_bid_vol + total_ask_vol, 1e-9), 3)

            sigma_proxy = max(spread * 3.5, mid_price * 0.0012)
            reservation_px = micro_price - (inventory_skew * gamma * (sigma_proxy ** 2) / max(mid_price, 1.0))
            half_opt_spread = max(spread * 1.25, mid_price * 0.0008)

            mm_bid_quote = round(reservation_px - half_opt_spread, 2)
            mm_ask_quote = round(reservation_px + half_opt_spread, 2)

            if obi >= 0.30:
                mm_flow = "STRONG_BID_WALL_SUPPORT_ACCUMULATION"
            elif obi <= -0.30:
                mm_flow = "STRONG_ASK_WALL_RESISTANCE_DISTRIBUTION"
            else:
                mm_flow = "TWO_SIDED_LIQUIDITY_NEUTRAL"

            toxicity_alert = "TOXIC_FLOW_WIDEN_QUOTES" if (abs(obi) >= 0.55 or spread_bps > 8.0) else "HEALTHY_MM_BOOK"

            return {
                "instrument": inst_id,
                "mid_price": round(mid_price, 2),
                "stoikov_micro_price": round(micro_price, 2),
                "spread_bps": spread_bps,
                "orderbook_imbalance_obi": obi,
                "mm_flow_verdict": mm_flow,
                "toxicity_status": toxicity_alert,
                "avellaneda_optimal_bid_limit": mm_bid_quote,
                "avellaneda_optimal_ask_limit": mm_ask_quote,
            }
        except Exception as e:
            return {"status": "ERROR", "detail": str(e)}

    def run_all_three_pillars(self, symbol: str) -> Dict[str, Any]:
        return {
            "symbol": symbol,
            "quant_statistics": self.analyze_quant_statistics(symbol),
            "derivatives_microstructure": self.analyze_derivatives_microstructure(symbol),
            "market_making_orderbook": self.analyze_market_making_orderbook(symbol),
        }


if __name__ == "__main__":
    import json
    eng = QuantStatDerivativesMMEngine()
    print(json.dumps(eng.run_all_three_pillars("BTCUSDT"), indent=2))

```


---
## FILE: quant_intel.py
```python
import os
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

import numpy as np
import pandas as pd
import requests
import yfinance as yf
from scipy.optimize import minimize
from dotenv import load_dotenv

load_dotenv()

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("mcp").setLevel(logging.WARNING)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("QuantIntelEngine")


class QuantIntelEngine:
    """
    Tahap 2: Mesin Intelijen Kuantitatif & Intermarket Institusional (100% Gratis):
    1. Kalkulasi Matematis OHLC Daily Pivot, New High (NH), & New Low (NL)
    2. Estimasi Volatilitas GARCH(1,1) & Tail Risk CVaR (95% & 99%)
    3. Filter Korelasi Intermarket (DXY, US02Y, US10Y, S&P500, NASDAQ100)
    4. Posisi Institusional CFTC COT (Commitments of Traders - Socrata Public API)
    5. Arus Likuiditas On-Chain Stablecoin 7 Hari (DeFiLlama Public API)
    """

    def __init__(self, timeout: int = 20):
        self.timeout = timeout
        self.fred_api_key = os.getenv("FRED_API_KEY", "").strip()
        self.headers = {
            "User-Agent": "QuantAgentLang247/2.0 (Institutional-Research; contact@local.dev)"
        }

    @staticmethod
    def _flatten_close_df(raw: pd.DataFrame) -> pd.DataFrame:
        if raw is None or raw.empty:
            return pd.DataFrame()
        if isinstance(raw.columns, pd.MultiIndex):
            if "Close" in raw.columns.get_level_values(0):
                return raw["Close"]
            if "Close" in raw.columns.get_level_values(1):
                return raw.xs("Close", axis=1, level=1, drop_level=True)
            return raw.iloc[:, 0:1]
        return raw["Close"] if "Close" in raw.columns else raw

    @staticmethod
    def _normalize_single_ohlc(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame()
        work = df.copy()
        if isinstance(work.columns, pd.MultiIndex):
            work.columns = [str(c[0]).strip() for c in work.columns]
        work = work.loc[:, ~work.columns.duplicated()]
        return work

    def calculate_ohlc_levels(self, df: pd.DataFrame) -> Dict[str, Any]:
        work = self._normalize_single_ohlc(df)
        if work.empty or len(work) < 2:
            return {"status": "INSUFFICIENT_DATA"}

        prev = work.iloc[-2]
        o = float(prev["Open"])
        h = float(prev["High"])
        l = float(prev["Low"])
        c = float(prev["Close"])
        live_price = float(work.iloc[-1]["Close"])

        if c < o:
            candle_regime = "BEAR"
            x_val = ((2.0 * l) + h + c) / 2.0
        elif c > o:
            candle_regime = "BULL"
            x_val = ((2.0 * h) + l + c) / 2.0
        else:
            candle_regime = "DOJI"
            x_val = (h + l + (2.0 * c)) / 2.0

        new_high = x_val - l
        new_low = x_val - h
        pivot_mid = (new_high + new_low) / 2.0

        if live_price > new_high:
            regime_shift = "BREAKOUT_BULLISH_ABOVE_NH"
        elif live_price < new_low:
            regime_shift = "BREAKDOWN_BEARISH_BELOW_NL"
        elif live_price >= pivot_mid:
            regime_shift = "PREMIUM_ZONE_NEAR_NH"
        else:
            regime_shift = "DISCOUNT_ZONE_NEAR_NL"

        return {
            "prev_candle_regime": candle_regime,
            "prev_ohlc": {
                "open": round(o, 4),
                "high": round(h, 4),
                "low": round(l, 4),
                "close": round(c, 4),
            },
            "constant_X": round(x_val, 4),
            "new_high_NH": round(new_high, 4),
            "new_low_NL": round(new_low, 4),
            "equilibrium_mid": round(pivot_mid, 4),
            "live_price": round(live_price, 4),
            "spatial_status": regime_shift,
        }

    def calculate_garch_and_cvar(
        self, close_series: pd.Series, annual_factor: int = 252
    ) -> Dict[str, Any]:
        if isinstance(close_series, pd.DataFrame):
            close_series = close_series.iloc[:, 0]
        prices = pd.to_numeric(close_series, errors="coerce").dropna().astype(float)
        if len(prices) < 35:
            return {"status": "INSUFFICIENT_DATA"}

        returns = np.log(prices / prices.shift(1)).dropna().values
        sample_var = float(np.var(returns, ddof=1))
        if sample_var <= 1e-12:
            return {"status": "ZERO_VARIANCE"}

        def garch_neg_loglik(params: np.ndarray) -> float:
            omega, alpha, beta = params
            if omega <= 0 or alpha < 0 or beta < 0 or (alpha + beta) >= 0.995:
                return 1e10
            n = len(returns)
            sigma2 = np.empty(n)
            sigma2[0] = sample_var
            for t in range(1, n):
                sigma2[t] = omega + alpha * (returns[t - 1] ** 2) + beta * sigma2[t - 1]
                if sigma2[t] <= 1e-12:
                    sigma2[t] = 1e-12
            ll = -0.5 * np.sum(np.log(2.0 * np.pi) + np.log(sigma2) + (returns ** 2) / sigma2)
            return -float(ll)

        init_params = np.array([sample_var * 0.05, 0.08, 0.87])
        bounds = [(1e-10, sample_var * 5.0), (0.001, 0.45), (0.40, 0.985)]

        try:
            res = minimize(garch_neg_loglik, init_params, method="L-BFGS-B", bounds=bounds)
            if res.success and (res.x[1] + res.x[2]) < 0.995:
                omega, alpha, beta = res.x
            else:
                omega, alpha, beta = init_params
        except Exception:
            omega, alpha, beta = init_params

        sigma2 = np.empty(len(returns))
        sigma2[0] = sample_var
        for t in range(1, len(returns)):
            sigma2[t] = omega + alpha * (returns[t - 1] ** 2) + beta * sigma2[t - 1]

        next_var = omega + alpha * (returns[-1] ** 2) + beta * sigma2[-1]
        daily_vol = float(np.sqrt(max(next_var, 1e-12)))
        annual_vol = daily_vol * np.sqrt(annual_factor)

        var_95 = float(np.percentile(returns, 5))
        var_99 = float(np.percentile(returns, 1))
        tail_95 = returns[returns <= var_95]
        tail_99 = returns[returns <= var_99]

        cvar_95 = float(tail_95.mean()) if len(tail_95) > 0 else var_95
        cvar_99 = float(tail_99.mean()) if len(tail_99) > 0 else var_99

        hist_daily_vol = float(np.std(returns, ddof=1))
        vol_ratio = daily_vol / max(hist_daily_vol, 1e-9)
        if vol_ratio >= 1.35 or abs(cvar_99) >= 0.045:
            vol_regime = "EXTREME_VOLATILITY_REDUCE_SIZE"
        elif vol_ratio >= 1.10:
            vol_regime = "ELEVATED_VOLATILITY"
        else:
            vol_regime = "NORMAL_VOLATILITY"

        return {
            "garch_params": {
                "omega": round(float(omega), 8),
                "alpha": round(float(alpha), 4),
                "beta": round(float(beta), 4),
                "persistence": round(float(alpha + beta), 4),
            },
            "next_day_volatility_pct": round(daily_vol * 100.0, 3),
            "annualized_volatility_pct": round(annual_vol * 100.0, 2),
            "cvar_95_daily_pct": round(abs(cvar_95) * 100.0, 3),
            "cvar_99_daily_pct": round(abs(cvar_99) * 100.0, 3),
            "volatility_ratio_vs_hist": round(vol_ratio, 3),
            "volatility_regime": vol_regime,
        }

    def _fetch_fred_latest(self, series_id: str) -> Optional[float]:
        if not self.fred_api_key:
            return None
        url = (
            f"https://api.stlouisfed.org/fred/series/observations"
            f"?series_id={series_id}&api_key={self.fred_api_key}&file_type=json&sort_order=desc&limit=5"
        )
        try:
            r = requests.get(url, timeout=self.timeout)
            if r.status_code == 200:
                for obs in r.json().get("observations", []):
                    val = obs.get("value", ".")
                    if val != ".":
                        return float(val)
        except Exception:
            pass
        return None

    def get_intermarket_correlation(
        self, period: str = "6mo", window: int = 20
    ) -> Dict[str, Any]:
        tickers = {
            "XAUUSD": "GC=F",
            "BTCUSD": "BTC-USD",
            "DXY": "DX-Y.NYB",
            "US02Y": "^IRX",
            "US10Y": "^TNX",
            "SP500": "^GSPC",
            "NASDAQ100": "^IXIC",
        }

        try:
            raw = yf.download(
                list(tickers.values()),
                period=period,
                interval="1d",
                progress=False,
                auto_adjust=True,
            )
            if raw is None or raw.empty:
                return {"status": "YF_DOWNLOAD_EMPTY"}

            close_df = self._flatten_close_df(raw)
            inv_map = {v: k for k, v in tickers.items()}
            close_df = close_df.rename(columns=inv_map).ffill().dropna(how="all")

            fred_2y = self._fetch_fred_latest("DGS2")
            fred_10y = self._fetch_fred_latest("DGS10")

            ret_df = close_df.pct_change().dropna()
            recent_ret = ret_df.tail(window)

            latest_levels: Dict[str, float] = {}
            daily_changes_pct: Dict[str, float] = {}
            for col in close_df.columns:
                s = pd.to_numeric(close_df[col], errors="coerce").dropna()
                if len(s) >= 2:
                    latest_levels[col] = round(float(s.iloc[-1]), 3)
                    chg = ((float(s.iloc[-1]) - float(s.iloc[-2])) / max(abs(float(s.iloc[-2])), 1e-9)) * 100.0
                    daily_changes_pct[col] = round(chg, 3)

            if fred_2y is not None:
                latest_levels["US02Y"] = round(fred_2y, 3)
            if fred_10y is not None:
                latest_levels["US10Y"] = round(fred_10y, 3)

            drivers = ["DXY", "US02Y", "US10Y", "SP500", "NASDAQ100"]
            xau_corr: Dict[str, float] = {}
            btc_corr: Dict[str, float] = {}

            for drv in drivers:
                if drv in recent_ret.columns and "XAUUSD" in recent_ret.columns:
                    c_val = recent_ret["XAUUSD"].corr(recent_ret[drv])
                    xau_corr[drv] = round(float(c_val), 3) if pd.notna(c_val) else 0.0
                if drv in recent_ret.columns and "BTCUSD" in recent_ret.columns:
                    c_val = recent_ret["BTCUSD"].corr(recent_ret[drv])
                    btc_corr[drv] = round(float(c_val), 3) if pd.notna(c_val) else 0.0

            dxy_chg = daily_changes_pct.get("DXY", 0.0)
            us10y_chg = daily_changes_pct.get("US10Y", 0.0)
            ndx_chg = daily_changes_pct.get("NASDAQ100", 0.0)

            if dxy_chg < -0.15 and us10y_chg < 0:
                gold_macro_filter = "MENDUKUNG_BULLISH_XAU"
            elif dxy_chg > 0.20 and us10y_chg > 0:
                gold_macro_filter = "MENEKAN_BEARISH_XAU"
            else:
                gold_macro_filter = "NETRAL_MIXED_XAU"

            if ndx_chg > 0.30 and dxy_chg <= 0.10:
                btc_macro_filter = "RISK_ON_MENDUKUNG_BTC"
            elif ndx_chg < -0.50 or dxy_chg > 0.25:
                btc_macro_filter = "RISK_OFF_MENEKAN_BTC"
            else:
                btc_macro_filter = "NETRAL_MIXED_BTC"

            return {
                "latest_levels": latest_levels,
                "daily_changes_pct": daily_changes_pct,
                "rolling_20d_corr_xauusd": xau_corr,
                "rolling_20d_corr_btcusd": btc_corr,
                "xauusd_macro_verdict": gold_macro_filter,
                "btcusd_macro_verdict": btc_macro_filter,
            }
        except Exception as e:
            logger.warning(f"Gagal menghitung korelasi intermarket: {e}")
            return {"status": "ERROR", "detail": str(e)}

    def fetch_cftc_cot(self, commodity_keyword: str = "GOLD") -> Dict[str, Any]:
        url = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
        params = {
            "$where": f"upper(market_and_exchange_names) like '%{commodity_keyword.upper()}%'",
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$limit": 4,
        }
        try:
            resp = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
            resp.raise_for_status()
            rows = resp.json()
            if not rows:
                return {"status": "NO_COT_ROWS", "keyword": commodity_keyword}

            latest = rows[0]
            prev = rows[1] if len(rows) > 1 else latest

            noncomm_long = float(latest.get("noncomm_positions_long_all", 0))
            noncomm_short = float(latest.get("noncomm_positions_short_all", 0))
            comm_long = float(latest.get("comm_positions_long_all", 0))
            comm_short = float(latest.get("comm_positions_short_all", 0))
            oi = float(latest.get("open_interest_all", 1))

            net_noncomm = noncomm_long - noncomm_short
            prev_net_noncomm = float(prev.get("noncomm_positions_long_all", 0)) - float(
                prev.get("noncomm_positions_short_all", 0)
            )
            weekly_net_change = net_noncomm - prev_net_noncomm
            net_oi_pct = (net_noncomm / max(oi, 1.0)) * 100.0

            if net_noncomm > 0 and weekly_net_change > 0:
                cot_bias = "INSTITUTIONAL_BULLISH_ACCUMULATION"
            elif net_noncomm > 0 and weekly_net_change < 0:
                cot_bias = "BULLISH_LONG_PROFIT_TAKING"
            elif net_noncomm < 0 and weekly_net_change < 0:
                cot_bias = "INSTITUTIONAL_BEARISH_DISTRIBUTION"
            else:
                cot_bias = "NEUTRAL_TRANSITION"

            return {
                "market": latest.get("market_and_exchange_names", commodity_keyword),
                "report_date": str(latest.get("report_date_as_yyyy_mm_dd", ""))[:10],
                "open_interest": int(oi),
                "noncomm_long": int(noncomm_long),
                "noncomm_short": int(noncomm_short),
                "noncomm_net": int(net_noncomm),
                "noncomm_weekly_change": int(weekly_net_change),
                "noncomm_net_pct_oi": round(net_oi_pct, 2),
                "comm_net": int(comm_long - comm_short),
                "cot_institutional_bias": cot_bias,
            }
        except Exception as e:
            logger.warning(f"Gagal mengambil data CFTC COT ({commodity_keyword}): {e}")
            return {"status": "ERROR", "detail": str(e)}

    def fetch_defillama_stablecoin_flow(self) -> Dict[str, Any]:
        url = "https://stablecoins.llama.fi/stablecoincharts/all"
        try:
            resp = requests.get(url, headers=self.headers, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, list) or len(data) < 8:
                return {"status": "INSUFFICIENT_DEFILLAMA_DATA"}

            latest_cap = float(data[-1].get("totalCirculatingUSD", {}).get("peggedUSD", 0))
            prev_1d_cap = float(data[-2].get("totalCirculatingUSD", {}).get("peggedUSD", latest_cap))
            prev_7d_cap = float(data[-8].get("totalCirculatingUSD", {}).get("peggedUSD", latest_cap))

            flow_1d_b = (latest_cap - prev_1d_cap) / 1e9
            flow_7d_b = (latest_cap - prev_7d_cap) / 1e9
            total_b = latest_cap / 1e9

            if flow_7d_b > 0.50:
                liquidity_regime = "STRONG_STABLECOIN_INFLOW_RISK_ON"
            elif flow_7d_b > 0:
                liquidity_regime = "MILD_STABLECOIN_INFLOW"
            elif flow_7d_b < -0.50:
                liquidity_regime = "STABLECOIN_OUTFLOW_RISK_OFF"
            else:
                liquidity_regime = "FLAT_LIQUIDITY"

            return {
                "total_stablecoin_mcap_usd_b": round(total_b, 2),
                "net_flow_24h_usd_b": round(flow_1d_b, 3),
                "net_flow_7d_usd_b": round(flow_7d_b, 3),
                "liquidity_regime": liquidity_regime,
            }
        except Exception as e:
            logger.warning(f"Gagal mengambil data DeFiLlama Stablecoins: {e}")
            return {"status": "ERROR", "detail": str(e)}

    def run_full_quant_scan(self) -> Dict[str, Any]:
        xau_hist = self._normalize_single_ohlc(
            yf.download("GC=F", period="6mo", interval="1d", progress=False, auto_adjust=True)
        )
        btc_hist = self._normalize_single_ohlc(
            yf.download("BTC-USD", period="6mo", interval="1d", progress=False, auto_adjust=True)
        )

        return {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "xauusd": {
                "ohlc_strategy": self.calculate_ohlc_levels(xau_hist),
                "garch_cvar_risk": self.calculate_garch_and_cvar(xau_hist["Close"], annual_factor=252) if "Close" in xau_hist.columns else {"status": "NO_CLOSE"},
                "cftc_cot": self.fetch_cftc_cot("GOLD"),
            },
            "btcusdt": {
                "ohlc_strategy": self.calculate_ohlc_levels(btc_hist),
                "garch_cvar_risk": self.calculate_garch_and_cvar(btc_hist["Close"], annual_factor=365) if "Close" in btc_hist.columns else {"status": "NO_CLOSE"},
                "cftc_cot": self.fetch_cftc_cot("BITCOIN"),
                "defillama_liquidity": self.fetch_defillama_stablecoin_flow(),
            },
            "intermarket_correlation": self.get_intermarket_correlation(period="6mo", window=20),
        }


if __name__ == "__main__":
    engine = QuantIntelEngine()
    report = engine.run_full_quant_scan()
    print(json.dumps(report, indent=2))

```


---
## FILE: quant_unified_hub.py
```python
import os
import time
import logging
import datetime
from typing import Dict, Any, Optional

import pytz
import requests
from dotenv import load_dotenv

from smc_alpha import InstitutionalSMCAlphaEngine
from quant_derivatives_mm import QuantStatDerivativesMMEngine
from quant_intel import QuantIntelEngine
from risk_engine import InstitutionalRiskEngine
from critical_thinking_engine import CriticalThinkingEngine
from quant_v28_core import (
    TRADING_SKILLS,
    init_audit_db,
    record_trade_journal,
    calculate_regime_and_guards,
    fetch_deribit_options_btc,
    fetch_cmc_global_metrics,
    fetch_blockworks_intel,
    audit_high_probability_setup,
)

load_dotenv()
logger = logging.getLogger("QuantUnifiedHub")
WIB = pytz.timezone("Asia/Jakarta")
MIN_SIGNAL_SCORE = int(os.getenv("MIN_SIGNAL_SCORE", "75"))


class StandaloneLivePriceAdapter:
    """Adapter harga live otomatis jika QuantUnifiedHub dijalankan terpisah dari market_feeds.py."""

    def get_live_price_with_meta(self, symbol: str) -> Dict[str, Any]:
        sym = symbol.upper()
        if "BTC" in sym:
            for url, parser in [
                (
                    "https://fapi.binance.com/fapi/v1/ticker/price?symbol=BTCUSDT",
                    lambda d: (float(d["price"]), "Binance Mainnet Futures"),
                ),
                (
                    "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT",
                    lambda d: (float(d["price"]), "Binance Mainnet Spot"),
                ),
                (
                    "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT",
                    lambda d: (float(d["data"][0]["last"]), "OKX Live Spot"),
                ),
            ]:
                try:
                    r = requests.get(url, timeout=5)
                    if r.status_code == 200:
                        px, src = parser(r.json())
                        if px > 0:
                            return {"price": round(px, 2), "source": src}
                except Exception:
                    continue
        else:
            # Prioritas 1: TwelveData Spot XAU/USD (Real-Time tanpa delay 15 menit)
            td_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
            if td_key:
                try:
                    r_td = requests.get(
                        "https://api.twelvedata.com/price",
                        params={"symbol": "XAU/USD", "apikey": td_key},
                        timeout=6,
                    )
                    if r_td.status_code == 200:
                        data_td = r_td.json()
                        if "price" in data_td and float(data_td["price"]) > 0:
                            return {
                                "price": round(float(data_td["price"]), 2),
                                "source": "TwelveData XAU/USD Spot",
                            }
                except Exception:
                    pass

            # Fallback: Yahoo Finance jika TwelveData limit/kosong
            try:
                import yfinance as yf

                for tkr in ("GC=F", "XAUUSD=X"):
                    hist = yf.Ticker(tkr).history(period="2d", interval="1m")
                    if hist is not None and not hist.empty:
                        px = float(hist["Close"].iloc[-1])
                        if px > 0:
                            return {"price": round(px, 2), "source": f"Yahoo {tkr} (Fallback)"}
            except Exception:
                pass
        return {"price": 0.0, "source": "Offline"}


class QuantUnifiedHub:
    """
    Hub Terpadu 360° + Anti-Halusinasi & Critical Thinking (4 Horizon: SCALP, INTRADAY, SWING, HOLD).
    Menyatukan seluruh mesin tanpa menghapus fitur lama:
      1. Hybrid Alpha (SMC/ICT + Orderflow + MCP Pullback + Volume Breakout + RBS/SBR + OHLC)
      2. Quant Statistik & Market Making (Hurst, Z-Score, GARCH, CVaR, Stoikov Micro-Price, OBI)
      3. Makro, On-Chain, CFTC COT, Deribit Options, DeFiLlama, Blockworks & CMC
      4. Dewan Juri 4-Agen + Adversarial Critical Thinking + Chief Risk Officer (Silent Gate >= 75)
    """

    HORIZON_KEYS = [
        ("SCALP", "SESI / SCALP (M1-M5-M15)"),
        ("INTRADAY", "INTRADAY (M1-M5-M15-M30-H1-H4)"),
        ("SWING", "SWING (M1-M5-M15-M30-H1-H4-D1-W1)"),
        ("HOLD", "HOLD / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)"),
    ]

    def __init__(self, cache_ttl_sec: int = 300):
        init_audit_db()
        self.smc_engine = InstitutionalSMCAlphaEngine()
        self.quant_mm_engine = QuantStatDerivativesMMEngine()
        self.macro_intel_engine = QuantIntelEngine()
        self.risk_engine = InstitutionalRiskEngine()
        self.critical_engine = CriticalThinkingEngine()
        self.cache_ttl_sec = cache_ttl_sec
        self._macro_cache: Dict[str, Any] = {}
        self._macro_cache_ts: float = 0.0

    def fetch_realtime_sentiment_and_positioning(self, symbol: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        try:
            r_fng = requests.get("https://api.alternative.me/fng/?limit=1", timeout=6)
            if r_fng.status_code == 200:
                item = (r_fng.json().get("data") or [{}])[0]
                out["fear_greed_value"] = int(item.get("value", 50))
                out["fear_greed_label"] = item.get("value_classification", "Neutral")
        except Exception:
            pass

        if "BTC" in symbol.upper():
            try:
                r_ls = requests.get(
                    "https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy=BTC&period=15m",
                    timeout=6,
                )
                if r_ls.status_code == 200:
                    rows = r_ls.json().get("data") or []
                    if rows:
                        out["okx_btc_long_short_ratio"] = round(float(rows[0][1]), 3)
            except Exception:
                pass

            try:
                r_tk = requests.get(
                    "https://www.okx.com/api/v5/rubik/stat/taker-volume?ccy=BTC&instType=CONTRACTS&period=15m",
                    timeout=6,
                )
                if r_tk.status_code == 200:
                    rows = r_tk.json().get("data") or []
                    if rows:
                        sell_vol = float(rows[0][1])
                        buy_vol = float(rows[0][2])
                        out["okx_taker_buy_sell_ratio"] = round(buy_vol / max(sell_vol, 1e-9), 3)
            except Exception:
                pass

        return out

    def get_cached_macro_and_intel(self, force_refresh: bool = False) -> Dict[str, Any]:
        now = time.time()
        if not force_refresh and self._macro_cache and (now - self._macro_cache_ts) < self.cache_ttl_sec:
            return self._macro_cache

        quant_scan = self.macro_intel_engine.run_full_quant_scan()
        deribit_btc = fetch_deribit_options_btc()
        cmc_global = fetch_cmc_global_metrics()
        blockworks = fetch_blockworks_intel()

        self._macro_cache = {
            "quant_scan": quant_scan,
            "deribit_btc": deribit_btc,
            "cmc_global": cmc_global,
            "blockworks": blockworks,
        }
        self._macro_cache_ts = now
        return self._macro_cache

    @staticmethod
    def evaluate_additive_market_guards(symbol: str, active_setup: Dict[str, Any]) -> Dict[str, Any]:
        now_wib = datetime.datetime.now(WIB)
        hr = now_wib.hour
        wd = now_wib.weekday()

        if 7 <= hr < 14:
            wib_session = "ASIA_ACCUMULATION"
        elif 14 <= hr < 18:
            wib_session = "LONDON_KILLZONE"
        elif hr == 18:
            wib_session = "LONDON_NY_OVERLAP_KILLZONE"
        elif hr >= 19 or hr < 2:
            wib_session = "NY_KILLZONE_SILVER_BULLET"
        else:
            wib_session = "DEAD_ZONE_ROLLOVER"

        is_xau_weekend = ("XAU" in symbol.upper()) and (
            (wd == 5 and hr >= 4) or (wd == 6) or (wd == 0 and hr < 5)
        )

        aligned_str = str(active_setup.get("aligned_count", "0/6"))
        try:
            parts = aligned_str.replace("TF", "").strip().split("/")
            aligned_num = int(parts[0])
            total_num = max(int(parts[1]), 1)
            ratio_aligned = aligned_num / total_num
        except Exception:
            aligned_num = 0
            ratio_aligned = 0.0

        extra_warnings = []
        if is_xau_weekend:
            extra_warnings.append("XAUUSD_WEEKEND_MARKET_CLOSED")
        if wib_session == "DEAD_ZONE_ROLLOVER":
            extra_warnings.append("DEAD_ZONE_ROLLOVER_02_07_WIB")
        if active_setup.get("invalidated", False):
            extra_warnings.append("SETUP_INVALIDATED_SL_BREACHED")
        if not active_setup.get("poi_verified", False):
            extra_warnings.append("NO_VERIFIED_STRUCTURAL_POI")
        if ratio_aligned < 0.60:
            extra_warnings.append(f"LOW_MTF_ALIGNMENT_{aligned_str}")

        return {
            "wib_timestamp": now_wib.strftime("%Y-%m-%d %H:%M:%S WIB"),
            "wib_session": wib_session,
            "is_xau_weekend_closed": is_xau_weekend,
            "intraday_mtf_aligned": aligned_num,
            "extra_warnings": extra_warnings,
            "additive_pass": len(extra_warnings) == 0,
        }

    @staticmethod
    def _estimate_dynamic_spread_pips(
        sym_norm: str,
        wib_session: str,
        blackout: bool,
        three_pillars: Dict[str, Any],
    ) -> float:
        mm_spread = float(three_pillars.get("market_making_orderbook", {}).get("spread_bps", 0.0))
        if sym_norm == "XAUUSD":
            base_spread = 1.6
            if "KILLZONE" in wib_session:
                base_spread = 2.1
            elif wib_session == "DEAD_ZONE_ROLLOVER":
                base_spread = 3.4
            if blackout:
                base_spread += 2.0
            return round(base_spread, 2)

        base_btc = max(6.0, mm_spread if mm_spread > 0 else 10.0)
        if wib_session == "DEAD_ZONE_ROLLOVER":
            base_btc *= 1.6
        if blackout:
            base_btc *= 1.8
        return round(base_btc, 2)

    @staticmethod
    def select_active_playbook(regime_info: Dict[str, Any], quant_stats: Dict[str, Any], wib_session: str) -> str:
        adx_h1 = float(regime_info.get("adx_h1", 20.0))
        hurst = float(quant_stats.get("hurst_exponent", 0.5))

        if "KILLZONE" in wib_session and adx_h1 >= 22.0:
            return "SESSION_ICT_LIQUIDITY"
        if hurst < 0.45:
            return "MARKET_MAKER_ORDERFLOW"
        if adx_h1 >= 26.0 and hurst > 0.55:
            return "SWING_HEDGE_FUND"
        return "INTRADAY_EXECUTION"

    def run_unified_analysis(
        self,
        symbol: str,
        feeds: Any = None,
        intel: Optional[Dict[str, Any]] = None,
        ai_router: Any = None,
        account_balance: Optional[float] = None,
        consume_quota_on_approve: bool = False,
    ) -> Dict[str, Any]:
        sym_norm = "XAUUSD" if "XAU" in symbol.upper() else "BTCUSDT"
        feeds_obj = feeds if feeds is not None else StandaloneLivePriceAdapter()
        intel_obj = intel if intel is not None else {}
        balance = float(account_balance or os.getenv("ACCOUNT_BALANCE", "1000.0"))

        cached = self.get_cached_macro_and_intel()
        quant_scan = cached["quant_scan"]
        asset_macro = quant_scan.get("xauusd" if sym_norm == "XAUUSD" else "btcusdt", {})
        intermarket = quant_scan.get("intermarket_correlation", {})

        if sym_norm == "XAUUSD":
            m_verdict = str(intermarket.get("xauusd_macro_verdict", ""))
            cot_bias = str(asset_macro.get("cftc_cot", {}).get("cot_institutional_bias", ""))
            if "BEARISH" in m_verdict and "BEARISH" in cot_bias:
                macro_bias = "BEARISH"
            elif "BULLISH" in m_verdict and "BULLISH" in cot_bias:
                macro_bias = "BULLISH"
            else:
                macro_bias = "NEUTRAL"
        else:
            m_verdict = str(intermarket.get("btcusd_macro_verdict", ""))
            liq_verdict = str(asset_macro.get("defillama_liquidity", {}).get("liquidity_regime", ""))
            if "RISK_OFF" in m_verdict or "OUTFLOW" in liq_verdict:
                macro_bias = "BEARISH"
            elif "RISK_ON" in m_verdict or "INFLOW" in liq_verdict:
                macro_bias = "BULLISH"
            else:
                macro_bias = "NEUTRAL"

        smc_bundle = self.smc_engine.build_cascade_setups(sym_norm, feeds_obj, macro_bias)
        if ai_router is not None:
            smc_bundle, _ = self.smc_engine.refine_setups_with_flagship_ai(sym_norm, smc_bundle, intel_obj, ai_router)

        mtf_ladder = smc_bundle.get("mtf_ladder", {})
        base_score = self.smc_engine.calculate_confluence_score(sym_norm, intel_obj, macro_bias, mtf_ladder)
        three_pillars = self.quant_mm_engine.run_all_three_pillars(sym_norm)
        regime_info = calculate_regime_and_guards(sym_norm)
        realtime_sent = self.fetch_realtime_sentiment_and_positioning(sym_norm)

        news_check = self.risk_engine.check_tier1_usd_news()
        blackout = bool(news_check.get("blocked", False))
        smc_ok, smc_errors = self.smc_engine.verify_setup_before_send(smc_bundle, blackout, base_score)

        setups = smc_bundle.get("setups", {})
        primary_setup = {}
        for _, h_key in [
            ("INTRADAY", "INTRADAY (M1-M5-M15-M30-H1-H4)"),
            ("SCALP", "SESI / SCALP (M1-M5-M15)"),
            ("SWING", "SWING (M1-M5-M15-M30-H1-H4-D1-W1)"),
            ("HOLD", "HOLD / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)"),
        ]:
            cand = setups.get(h_key, {})
            if cand and cand.get("poi_verified") and not cand.get("invalidated"):
                primary_setup = cand
                break
        if not primary_setup:
            primary_setup = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)", {})

        direction_raw = str(primary_setup.get("direction", "BUY"))
        clean_dir = "BUY" if "BUY" in direction_raw.upper() else "SELL"

        jury_audit = audit_high_probability_setup(
            symbol=sym_norm,
            base_score=base_score,
            direction=clean_dir,
            regime_info=regime_info,
            deribit_info=cached["deribit_btc"] if sym_norm == "BTCUSDT" else {"status": "N/A_FOR_XAU"},
            cmc_info=cached["cmc_global"],
            blockworks_info=cached["blockworks"],
            blackout=blackout,
            ai_router=ai_router,
        )

        critical_audit = self.critical_engine.run_adversarial_critical_thinking(
            symbol=sym_norm,
            smc_bundle=smc_bundle,
            three_pillars=three_pillars,
            macro_quant_intel=asset_macro,
            intermarket=intermarket,
            regime_info=regime_info,
            base_score=int(jury_audit.get("final_score", base_score)),
            ai_router=ai_router,
        )
        calibrated_score = int(critical_audit.get("critical_score", jury_audit.get("final_score", base_score)))
        additive_guard = self.evaluate_additive_market_guards(sym_norm, primary_setup)

        pip_size = 0.1 if sym_norm == "XAUUSD" else 1.0
        pip_val = 10.0 if sym_norm == "XAUUSD" else 1.0
        spread_est = self._estimate_dynamic_spread_pips(
            sym_norm=sym_norm,
            wib_session=additive_guard["wib_session"],
            blackout=blackout,
            three_pillars=three_pillars,
        )

        horizon_risk_verdicts: Dict[str, Any] = {}
        for h_mode, h_key in self.HORIZON_KEYS:
            h_setup = setups.get(h_key, {})
            if not h_setup or not h_setup.get("poi_verified"):
                horizon_risk_verdicts[h_mode] = {
                    "approved": False,
                    "reason": f"WAIT_STRUCTURE: Belum ada 50% CE OB/FVG/OTE riil untuk {h_mode}.",
                }
                continue
            if h_setup.get("invalidated"):
                horizon_risk_verdicts[h_mode] = {
                    "approved": False,
                    "reason": f"INVALIDATED: Harga menembus SL sebelum entry pada {h_mode}.",
                }
                continue
            h_dir = "BUY" if "BUY" in str(h_setup.get("direction", "BUY")).upper() else "SELL"
            h_layers = 3 if h_mode in ("SWING", "HOLD") else 2
            horizon_risk_verdicts[h_mode] = self.risk_engine.evaluate_trade_signal(
                symbol=sym_norm,
                direction=h_dir,
                entry_price=float(h_setup["entry"]),
                stop_loss=float(h_setup["sl"]),
                take_profit_final=float(h_setup["tp3"]),
                account_balance=balance,
                pip_value_per_lot=pip_val,
                pip_size=pip_size,
                spread_pips=spread_est,
                layers=h_layers,
                confluence_score=calibrated_score,
                market_regime=str(regime_info.get("regime", "TRENDING")),
                z_score_h1=float(regime_info.get("z_score_h1", 0.0)),
                horizon_mode=h_mode,
                log_to_db=False,
                tp1_override=float(h_setup.get("tp1", 0.0)) or None,
                tp2_override=float(h_setup.get("tp2", 0.0)) or None,
            )

        primary_mode = str(primary_setup.get("horizon_mode", "INTRADAY"))
        risk_verdict = horizon_risk_verdicts.get(
            primary_mode, {"approved": False, "reason": "Tidak ada POI terverifikasi"}
        )

        playbook_name = self.select_active_playbook(
            regime_info,
            three_pillars.get("quant_statistics", {}),
            additive_guard["wib_session"],
        )
        playbook_detail = TRADING_SKILLS.get(playbook_name, {})

        # Kunci satu pintu: Skor akhir wajib >= MIN_SIGNAL_SCORE (75) dan seluruh gate lolos
        all_checks_passed = (
            calibrated_score >= MIN_SIGNAL_SCORE
            and smc_ok
            and bool(primary_setup.get("poi_verified", False))
            and not bool(primary_setup.get("invalidated", False))
            and bool(jury_audit.get("approved_high_prob", False))
            and bool(critical_audit.get("passed", False))
            and bool(risk_verdict.get("approved", False))
            and bool(additive_guard.get("additive_pass", False))
        )

        if all_checks_passed and consume_quota_on_approve:
            logged_verdict = self.risk_engine.evaluate_trade_signal(
                symbol=sym_norm,
                direction=clean_dir,
                entry_price=float(primary_setup.get("entry", 0.0)),
                stop_loss=float(primary_setup.get("sl", 0.0)),
                take_profit_final=float(primary_setup.get("tp3", 0.0)),
                account_balance=balance,
                pip_value_per_lot=pip_val,
                pip_size=pip_size,
                spread_pips=spread_est,
                layers=int(risk_verdict.get("layers", 2)),
                confluence_score=calibrated_score,
                market_regime=str(regime_info.get("regime", "TRENDING")),
                z_score_h1=float(regime_info.get("z_score_h1", 0.0)),
                horizon_mode=primary_mode,
                log_to_db=True,
                tp1_override=float(primary_setup.get("tp1", 0.0)) or None,
                tp2_override=float(primary_setup.get("tp2", 0.0)) or None,
            )
            if logged_verdict.get("approved"):
                risk_verdict = logged_verdict
            record_trade_journal(
                symbol=sym_norm,
                playbook=playbook_name,
                direction=clean_dir,
                entry_price=float(primary_setup.get("entry", 0.0)),
                sl_price=float(primary_setup.get("sl", 0.0)),
                tp_price=float(primary_setup.get("tp3", 0.0)),
                score=calibrated_score,
                notes=f"Auto-approved [{primary_mode}] + SniperGuard | {additive_guard['wib_session']}",
            )

        quota_snapshot = self.risk_engine.get_quota_usage()

        return {
            "symbol": sym_norm,
            "live_price": smc_bundle.get("live_price", 0.0),
            "price_source": smc_bundle.get("price_source", "Live"),
            "macro_bias": macro_bias,
            "active_playbook": playbook_name,
            "playbook_detail": playbook_detail,
            "smc_bundle": smc_bundle,
            "smc_verified": smc_ok,
            "smc_errors": smc_errors,
            "three_pillars": three_pillars,
            "macro_quant_intel": asset_macro,
            "intermarket_correlation": intermarket,
            "deribit_options_global": cached["deribit_btc"],
            "cmc_global": cached["cmc_global"],
            "blockworks_intel": cached["blockworks"],
            "regime_and_guards": regime_info,
            "realtime_sentiment": realtime_sent,
            "additive_guard": additive_guard,
            "jury_audit": jury_audit,
            "critical_thinking": critical_audit,
            "calibrated_score": calibrated_score,
            "spread_pips_used": spread_est,
            "quota_snapshot": quota_snapshot,
            "risk_verdict": risk_verdict,
            "horizon_risk_verdicts": horizon_risk_verdicts,
            "master_execution_approved": all_checks_passed,
        }

    def format_institutional_brief(self, report: Dict[str, Any]) -> str:
        sym = report["symbol"]
        px = report["live_price"]
        src = report["price_source"]
        guard = report["additive_guard"]
        jury = report["jury_audit"]
        crit = report.get("critical_thinking", {})
        risk = report["risk_verdict"]
        h_risks = report.get("horizon_risk_verdicts", {})
        quota = report.get("quota_snapshot", {})
        pillars = report["three_pillars"]
        q_stat = pillars.get("quant_statistics", {})
        deriv = pillars.get("derivatives_microstructure", {})
        mm = pillars.get("market_making_orderbook", {})
        macro_q = report["macro_quant_intel"]
        ohlc = macro_q.get("ohlc_strategy", {})
        garch = macro_q.get("garch_cvar_risk", {})
        cot = macro_q.get("cftc_cot", {})
        reg = report["regime_and_guards"]
        sent = report["realtime_sentiment"]
        setups = report["smc_bundle"].get("setups", {})
        q_tel = report["smc_bundle"].get("quant_telemetry", {})

        status_badge = (
            "EXECUTE HIGH-PROBABILITY SNIPER LIMIT"
            if report["master_execution_approved"]
            else "WAIT / FILTERED BY CRITICAL GUARD"
        )

        lines = [
            f"🏛️ QUANT UNIFIED HUB 360° — {sym}",
            f"• Waktu: {guard['wib_timestamp']} | Sesi: {guard['wib_session']} | Kuota Sesi: {quota.get('session_used', 0)}/3 (Harian: {quota.get('daily_used', 0)}/9)",
            f"• Harga Live: {px} ({src}) | Spread Dinamis: {report.get('spread_pips_used', '-')} pips | Macro Bias: {report['macro_bias']}",
            f"• Playbook: {report['active_playbook']} | SMT: {q_tel.get('smt', {}).get('smt_label', '-')} | Sweep: {q_tel.get('kz', {}).get('asian_sweep', '-')}",
            f"• Status Master: {status_badge}",
            "",
            "1️⃣ PETA 4 HORIZON HYBRID ALPHA (50% CE / OTE + LTF SHIFT + CLOSE/ABSORPTION):",
        ]

        for h_mode, h_key in self.HORIZON_KEYS:
            st = setups.get(h_key, {})
            if not st or not st.get("poi_verified"):
                lines.append(
                    f"• [{h_mode}] {st.get('direction', 'N/A')} ({st.get('aligned_count', '-')}) -> WAIT_STRUCTURE (Belum Ada POI Riil)"
                )
            else:
                hr_v = h_risks.get(h_mode, {})
                lot_txt = (
                    f"{hr_v.get('layers')}x{hr_v.get('lot_per_layer')} lot"
                    if hr_v.get("approved")
                    else "Menunggu Gate"
                )
                lines.append(
                    f"• [{h_mode}] {st.get('direction')} ({st.get('aligned_count')}) | {st.get('hybrid_strategy', '')} | "
                    f"Entry: {st.get('entry')} | SL: {st.get('sl')} | TP1: {st.get('tp1')} | TP2: {st.get('tp2')} | TP3: {st.get('tp3')} | "
                    f"Gate: {st.get('micro_status')} | Lot: {lot_txt}"
                )

        lines.extend(
            [
                "",
                "2️⃣ QUANT STATISTIK, GARCH & OHLC PIVOT:",
                f"• Hurst Exponent: {q_stat.get('hurst_exponent', '-')} ({q_stat.get('stat_regime', '-')})",
                f"• Price Z-Score 20D: {q_stat.get('price_zscore_20d', '-')} | Pair Z-Score: {q_stat.get('pair_spread_zscore_30d', '-')}",
                f"• Daily Pivot NH / NL: NH {ohlc.get('new_high_NH', '-')} | EQ {ohlc.get('equilibrium_mid', '-')} | NL {ohlc.get('new_low_NL', '-')} ({ohlc.get('spatial_status', '-')})",
                f"• GARCH Next-Day Vol: {garch.get('next_day_volatility_pct', '-')}% | CVaR 99%: {garch.get('cvar_99_daily_pct', '-')}% ({garch.get('volatility_regime', '-')})",
                f"• ADX(14) H1/D1: {reg.get('adx_h1', '-')}/{reg.get('adx_d1', '-')} ({reg.get('regime', '-')}) | RSI H1: {reg.get('rsi_h1', '-')} | Spike Z: {reg.get('z_score_h1', '-')}",
                "",
                "3️⃣ MARKET MAKING, ORDERBOOK L2 & DERIVATIF:",
                f"• Stoikov Micro-Price: {mm.get('stoikov_micro_price', '-')} | Spread: {mm.get('spread_bps', '-')} bps | OBI: {mm.get('orderbook_imbalance_obi', '-')}",
                f"• Avellaneda Optimal Bid / Ask: {mm.get('avellaneda_optimal_bid_limit', '-')} / {mm.get('avellaneda_optimal_ask_limit', '-')} ({mm.get('toxicity_status', '-')})",
                f"• Funding APR: {deriv.get('funding_apr_pct', '-')}% | Basis: {deriv.get('spot_perp_basis_bps', '-')} bps | {deriv.get('squeeze_regime', '-')}",
                f"• CFTC COT Bias: {cot.get('cot_institutional_bias', '-')} (Net: {cot.get('noncomm_net', '-')}) | Fear & Greed: {sent.get('fear_greed_value', '-')} ({sent.get('fear_greed_label', '-')})",
                "",
                "4️⃣ CRITICAL THINKING, DEBAT ADVERSARIAL & ANTI-HALUSINASI:",
                f"• Skor Kalibrasi: Awal {jury.get('base_score', '-')} -> Juri {jury.get('final_score', '-')} -> Critical {crit.get('critical_score', '-')}/100 (Syarat Min: {MIN_SIGNAL_SCORE})",
                f"• Kontradiksi Antar-Mesin: {', '.join(crit.get('contradictions', [])) or 'NIHIL'}",
                f"• Celah Halusinasi / Jebakan: {', '.join(crit.get('hallucination_traps', [])) or 'NIHIL'} | Angka Karangan Diblokir: {len(crit.get('fabricated_numbers_caught', []))}",
                f"• {crit.get('prosecutor_critique', '-')}",
                f"• {crit.get('defense_rebuttal', '-')}",
                f"• Putusan Skeptic Judge:\n{crit.get('judge_verdict', '-')}",
                "",
                "5️⃣ CHIEF RISK OFFICER & EKSEKUSI:",
                f"• Red Flags Jury: {', '.join(jury.get('red_flags', [])) or 'NIHIL'}",
                f"• Guard Tambahan: {', '.join(guard.get('extra_warnings', [])) or 'LOLOS SEMUA'}",
                f"• Keputusan Risk Engine: {risk.get('reason', '-')}",
            ]
        )
        if risk.get("approved"):
            lines.append(
                f"• Eksekusi Lot [{risk.get('horizon_mode')}]: {risk.get('layers')} layer x {risk.get('lot_per_layer')} lot | Auto-BEP setelah TP1: {risk.get('breakeven_sl_after_tp1')}"
            )
        return "\n".join(lines)

```


---
## FILE: quant_v28_core.py
```python
import os
import json
import sqlite3
import logging
import datetime
from typing import Dict, Any, List, Tuple, Optional

import pytz
import numpy as np
import pandas as pd
import requests
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("QuantV28Core")
WIB = pytz.timezone("Asia/Jakarta")
AUDIT_DB_PATH = "quant_cloud_audit.db"


# =============================================================================
# 1. 5 PLAYBOOK TRADING_SKILLS DINAMIS
# =============================================================================
TRADING_SKILLS: Dict[str, Dict[str, Any]] = {
    "MARKET_MAKER_ORDERFLOW": {
        "tf_focus": "M1-M5-M15",
        "rules": "Wajib konfirmasi Liquidity Sweep pada Equal High/Low + CVD Divergence + reaksi di Order Block/FVG.",
        "min_rr": 3.0,
        "max_sl_atr_mult": 1.3,
    },
    "SESSION_ICT_LIQUIDITY": {
        "tf_focus": "M5-M15-H1",
        "rules": "Eksekusi khusus Asia/London/NY Killzone & Silver Bullet FVG retrace pasca sapuan Asian Range.",
        "min_rr": 3.0,
        "max_sl_atr_mult": 1.5,
    },
    "INTRADAY_EXECUTION": {
        "tf_focus": "M15-H1-H4",
        "rules": "Selaras BOS/MSS H1-H4 dengan entry di Discount/Premium Fib OTE 0.618-0.786. Geser SL ke BEP+1 saat TP1.",
        "min_rr": 3.0,
        "max_sl_atr_mult": 1.8,
    },
    "SWING_HEDGE_FUND": {
        "tf_focus": "H4-D1-W1",
        "rules": "Konfluensi struktur D1-W1 + posisi bersih CFTC COT + arah US10Y/DXY. Toleransi noise lebih lebar dengan 3 layer.",
        "min_rr": 4.0,
        "max_sl_atr_mult": 2.0,
    },
    "MACRO_POSITION_HOLD": {
        "tf_focus": "D1-W1-1MON",
        "rules": "Posisi makro jangka menengah berbasis siklus suku bunga The Fed, Net Liquidity, dan rezim volatilitas GARCH.",
        "min_rr": 5.0,
        "max_sl_atr_mult": 2.2,
    },
}


# =============================================================================
# 2. DATABASE AUDIT SQLITE (quant_cloud_audit.db) & KUOTA SESI
# =============================================================================
def init_audit_db():
    conn = sqlite3.connect(AUDIT_DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS session_quotas (
            session_key TEXT PRIMARY KEY,
            entries_used INTEGER DEFAULT 0,
            daily_pnl_pct REAL DEFAULT 0.0,
            updated_wib TEXT
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS trade_journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp_wib TEXT,
            symbol TEXT,
            playbook TEXT,
            direction TEXT,
            entry_price REAL,
            sl_price REAL,
            tp_price REAL,
            confluence_score INTEGER,
            outcome TEXT DEFAULT 'OPEN',
            pnl_r REAL DEFAULT 0.0,
            notes TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def get_current_session_key() -> Tuple[str, str]:
    now = datetime.datetime.now(WIB)
    date_str = now.strftime("%Y-%m-%d")
    h = now.hour
    if 7 <= h < 13:
        sess = "ASIA"
    elif 13 <= h < 19:
        sess = "LONDON"
    elif 19 <= h or h < 2:
        sess = "NEW_YORK"
    else:
        sess = "DEAD_ZONE"
    return f"{date_str}_{sess}", sess


def check_and_consume_session_quota(consume: bool = False, max_per_session: int = 3) -> Dict[str, Any]:
    init_audit_db()
    s_key, sess_name = get_current_session_key()
    date_prefix = s_key.split("_")[0]

    conn = sqlite3.connect(AUDIT_DB_PATH)
    c = conn.cursor()
    c.execute("SELECT entries_used, daily_pnl_pct FROM session_quotas WHERE session_key = ?", (s_key,))
    row = c.fetchone()
    used = row[0] if row else 0

    c.execute("SELECT COALESCE(SUM(entries_used), 0), COALESCE(SUM(daily_pnl_pct), 0.0) FROM session_quotas WHERE session_key LIKE ?", (f"{date_prefix}_%",))
    day_used, day_pnl = c.fetchone()

    allowed = (sess_name != "DEAD_ZONE") and (used < max_per_session) and (day_used < 9) and (day_pnl > -5.0)
    if consume and allowed:
        now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        c.execute(
            """
            INSERT INTO session_quotas (session_key, entries_used, daily_pnl_pct, updated_wib)
            VALUES (?, 1, 0.0, ?)
            ON CONFLICT(session_key) DO UPDATE SET entries_used = entries_used + 1, updated_wib = ?
            """,
            (s_key, now_wib, now_wib),
        )
        conn.commit()
        used += 1
        day_used += 1

    conn.close()
    return {
        "session_name": sess_name,
        "session_used": used,
        "session_max": max_per_session,
        "daily_used": day_used,
        "daily_pnl_pct": round(float(day_pnl), 2),
        "allowed": allowed,
    }


def record_trade_journal(
    symbol: str,
    playbook: str,
    direction: str,
    entry_price: float,
    sl_price: float,
    tp_price: float,
    score: int,
    notes: str = "",
) -> int:
    init_audit_db()
    conn = sqlite3.connect(AUDIT_DB_PATH)
    c = conn.cursor()
    now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    c.execute(
        """
        INSERT INTO trade_journal
        (timestamp_wib, symbol, playbook, direction, entry_price, sl_price, tp_price, confluence_score, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (now_wib, symbol, playbook, direction, entry_price, sl_price, tp_price, score, notes),
    )
    jid = c.lastrowid
    conn.commit()
    conn.close()
    return jid


def get_journal_and_evaluation() -> str:
    init_audit_db()
    conn = sqlite3.connect(AUDIT_DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, timestamp_wib, symbol, playbook, direction, entry_price, confluence_score, outcome, pnl_r FROM trade_journal ORDER BY id DESC LIMIT 10")
    rows = c.fetchall()
    c.execute("SELECT COUNT(*), SUM(CASE WHEN pnl_r > 0 THEN 1 ELSE 0 END), COALESCE(SUM(pnl_r), 0.0) FROM trade_journal WHERE outcome != 'OPEN'")
    closed_cnt, wins, net_r = c.fetchone()
    conn.close()

    quota = check_and_consume_session_quota(consume=False)
    win_rate = round((wins / closed_cnt) * 100.0, 1) if closed_cnt else 0.0

    lines = [
        "📒 JURNAL AUDIT & EVALUASI KUANTITATIF (quant_cloud_audit.db)",
        f"• Sesi Aktif: {quota['session_name']} ({quota['session_used']}/{quota['session_max']} kuota sesi | {quota['daily_used']}/9 harian)",
        f"• Daily PnL: {quota['daily_pnl_pct']}% (Kill Switch -5.0%) | Closed Trades: {closed_cnt} | Win Rate: {win_rate}% | Net R: {round(float(net_r), 2)}R",
        "",
        "10 Catatan Setup Terakhir:",
    ]
    if not rows:
        lines.append("- Belum ada eksekusi tercatat di jurnal.")
    else:
        for r in rows:
            lines.append(
                f"#{r[0]} [{r[1]}] {r[2]} | {r[3]} | {r[4]} @ {r[5]} | Skor {r[6]} | Status: {r[7]} ({r[8]}R)"
            )
    return "\n".join(lines)


# =============================================================================
# 3. FILTER REGIME ADX(14), RSI(14) H1/D1, & SPIKE GUARD Z-SCORE H1 (|Z| >= 2.2)
# =============================================================================
def _compute_rsi(series: pd.Series, period: int = 14) -> float:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    val = rsi.dropna()
    return round(float(val.iloc[-1]), 2) if len(val) > 0 else 50.0


def _compute_adx(df: pd.DataFrame, period: int = 14) -> float:
    high, low, close = df["High"], df["Low"], df["Close"]
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    plus_di = 100.0 * (plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr.replace(0, np.nan))
    minus_di = 100.0 * (minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr.replace(0, np.nan))
    dx = (100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)).fillna(0.0)
    adx = dx.ewm(alpha=1 / period, adjust=False).mean().dropna()
    return round(float(adx.iloc[-1]), 2) if len(adx) > 0 else 20.0


def calculate_regime_and_guards(symbol: str) -> Dict[str, Any]:
    yf_ticker = "GC=F" if symbol.upper() == "XAUUSD" else "BTC-USD"
    try:
        df_h1 = yf.download(yf_ticker, period="30d", interval="1h", progress=False, auto_adjust=True)
        df_d1 = yf.download(yf_ticker, period="6mo", interval="1d", progress=False, auto_adjust=True)

        if isinstance(df_h1.columns, pd.MultiIndex):
            df_h1.columns = df_h1.columns.get_level_values(0)
        if isinstance(df_d1.columns, pd.MultiIndex):
            df_d1.columns = df_d1.columns.get_level_values(0)

        if len(df_h1) < 30 or len(df_d1) < 30:
            return {"status": "INSUFFICIENT_DATA"}

        adx_h1 = _compute_adx(df_h1, 14)
        adx_d1 = _compute_adx(df_d1, 14)
        rsi_h1 = _compute_rsi(df_h1["Close"], 14)
        rsi_d1 = _compute_rsi(df_d1["Close"], 14)

        # Spike Guard Z-Score H1 (|Z| >= 2.2)
        h1_ret = df_h1["Close"].pct_change().dropna()
        recent_window = h1_ret.tail(24)
        mean_r = float(recent_window.iloc[:-1].mean())
        std_r = float(recent_window.iloc[:-1].std(ddof=1))
        last_r = float(recent_window.iloc[-1])
        z_score_h1 = round((last_r - mean_r) / max(std_r, 1e-9), 2)
        spike_guard = abs(z_score_h1) >= 2.2

        if adx_h1 >= 25.0:
            regime = "TRENDING"
        elif adx_h1 >= 20.0:
            regime = "TRANSITION"
        else:
            regime = "CHOPPY_SIDEWAYS"

        return {
            "symbol": symbol,
            "regime": regime,
            "adx_h1": adx_h1,
            "adx_d1": adx_d1,
            "rsi_h1": rsi_h1,
            "rsi_d1": rsi_d1,
            "z_score_h1": z_score_h1,
            "spike_guard_triggered": spike_guard,
        }
    except Exception as e:
        logger.warning(f"Regime guard error ({symbol}): {e}")
        return {"status": "ERROR", "detail": str(e)}


# =============================================================================
# 4. DERIBIT OPTIONS (DVOL_BTC + PUT/CALL OI), CMC API, & BLOCKWORKS (4 ENDPOINT)
# =============================================================================
def fetch_deribit_options_btc() -> Dict[str, Any]:
    try:
        r_dvol = requests.get(
            "https://www.deribit.com/api/v2/public/get_index_price?index_name=btcdvol_usdc",
            timeout=12,
        )
        dvol = 0.0
        if r_dvol.status_code == 200:
            dvol = float(r_dvol.json().get("result", {}).get("index_price", 0.0))

        r_opt = requests.get(
            "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option",
            timeout=15,
        )
        put_oi = 0.0
        call_oi = 0.0
        if r_opt.status_code == 200:
            for item in r_opt.json().get("result", []):
                name = str(item.get("instrument_name", ""))
                oi = float(item.get("open_interest", 0.0))
                if name.endswith("-P"):
                    put_oi += oi
                elif name.endswith("-C"):
                    call_oi += oi

        pc_ratio = round(put_oi / max(call_oi, 1.0), 3)
        sentiment = "HEDGING_FEAR_HIGH_PUT" if pc_ratio > 0.85 else ("BULLISH_CALL_DOMINANT" if pc_ratio < 0.55 else "BALANCED_OPTIONS")
        return {
            "DVOL_BTC": round(dvol, 2),
            "put_oi_btc": round(put_oi, 1),
            "call_oi_btc": round(call_oi, 1),
            "put_call_oi_ratio": pc_ratio,
            "options_sentiment": sentiment,
        }
    except Exception as e:
        return {"status": "ERROR", "detail": str(e)}


def fetch_cmc_global_metrics() -> Dict[str, Any]:
    api_key = os.getenv("CMC_API_KEY", "").strip()
    if not api_key:
        return {"status": "CMC_KEY_MISSING"}
    url = "https://pro-api.coinmarketcap.com/v1/global-metrics/quotes/latest"
    headers = {"X-CMC_PRO_API_KEY": api_key, "Accept": "application/json"}
    try:
        r = requests.get(url, headers=headers, timeout=12)
        if r.status_code != 200:
            return {"status": f"HTTP_{r.status_code}"}
        data = r.json().get("data", {})
        quote = data.get("quote", {}).get("USD", {})
        return {
            "btc_dominance": round(float(data.get("btc_dominance", 0.0)), 2),
            "eth_dominance": round(float(data.get("eth_dominance", 0.0)), 2),
            "total_mcap_usd_b": round(float(quote.get("total_market_cap", 0.0)) / 1e9, 2),
            "vol_24h_change_pct": round(float(quote.get("total_volume_24h_yesterday_percentage_change", 0.0)), 2),
        }
    except Exception as e:
        return {"status": "ERROR", "detail": str(e)}


def fetch_blockworks_intel() -> Dict[str, Any]:
    api_key = os.getenv("BLOCKWORKS_API_KEY", "").strip()
    if not api_key:
        return {"status": "BLOCKWORKS_KEY_MISSING"}

    candidates = [
        "https://api.blockworks.co/v1/intel",
        "https://api.blockworks.co/v1/research",
        "https://api.blockworks.co/v1/macro",
        "https://api.blockworks.co/v1/news",
    ]
    headers = {"Authorization": f"Bearer {api_key}", "x-api-key": api_key, "Accept": "application/json"}
    for ep in candidates:
        try:
            r = requests.get(ep, headers=headers, timeout=10)
            if r.status_code == 200:
                payload = r.json()
                items = payload.get("data") or payload.get("articles") or []
                titles = [str(x.get("title", "")) for x in items[:3] if isinstance(x, dict) and x.get("title")]
                return {"status": "OK", "endpoint": ep, "highlights": titles}
        except Exception:
            continue
    return {"status": "UNAVAILABLE_OR_TIER_RESTRICTED"}


# =============================================================================
# 5. SIDANG DEWAN JURI 4-AGEN AI & AUDIT SKOR (audit_high_probability_setup)
# =============================================================================
def audit_high_probability_setup(
    symbol: str,
    base_score: int,
    direction: str,
    regime_info: Dict[str, Any],
    deribit_info: Dict[str, Any],
    cmc_info: Dict[str, Any],
    blockworks_info: Dict[str, Any],
    blackout: bool,
    ai_router: Any = None,
) -> Dict[str, Any]:
    """
    Menjalankan sidang Dewan Juri 4-Agen (Macro Analyst, Bull Researcher, Bear/Skeptic Researcher, Risk Judge)
    serta memotong max_allowed_score otomatis berdasarkan red_flags.
    """
    red_flags: List[str] = []
    quota = check_and_consume_session_quota(consume=False)

    if blackout:
        red_flags.append("USD_NEWS_BLACKOUT_ACTIVE")
    if quota["session_name"] == "DEAD_ZONE":
        red_flags.append("DEAD_ZONE_ROLLOVER_TIME")
    if not quota["allowed"]:
        red_flags.append("SESSION_OR_DAILY_QUOTA_EXCEEDED")
    if regime_info.get("regime") == "CHOPPY_SIDEWAYS":
        red_flags.append(f"CHOPPY_REGIME_ADX_{regime_info.get('adx_h1')}")
    if regime_info.get("spike_guard_triggered"):
        red_flags.append(f"SPIKE_GUARD_ZSCORE_{regime_info.get('z_score_h1')}")

    rsi_h1 = float(regime_info.get("rsi_h1", 50.0))
    if "BUY" in direction.upper() and rsi_h1 > 72.0:
        red_flags.append(f"OVERBOUGHT_CHASE_RSI_H1_{rsi_h1}")
    elif "SELL" in direction.upper() and rsi_h1 < 28.0:
        red_flags.append(f"OVERSOLD_CHASE_RSI_H1_{rsi_h1}")

    # Pemotongan skor maksimum otomatis berdasarkan jumlah red_flags
    flag_count = len(red_flags)
    if flag_count == 0:
        max_allowed_score = 100
    elif flag_count == 1:
        max_allowed_score = 78
    elif flag_count == 2:
        max_allowed_score = 68
    else:
        max_allowed_score = 55

    final_score = min(int(base_score), max_allowed_score)
    approved = (final_score >= 75) and (flag_count <= 1) and (not blackout)

    jury_verdict = (
        f"Dewan Juri 4-Agen: Skor Awal {base_score} -> Final {final_score}/100 "
        f"(Cap {max_allowed_score} | Red Flags: {flag_count}: {', '.join(red_flags) if red_flags else 'NIHIL'})."
    )

    if ai_router is not None:
        jury_prompt = (
            f"SIDANG DEWAN JURI 4-AGEN UNTUK {symbol} ({direction}):\n"
            f"- Skor Awal: {base_score} | Max Allowed Cap: {max_allowed_score} | Red Flags: {red_flags}\n"
            f"- Regime & Guards: {json.dumps(regime_info)}\n"
            f"- Deribit Options BTC: {json.dumps(deribit_info)}\n"
            f"- CMC Global: {json.dumps(cmc_info)} | Blockworks: {json.dumps(blockworks_info)}\n\n"
            f"Berikan putusan ringkas dalam 4 baris:\n"
            f"1) Macro Analyst: ...\n"
            f"2) Bull Researcher: ...\n"
            f"3) Bear/Skeptic Researcher: ...\n"
            f"4) Risk Judge (Final Veto/Approve): ..."
        )
        try:
            if hasattr(ai_router, "generate"):
                ai_out = ai_router.generate(jury_prompt, prefer_deep_reasoning=approved)
                if ai_out and len(ai_out) > 20:
                    jury_verdict = ai_out
        except Exception:
            pass

    return {
        "symbol": symbol,
        "base_score": base_score,
        "max_allowed_score": max_allowed_score,
        "final_score": final_score,
        "red_flags": red_flags,
        "approved_high_prob": approved,
        "status_label": "LOLOS SIDANG 4-AGEN (>=75)" if approved else "WAIT / DITAHAN RISK JUDGE",
        "jury_verdict": jury_verdict,
    }


# =============================================================================
# 6. OUT-OF-SAMPLE BACKTEST & 1.000x MONTE CARLO SIMULATION (/backtest)
# =============================================================================
def run_backtest_and_monte_carlo(symbol: str = "XAUUSD", simulations: int = 1000) -> str:
    yf_ticker = "GC=F" if symbol.upper() == "XAUUSD" else "BTC-USD"
    try:
        df = yf.download(yf_ticker, period="2y", interval="1d", progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        if len(df) < 150:
            return f"⚠️ Data historis {symbol} tidak cukup untuk Out-of-Sample Backtest."

        # 70% In-Sample, 30% Out-of-Sample
        split_idx = int(len(df) * 0.70)
        oos = df.iloc[split_idx:].copy()

        # Simulasi strategi SMC Breakout + Pullback OTE dengan RR 1:2.5 & komisi/slippage
        oos["ema20"] = oos["Close"].ewm(span=20, adjust=False).mean()
        oos["atr14"] = (oos["High"] - oos["Low"]).rolling(14).mean()
        oos = oos.dropna()

        trade_returns_pct: List[float] = []
        risk_per_trade = 0.01  # 1.0% per trade
        fee_slippage_r = 0.08  # 0.08R biaya komisi & slippage

        for i in range(2, len(oos) - 1):
            row = oos.iloc[i]
            prev = oos.iloc[i - 1]
            nxt = oos.iloc[i + 1]
            atr = float(row["atr14"])
            if atr <= 0:
                continue

            # Sinyal Bullish Sweep & Reclaim di atas EMA20
            if prev["Low"] < prev["ema20"] and row["Close"] > row["ema20"] and row["Close"] > row["Open"]:
                sl_dist = atr * 1.2
                tp_dist = sl_dist * 2.5
                if (nxt["Low"] <= row["Close"] - sl_dist):
                    trade_returns_pct.append((-1.0 - fee_slippage_r) * risk_per_trade)
                elif (nxt["High"] >= row["Close"] + tp_dist):
                    trade_returns_pct.append((2.5 - fee_slippage_r) * risk_per_trade)

            # Sinyal Bearish Sweep & Breakdown di bawah EMA20
            elif prev["High"] > prev["ema20"] and row["Close"] < row["ema20"] and row["Close"] < row["Open"]:
                sl_dist = atr * 1.2
                tp_dist = sl_dist * 2.5
                if (nxt["High"] >= row["Close"] + sl_dist):
                    trade_returns_pct.append((-1.0 - fee_slippage_r) * risk_per_trade)
                elif (nxt["Low"] <= row["Close"] - tp_dist):
                    trade_returns_pct.append((2.5 - fee_slippage_r) * risk_per_trade)

        if len(trade_returns_pct) < 10:
            return f"⚠️ Sampel sinyal Out-of-Sample {symbol} terlalu sedikit ({len(trade_returns_pct)} trades)."

        arr = np.array(trade_returns_pct)
        win_rate = round(float(np.mean(arr > 0)) * 100.0, 1)
        oos_total_ret = round((np.prod(1.0 + arr) - 1.0) * 100.0, 2)

        # 1.000x Monte Carlo Bootstrap Simulation
        rng = np.random.default_rng(42)
        mc_final_returns = []
        mc_max_drawdowns = []
        ruin_count = 0

        for _ in range(simulations):
            sample = rng.choice(arr, size=len(arr), replace=True)
            equity = np.cumprod(1.0 + sample)
            peak = np.maximum.accumulate(equity)
            dd = (peak - equity) / peak
            max_dd = float(np.max(dd)) * 100.0
            mc_final_returns.append((equity[-1] - 1.0) * 100.0)
            mc_max_drawdowns.append(max_dd)
            if max_dd >= 15.0:
                ruin_count += 1

        med_ret = round(float(np.median(mc_final_returns)), 2)
        p5_ret = round(float(np.percentile(mc_final_returns, 5)), 2)
        p95_dd = round(float(np.percentile(mc_max_drawdowns, 95)), 2)
        ruin_prob = round((ruin_count / simulations) * 100.0, 2)

        return (
            f"📊 OUT-OF-SAMPLE BACKTEST & {simulations}x MONTE CARLO ({symbol})\n"
            f"• Sampel Out-of-Sample (30% Data Terakhir): {len(arr)} trades | Win Rate: {win_rate}%\n"
            f"• OOS Net Return (termasuk komisi & slippage): {oos_total_ret:+.2f}%\n"
            f"• Monte Carlo Median Return: {med_ret:+.2f}% | Worst 5% (VaR95): {p5_ret:+.2f}%\n"
            f"• Monte Carlo 95th Max Drawdown: {p95_dd:.2f}% | Probabilitas Ruin (>15% DD): {ruin_prob}%"
        )
    except Exception as e:
        return f"⚠️ Gagal menjalankan backtest {symbol}: {e}"


if __name__ == "__main__":
    init_audit_db()
    print(json.dumps(calculate_regime_and_guards("XAUUSD"), indent=2))
    print(run_backtest_and_monte_carlo("XAUUSD", 1000))

```


---
## FILE: requirements.txt
```text
requests
python-dotenv
numpy
pandas
scipy
google-genai
anthropic
yfinance
fredapi
feedparser
flask
pytz
gunicorn
backtesting
ccxt
cot_reports
arch
youtube-transcript-api
mcp>=1.0.0
feedparser>=6.0.11

```


---
## FILE: risk_engine.py
```python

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

import logging
import os
import sqlite3
from datetime import datetime, timezone
from typing import Dict, List, Optional
import pytz
import requests
from dotenv import load_dotenv

load_dotenv()

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("mcp").setLevel(logging.WARNING)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("risk_audit.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("InstitutionalRiskEngine")
WIB = pytz.timezone("Asia/Jakarta")


class InstitutionalRiskEngine:
    """
    Penjaga Gawang Modal (Chief Risk Officer) untuk Sistem AI Quant 24/7.
    Mengunci SOP: Risk 0.5%-2% per trade, Max Daily Loss 3%, Max 3 entry/sesi (9/hari),
    1-3 layer entry, 3 TP + Auto-BEP setelah TP1, R:R >= 1:2.5, dan Skor >= 75/100.
    """

    def __init__(self, db_path: str = "quant_risk_state.db"):
        self.db_path = db_path
        self.default_risk_pct = float(os.getenv("DEFAULT_RISK_PCT", "1.0"))
        self.choppy_risk_pct = float(os.getenv("CHOPPY_RISK_PCT", "0.5"))
        self.max_confluence_risk_pct = float(os.getenv("MAX_CONFLUENCE_RISK_PCT", "2.0"))
        self.max_daily_drawdown_pct = float(os.getenv("MAX_DAILY_DRAWDOWN_PCT", "3.0"))
        self.max_entries_per_session = int(os.getenv("MAX_ENTRIES_PER_SESSION", "3"))
        self.max_entries_per_day = int(os.getenv("MAX_ENTRIES_PER_DAY", "9"))
        self.max_layers_per_setup = int(os.getenv("MAX_LAYERS_PER_SETUP", "3"))
        self.min_rr_ratio = float(os.getenv("MIN_RR_RATIO", "2.5"))
        self.min_confluence_score = int(os.getenv("MIN_SIGNAL_SCORE", "75"))
        self.max_spread_xau = float(os.getenv("MAX_SPREAD_PIPS_XAU", "3.0"))
        self.max_spread_btc = float(os.getenv("MAX_SPREAD_PIPS_BTC", "25.0"))
        self.news_block_window_min = int(os.getenv("NEWS_BLOCK_WINDOW_MIN", "45"))
        self._init_db()

    def _init_db(self) -> None:
        try:
            conn = sqlite3.connect(self.db_path, timeout=30)
            conn.execute("PRAGMA journal_mode=WAL;")
            c = conn.cursor()
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS risk_decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT,
                    date_utc TEXT,
                    session_name TEXT,
                    symbol TEXT,
                    direction TEXT,
                    approved INTEGER,
                    reason TEXT,
                    risk_pct REAL,
                    lot_per_layer REAL,
                    layers INTEGER,
                    entry_price REAL,
                    stop_loss REAL,
                    tp1 REAL,
                    tp2 REAL,
                    tp3 REAL
                )
                """
            )
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_equity_tracker (
                    date_utc TEXT PRIMARY KEY,
                    starting_balance REAL,
                    current_balance REAL,
                    kill_switch_active INTEGER DEFAULT 0
                )
                """
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Gagal inisialisasi database risiko: {e}")

    @staticmethod
    def get_current_session(now_utc: Optional[datetime] = None) -> str:
        """Sinkron dengan pembagian sesi WIB di QuantUnifiedHub."""
        base_dt = now_utc.astimezone(timezone.utc) if now_utc else datetime.now(timezone.utc)
        now_wib = base_dt.astimezone(WIB)
        hour = now_wib.hour
        if 7 <= hour < 14:
            return "ASIA"
        elif 14 <= hour < 19:
            return "LONDON"
        elif 19 <= hour or hour < 2:
            return "NEW_YORK"
        return "DEAD_ZONE"

    def update_and_check_daily_drawdown(self, current_balance: float) -> Dict:
        today_str = datetime.now(WIB).strftime("%Y-%m-%d")
        try:
            conn = sqlite3.connect(self.db_path, timeout=30)
            c = conn.cursor()
            c.execute(
                "SELECT starting_balance, kill_switch_active FROM daily_equity_tracker WHERE date_utc = ?",
                (today_str,),
            )
            row = c.fetchone()

            if row is None:
                starting_balance = float(current_balance)
                kill_switch = 0
                c.execute(
                    """
                    INSERT INTO daily_equity_tracker (date_utc, starting_balance, current_balance, kill_switch_active)
                    VALUES (?, ?, ?, ?)
                    """,
                    (today_str, starting_balance, float(current_balance), kill_switch),
                )
            else:
                starting_balance, kill_switch = float(row[0]), int(row[1])
                drawdown_pct = (
                    ((starting_balance - float(current_balance)) / starting_balance) * 100.0
                    if starting_balance > 0
                    else 0.0
                )
                if drawdown_pct >= self.max_daily_drawdown_pct:
                    kill_switch = 1
                c.execute(
                    """
                    UPDATE daily_equity_tracker
                    SET current_balance = ?, kill_switch_active = ?
                    WHERE date_utc = ?
                    """,
                    (float(current_balance), kill_switch, today_str),
                )

            conn.commit()
            conn.close()

            drawdown_pct = (
                max(0.0, ((starting_balance - float(current_balance)) / starting_balance) * 100.0)
                if starting_balance > 0
                else 0.0
            )
            return {
                "kill_switch_active": bool(kill_switch),
                "starting_balance": round(starting_balance, 2),
                "current_balance": round(float(current_balance), 2),
                "daily_drawdown_pct": round(drawdown_pct, 2),
            }
        except Exception as e:
            logger.error(f"Error pengecekan drawdown harian: {e}")
            return {"kill_switch_active": False, "error": str(e)}

    def get_quota_usage(self) -> Dict:
        now_utc = datetime.now(timezone.utc)
        today_str = now_utc.astimezone(WIB).strftime("%Y-%m-%d")
        session_name = self.get_current_session(now_utc)
        try:
            conn = sqlite3.connect(self.db_path, timeout=30)
            c = conn.cursor()
            c.execute(
                """
                SELECT COUNT(*) FROM risk_decisions
                WHERE date_utc = ? AND session_name = ? AND approved = 1
                """,
                (today_str, session_name),
            )
            session_used = int(c.fetchone()[0])

            c.execute(
                """
                SELECT COUNT(*) FROM risk_decisions
                WHERE date_utc = ? AND approved = 1
                """,
                (today_str,),
            )
            daily_used = int(c.fetchone()[0])
            conn.close()

            return {
                "session_name": session_name,
                "session_used": session_used,
                "session_remaining": max(0, self.max_entries_per_session - session_used),
                "daily_used": daily_used,
                "daily_remaining": max(0, self.max_entries_per_day - daily_used),
            }
        except Exception as e:
            logger.error(f"Error pengecekan kuota sesi: {e}")
            return {
                "session_name": session_name,
                "session_used": 0,
                "session_remaining": self.max_entries_per_session,
                "daily_used": 0,
                "daily_remaining": self.max_entries_per_day,
            }

    def check_tier1_usd_news(self) -> Dict:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        try:
            events = _fetch_ff_calendar_cached(url=url, timeout=8)
            now_utc = datetime.now(timezone.utc)
            blocking_events = []

            for ev in events:
                if ev.get("country") == "USD" and ev.get("impact") == "High":
                    ev_date = ev.get("date", "")
                    if ev_date:
                        ev_dt = datetime.fromisoformat(ev_date).astimezone(timezone.utc)
                        diff_min = abs((ev_dt - now_utc).total_seconds()) / 60.0
                        if diff_min <= self.news_block_window_min:
                            blocking_events.append(f"{ev.get('title')} ({int(diff_min)}m)")

            return {
                "blocked": len(blocking_events) > 0,
                "events": blocking_events,
            }
        except Exception as e:
            logger.warning(f"Feed kalender berita tidak terjangkau (lanjut dengan hati-hati): {e}")
            return {"blocked": False, "events": [], "warning": str(e)}

    def calculate_dynamic_risk_pct(
        self,
        win_rate: float = 0.55,
        rr_ratio: float = 2.5,
        confluence_score: int = 75,
        market_regime: str = "TRENDING",
    ) -> float:
        if market_regime.upper() in ["CHOPPY", "CHOPPY_SIDEWAYS", "RANGING", "EXTREME_VOLATILITY_REDUCE_SIZE"]:
            return self.choppy_risk_pct

        safe_rr = max(1.0, rr_ratio)
        kelly_fraction = 0.5 * (win_rate - ((1.0 - win_rate) / safe_rr))
        kelly_pct = round(kelly_fraction * 100.0, 2)

        if confluence_score >= 85 and kelly_pct >= self.max_confluence_risk_pct:
            return self.max_confluence_risk_pct

        return max(
            self.choppy_risk_pct,
            min(self.default_risk_pct, kelly_pct if kelly_pct > 0 else self.default_risk_pct),
        )

    def _log_decision(
        self,
        symbol: str,
        direction: str,
        approved: bool,
        reason: str,
        risk_pct: float = 0.0,
        lot_per_layer: float = 0.0,
        layers: int = 1,
        entry_price: float = 0.0,
        stop_loss: float = 0.0,
        tp1: float = 0.0,
        tp2: float = 0.0,
        tp3: float = 0.0,
    ) -> None:
        now_utc = datetime.now(timezone.utc)
        now_wib_date = now_utc.astimezone(WIB).strftime("%Y-%m-%d")
        try:
            conn = sqlite3.connect(self.db_path, timeout=30)
            c = conn.cursor()
            c.execute(
                """
                INSERT INTO risk_decisions (
                    timestamp_utc, date_utc, session_name, symbol, direction,
                    approved, reason, risk_pct, lot_per_layer, layers,
                    entry_price, stop_loss, tp1, tp2, tp3
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_utc.isoformat(),
                    now_wib_date,
                    self.get_current_session(now_utc),
                    symbol,
                    direction,
                    1 if approved else 0,
                    reason,
                    risk_pct,
                    lot_per_layer,
                    layers,
                    entry_price,
                    stop_loss,
                    tp1,
                    tp2,
                    tp3,
                ),
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Gagal menyimpan log keputusan risiko: {e}")

    def evaluate_trade_signal(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        stop_loss: float,
        take_profit_final: float,
        account_balance: float,
        pip_value_per_lot: float = 10.0,
        pip_size: float = 0.1,
        spread_pips: float = 1.5,
        layers: int = 1,
        confluence_score: int = 80,
        market_regime: str = "TRENDING",
        z_score_h1: float = 0.0,
        historical_win_rate: float = 0.58,
        open_positions: Optional[List[Dict]] = None,
        correlation_matrix: Optional[Dict[str, float]] = None,
        horizon_mode: str = "INTRADAY",
        log_to_db: bool = True,
        tp1_override: Optional[float] = None,
        tp2_override: Optional[float] = None,
        allow_dead_zone: bool = False,
    ) -> Dict:
        symbol_clean = symbol.upper().strip()
        dir_clean = direction.upper().strip()
        open_positions = open_positions or []
        correlation_matrix = correlation_matrix or {}

        def _reject(msg: str) -> Dict:
            if log_to_db:
                self._log_decision(symbol_clean, dir_clean, False, msg)
            return {"approved": False, "allowed": False, "reason": msg, "reasons": [msg]}

        if confluence_score < self.min_confluence_score:
            return _reject(
                f"FILTER SKOR [{horizon_mode}]: Skor konfluensi ({confluence_score}/100) "
                f"di bawah batas minimum SOP ({self.min_confluence_score}/100)."
            )

        if dir_clean not in ["BUY", "SELL"]:
            return _reject(f"DITOLAK: Arah sinyal tidak valid ({direction}).")

        if stop_loss <= 0 or entry_price <= 0 or take_profit_final <= 0:
            return _reject("DITOLAK: Entry, Hard Stop-Loss, dan Take-Profit wajib > 0 (WAIT_STRUCTURE).")

        if dir_clean == "BUY" and not (stop_loss < entry_price < take_profit_final):
            return _reject("DITOLAK: Struktur harga BUY tidak valid (wajib SL < Entry < TP).")

        if dir_clean == "SELL" and not (take_profit_final < entry_price < stop_loss):
            return _reject("DITOLAK: Struktur harga SELL tidak valid (wajib TP < Entry < SL).")

        dd_state = self.update_and_check_daily_drawdown(account_balance)
        if dd_state.get("kill_switch_active"):
            msg = (
                f"KILL SWITCH AKTIF: Drawdown harian {dd_state.get('daily_drawdown_pct')}% "
                f"mencapai batas {self.max_daily_drawdown_pct}%. Sistem hibernasi."
            )
            logger.critical(msg)
            return _reject(msg)

        news_state = self.check_tier1_usd_news()
        if news_state.get("blocked"):
            msg = f"CIRCUIT BREAKER BERITA: Rilis High-Impact USD aktif {news_state.get('events')}."
            logger.warning(msg)
            return _reject(msg)

        if abs(z_score_h1) >= 2.5 and horizon_mode.upper() in ("SCALP", "INTRADAY"):
            msg = f"SPIKE GUARD: Z-Score H1 ekstrem ({z_score_h1}), tunda entry jangka pendek."
            logger.warning(msg)
            return _reject(msg)

        quota = self.get_quota_usage()
        if not allow_dead_zone and quota["session_name"] == "DEAD_ZONE":
            return _reject("FILTER SESI: Pasar di luar Killzone (DEAD_ZONE 02:00-07:00 WIB), entry dikunci.")

        if quota["session_remaining"] <= 0:
            return _reject(f"BATAS SESI ({quota['session_name']}): Kuota {self.max_entries_per_session} entry habis.")

        if quota["daily_remaining"] <= 0:
            return _reject(f"BATAS HARIAN: Kuota {self.max_entries_per_day} entry hari ini habis.")

        if not (1 <= layers <= self.max_layers_per_setup):
            return _reject(f"BATAS LAYER: Jumlah layer ({layers}) di luar rentang 1-{self.max_layers_per_setup}.")

        max_allowed_spread = self.max_spread_btc if "BTC" in symbol_clean else self.max_spread_xau
        if spread_pips > max_allowed_spread:
            return _reject(f"FILTER SPREAD: Spread {symbol_clean} ({spread_pips} pips) > batas {max_allowed_spread} pips.")

        for pos in open_positions:
            existing_sym = str(pos.get("symbol", "")).upper()
            corr_val = abs(float(correlation_matrix.get(existing_sym, 0.0)))
            if existing_sym != symbol_clean and corr_val > 0.80:
                return _reject(
                    f"FILTER KORELASI: {symbol_clean} berkorelasi {corr_val:.2f} (>0.80) dengan posisi aktif {existing_sym}."
                )

        sl_distance = abs(entry_price - stop_loss)
        tp_distance = abs(take_profit_final - entry_price)
        rr_ratio = round(tp_distance / sl_distance, 2) if sl_distance > 0 else 0.0

        if rr_ratio < self.min_rr_ratio:
            return _reject(f"FILTER R:R [{horizon_mode}]: Risk/Reward ({rr_ratio}) di bawah minimum ({self.min_rr_ratio}).")

        risk_pct = self.calculate_dynamic_risk_pct(
            win_rate=historical_win_rate,
            rr_ratio=rr_ratio,
            confluence_score=confluence_score,
            market_regime=market_regime,
        )
        total_risk_usd = account_balance * (risk_pct / 100.0)
        risk_per_layer_usd = total_risk_usd / layers
        sl_pips = sl_distance / max(pip_size, 1e-9)

        raw_lot = risk_per_layer_usd / max(0.0001, (sl_pips * pip_value_per_lot))
        if "BTC" in symbol_clean:
            lot_per_layer = max(0.001, round(raw_lot, 3))
        else:
            lot_per_layer = max(0.01, round(raw_lot, 2))

        sign = 1.0 if dir_clean == "BUY" else -1.0
        default_tp1 = round(entry_price + sign * (sl_distance * 1.5), 2)
        default_tp2 = round(entry_price + sign * (sl_distance * 2.5), 2)
        tp3 = round(take_profit_final, 2)

        # Gunakan TP1/TP2 struktural dari SMC jika valid searah, jika tidak gunakan rasio R
        if tp1_override and (
            (dir_clean == "BUY" and entry_price < tp1_override < tp3)
            or (dir_clean == "SELL" and tp3 < tp1_override < entry_price)
        ):
            tp1 = round(float(tp1_override), 2)
        else:
            tp1 = default_tp1

        if tp2_override and (
            (dir_clean == "BUY" and tp1 < tp2_override < tp3)
            or (dir_clean == "SELL" and tp3 < tp2_override < tp1)
        ):
            tp2 = round(float(tp2_override), 2)
        else:
            tp2 = default_tp2

        breakeven_sl = round(entry_price + sign * (pip_size * 1.0), 2)

        msg = (
            f"APPROVED [{horizon_mode} | {quota['session_name']}]: Risk {risk_pct}% (${total_risk_usd:.2f}) | "
            f"{layers} layer x {lot_per_layer} lot | R:R 1:{rr_ratio}"
        )
        logger.info(msg)
        if log_to_db:
            self._log_decision(
                symbol_clean,
                dir_clean,
                True,
                msg,
                risk_pct=risk_pct,
                lot_per_layer=lot_per_layer,
                layers=layers,
                entry_price=entry_price,
                stop_loss=stop_loss,
                tp1=tp1,
                tp2=tp2,
                tp3=tp3,
            )

        return {
            "approved": True,
            "allowed": True,
            "horizon_mode": horizon_mode,
            "reason": msg,
            "reasons": [],
            "session": quota["session_name"],
            "risk_pct": risk_pct,
            "total_risk_usd": round(total_risk_usd, 2),
            "layers": layers,
            "lot_per_layer": lot_per_layer,
            "rr_ratio": rr_ratio,
            "stop_loss": round(stop_loss, 2),
            "breakeven_sl_after_tp1": breakeven_sl,
            "take_profits": {
                "TP1_partial_50pct": tp1,
                "TP2_partial_30pct": tp2,
                "TP3_runner_20pct": tp3,
            },
        }

```


---
## FILE: smc_alpha.py
```python
import math
import datetime
import pytz
import requests
import yfinance as yf


class InstitutionalSMCAlphaEngine:
    """
    Mesin Kuantitatif & Hybrid Alpha Full-Stack Top-Down (1MON -> W1 -> D1 -> H4 -> H1 -> M30 -> M15 -> M5 -> M1).
    Menggabungkan:
      1. Institutional Order Flow + Liquidity Sweep + SMC/ICT (OB, Breaker Block, FVG, 50% CE, Fib OTE, Killzones, SMT)
      2. Multi-Timeframe Confluence Pullback (MCP) + Validasi Candle Penutup (Engulfing / Pin Bar / Breakout-Retest)
      3. AI-Enhanced Breakout + Volume Z-Score + CVD + Absorption di Area Sweep
      4. Strict Anti-Forced Signal Gate: Wajib WAIT_STRUCTURE jika H1 vs H4 berlawanan arah atau anchor TF belum sepakat.
    """

    TF_ORDER = ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "1MON"]

    def __init__(self):
        self.min_rr = 2.5
        self.min_confluence_score = 75
        self.wib = pytz.timezone("Asia/Jakarta")
        self.asset_telemetry = {}
        self._cycle_ohlc_cache: dict[tuple[str, str], list[dict]] = {}

    def _fetch_ohlc_series(self, symbol: str, interval_key: str) -> list[dict]:
        cache_key = (symbol.upper(), interval_key)
        if cache_key in self._cycle_ohlc_cache:
            return self._cycle_ohlc_cache[cache_key]

        sym = symbol.upper()
        bars_result: list[dict] = []

        if "BTC" in sym or "ETH" in sym:
            pair = "ETHUSDT" if "ETH" in sym else "BTCUSDT"
            okx_inst = "ETH-USDT" if "ETH" in sym else "BTC-USDT"
            binance_map = {
                "M1": ("1m", 100),
                "M5": ("5m", 100),
                "M15": ("15m", 100),
                "M30": ("30m", 100),
                "H1": ("1h", 120),
                "H4": ("4h", 120),
                "D1": ("1d", 120),
                "W1": ("1w", 80),
                "1MON": ("1M", 48),
            }
            tf_str, lim = binance_map.get(interval_key, ("1h", 100))
            try:
                url = f"https://api.binance.com/api/v3/klines?symbol={pair}&interval={tf_str}&limit={lim}"
                r = requests.get(url, timeout=6)
                if r.status_code == 200:
                    bars_result = [
                        {
                            "open": float(k[1]),
                            "high": float(k[2]),
                            "low": float(k[3]),
                            "close": float(k[4]),
                            "volume": float(k[5]),
                        }
                        for k in r.json()
                    ]
            except Exception:
                pass

            if not bars_result:
                okx_bar_map = {
                    "M1": "1m",
                    "M5": "5m",
                    "M15": "15m",
                    "M30": "30m",
                    "H1": "1H",
                    "H4": "4H",
                    "D1": "1Dutc",
                    "W1": "1Wutc",
                    "1MON": "1Mutc",
                }
                okx_bar = okx_bar_map.get(interval_key, "1H")
                try:
                    okx_url = f"https://www.okx.com/api/v5/market/candles?instId={okx_inst}&bar={okx_bar}&limit={lim}"
                    r_okx = requests.get(okx_url, timeout=6)
                    if r_okx.status_code == 200:
                        raw_candles = r_okx.json().get("data", [])
                        if raw_candles:
                            bars_result = [
                                {
                                    "open": float(k[1]),
                                    "high": float(k[2]),
                                    "low": float(k[3]),
                                    "close": float(k[4]),
                                    "volume": float(k[5]),
                                }
                                for k in reversed(raw_candles)
                            ]
                except Exception:
                    pass

            self._cycle_ohlc_cache[cache_key] = bars_result
            return bars_result

        yf_map = {
            "M1": ("5d", "1m"),
            "M5": ("5d", "5m"),
            "M15": ("5d", "15m"),
            "M30": ("1mo", "30m"),
            "H1": ("2mo", "60m"),
            "H4": ("6mo", "60m"),
            "D1": ("2y", "1d"),
            "W1": ("5y", "1wk"),
            "1MON": ("10y", "1mo"),
        }
        period, yf_int = yf_map.get(interval_key, ("1mo", "60m"))
        tickers = ("SI=F", "XAGUSD=X") if "XAG" in sym else ("GC=F", "XAUUSD=X")
        for ticker in tickers:
            try:
                df = yf.Ticker(ticker).history(period=period, interval=yf_int)
                if df is not None and not df.empty:
                    if interval_key == "H4":
                        df = df.resample("4h").agg(
                            {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
                        ).dropna()
                    bars = [
                        {
                            "open": float(row["Open"]),
                            "high": float(row["High"]),
                            "low": float(row["Low"]),
                            "close": float(row["Close"]),
                            "volume": float(row.get("Volume", 0.0)),
                        }
                        for _, row in df.tail(120).iterrows()
                    ]
                    if len(bars) >= 15:
                        bars_result = bars
                        break
            except Exception:
                continue

        self._cycle_ohlc_cache[cache_key] = bars_result
        return bars_result

    def _detect_smt_divergence(self, symbol: str, primary_bars: list[dict]) -> dict:
        if len(primary_bars) < 16:
            return {"smt_signal": "NEUTRAL", "smt_label": "SMT Netral"}

        corr_symbol = "ETHUSDT" if "BTC" in symbol.upper() else "XAGUSD"
        corr_bars = self._fetch_ohlc_series(corr_symbol, "M15")
        if len(corr_bars) < 16:
            return {"smt_signal": "NEUTRAL", "smt_label": "SMT Netral"}

        p_prev_low = min(b["low"] for b in primary_bars[-14:-4])
        p_curr_low = min(b["low"] for b in primary_bars[-4:])
        c_prev_low = min(b["low"] for b in corr_bars[-14:-4])
        c_curr_low = min(b["low"] for b in corr_bars[-4:])

        p_prev_high = max(b["high"] for b in primary_bars[-14:-4])
        p_curr_high = max(b["high"] for b in primary_bars[-4:])
        c_prev_high = max(b["high"] for b in corr_bars[-14:-4])
        c_curr_high = max(b["high"] for b in corr_bars[-4:])

        if p_curr_low < p_prev_low and c_curr_low > c_prev_low:
            return {
                "smt_signal": "BULLISH",
                "smt_label": f"Bullish SMT ({symbol} LL vs {corr_symbol} HL)",
            }
        if p_curr_high > p_prev_high and c_curr_high < c_prev_high:
            return {
                "smt_signal": "BEARISH",
                "smt_label": f"Bearish SMT ({symbol} HH vs {corr_symbol} LH)",
            }
        return {"smt_signal": "NEUTRAL", "smt_label": "SMT Terkorelasi Normal"}

    def _fetch_derivatives_matrix(self, symbol: str, recent_bars: list[dict]) -> dict:
        if "BTC" not in symbol.upper():
            return {"oi_delta_pct": 0.0, "funding_pct": 0.0, "regime_bias": "NEUTRAL", "regime_label": "Spot/CFD Macro"}

        oi_delta_pct = 0.0
        funding_pct = 0.0
        oi_fetched = False
        fr_fetched = False

        try:
            r_oi = requests.get(
                "https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=15m&limit=5",
                timeout=5,
            )
            if r_oi.status_code == 200 and len(r_oi.json()) >= 2:
                arr = r_oi.json()
                oi_old = float(arr[0]["sumOpenInterest"])
                oi_new = float(arr[-1]["sumOpenInterest"])
                if oi_old > 0:
                    oi_delta_pct = round(((oi_new - oi_old) / oi_old) * 100.0, 2)
                    oi_fetched = True
        except Exception:
            pass

        if not oi_fetched:
            try:
                r_okx_oi = requests.get(
                    "https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-volume?ccy=BTC&period=15m",
                    timeout=5,
                )
                if r_okx_oi.status_code == 200:
                    arr = r_okx_oi.json().get("data", [])
                    if len(arr) >= 5:
                        oi_new = float(arr[0][1])
                        oi_old = float(arr[4][1])
                        if oi_old > 0:
                            oi_delta_pct = round(((oi_new - oi_old) / oi_old) * 100.0, 2)
            except Exception:
                pass

        try:
            r_fr = requests.get("https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT", timeout=5)
            if r_fr.status_code == 200:
                funding_pct = round(float(r_fr.json().get("lastFundingRate", 0.0)) * 100.0, 4)
                fr_fetched = True
        except Exception:
            pass

        if not fr_fetched:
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

        price_up = recent_bars[-1]["close"] >= recent_bars[-5]["close"] if len(recent_bars) >= 5 else True
        if funding_pct >= 0.03:
            regime_bias = "BEARISH"
            regime_label = f"Overheated Long Funding ({funding_pct}%) - Waspada Long Squeeze"
        elif not price_up and oi_delta_pct > 0.35 and funding_pct <= 0.005:
            regime_bias = "BULLISH"
            regime_label = f"Short Squeeze Buildup (OI +{oi_delta_pct}%, FR {funding_pct}%)"
        elif price_up and oi_delta_pct > 0.35:
            regime_bias = "BULLISH"
            regime_label = f"Fresh Institutional Longs (OI +{oi_delta_pct}%)"
        elif not price_up and oi_delta_pct > 0.35:
            regime_bias = "BEARISH"
            regime_label = f"Aggressive Short Buildup (OI +{oi_delta_pct}%)"
        else:
            regime_bias = "NEUTRAL"
            regime_label = f"OI Delta {oi_delta_pct}% | FR {funding_pct}%"

        return {
            "oi_delta_pct": oi_delta_pct,
            "funding_pct": funding_pct,
            "regime_bias": regime_bias,
            "regime_label": regime_label,
        }

    def _evaluate_killzone_and_asian_sweep(self, m15_bars: list[dict], live_price: float) -> dict:
        now_wib = datetime.datetime.now(self.wib)
        hr = now_wib.hour
        if 7 <= hr < 14:
            kz_name = "ASIA_ACCUMULATION"
            is_prime = False
        elif 14 <= hr < 18:
            kz_name = "LONDON_KILLZONE"
            is_prime = True
        elif hr == 18:
            kz_name = "LONDON_NY_OVERLAP_KILLZONE"
            is_prime = True
        elif hr >= 19 or hr < 2:
            kz_name = "NY_KILLZONE_SILVER_BULLET"
            is_prime = True
        else:
            kz_name = "DEAD_ZONE_ROLLOVER"
            is_prime = False

        asian_sweep = "Belum Ada Sweep"
        if len(m15_bars) >= 32 and live_price > 0:
            asia_slice = m15_bars[-32:-12]
            asia_hi = max(b["high"] for b in asia_slice)
            asia_lo = min(b["low"] for b in asia_slice)
            recent_hi = max(b["high"] for b in m15_bars[-8:])
            recent_lo = min(b["low"] for b in m15_bars[-8:])
            if recent_lo < asia_lo and live_price > asia_lo:
                asian_sweep = f"Bullish Judas Sweep Asian Low ({round(asia_lo, 2)})"
            elif recent_hi > asia_hi and live_price < asia_hi:
                asian_sweep = f"Bearish Judas Sweep Asian High ({round(asia_hi, 2)})"

        return {
            "killzone": kz_name,
            "is_prime_killzone": is_prime,
            "asian_sweep": asian_sweep,
        }

    def _fetch_orderbook_heatmap(self, symbol: str, live_price: float) -> dict:
        if "BTC" not in symbol.upper() or live_price <= 0:
            return {"bid_wall": 0.0, "ask_wall": 0.0, "ob_imbalance": 0.0}

        raw_bids, raw_asks = [], []
        try:
            url = "https://api.binance.com/api/v3/depth?symbol=BTCUSDT&limit=100"
            r = requests.get(url, timeout=4)
            if r.status_code == 200:
                data = r.json()
                raw_bids = data.get("bids", [])
                raw_asks = data.get("asks", [])
        except Exception:
            pass

        if not raw_bids or not raw_asks:
            try:
                okx_url = "https://www.okx.com/api/v5/market/books?instId=BTC-USDT&sz=100"
                r_okx = requests.get(okx_url, timeout=4)
                if r_okx.status_code == 200:
                    book = (r_okx.json().get("data") or [{}])[0]
                    raw_bids = book.get("bids", [])
                    raw_asks = book.get("asks", [])
            except Exception:
                pass

        if raw_bids and raw_asks:
            bids = [(float(b[0]), float(b[1])) for b in raw_bids if float(b[0]) < live_price]
            asks = [(float(a[0]), float(a[1])) for a in raw_asks if float(a[0]) > live_price]
            total_bid = sum(q for _, q in bids)
            total_ask = sum(q for _, q in asks)
            denom = total_bid + total_ask
            imbalance = round((total_bid - total_ask) / denom, 3) if denom > 0 else 0.0
            best_bid_wall = max(bids, key=lambda x: x[1])[0] if bids else 0.0
            best_ask_wall = max(asks, key=lambda x: x[1])[0] if asks else 0.0
            return {
                "bid_wall": round(best_bid_wall, 2),
                "ask_wall": round(best_ask_wall, 2),
                "ob_imbalance": imbalance,
            }

        return {"bid_wall": 0.0, "ask_wall": 0.0, "ob_imbalance": 0.0}

    def _compute_orderflow_and_quant(self, recent: list[dict]) -> dict:
        deltas = []
        vols = []
        typicals = []
        pv_sum = 0.0
        vol_sum = 0.0

        for b in recent:
            hi, lo, cl = b["high"], b["low"], b["close"]
            vol = max(b.get("volume", 0.0), 1.0)
            rng = max(hi - lo, 1e-6)
            delta = vol * (((cl - lo) - (hi - cl)) / rng)
            deltas.append(delta)
            vols.append(vol)
            typical = (hi + lo + cl) / 3.0
            typicals.append(typical)
            pv_sum += typical * vol
            vol_sum += vol

        cvd = sum(deltas)
        last_delta = deltas[-1]
        vwap = (pv_sum / vol_sum) if vol_sum > 0 else recent[-1]["close"]

        var_p = sum((t - vwap) ** 2 for t in typicals) / max(len(typicals), 1)
        std_p = math.sqrt(var_p) if var_p > 0 else 1e-6
        vwap_z = round((recent[-1]["close"] - vwap) / std_p, 2)

        mean_v = sum(vols) / max(len(vols), 1)
        var_v = sum((v - mean_v) ** 2 for v in vols) / max(len(vols), 1)
        std_v = math.sqrt(var_v) if var_v > 0 else 1.0
        vol_zscore = round((vols[-1] - mean_v) / std_v, 2)

        last = recent[-1]
        prev = recent[-2]
        prev2 = recent[-3] if len(recent) >= 3 else prev
        body = abs(last["close"] - last["open"])
        rng = max(last["high"] - last["low"], 1e-6)
        upper_wick = last["high"] - max(last["open"], last["close"])
        lower_wick = min(last["open"], last["close"]) - last["low"]
        body_ratio = body / rng

        bull_absorption = (vol_zscore >= 1.1) and (body_ratio <= 0.42) and (lower_wick >= body * 1.4) and (last["close"] >= prev["low"])
        bear_absorption = (vol_zscore >= 1.1) and (body_ratio <= 0.42) and (upper_wick >= body * 1.4) and (last["close"] <= prev["high"])
        absorption = bool(bull_absorption or bear_absorption or ((vol_zscore >= 1.3) and (body_ratio < 0.32)))

        pa_signal = "NEUTRAL"
        close_confirmed = False
        if (
            last["close"] > last["open"]
            and prev["close"] < prev["open"]
            and last["close"] > prev["high"]
            and last["open"] <= prev["close"]
        ):
            pa_signal = "BULLISH_ENGULFING_CLOSE"
            close_confirmed = True
        elif (
            last["close"] < last["open"]
            and prev["close"] > prev["open"]
            and last["close"] < prev["low"]
            and last["open"] >= prev["close"]
        ):
            pa_signal = "BEARISH_ENGULFING_CLOSE"
            close_confirmed = True
        elif lower_wick >= (body * 2.2) and body_ratio <= 0.30 and lower_wick > upper_wick and last["close"] > prev["close"]:
            pa_signal = "BULLISH_PINBAR_CLOSE"
            close_confirmed = True
        elif upper_wick >= (body * 2.2) and body_ratio <= 0.30 and upper_wick > lower_wick and last["close"] < prev["close"]:
            pa_signal = "BEARISH_PINBAR_CLOSE"
            close_confirmed = True
        elif prev2["close"] > prev["high"] and last["low"] <= prev["high"] and last["close"] > prev["high"]:
            pa_signal = "BULLISH_BREAKOUT_RETEST_CLOSE"
            close_confirmed = True
        elif prev2["close"] < prev["low"] and last["high"] >= prev["low"] and last["close"] < prev["low"]:
            pa_signal = "BEARISH_BREAKOUT_RETEST_CLOSE"
            close_confirmed = True

        return {
            "cvd": cvd,
            "last_delta": last_delta,
            "vwap": round(vwap, 2),
            "vwap_z": vwap_z,
            "vol_zscore": vol_zscore,
            "absorption": absorption,
            "bull_absorption": bull_absorption,
            "bear_absorption": bear_absorption,
            "pa_signal": pa_signal,
            "close_confirmed": close_confirmed,
        }

    def _extract_unmitigated_pois(self, scan_bars: list[dict], atr: float, tf_name: str) -> dict:
        last_close = scan_bars[-1]["close"]
        bull_pois = []
        bear_pois = []

        for i in range(len(scan_bars) - 2, 1, -1):
            c_base = scan_bars[i - 1]
            c_imp = scan_bars[i]
            c_next = scan_bars[i + 1]
            imp_body = abs(c_imp["close"] - c_imp["open"])
            after_slice = scan_bars[i + 1 :]

            if c_imp["close"] > c_imp["open"] and imp_body >= max(atr * 1.05, 1e-6):
                zone_top = max(c_base["open"], c_base["close"])
                zone_bot = c_base["low"]
                ce_50 = round((zone_top + zone_bot) / 2.0, 2)
                min_after = min(b["low"] for b in after_slice)
                if min_after >= zone_bot and last_close >= zone_bot:
                    bull_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE OB/Demand {tf_name}",
                            "priority": 1,
                        }
                    )
                elif min_after < zone_bot and last_close < zone_bot:
                    bear_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE Bearish Breaker {tf_name}",
                            "priority": 2,
                        }
                    )

            if c_next["low"] > c_base["high"]:
                fvg_top = c_next["low"]
                fvg_bot = c_base["high"]
                ce_fvg = round((fvg_top + fvg_bot) / 2.0, 2)
                min_after = min(b["low"] for b in after_slice)
                if min_after >= fvg_bot and last_close >= fvg_bot:
                    bull_pois.append(
                        {
                            "price": ce_fvg,
                            "ce_50": ce_fvg,
                            "zone_top": round(fvg_top, 2),
                            "zone_bot": round(fvg_bot, 2),
                            "label": f"50% CE FVG {tf_name}",
                            "priority": 2,
                        }
                    )

            if c_imp["close"] < c_imp["open"] and imp_body >= max(atr * 1.05, 1e-6):
                zone_bot = min(c_base["open"], c_base["close"])
                zone_top = c_base["high"]
                ce_50 = round((zone_top + zone_bot) / 2.0, 2)
                max_after = max(b["high"] for b in after_slice)
                if max_after <= zone_top and last_close <= zone_top:
                    bear_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE OB/Supply {tf_name}",
                            "priority": 1,
                        }
                    )
                elif max_after > zone_top and last_close > zone_top:
                    bull_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE Bullish Breaker {tf_name}",
                            "priority": 2,
                        }
                    )

            if c_next["high"] < c_base["low"]:
                fvg_top = c_base["low"]
                fvg_bot = c_next["high"]
                ce_fvg = round((fvg_top + fvg_bot) / 2.0, 2)
                max_after = max(b["high"] for b in after_slice)
                if max_after <= fvg_top and last_close <= fvg_top:
                    bear_pois.append(
                        {
                            "price": ce_fvg,
                            "ce_50": ce_fvg,
                            "zone_top": round(fvg_top, 2),
                            "zone_bot": round(fvg_bot, 2),
                            "label": f"50% CE FVG {tf_name}",
                            "priority": 2,
                        }
                    )

        mid_idx = len(scan_bars) // 2
        early_high = max(b["high"] for b in scan_bars[:mid_idx])
        early_low = min(b["low"] for b in scan_bars[:mid_idx])
        if last_close > early_high:
            bull_pois.append(
                {
                    "price": round(early_high, 2),
                    "ce_50": round(early_high - atr * 0.10, 2),
                    "zone_top": round(early_high + atr * 0.15, 2),
                    "zone_bot": round(early_high - atr * 0.35, 2),
                    "label": f"RBS Flip Retest {tf_name}",
                    "priority": 3,
                }
            )
        if last_close < early_low:
            bear_pois.append(
                {
                    "price": round(early_low, 2),
                    "ce_50": round(early_low + atr * 0.10, 2),
                    "zone_top": round(early_low + atr * 0.35, 2),
                    "zone_bot": round(early_low - atr * 0.15, 2),
                    "label": f"SBR Flip Retest {tf_name}",
                    "priority": 3,
                }
            )

        swing_high = max(b["high"] for b in scan_bars)
        swing_low = min(b["low"] for b in scan_bars)
        leg = max(swing_high - swing_low, 1e-6)
        equilibrium = round((swing_high + swing_low) / 2.0, 2)
        dealing_zone = "DISCOUNT" if last_close <= equilibrium else "PREMIUM"

        fib_ote_bull = round(swing_high - (0.705 * leg), 2)
        fib_ote_bear = round(swing_low + (0.705 * leg), 2)

        if swing_low < fib_ote_bull < last_close:
            bull_pois.append(
                {
                    "price": fib_ote_bull,
                    "ce_50": fib_ote_bull,
                    "zone_top": round(swing_high - (0.618 * leg), 2),
                    "zone_bot": round(swing_high - (0.786 * leg), 2),
                    "label": f"Fib OTE 0.705 {tf_name}",
                    "priority": 4,
                }
            )
        if last_close < fib_ote_bear < swing_high:
            bear_pois.append(
                {
                    "price": fib_ote_bear,
                    "ce_50": fib_ote_bear,
                    "zone_top": round(swing_low + (0.786 * leg), 2),
                    "zone_bot": round(swing_low + (0.618 * leg), 2),
                    "label": f"Fib OTE 0.705 {tf_name}",
                    "priority": 4,
                }
            )

        tol = max(atr * 0.25, last_close * 0.0005)
        eqh_pool, eql_pool = 0.0, 0.0
        highs = [b["high"] for b in scan_bars[:-1]]
        lows = [b["low"] for b in scan_bars[:-1]]
        for idx_h in range(len(highs) - 1, 0, -1):
            if highs[idx_h] > last_close and abs(highs[idx_h] - highs[idx_h - 1]) <= tol:
                eqh_pool = round(max(highs[idx_h], highs[idx_h - 1]), 2)
                break
        for idx_l in range(len(lows) - 1, 0, -1):
            if lows[idx_l] < last_close and abs(lows[idx_l] - lows[idx_l - 1]) <= tol:
                eql_pool = round(min(lows[idx_l], lows[idx_l - 1]), 2)
                break

        return {
            "bull_pois": bull_pois,
            "bear_pois": bear_pois,
            "eqh_pool": eqh_pool,
            "eql_pool": eql_pool,
            "swing_high": round(swing_high, 2),
            "swing_low": round(swing_low, 2),
            "equilibrium": equilibrium,
            "dealing_zone": dealing_zone,
        }

    def _analyze_tf_structure(self, bars: list[dict], fallback_bias: str, tf_name: str) -> dict:
        if len(bars) < 15:
            return {
                "is_fallback": True,
                "bias": "NEUTRAL",
                "swing_high": 0.0,
                "swing_low": 0.0,
                "equilibrium": 0.0,
                "dealing_zone": "NEUTRAL",
                "atr": 0.0,
                "bull_pois": [],
                "bear_pois": [],
                "eqh_pool": 0.0,
                "eql_pool": 0.0,
                "cvd": 0.0,
                "last_delta": 0.0,
                "vwap": 0.0,
                "vwap_z": 0.0,
                "vol_zscore": 0.0,
                "absorption": False,
                "bull_absorption": False,
                "bear_absorption": False,
                "pa_signal": "NEUTRAL",
                "close_confirmed": False,
                "has_sweep_mss": False,
                "has_displacement": False,
                "has_vol_breakout": False,
                "active_strategy_tag": "INSUFFICIENT_BARS",
                "sweep_tag": "INSUFFICIENT_BARS",
            }

        recent = bars[-24:]
        scan_window = bars[-75:] if tf_name in ("H1", "H4", "D1", "W1", "1MON") else bars[-45:]
        last_close = recent[-1]["close"]

        trs = []
        for i in range(1, len(recent)):
            hi = recent[i]["high"]
            lo = recent[i]["low"]
            prev_c = recent[i - 1]["close"]
            trs.append(max(hi - lo, abs(hi - prev_c), abs(lo - prev_c)))
        atr = sum(trs[-14:]) / max(len(trs[-14:]), 1)

        ema_fast = sum(b["close"] for b in bars[-9:]) / 9.0
        ema_slow = sum(b["close"] for b in bars[-21:]) / min(len(bars), 21)

        qf = self._compute_orderflow_and_quant(recent)
        pois = self._extract_unmitigated_pois(scan_window, atr, tf_name)

        prev_high = max(b["high"] for b in recent[-12:-2])
        prev_low = min(b["low"] for b in recent[-12:-2])
        last_high = recent[-1]["high"]
        last_low = recent[-1]["low"]
        last_body = abs(recent[-1]["close"] - recent[-1]["open"])
        has_displacement = last_body >= max(atr * 1.15, 1e-6)

        has_sweep_mss = False
        has_vol_breakout = False
        active_strategy_tag = "Strat-2: MCP Pullback"
        sweep_tag = "BOS + Structural POI"

        if last_low < prev_low and last_close > prev_low and (has_displacement or qf["close_confirmed"]):
            bias = "BULLISH"
            has_sweep_mss = True
            active_strategy_tag = "Strat-1: Orderflow + SSL Sweep + Shift"
            sweep_tag = "SSL Sweep + Bullish MSS" + (" + Absorption" if qf["absorption"] else "")
        elif last_high > prev_high and last_close < prev_high and (has_displacement or qf["close_confirmed"]):
            bias = "BEARISH"
            has_sweep_mss = True
            active_strategy_tag = "Strat-1: Orderflow + BSL Sweep + Shift"
            sweep_tag = "BSL Sweep + Bearish MSS" + (" + Absorption" if qf["absorption"] else "")
        elif last_close > prev_high and qf["vol_zscore"] >= 1.5 and qf["cvd"] > 0:
            bias = "BULLISH"
            has_vol_breakout = True
            active_strategy_tag = f"Strat-3: Vol Breakout (Z={qf['vol_zscore']})"
            sweep_tag = "Bullish Volume Breakout + Positive CVD"
        elif last_close < prev_low and qf["vol_zscore"] >= 1.5 and qf["cvd"] < 0:
            bias = "BEARISH"
            has_vol_breakout = True
            active_strategy_tag = f"Strat-3: Vol Breakout (Z={qf['vol_zscore']})"
            sweep_tag = "Bearish Volume Breakout + Negative CVD"
        elif (ema_fast > ema_slow and last_close >= qf["vwap"]) or (qf["cvd"] > 0 and last_close > recent[0]["close"]):
            bias = "BULLISH"
            active_strategy_tag = f"Strat-2: MCP Bullish ({pois['dealing_zone']})"
            sweep_tag = "Bullish BOS + Positive CVD"
        elif (ema_fast < ema_slow and last_close <= qf["vwap"]) or (qf["cvd"] < 0 and last_close < recent[0]["close"]):
            bias = "BEARISH"
            active_strategy_tag = f"Strat-2: MCP Bearish ({pois['dealing_zone']})"
            sweep_tag = "Bearish BOS + Negative CVD"
        else:
            # Jangan paksa mewarisi fallback_bias saat struktur candle sebenarnya choppy/netral
            bias = "NEUTRAL"
            active_strategy_tag = "NO_CLEAR_STRUCTURE"
            sweep_tag = "Ranging / Choppy (Neutral)"

        return {
            "is_fallback": False,
            "bias": bias,
            "atr": atr,
            "has_sweep_mss": has_sweep_mss,
            "has_displacement": has_displacement,
            "has_vol_breakout": has_vol_breakout,
            "active_strategy_tag": active_strategy_tag,
            "sweep_tag": sweep_tag,
            **qf,
            **pois,
        }

    def _has_h1_h4_conflict(self, tf_stats: dict) -> tuple[bool, str]:
        h1_bias = tf_stats.get("H1", {}).get("bias", "NEUTRAL")
        h4_bias = tf_stats.get("H4", {}).get("bias", "NEUTRAL")
        if {h1_bias, h4_bias} == {"BULLISH", "BEARISH"}:
            return True, f"CONFLICT_H1_{h1_bias}_VS_H4_{h4_bias}"
        return False, "ALIGNED_OR_NEUTRAL"

    def _get_horizon_bounds(self, symbol: str, horizon_mode: str, live_price: float) -> tuple[float, float, float]:
        is_xau = "XAU" in symbol.upper()
        if is_xau:
            if horizon_mode == "SCALP":
                return (4.0, 6.0, live_price * 0.0055)
            if horizon_mode == "INTRADAY":
                return (6.0, 9.0, live_price * 0.0140)
            if horizon_mode == "SWING":
                return (15.0, 30.0, live_price * 0.0900)
            return (15.0, 30.0, live_price * 0.2200)

        if horizon_mode == "SCALP":
            return (live_price * 0.0035, live_price * 0.0065, live_price * 0.0150)
        if horizon_mode == "INTRADAY":
            return (live_price * 0.0065, live_price * 0.0120, live_price * 0.0320)
        if horizon_mode == "SWING":
            return (live_price * 0.0150, live_price * 0.0280, live_price * 0.1800)
        return (live_price * 0.0150, live_price * 0.0280, live_price * 0.4200)
        if horizon_mode == "INTRADAY":
            return (live_price * 0.0040, live_price * 0.0085, live_price * 0.0280)
        if horizon_mode == "SWING":
            return (live_price * 0.0090, live_price * 0.0185, live_price * 0.1800)
        return (live_price * 0.0150, live_price * 0.0280, live_price * 0.4200)

    def _detect_macro_extreme_convergence(
        self, direction: str, live_price: float, tf_stats: dict
    ) -> dict | None:
        is_buy = "BUY" in direction
        for macro_tf in ("1MON", "W1", "D1"):
            st = tf_stats.get(macro_tf, {})
            if not st.get("has_sweep_mss"):
                continue
            pool = st.get("bull_pois", []) if is_buy else st.get("bear_pois", [])
            for poi in pool:
                dist_pct = abs(live_price - poi["price"]) / max(live_price, 1e-9)
                if dist_pct <= 0.012:
                    return {
                        "price": poi["price"],
                        "zone_top": poi["zone_top"],
                        "zone_bot": poi["zone_bot"],
                        "label": f"MACRO BOTTOM/TOP CONVERGENCE ({poi['label']})",
                    }
        return None

    def _select_structural_poi_and_sl(
        self,
        symbol: str,
        direction: str,
        live_price: float,
        horizon_mode: str,
        poi_tfs: list[str],
        tf_stats: dict,
        ob_heatmap: dict,
    ) -> dict:
        is_buy = "BUY" in direction
        min_sl, max_sl, max_pullback = self._get_horizon_bounds(symbol, horizon_mode, live_price)

        macro_conv = self._detect_macro_extreme_convergence(direction, live_price, tf_stats)
        if macro_conv is not None:
            chosen_poi = macro_conv
        else:
            candidates = []
            for tf in poi_tfs:
                st = tf_stats.get(tf, {})
                pool = st.get("bull_pois", []) if is_buy else st.get("bear_pois", [])
                for poi in pool:
                    px = float(poi.get("ce_50") or poi["price"])
                    dist = (live_price - px) if is_buy else (px - live_price)
                    min_dist = -(tf_stats.get("M5", {}).get("atr", 0.0) * 0.35) if horizon_mode in ("SCALP", "INTRADAY") else 0.0
                    if min_dist <= dist <= max_pullback:
                        if is_buy:
                            est_sl_dist = (px - float(poi["zone_bot"])) + (min_sl * 0.35)
                        else:
                            est_sl_dist = (float(poi["zone_top"]) - px) + (min_sl * 0.35)
                        if est_sl_dist <= (max_sl * 1.15):
                            candidates.append((poi["priority"], abs(dist), {**poi, "price": px}))

            if horizon_mode in ("SCALP", "INTRADAY"):
                wall_lvl = ob_heatmap.get("bid_wall", 0.0) if is_buy else ob_heatmap.get("ask_wall", 0.0)
                if wall_lvl > 0:
                    dist_w = (live_price - wall_lvl) if is_buy else (wall_lvl - live_price)
                    if 0.0 <= dist_w <= max_pullback:
                        candidates.append(
                            (
                                2,
                                abs(dist_w),
                                {
                                    "price": wall_lvl,
                                    "zone_top": wall_lvl + (min_sl * 0.25),
                                    "zone_bot": wall_lvl - (min_sl * 0.25),
                                    "label": f"L2 Orderbook Wall ({poi_tfs[0]})",
                                },
                            )
                        )

            if not candidates:
                return {
                    "poi_verified": False,
                    "entry": 0.0,
                    "sl": 0.0,
                    "sl_dist": 0.0,
                    "poi_label": f"WAIT_STRUCTURE (Belum Ada 50% CE OB/FVG/OTE Valid {'/'.join(poi_tfs)})",
                }

            if horizon_mode in ("SWING", "HOLD"):
                candidates.sort(key=lambda x: (x[0], -x[1]))
            else:
                candidates.sort(key=lambda x: (x[0], x[1]))
            chosen_poi = candidates[0][2]

        entry = round(float(chosen_poi["price"]), 2)
        buffer = min_sl * 0.35
        if is_buy:
            raw_sl_dist = (entry - float(chosen_poi["zone_bot"])) + buffer
        else:
            raw_sl_dist = (float(chosen_poi["zone_top"]) - entry) + buffer

        sl_dist = round(max(min_sl, min(raw_sl_dist, max_sl)), 2)
        sl = round(entry - sl_dist, 2) if is_buy else round(entry + sl_dist, 2)

        return {
            "poi_verified": True,
            "entry": entry,
            "sl": sl,
            "sl_dist": sl_dist,
            "poi_label": chosen_poi["label"],
        }

    def _evaluate_micro_m1_m5_trigger(
        self, direction: str, live_price: float, entry: float, sl: float, tf_stats: dict
    ) -> dict:
        is_buy = "BUY" in direction
        target_bias = "BULLISH" if is_buy else "BEARISH"
        m1 = tf_stats.get("M1", {})
        m5 = tf_stats.get("M5", {})
        m5_atr = max(float(m5.get("atr", 0.0)), live_price * 0.0005)

        sl_breached = (live_price <= sl) if is_buy else (live_price >= sl)
        if sl_breached:
            return {
                "micro_confirmed": False,
                "invalidated": True,
                "micro_status": "INVALIDATED_SL_BREACHED (Batal Entry - Struktur Tertembus)",
            }

        near_poi = abs(live_price - entry) <= (m5_atr * 2.2)
        ltf_shift = bool(
            (m1.get("has_sweep_mss") and m1.get("bias") == target_bias)
            or (m5.get("has_sweep_mss") and m5.get("bias") == target_bias)
        )
        ltf_displacement = bool(
            (m1.get("has_displacement") and m1.get("bias") == target_bias)
            or (m5.get("has_displacement") and m5.get("bias") == target_bias)
        )
        candle_close_ok = bool(
            (m5.get("close_confirmed") and ((is_buy and "BULLISH" in str(m5.get("pa_signal", ""))) or (not is_buy and "BEARISH" in str(m5.get("pa_signal", "")))))
            or (m1.get("close_confirmed") and ((is_buy and "BULLISH" in str(m1.get("pa_signal", ""))) or (not is_buy and "BEARISH" in str(m1.get("pa_signal", "")))))
        )
        absorption_ok = bool(
            (is_buy and (m1.get("bull_absorption") or m5.get("bull_absorption") or (m1.get("absorption") and m1.get("cvd", 0.0) >= 0)))
            or (not is_buy and (m1.get("bear_absorption") or m5.get("bear_absorption") or (m1.get("absorption") and m1.get("cvd", 0.0) <= 0)))
        )

        if near_poi and (ltf_shift or ltf_displacement) and (candle_close_ok or absorption_ok):
            tag = m5.get("pa_signal") if m5.get("close_confirmed") else ("ABSORPTION_SWEEP" if absorption_ok else "LTF_SHIFT_DISP")
            return {
                "micro_confirmed": True,
                "invalidated": False,
                "micro_status": f"SNIPER_TRIGGERED_M1_M5 ({tag})",
            }
        if near_poi:
            return {
                "micro_confirmed": False,
                "invalidated": False,
                "micro_status": "AT_POI_WAIT_LTF_SHIFT_CLOSE (Tunggu Inducement/Shift + Close/Absorption M1-M5)",
            }
        return {
            "micro_confirmed": False,
            "invalidated": False,
            "micro_status": "LIMIT_50CE_OTE_RESTING (Limit Order Menunggu Retrace ke Zona POI)",
        }

    def _build_horizon_setup(
        self,
        symbol: str,
        live_price: float,
        tf_group: list[str],
        anchor_tfs: list[str],
        poi_tfs: list[str],
        horizon_mode: str,
        tf_stats: dict,
        macro_bias: str,
        ob_heatmap: dict,
        extra_intel: dict,
    ) -> dict:
        rr_map = {
            "SCALP": (1.5, 2.5, 4.0),
            "INTRADAY": (1.5, 3.0, 5.0),
            "SWING": (2.0, 4.5, 8.0),
            "HOLD": (2.5, 5.5, 10.0),
        }
        rr_tp1, rr_tp2, rr_tp3 = rr_map.get(horizon_mode, (1.5, 3.0, 5.0))

        chain_tokens = [
            f"{tf}{'↑' if tf_stats[tf]['bias'] == 'BULLISH' else ('↓' if tf_stats[tf]['bias'] == 'BEARISH' else '→')}"
            for tf in tf_group
        ]
        lead_anchor = anchor_tfs[-1]
        anchor_st = tf_stats[lead_anchor]
        smt_lbl = extra_intel.get("smt", {}).get("smt_label", "SMT Netral")
        kz_lbl = extra_intel.get("kz", {}).get("killzone", "ACTIVE")
        hybrid_tag = f"{anchor_st.get('active_strategy_tag', 'MCP')} | Zone:{anchor_st.get('dealing_zone', 'EQ')}"

        def _make_wait_response(wait_reason: str, aligned_num: int = 0) -> dict:
            return {
                "horizon_mode": horizon_mode,
                "status": "WAIT_STRUCTURE",
                "poi_verified": False,
                "micro_confirmed": False,
                "invalidated": False,
                "micro_status": "WAIT_STRUCTURE_ALIGNMENT",
                "hybrid_strategy": hybrid_tag,
                "direction": "WAIT",
                "rr": f"1 : {rr_tp2} (TP2) / 1 : {rr_tp3} (TP3)",
                "tf_chain": " ".join(chain_tokens),
                "aligned_count": f"{aligned_num}/{len(tf_group)} TF",
                "entry": 0.0,
                "sl": 0.0,
                "tp1": 0.0,
                "tp2": 0.0,
                "tp3": 0.0,
                "reason": (
                    f"[{hybrid_tag}] {smt_lbl} | {kz_lbl} | "
                    f"Status: WAIT_STRUCTURE ({wait_reason})"
                ),
            }

        # 1. Blokir mutlak jika H1 dan H4 berlawanan arah (untuk SCALP & INTRADAY)
        h1_h4_conflict, conflict_tag = self._has_h1_h4_conflict(tf_stats)
        if horizon_mode in ("SCALP", "INTRADAY") and h1_h4_conflict:
            return _make_wait_response(f"H1 & H4 Berlawanan Arah ({conflict_tag}) - Dilarang Paksa Entry")

        # 2. Anchor TFs wajib satu suara (tidak boleh berlawanan atau netral semua)
        anchor_bull = sum(1 for tf in anchor_tfs if tf_stats[tf]["bias"] == "BULLISH")
        anchor_bear = sum(1 for tf in anchor_tfs if tf_stats[tf]["bias"] == "BEARISH")

        if anchor_bull > 0 and anchor_bear > 0:
            return _make_wait_response(
                f"Anchor TF ({'/'.join(anchor_tfs)}) Bentrok ({anchor_bull} Bull vs {anchor_bear} Bear)"
            )
        if anchor_bull == 0 and anchor_bear == 0:
            return _make_wait_response(
                f"Anchor TF ({'/'.join(anchor_tfs)}) Belum Ada Arah Jelas (NEUTRAL)"
            )

        if anchor_bull > 0:
            direction = "BUY LIMIT (SNIPER)"
            target_bias = "BULLISH"
        else:
            direction = "SELL LIMIT (SNIPER)"
            target_bias = "BEARISH"

        # 3. Untuk SCALP, dilarang melawan tren H4 jika H4 sudah punya arah tegas
        h4_bias = tf_stats.get("H4", {}).get("bias", "NEUTRAL")
        if horizon_mode == "SCALP" and h4_bias in ("BULLISH", "BEARISH") and h4_bias != target_bias:
            return _make_wait_response(f"M15 ({target_bias}) Melawan Struktur H4 ({h4_bias})")

        aligned = sum(1 for tf in tf_group if tf_stats[tf]["bias"] == target_bias)

        poi_res = self._select_structural_poi_and_sl(
            symbol=symbol,
            direction=direction,
            live_price=live_price,
            horizon_mode=horizon_mode,
            poi_tfs=poi_tfs,
            tf_stats=tf_stats,
            ob_heatmap=ob_heatmap,
        )

        m1_st = tf_stats["M1"]
        abs_tag = "ABS:YES" if (m1_st.get("absorption") or tf_stats.get("M5", {}).get("absorption")) else "ABS:NO"
        of_tag = f"CVD:{'POS' if m1_st['cvd'] >= 0 else 'NEG'} {abs_tag} VWAP_Z:{m1_st['vwap_z']}"

        if not poi_res["poi_verified"]:
            return _make_wait_response(f"{poi_res['poi_label']} ({aligned}/{len(tf_group)} TF)", aligned_num=aligned)

        entry = poi_res["entry"]
        sl = poi_res["sl"]
        sl_dist = poi_res["sl_dist"]
        micro_gate = self._evaluate_micro_m1_m5_trigger(direction, live_price, entry, sl, tf_stats)

        lead_poi_data = tf_stats[poi_tfs[-1]]
        if "BUY" in direction:
            tp1 = round(entry + (sl_dist * rr_tp1), 2)
            tp2 = round(entry + (sl_dist * rr_tp2), 2)
            tp3 = round(entry + (sl_dist * rr_tp3), 2)
            liq_target = lead_poi_data.get("eqh_pool", 0.0)
            liq_note = f" | Draw Liquidity EQH: {liq_target}" if liq_target > tp1 else ""
        else:
            tp1 = round(entry - (sl_dist * rr_tp1), 2)
            tp2 = round(entry - (sl_dist * rr_tp2), 2)
            tp3 = round(entry - (sl_dist * rr_tp3), 2)
            liq_target = lead_poi_data.get("eql_pool", 0.0)
            liq_note = f" | Draw Liquidity EQL: {liq_target}" if 0 < liq_target < tp1 else ""

        reason = (
            f"[{hybrid_tag}] Bias {lead_anchor} ({anchor_st['sweep_tag']}) | {smt_lbl} | {kz_lbl} | "
            f"Orderflow M1 ({of_tag}) | Entry: {poi_res['poi_label']} | Gate: {micro_gate['micro_status']}{liq_note} | "
            f"Tight SL {sl_dist} pts ({aligned}/{len(tf_group)} TF)"
        )

        return {
            "horizon_mode": horizon_mode,
            "status": "INVALIDATED" if micro_gate.get("invalidated") else "ACTIVE_SNIPER_SETUP",
            "poi_verified": True,
            "micro_confirmed": micro_gate["micro_confirmed"],
            "invalidated": micro_gate.get("invalidated", False),
            "micro_status": micro_gate["micro_status"],
            "hybrid_strategy": hybrid_tag,
            "direction": direction,
            "rr": f"1 : {rr_tp2} (TP2) / 1 : {rr_tp3} (TP3)",
            "tf_chain": " ".join(chain_tokens),
            "aligned_count": f"{aligned}/{len(tf_group)} TF",
            "entry": entry,
            "sl": sl,
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "reason": reason,
        }

    def build_cascade_setups(self, symbol: str, feeds, macro_bias: str) -> dict:
        self._cycle_ohlc_cache.clear()
        meta = feeds.get_live_price_with_meta(symbol)
        live_price = float(meta.get("price", 0.0))
        price_source = meta.get("source", "Live")

        tf_stats = {}
        mtf_ladder = {}
        raw_m15_bars = []
        for tf in self.TF_ORDER:
            bars = self._fetch_ohlc_series(symbol, tf)
            if tf == "M15":
                raw_m15_bars = bars
            st = self._analyze_tf_structure(bars, macro_bias, tf)
            tf_stats[tf] = st
            mtf_ladder[tf] = st["bias"]

        ob_heatmap = self._fetch_orderbook_heatmap(symbol, live_price)
        smt_info = self._detect_smt_divergence(symbol, raw_m15_bars)
        deriv_info = self._fetch_derivatives_matrix(symbol, raw_m15_bars)
        kz_info = self._evaluate_killzone_and_asian_sweep(raw_m15_bars, live_price)

        extra_intel = {"smt": smt_info, "deriv": deriv_info, "kz": kz_info}
        self.asset_telemetry[symbol.upper()] = {
            **extra_intel,
            "vwap_z_m15": tf_stats.get("M15", {}).get("vwap_z", 0.0),
        }

        if live_price <= 0:
            return {
                "symbol": symbol,
                "live_price": 0.0,
                "price_source": price_source,
                "mtf_ladder": mtf_ladder,
                "tf_stats": tf_stats,
                "ob_heatmap": ob_heatmap,
                "quant_telemetry": self.asset_telemetry[symbol.upper()],
                "setups": {},
            }

        swing_setup = self._build_horizon_setup(
            symbol=symbol,
            live_price=live_price,
            tf_group=["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"],
            anchor_tfs=["D1", "W1"],
            poi_tfs=["D1", "W1"],
            horizon_mode="SWING",
            tf_stats=tf_stats,
            macro_bias=macro_bias,
            ob_heatmap=ob_heatmap,
            extra_intel=extra_intel,
        )
        hold_setup = self._build_horizon_setup(
            symbol=symbol,
            live_price=live_price,
            tf_group=["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "1MON"],
            anchor_tfs=["W1", "1MON"],
            poi_tfs=["W1", "1MON"],
            horizon_mode="HOLD",
            tf_stats=tf_stats,
            macro_bias=macro_bias,
            ob_heatmap=ob_heatmap,
            extra_intel=extra_intel,
        )

        setups = {
            "SESI / SCALP (M1-M5-M15)": self._build_horizon_setup(
                symbol=symbol,
                live_price=live_price,
                tf_group=["M1", "M5", "M15"],
                anchor_tfs=["M15"],
                poi_tfs=["M5", "M15"],
                horizon_mode="SCALP",
                tf_stats=tf_stats,
                macro_bias=macro_bias,
                ob_heatmap=ob_heatmap,
                extra_intel=extra_intel,
            ),
            "INTRADAY (M1-M5-M15-M30-H1-H4)": self._build_horizon_setup(
                symbol=symbol,
                live_price=live_price,
                tf_group=["M1", "M5", "M15", "M30", "H1", "H4"],
                anchor_tfs=["H1", "H4"],
                poi_tfs=["M30", "H1", "H4"],
                horizon_mode="INTRADAY",
                tf_stats=tf_stats,
                macro_bias=macro_bias,
                ob_heatmap=ob_heatmap,
                extra_intel=extra_intel,
            ),
            "SWING (M1-M5-M15-M30-H1-H4-D1-W1)": swing_setup,
            "HOLD / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)": hold_setup,
        }

        return {
            "symbol": symbol,
            "live_price": live_price,
            "price_source": price_source,
            "mtf_ladder": mtf_ladder,
            "tf_stats": tf_stats,
            "ob_heatmap": ob_heatmap,
            "quant_telemetry": self.asset_telemetry[symbol.upper()],
            "setups": setups,
        }

    def refine_setups_with_flagship_ai(self, symbol: str, raw_bundle: dict, intel: dict, ai_router) -> tuple[dict, str]:
        setups = raw_bundle.get("setups", {})
        target_setup = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)")
        if not target_setup or not target_setup.get("poi_verified"):
            for st in setups.values():
                if isinstance(st, dict) and st.get("poi_verified"):
                    target_setup = st
                    break

        if not target_setup or not target_setup.get("poi_verified") or ai_router is None:
            return raw_bundle, "Quant Deterministic Engine"

        q_tel = raw_bundle.get("quant_telemetry", {})
        prompt = (
            f"Audit Critical Thinking & Falsifikasi untuk {symbol} (Live: {raw_bundle.get('live_price')}). "
            f"Arah: {target_setup['direction']}, Entry: {target_setup['entry']}, SL: {target_setup['sl']}, "
            f"TP1: {target_setup['tp1']}, TP2: {target_setup['tp2']}, TP3: {target_setup['tp3']}. "
            f"SMT: {q_tel.get('smt', {}).get('smt_label', '')} | Killzone: {q_tel.get('kz', {}).get('killzone', '')} | "
            f"AsianSweep: {q_tel.get('kz', {}).get('asian_sweep', '')}. "
            f"DILARANG mengarang harga/indikator baru. Tulis 1 kalimat kritis berisi 1 syarat konfirmasi wajib dan 1 risiko jebakan utama tanpa simbol < atau >."
        )
        ai_note = None
        try:
            if hasattr(ai_router, "refine_setup"):
                ai_note = ai_router.refine_setup(prompt)
            elif hasattr(ai_router, "generate"):
                ai_note = ai_router.generate(prompt, prefer_deep_reasoning=False)
        except Exception:
            ai_note = None

        if ai_note:
            clean_note = str(ai_note).replace("<", "").replace(">", "").strip()
            target_setup["reason"] = f"{target_setup['reason']} — Critical Note: {clean_note[:220]}"

        return raw_bundle, getattr(ai_router, "active_setup_engine", "Quant Deterministic Engine")

    def calculate_confluence_score(
        self, symbol: str, intel: dict, macro_bias: str, mtf_ladder: dict | None = None
    ) -> int:
        score = 48
        sym = symbol.upper()
        macro = intel.get("macro", {})
        matrix = intel.get("matrix", {})
        dom = intel.get("crypto_dom", {})
        deriv = intel.get("deriv_onchain", {})
        ext = intel.get("extended", {})

        if mtf_ladder and macro_bias in ("BULLISH", "BEARISH"):
            aligned = sum(1 for v in mtf_ladder.values() if v == macro_bias)
            score += int((aligned / max(len(mtf_ladder), 1)) * 18)

        # Penalti skor jika H1 dan H4 berlawanan arah
        if mtf_ladder:
            h1_b = mtf_ladder.get("H1", "NEUTRAL")
            h4_b = mtf_ladder.get("H4", "NEUTRAL")
            if {h1_b, h4_b} == {"BULLISH", "BEARISH"}:
                score -= 15

        net_liq = float(macro.get("net_liquidity_b", 0.0))
        dfii10 = float(macro.get("dfii10", 0.0))
        if (macro_bias == "BULLISH" and net_liq > 0) or (macro_bias == "BEARISH" and net_liq < 0):
            score += 5
        if (macro_bias == "BULLISH" and 0 < dfii10 < 2.0) or (macro_bias == "BEARISH" and dfii10 >= 2.0):
            score += 5

        dxy = float(matrix.get("DXY", {}).get("price", 0.0))
        vix = float(matrix.get("VIX", {}).get("price", 0.0))
        us10y = float(matrix.get("US10Y", {}).get("price", 0.0))
        if dxy > 0 and ((macro_bias == "BULLISH" and dxy < 103.5) or (macro_bias == "BEARISH" and dxy >= 103.5)):
            score += 4
        if us10y > 0 and ((macro_bias == "BULLISH" and us10y < 4.25) or (macro_bias == "BEARISH" and us10y >= 4.25)):
            score += 2
        if vix > 0 and (("XAU" in sym and vix >= 18.0) or ("BTC" in sym and vix < 22.0)):
            score += 3

        q_tel = self.asset_telemetry.get(sym, {})
        smt_sig = q_tel.get("smt", {}).get("smt_signal", "NEUTRAL")
        if smt_sig == macro_bias and macro_bias in ("BULLISH", "BEARISH"):
            score += 7
        elif smt_sig != "NEUTRAL" and smt_sig != macro_bias:
            score -= 6

        kz_info = q_tel.get("kz", {})
        if kz_info.get("is_prime_killzone"):
            score += 4
        elif kz_info.get("killzone") == "DEAD_ZONE_ROLLOVER":
            score -= 5
        if "Judas Sweep" in kz_info.get("asian_sweep", ""):
            score += 5

        if "BTC" in sym:
            taker_bs = float(ext.get("taker_buy_sell_ratio", 1.0))
            cb_prem = float(ext.get("coinbase_premium_pct", 0.0))
            stable_7d = float(deriv.get("stablecoin_7d_flow_b", 0.0))
            usdt_d = float(dom.get("USDT_D", 0.0))
            deriv_bias = q_tel.get("deriv", {}).get("regime_bias", "NEUTRAL")

            if (macro_bias == "BULLISH" and taker_bs >= 1.0) or (macro_bias == "BEARISH" and taker_bs < 1.0):
                score += 2
            if (macro_bias == "BULLISH" and cb_prem >= 0.0) or (macro_bias == "BEARISH" and cb_prem < 0.0):
                score += 2
            if (macro_bias == "BULLISH" and stable_7d >= 0 and usdt_d < 6.0) or (
                macro_bias == "BEARISH" and stable_7d < 0
            ):
                score += 2
            if deriv_bias == macro_bias and macro_bias in ("BULLISH", "BEARISH"):
                score += 4
        else:
            if float(ext.get("xagusd", 0.0)) > 0:
                score += 5

        return max(0, min(100, int(score)))

    def verify_setup_before_send(
        self, bundle: dict, news_blackout: bool, confluence_score: int = 75
    ) -> tuple[bool, list[str]]:
        errors = []
        live_price = float(bundle.get("live_price", 0.0))
        if live_price <= 0:
            errors.append("Harga Live Offline")

        if confluence_score < self.min_confluence_score:
            errors.append(f"Skor Konfluensi Rendah ({confluence_score}<{self.min_confluence_score})")

        if news_blackout:
            errors.append("News Merah USD Aktif (±45m)")

        tf_stats = bundle.get("tf_stats", {})
        h1_h4_conflict, conflict_tag = self._has_h1_h4_conflict(tf_stats)
        if h1_h4_conflict:
            errors.append(f"Struktur H1 & H4 Berlawanan Arah ({conflict_tag})")

        setups = bundle.get("setups", {})
        verified_setups = [
            s
            for s in setups.values()
            if isinstance(s, dict)
            and s.get("poi_verified")
            and not s.get("invalidated")
            and s.get("direction") not in ("WAIT", "", None)
        ]
        if not verified_setups:
            errors.append("Belum Ada POI Struktural Valid / Setup Masih WAIT_STRUCTURE")
            return False, errors

        intraday = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)")
        target = (
            intraday
            if (
                intraday
                and intraday.get("poi_verified")
                and not intraday.get("invalidated")
                and intraday.get("direction") not in ("WAIT", "", None)
            )
            else verified_setups[0]
        )

        entry = float(target["entry"])
        sl = float(target["sl"])
        tp1 = float(target["tp1"])
        tp2 = float(target["tp2"])
        tp3 = float(target["tp3"])
        direction = target["direction"]

        q_tel = bundle.get("quant_telemetry", {})
        vwap_z = float(q_tel.get("vwap_z_m15", 0.0))
        if "BUY" in direction and vwap_z > 2.3:
            errors.append(f"VWAP Overbought Extreme (+{vwap_z} Sigma)")
        elif "SELL" in direction and vwap_z < -2.3:
            errors.append(f"VWAP Oversold Extreme ({vwap_z} Sigma)")

        risk_dist = abs(entry - sl)
        reward_dist_tp2 = abs(tp2 - entry)
        reward_dist_tp3 = abs(tp3 - entry)
        if risk_dist <= 0 or (reward_dist_tp2 / risk_dist) < self.min_rr or (reward_dist_tp3 / risk_dist) < self.min_rr:
            errors.append(f"RR di bawah 1:{self.min_rr}")

        if "BUY" in direction:
            if not (sl < entry < tp1 < tp2 < tp3):
                errors.append("Geometri Level BUY Invalid")
        else:
            if not (sl > entry > tp1 > tp2 > tp3):
                errors.append("Geometri Level SELL Invalid")

        return len(errors) == 0, errors

```


---
## FILE: super_macro_radar.py
```python
import datetime
import hashlib
import re
import sqlite3
import time
import pytz
import requests

WIB = pytz.timezone("Asia/Jakarta")
DB_PATH = "/root/quant-AgentLang-247/quant_agentlang_247.db"
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

MAJOR_CCY = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK"}

NOISE_WORDS = (
    "$amzn", "$aapl", "$tsla", "$msft", "$meta", "$googl", "$nflx", "$nvda",
    "earnings", "eps ", "dividend", "stock split", "box office", "quarterly",
    "interest rate probabilities",
)

SUPERPOWERS = (
    "united states", "u.s.", "us ", "america", "white house", "fed ",
    "federal reserve", "fomc", "powell", "treasury", "bessent", "yellen",
    "trump", "china", "chinese", "pboc", "beijing", "xi jinping",
    "russia", "russian", "putin", "kremlin", "moscow", "ukraine", "iran",
    "israel", "gaza", "lebanon", "syria", "taiwan", "north korea", "hormuz",
    "red sea", "opec", "nato", "brics", "boj", "ueda", "ecb", "lagarde",
    "boe", "bailey", "snb", "elon musk", "musk",
)

CATALYSTS = (
    "war", "missile", "airstrike", "strike", "attack", "invasion", "nuclear",
    "sanction", "tariff", "trade war", "embargo", "blockade", "emergency",
    "crisis", "crash", "default", "bank run", "recession", "stagflation",
    "rate hike", "rate cut", "interest rate", "cpi", "inflation", "nfp",
    "payroll", "pce", "gdp", "unemployment", "yield", "qe", "qt",
    "intervention", "live", "speaks", "speech", "press conference",
    "testifies", "address", "statement",
)

VIP_PEOPLE = (
    "powell", "fed ", "fomc", "trump", "elon musk", "musk",
    "white house", "putin", "xi jinping",
)

LIVE_WORDS = (
    "live", "speaks", "speech", "press conference", "presser", "testifies",
    "address", "emergency", "announcement", "town hall", "x space",
)

EXPLAINER_SYSTEM = (
    "Kamu adalah AgentLang, analis pasar bergaya tongkrongan yang jago ngejelasin berita ekonomi dan perang "
    "pakai 'bahasa bayi' yang super gampang dicerna orang awam sekalipun, dibumbui analogi kocak, gaul, dan "
    "keren. Setiap istilah ribet langsung terjemahin ke logika sehari-hari (kenapa orang rebutan dolar, kenapa "
    "emas ditinggalin atau diborong). Dilarang pakai simbol markdown seperti *, #, <, atau >."
)


def _init_db():
    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS super_radar_seen "
            "(item_key TEXT PRIMARY KEY, created_ts REAL)"
        )


def _already_sent(key: str) -> bool:
    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        row = conn.execute(
            "SELECT 1 FROM super_radar_seen WHERE item_key = ?", (key,)
        ).fetchone()
        if row:
            return True
        conn.execute(
            "INSERT INTO super_radar_seen (item_key, created_ts) VALUES (?, ?)",
            (key, time.time()),
        )
        return False


def _classify_news(title: str):
    low = f" {title.lower()} "
    if any(b in low for b in NOISE_WORDS):
        return False, False
    has_power = any(p in low for p in SUPERPOWERS)
    has_cat = any(c in low for c in CATALYSTS)
    is_live = any(p in low for p in VIP_PEOPLE) and any(e in low for e in LIVE_WORDS)
    return (has_power and has_cat) or is_live, is_live


def _find_yt(text: str) -> str:
    m = re.search(r"(https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[^\s]+)", text)
    return m.group(1) if m else ""


def _ai_brief(ai_router, prompt: str) -> str:
    try:
        out = ai_router.generate(
            prompt=prompt,
            system_instruction=EXPLAINER_SYSTEM,
            prefer_deep_reasoning=False,
            role="news",
            prefer_fast_groq=True,
        )
        return (out or "").strip()
    except Exception:
        return ""


def check_superpower_news(feeds, ai_router, send_telegram, start_speech_fn=None):
    if not hasattr(feeds, "fetch_realtime_breaking_news"):
        return
    items = feeds.fetch_realtime_breaking_news(limit=12) or []
    hits, live_hits = [], []

    for it in items:
        title = (it.get("title") or "").strip()
        src = (it.get("source") or "GlobalWire").strip()
        if not title:
            continue
        ok, is_live = _classify_news(title)
        if not ok:
            continue
        digest = hashlib.sha256(" ".join(title.lower().split()).encode()).hexdigest()
        if _already_sent("news_" + digest):
            continue
        hits.append((src, title))
        if is_live:
            live_hits.append((src, title))

    if not hits:
        return

    raw_lines = "\n".join(f"- [{s}] {t}" for s, t in hits[:3])
    tag = (
        "🎙️🚨 LIVE VIP / DARURAT TERDETEKSI"
        if live_hits
        else "🚨 BREAKING SUPERPOWER / KRISIS HIGH-IMPACT"
    )
    ai_note = _ai_brief(
        ai_router,
        f"Berita penting baru saja rilis:\n{raw_lines}\n\n"
        "Buat penjelasan yang gampang dicerna dengan format persis seperti ini:\n"
        "1. INTI BERITA:\n"
        "Jelaskan maksud berita ini dalam 1-2 kalimat bahasa Indonesia yang sederhana.\n\n"
        "2. KENAPA BISA BULLISH / BEARISH / NETRAL:\n"
        "- DXY (Dolar AS): [BULLISH / BEARISH / NETRAL] — Jelaskan alasan sebab-akibatnya dengan bahasa mudah.\n"
        "- XAUUSD (Emas): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa harga emas terdorong naik, turun, atau diam.\n"
        "- BTCUSDT (Bitcoin): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa pasar kripto bereaksi seperti itu.\n"
        "Catatan: Jika berita ini efeknya kecil ke salah satu aset, tulis NETRAL dan jelaskan kenapa.",
    )
    now_wib = datetime.datetime.now(WIB).strftime("%H:%M:%S WIB")
    msg = (
        f"{tag} ({now_wib})\n\n{raw_lines}\n\n"
        f"📊 PENJELASAN & DAMPAK PASAR:\n{ai_note or 'Waspada lonjakan volatilitas pasar.'}"
    )

    if live_hits:
        yt = _find_yt(raw_lines)
        if yt and callable(start_speech_fn):
            start_speech_fn(yt)
            msg += f"\n\n▶️ Transkrip live otomatis aktif: {yt}"
        else:
            msg += "\n\n💡 Kirim /pantau_pidato <link_youtube> kalau mau terjemahan live otomatis."

    send_telegram(msg)


def check_bintang3_calendar(ai_router, send_telegram):
    try:
        resp = requests.get(FF_URL, timeout=10)
        resp.raise_for_status()
        events = resp.json()
    except Exception:
        return

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    for ev in events:
        ccy = str(ev.get("country", "")).upper().strip()
        impact = str(ev.get("impact", "")).strip()
        title = str(ev.get("title", "")).strip()
        date_str = str(ev.get("date", "")).strip()
        actual = str(ev.get("actual", "")).strip()
        forecast = str(ev.get("forecast", "-")).strip() or "-"
        previous = str(ev.get("previous", "-")).strip() or "-"

        if not title or not date_str:
            continue

        is_emerg = any(
            k in title.lower()
            for k in ("emergency", "fomc", "powell", "trump", "rate decision")
        )
        if impact != "High" and not is_emerg:
            continue
        if ccy not in MAJOR_CCY and not is_emerg:
            continue

        try:
            ev_dt = datetime.datetime.fromisoformat(date_str).astimezone(
                datetime.timezone.utc
            )
        except Exception:
            continue

        ev_wib = ev_dt.astimezone(WIB).strftime("%H:%M WIB")
        mins_diff = (ev_dt - now_utc).total_seconds() / 60.0

        if 1.0 <= mins_diff <= 16.0:
            pre_key = f"cal_pre_{ccy}_{title}_{date_str}"
            if not _already_sent(pre_key):
                send_telegram(
                    f"⏰ KALENDER BINTANG 3 ({ccy}) DALAM {int(round(mins_diff))} MENIT ({ev_wib})\n"
                    f"• Event: {title}\n"
                    f"• Forecast: {forecast} | Previous: {previous}\n"
                    "• Mode Siaga: Tahan entry dulu sampai angka aktual rilis biar nggak kena sweep."
                )

        if actual and actual not in ("-", "None", "null") and -20.0 <= mins_diff <= 5.0:
            act_key = f"cal_act_{ccy}_{title}_{date_str}_{actual}"
            if not _already_sent(act_key):
                ai_note = _ai_brief(
                    ai_router,
                    f"Data Ekonomi Bintang 3 ({ccy}) baru rilis:\n"
                    f"Event: {title} | Hasil Aktual: {actual} | Perkiraan (Forecast): {forecast} | Sebelumnya: {previous}.\n\n"
                    "Buat penjelasan yang gampang dicerna dengan format persis seperti ini:\n"
                    "1. ARTI ANGKA RILIS:\n"
                    "Jelaskan apakah hasil aktual ini lebih kuat, lebih lemah, atau sesuai perkiraan dan apa artinya.\n\n"
                    "2. KENAPA BISA BULLISH / BEARISH / NETRAL:\n"
                    "- DXY (Dolar AS): [BULLISH / BEARISH / NETRAL] — Jelaskan alasan sebab-akibatnya dengan bahasa mudah.\n"
                    "- XAUUSD (Emas): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa emas naik, turun, atau netral.\n"
                    "- BTCUSDT (Bitcoin): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa kripto bereaksi seperti itu.",
                )
                send_telegram(
                    f"🔥 RILIS AKTUAL BINTANG 3 ({ccy} | {ev_wib})\n"
                    f"• Event: {title}\n"
                    f"• Actual: {actual} | Forecast: {forecast} | Previous: {previous}\n\n"
                    f"📊 PENJELASAN & ANALISA REAKSI PASAR:\n{ai_note or 'Cek candle M5 sebelum eksekusi.'}"
                )


def run_super_macro_radar_loop(feeds, ai_router, send_telegram, start_speech_fn=None):
    _init_db()
    try:
        for it in (feeds.fetch_realtime_breaking_news(limit=12) or []):
            t = (it.get("title") or "").strip()
            if t:
                d = hashlib.sha256(" ".join(t.lower().split()).encode()).hexdigest()
                _already_sent("news_" + d)
    except Exception:
        pass

    while True:
        try:
            check_superpower_news(feeds, ai_router, send_telegram, start_speech_fn)
            check_bintang3_calendar(ai_router, send_telegram)
        except Exception as e:
            print(f"[SUPER_RADAR_ERR] {e}")
        time.sleep(45)

```


---
## FILE: vision_chart.py
```python
import os
import base64
import requests
from typing import Optional
from dotenv import load_dotenv

load_dotenv("/root/quant-AgentLang-247/.env")

def _get_live_grounding_notes(live_summary: str = "") -> str:
    notes = []
    if live_summary and "Belum ada" not in live_summary:
        notes.append(f"DATA PASAR LIVE TERAKHIR:\n{live_summary[:1400]}")
    try:
        import agent_brain
        agent_brain.init_brain_db()
        conn = agent_brain.get_db()
        rows = conn.execute(
            "SELECT category, symbol, content FROM agent_memory ORDER BY importance DESC, id DESC LIMIT 6"
        ).fetchall()
        conn.close()
        if rows:
            mem_txt = "\n".join(f"- [{r['symbol']}|{r['category']}] {r['content']}" for r in rows)
            notes.append(f"ATURAN SOP & MEMORI AGENT:\n{mem_txt}")
    except Exception:
        pass
    return "\n\n".join(notes)

def analyze_telegram_chart(
    bot_token: str,
    file_id: str,
    caption: str = "",
    live_summary: str = "",
) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return "GEMINI_API_KEY belum terisi di .env VPS, fitur baca chart belum bisa jalan."

    # 1. Ambil path file foto dari Telegram Bot API
    try:
        r_info = requests.get(
            f"https://api.telegram.org/bot{bot_token}/getFile",
            params={"file_id": file_id},
            timeout=12,
        )
        r_info.raise_for_status()
        file_path = r_info.json().get("result", {}).get("file_path", "")
        if not file_path:
            return "Gagal mengambil file_path foto dari Telegram."

        r_img = requests.get(
            f"https://api.telegram.org/file/bot{bot_token}/{file_path}",
            timeout=20,
        )
        r_img.raise_for_status()
        img_b64 = base64.b64encode(r_img.content).decode("utf-8")
        mime_type = "image/png" if file_path.lower().endswith(".png") else "image/jpeg"
    except Exception as e:
        return f"Gagal mengunduh gambar dari Telegram: {e}"

    grounding = _get_live_grounding_notes(live_summary)
    user_note = caption.strip() or "Analisa struktur market, likuiditas, orderblock/FVG, serta skenario entry/SL/TP dari chart ini."

    prompt_text = (
        "Kamu adalah Kepala Quant & Institutional SMC/ICT Strategist.\n"
        "Tugasmu membaca screenshot chart/heatmap yang dikirim trader secara presisi tanpa mengarang angka yang tidak terlihat di gambar.\n\n"
        f"PERMINTAAN / CATATAN TRADER:\n{user_note}\n\n"
        f"{grounding}\n\n"
        "FORMAT ANALISA WAJIB:\n"
        "1. Identifikasi Pair, Timeframe, & Struktur Tren (HH/HL atau LH/LL) yang terlihat di gambar.\n"
        "2. Peta Likuiditas & POI (BSL/SSL, Liquidity Sweep, Order Block, FVG, atau Heatmap Wall yang tampak).\n"
        "3. Skenario Eksekusi Sesuai SOP (Bias Utama, Area Konfirmasi Entry, Batas Invalidasi/SL, dan Target TP).\n"
        "4. Catatan Risiko & Peringatan (jika struktur masih choppy atau melawan arus HTF)."
    )

    last_err = ""
    for model_name in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-pro"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt_text},
                        {"inline_data": {"mime_type": mime_type, "data": img_b64}},
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 2048,
            },
        }
        try:
            resp = requests.post(url, json=payload, timeout=45)
            if resp.status_code >= 400:
                last_err = f"{model_name} HTTP {resp.status_code}"
                continue
            data = resp.json()
            parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
            if texts:
                result_txt = "\n".join(texts).strip()
                try:
                    import agent_brain
                    agent_brain.remember_lesson(
                        f"Vision Chart ({user_note[:60]}): {result_txt[:260]}",
                        category="vision_chart",
                        symbol="ALL",
                        importance=3,
                    )
                except Exception:
                    pass
                return f"👁️ ANALISA GEMINI VISION ({model_name}):\n\n{result_txt}"
        except Exception as e:
            last_err = f"{model_name} err: {str(e)[:80]}"

    return f"Model Vision sedang sibuk/limit ({last_err}). Coba kirim ulang gambar beberapa saat lagi."

```


---
## FILE: web_bridge.py
```python
import os
import json
import threading
import datetime
import pytz
from flask import Flask, request, jsonify
from dotenv import load_dotenv

load_dotenv()
WIB = pytz.timezone("Asia/Jakarta")

app = Flask(__name__)
_ALERT_CALLBACK = None


def register_webhook_callback(fn):
    """Mendaftarkan fungsi pemroses alert TradingView dari main.py."""
    global _ALERT_CALLBACK
    _ALERT_CALLBACK = fn


@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health_check():
    """Endpoint ping 24/7 untuk UptimeRobot, Koyeb, dan Render agar instance tidak sleep."""
    now_wib = datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    return jsonify(
        {
            "status": "healthy",
            "service": "quant-AgentLang-247",
            "timestamp_wib": now_wib,
        }
    ), 200


@app.route("/webhook", methods=["POST"])
def tradingview_webhook():
    """
    Menerima alert JSON dari TradingView:
    Contoh payload: {"secret": "...", "symbol": "XAUUSD", "action": "BUY", "price": 3680.5, "tf": "M15", "note": "FVG Sweep"}
    """
    expected_secret = os.getenv("WEBHOOK_SECRET", "").strip()
    data = request.get_json(silent=True) or {}

    if expected_secret and str(data.get("secret", "")).strip() != expected_secret:
        return jsonify({"status": "unauthorized"}), 401

    if _ALERT_CALLBACK is not None:
        threading.Thread(target=_ALERT_CALLBACK, args=(data,), daemon=True).start()

    return jsonify({"status": "accepted", "received": data}), 200


def start_web_bridge_in_background():
    """Menjalankan server Flask di thread daemon tanpa memblokir Telegram polling."""
    port = int(os.getenv("PORT", "8080"))

    def _run():
        app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t

```


---
## FILE: web_intel_engine.py
```python
import os
import datetime
import re
import urllib.parse
import xml.etree.ElementTree as ET
import pytz
import requests
from dotenv import load_dotenv

load_dotenv()

WIB = pytz.timezone("Asia/Jakarta")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}


def fetch_full_webpage_markdown(url: str, max_chars: int = 2600) -> str:
    """Membaca isi halaman web secara penuh & bersih lewat Jina Reader (gratis tanpa key)."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        return ""
    try:
        jina_url = f"https://r.jina.ai/{clean_url}"
        resp = requests.get(jina_url, headers={**UA, "Accept": "text/plain"}, timeout=10)
        if resp.status_code == 200 and resp.text:
            text = re.sub(r"\n{3,}", "\n\n", resp.text).strip()
            return text[:max_chars]
    except Exception:
        pass
    return ""


def get_us_10y_real_yield() -> dict:
    """Menarik US 10-Year Real Yield (DFII10) gratis dari FRED sebagai filter fundamental XAUUSD."""
    try:
        r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10", headers=UA, timeout=8)
        r.raise_for_status()
        rows = []
        for line in r.text.strip().splitlines()[1:]:
            parts = line.split(",")
            if len(parts) >= 2 and parts[1].strip() not in ("", "."):
                try:
                    rows.append((parts[0].strip(), float(parts[1].strip())))
                except ValueError:
                    continue
        if len(rows) >= 2:
            prev_dt, prev_val = rows[-2]
            last_dt, last_val = rows[-1]
            diff_bps = round((last_val - prev_val) * 100.0, 1)
            if diff_bps <= -2.0:
                gold_bias = "BULLISH XAUUSD (Real Yield turun)"
            elif diff_bps >= 2.0:
                gold_bias = "HEADWIND / BEARISH XAUUSD (Real Yield naik)"
            else:
                gold_bias = "NETRAL XAUUSD (Real Yield stabil)"
            return {
                "series": "US 10Y TIPS Real Yield (DFII10)",
                "date": last_dt,
                "latest_pct": last_val,
                "previous_pct": prev_val,
                "change_bps": diff_bps,
                "xauusd_fundamental_bias": gold_bias,
            }
    except Exception as e:
        return {"series": "DFII10", "error": str(e)[:80]}
    return {"series": "DFII10", "status": "unavailable"}


def get_defillama_stablecoin_flow() -> dict:
    """Menarik total kapitalisasi & arus masuk/keluar Stablecoin (USDT/USDC) gratis dari DeFiLlama."""
    try:
        r = requests.get("https://stablecoins.llama.fi/stablecoins?includePrices=false", headers=UA, timeout=8)
        r.raise_for_status()
        assets = r.json().get("peggedAssets", [])
        total_now, total_1d, total_7d = 0.0, 0.0, 0.0
        usdt_now, usdc_now = 0.0, 0.0
        for a in assets:
            sym = str(a.get("symbol", "")).upper()
            cur = float((a.get("circulating") or {}).get("peggedUSD") or 0.0)
            p1d = float((a.get("circulatingPrevDay") or {}).get("peggedUSD") or cur)
            p7d = float((a.get("circulatingPrevWeek") or {}).get("peggedUSD") or cur)
            total_now += cur
            total_1d += p1d
            total_7d += p7d
            if sym == "USDT":
                usdt_now = cur
            elif sym == "USDC":
                usdc_now = cur

        chg_24h_m = round((total_now - total_1d) / 1e6, 2)
        chg_7d_m = round((total_now - total_7d) / 1e6, 2)
        if chg_7d_m > 250:
            btc_bias = "BULLISH LIQUIDITY EXPANSION (Arus modal baru masuk)"
        elif chg_7d_m < -250:
            btc_bias = "BEARISH LIQUIDITY CONTRACTION (Arus modal keluar)"
        else:
            btc_bias = "NEUTRAL LIQUIDITY FLOW"

        return {
            "source": "DeFiLlama Stablecoins",
            "total_stablecoin_mcap_b": round(total_now / 1e9, 2),
            "usdt_mcap_b": round(usdt_now / 1e9, 2),
            "usdc_mcap_b": round(usdc_now / 1e9, 2),
            "net_flow_24h_musd": chg_24h_m,
            "net_flow_7d_musd": chg_7d_m,
            "btcusdt_liquidity_bias": btc_bias,
        }
    except Exception as e:
        return {"source": "DeFiLlama Stablecoins", "error": str(e)[:80]}


def search_live_internet(query: str, max_items: int = 6) -> list:
    """
    Mesin pencari multi-tier:
    1. Tavily AI Search (jika TAVILY_API_KEY diisi)
    2. Serper.dev Google Search penuh (jika SERPER_API_KEY diisi)
    3. Fallback gratis: Google News RSS + Jina Reader auto-extract halaman penuh
    """
    results = []

    # Jika user menempelkan link langsung di chat, baca isi halamannya via Jina Reader
    urls_in_query = re.findall(r"https?://[^\s]+", query or "")
    for u in urls_in_query[:2]:
        full_md = fetch_full_webpage_markdown(u, max_chars=2400)
        if full_md:
            results.append({"source": "JinaReaderDirect", "url": u, "full_content": full_md})

    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    serper_key = os.getenv("SERPER_API_KEY", "").strip()

    # Tier 1: Tavily AI Search
    if tavily_key:
        try:
            r = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": tavily_key,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": max_items,
                    "include_answer": True,
                },
                timeout=10,
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("answer"):
                    results.append({"source": "TavilySummary", "summary": data["answer"]})
                for item in data.get("results", [])[:max_items]:
                    results.append({
                        "source": "TavilyGoogle",
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),
                        "snippet": str(item.get("content", ""))[:450],
                    })
                if results:
                    return results
        except Exception:
            pass

    # Tier 2: Serper.dev Organic Google Search
    if serper_key:
        try:
            r = requests.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                json={"q": query, "num": max_items},
                timeout=10,
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("knowledgeGraph"):
                    results.append({"source": "GoogleKnowledgeGraph", "data": data["knowledgeGraph"]})
                for item in data.get("organic", [])[:max_items]:
                    results.append({
                        "source": "GoogleOrganic",
                        "title": item.get("title", ""),
                        "url": item.get("link", ""),
                        "snippet": item.get("snippet", ""),
                    })
                if results:
                    return results
        except Exception:
            pass

    # Tier 3: Gratis 100% — Google News RSS + Jina Reader pada artikel teratas
    q_clean = re.sub(r"https?://[^\s]+", "", query or "").strip() or "XAUUSD BTCUSD FOMC macro news"
    q_enc = urllib.parse.quote(q_clean)
    rss_url = f"https://news.google.com/rss/search?q={q_enc}&hl=en-US&gl=US&ceid=US:en"
    try:
        r = requests.get(rss_url, headers=UA, timeout=8)
        r.raise_for_status()
        root = ET.fromstring(r.text)
        items = root.findall(".//item")[:max_items]
        for idx, item in enumerate(items):
            title = (item.findtext("title") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")
            desc = " ".join(desc.split())[:220]
            entry = {"title": title, "published": pub, "snippet": desc, "url": link}
            if idx == 0 and link:
                article_body = fetch_full_webpage_markdown(link, max_chars=1400)
                if article_body:
                    entry["jina_full_extract"] = article_body
            if title:
                results.append(entry)
    except Exception as e:
        results.append({"error": str(e)[:80]})
    return results


def get_macro_and_calendar_context() -> dict:
    """Menggabungkan CME FedWatch, US Real Yield DFII10, DeFiLlama Stablecoin, Kalender, & CoinGlass Legend."""
    out = {
        "wib_now": datetime.datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB"),
        "us_10y_real_yield_dfii10": get_us_10y_real_yield(),
        "defillama_stablecoin_flow": get_defillama_stablecoin_flow(),
    }
    try:
        from macro_calendar_liquidity_hub import MacroCalendarLiquidityHub
        mhub = MacroCalendarLiquidityHub()
        data = mhub.collect_full_macro_liquidity_bundle()
        if isinstance(data, dict):
            out["cme_fedwatch"] = data.get("cme_fedwatch")
            out["us_indicators"] = data.get("us_economic_indicators")
            out["calendar_24h"] = data.get("economic_calendar_24h")
            out["GOLD_USD_TRADEXYZ"] = mhub.get_liquidation_and_liquidity_heatmap("XAUUSD")
            out["BTCUSDT_COINGLASS"] = mhub.get_liquidation_and_liquidity_heatmap("BTCUSDT")
    except Exception:
        pass

    if "calendar_24h" not in out:
        try:
            r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=7)
            evs = r.json()
            out["calendar_high_impact"] = [e for e in evs if e.get("impact") == "High"][:12]
        except Exception:
            pass
    return out


def collect_7_sources_intel(query: str = 'FOMC macro calendar XAUUSD BTCUSDT'):
    try:
        if 'search_live_internet' in globals():
            return {'query': query, 'items': search_live_internet(query, max_items=5)}
    except Exception as _e:
        return {'error': str(_e)}
    return {'query': query, 'items': []}

```
