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
