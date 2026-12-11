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


def format_etf_focused_report(bundle: dict) -> str:
    etf = bundle.get("btc_spot_etf_flow") or {}
    cp = bundle.get("cryptopanic_sentiment") or {}
    headers = etf.get("headers") or []
    rows = etf.get("recent_table_rows") or []

    out = ["🏦 FOKUS ETF BITCOIN SPOT & SENTIMEN INSTITUSIONAL:"]
    if headers:
        norm_hdr = []
        gs_seen = 0
        for h in headers:
            if str(h).strip().lower() == "grayscale":
                gs_seen += 1
                norm_hdr.append("Grayscale (GBTC)" if gs_seen == 1 else "Grayscale (Mini/BTC)")
            else:
                norm_hdr.append(str(h).strip())
        out.append("- Kolom: " + " | ".join(norm_hdr))
    for r in rows[-4:]:
        out.append("- " + str(r).strip())

    overall = cp.get("overall_sentiment", "N/A")
    bull = cp.get("bull_count", 0)
    bear = cp.get("bear_count", 0)
    out.append(f"\n📰 Sentimen Berita ETF/Kripto ({overall} | Bull:{bull} Bear:{bear}):")
    for item in (cp.get("items") or [])[:4]:
        if isinstance(item, dict):
            out.append(f"- [{item.get('sentiment', 'NEUTRAL')}] {item.get('title', '')}")
        else:
            out.append(f"- {str(item)}")
    return "\n".join(out)


def format_whale_focused_report(bundle: dict) -> str:
    cx = bundle.get("ccxt_multi_exchange") or {}
    wh = bundle.get("btc_onchain_whales") or {}
    min_btc = wh.get("min_btc", 50.0)

    out = ["🐋 FOKUS WHALE MEMPOOL, FUNDING & SPREAD DERIVATIF:"]
    spread = cx.get("spread_usd", "N/A")
    out.append(f"\n⚖️ Cross-Exchange BTC Funding & Spread (Spread: {spread}):")
    for ex_row in (cx.get("exchanges") or []):
        if isinstance(ex_row, dict):
            out.append(
                f"- {str(ex_row.get('exchange', '')).upper()}: "
                f"{ex_row.get('last_price', 'N/A')} | Funding: {ex_row.get('funding_rate_pct', 'N/A')}"
            )
        else:
            out.append(f"- {str(ex_row)}")

    out.append(f"\n⛓️ On-Chain Whale Mempool (>= {min_btc} BTC):")
    txs = wh.get("transactions") or wh.get("whales") or []
    if txs:
        for t in txs[:5]:
            if isinstance(t, dict):
                out.append(f"- {t.get('btc', t.get('amount', 'N/A'))} BTC (tx {t.get('txid', t.get('hash', ''))})")
            else:
                out.append(f"- {str(t)}")
    else:
        out.append("- Tidak ada transaksi whale >= threshold pada batch mempool saat ini.")
    return "\n".join(out)


# === ALIGNED FOCUSED FORMATTERS ===
def _format_grayscale_headers(headers: list) -> list:
    out = []
    gs_idx = 0
    for h in (headers or []):
        s = str(h).strip()
        if s.lower() == "grayscale":
            gs_idx += 1
            out.append("Grayscale (GBTC)" if gs_idx == 1 else "Grayscale (Mini/BTC)")
        else:
            out.append(s)
    return out


def format_etf_focused_report(bundle: dict) -> str:
    etf = (bundle or {}).get("btc_spot_etf_flow") or {}
    cp = (bundle or {}).get("cryptopanic_sentiment") or {}

    etf_status = etf.get("status", "UNKNOWN")
    headers = _format_grayscale_headers(etf.get("headers") or [])
    rows = etf.get("recent_rows") or etf.get("recent_table_rows") or []

    lines = [f"🏦 FOKUS ETF BITCOIN SPOT & SENTIMEN INSTITUSIONAL (ETF: {etf_status}):"]
    if headers:
        lines.append("- Kolom: " + " | ".join(headers))
    if rows:
        for r in rows[-4:]:
            lines.append("- " + str(r).strip())
    else:
        lines.append(f"- Data tabel Farside belum tersedia (status: {etf_status}).")

    overall = cp.get("overall_sentiment", "N/A")
    bull = cp.get("bullish_count", cp.get("bull_count", 0))
    bear = cp.get("bearish_count", cp.get("bear_count", 0))
    lines.append(f"\n📰 Sentimen Berita ETF/Kripto ({overall} | Bull:{bull} Bear:{bear}):")

    items = cp.get("headlines") or cp.get("items") or []
    if items:
        for it in items[:5]:
            if isinstance(it, dict):
                tag = it.get("sentiment", "NEUTRAL")
                title = it.get("title", "")
                src_name = it.get("source", "")
                suffix = f" ({src_name})" if src_name else ""
                lines.append(f"- [{tag}] {title}{suffix}")
            else:
                lines.append(f"- {str(it)}")
    else:
        lines.append("- Tidak ada headline berita terbaru.")

    return "\n".join(lines)


def format_whale_focused_report(bundle: dict) -> str:
    cx = (bundle or {}).get("ccxt_multi_exchange") or {}
    wh = (bundle or {}).get("btc_onchain_whales") or {}

    spread = cx.get("cross_exchange_spread_usd", cx.get("spread_usd", "N/A"))
    spread_txt = f"${spread}" if isinstance(spread, (int, float)) else str(spread)

    lines = [
        "🐋 FOKUS WHALE MEMPOOL, FUNDING & SPREAD DERIVATIF:",
        f"\n⚖️ Cross-Exchange BTC Funding & Spread (Spread: {spread_txt}):",
    ]

    ex_map = cx.get("exchanges") or {}
    if isinstance(ex_map, dict) and ex_map:
        for ex_name, info in ex_map.items():
            if isinstance(info, dict):
                last_px = info.get("last", info.get("last_price", "N/A"))
                px_txt = f"${last_px:,.2f}" if isinstance(last_px, (int, float)) else str(last_px)
                fr = info.get("funding_rate_pct", "N/A")
                fr_txt = f"{fr}%" if isinstance(fr, (int, float)) and not str(fr).endswith("%") else str(fr)
                lines.append(f"- {str(ex_name).upper()}: {px_txt} | Funding: {fr_txt}")
            else:
                lines.append(f"- {str(ex_name).upper()}: {str(info)}")
    elif isinstance(ex_map, list) and ex_map:
        for ex_row in ex_map:
            lines.append("- " + str(ex_row))
    else:
        lines.append("- Data multi-exchange belum tersedia.")

    min_btc = wh.get("threshold_btc", wh.get("min_btc", 50.0))
    lines.append(f"\n⛓️ On-Chain Whale Mempool (>= {min_btc} BTC):")

    txs = wh.get("whales") or wh.get("transactions") or []
    if txs:
        for t in txs[:5]:
            if isinstance(t, dict):
                amt = t.get("btc", t.get("amount", "N/A"))
                txid = t.get("txid", t.get("hash", ""))
                lines.append(f"- {amt} BTC (tx {txid})")
            else:
                lines.append(f"- {str(t)}")
    else:
        lines.append(f"- Tidak ada transaksi whale >= {min_btc} BTC terdeteksi saat ini (status: {wh.get('status', 'OK')}).")

    return "\n".join(lines)
