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
