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
    0.382, 0.618, 0.705, 0.786, 1.272, 1.618, 2.618, 61.8, 70.5, 75.0, 78.6, 80.0, 100.0, 200.0, 247.0, 360.0, 500.0,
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
        tol = max(val * 0.015, 0.05) if val <= 10.0 else max(val * tolerance_pct, 1.0)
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
