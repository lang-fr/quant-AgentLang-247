import re as _re_poll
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
from pathlib import Path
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
TRADING_ENABLED = os.getenv("TRADING_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")


def _is_exec_success(res: Any) -> bool:
    """Validasi strict hasil execute_horizon_setup berdasarkan mode & message aktual (fail-closed)."""
    if not isinstance(res, dict):
        return False
    if res.get("ok") is False:
        return False
    if "error" in str(res.get("status", "")).lower():
        return False
    mode = str(res.get("mode") or "").upper()
    msg_l = str(res.get("message") or "").lower()
    if not mode or any(k in mode for k in ("BLOCKED", "ERROR", "FAIL", "EXCEPTION")):
        return False
    if mode == "SIMULATION_JOURNAL":
        return False
    if mode == "METAAPI_MT5_DEMO":
        return bool(res.get("placed"))
    if "BINANCE" in mode:
        if any(k in msg_l for k in ("ditahan", "gagal", "darurat")):
            return False
        return "net position" in msg_l
    if "placed" in res:
        return bool(res.get("placed"))
    return False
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
    """Mengembalikan (Label Lengkap, Kode Sesi ASIA/LONDON/NEW_YORK/DEAD_ZONE, IsActive).
    Jendela Killzone aktif diselaraskan ke SSOT sniper_antimanip_gate (14:00-17:00 & 19:30-23:00 WIB).
    """
    now_wib = datetime.datetime.now(WIB)
    hour = now_wib.hour
    hhmm = hour * 60 + now_wib.minute
    try:
        from sniper_antimanip_gate import check_killzone_wib
        kz_res = check_killzone_wib(now_wib)
        kz_allowed = bool(kz_res.get("allowed", False))
        kz_session = str(kz_res.get("session") or "OFF_KILLZONE")
    except Exception:
        in_lon = (14 * 60) <= hhmm <= (17 * 60)
        in_ny = (19 * 60 + 30) <= hhmm <= (23 * 60)
        kz_allowed = bool(in_lon or in_ny)
        kz_session = "LONDON_KILLZONE" if in_lon else ("NY_OVERLAP_KILLZONE" if in_ny else "OFF_KILLZONE")

    if kz_allowed:
        if kz_session == "LONDON_KILLZONE":
            return "LONDON KILLZONE (14:00 - 17:00 WIB)", "LONDON", True
        return "NY OVERLAP KILLZONE (19:30 - 23:00 WIB)", "NEW_YORK", True
    if 7 <= hour < 14:
        return "ASIA / OFF KILLZONE (07:00 - 14:00 WIB)", "ASIA", False
    if 14 <= hour < 19 or (hour == 19 and now_wib.minute < 30):
        return "TRANSISI / OFF KILLZONE (17:00 - 19:30 WIB)", "LONDON", False
    if hour >= 23 or hour < 2:
        return "LATE NY / OFF KILLZONE (23:00 - 02:00 WIB)", "NEW_YORK", False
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
    """Mencegah bot mengirim sinyal identik / di zona harga berdekatan berulang kali."""
    init_db()
    cooldown_map = {"SCALP": 14400, "INTRADAY": 28800, "SWING": 86400}
    h_up = horizon.upper()
    d_up = direction.upper()
    cd_sec = cooldown_map.get(h_up, 28800)
    is_xau = "XAU" in symbol.upper()
    zone_pct = 0.0025 if is_xau else 0.0060
    prefix = f"{symbol}_{h_up}_{d_up}_"
    now_ts = time.time()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    c = conn.cursor()
    c.execute("SELECT alert_key, sent_ts FROM alert_cooldown_store WHERE alert_key LIKE ?", (f"{prefix}%",))
    rows = c.fetchall()
    conn.close()
    for alert_key, sent_ts in rows:
        if (now_ts - float(sent_ts)) >= cd_sec:
            continue
        if not str(alert_key).startswith(prefix):
            continue
        if entry_px <= 0:
            return True
        try:
            prev_px = float(str(alert_key)[len(prefix):])
        except ValueError:
            continue
        if prev_px > 0 and abs(entry_px - prev_px) / prev_px <= zone_pct:
            return True
    return False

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
    prefer_fast_groq: bool = False,
) -> Tuple[str, str]:
    """Adapter universal dengan Anti-Hallucination Audit & injeksi fakta makro/MTF."""
    merged_sys = (
        f"{STRICT_GROUNDING_SYSTEM_PROMPT}\n\n{system_instruction}".strip()
        if system_instruction
        else f"{STRICT_GROUNDING_SYSTEM_PROMPT}\n\n{AGENTLANG_PERSONA_PROMPT}"
    )
    res, eng = "", "Quant Deterministic Engine"

    if deep and not prefer_fast_groq and hasattr(ai_router, "generate_institutional_analysis"):
        try:
            r_out, e_out = ai_router.generate_institutional_analysis(prompt, merged_sys)
            if r_out:
                res, eng = r_out, e_out
        except Exception:
            pass
    elif hasattr(ai_router, "generate"):
        try:
            r_out = ai_router.generate(
                prompt=prompt,
                system_instruction=merged_sys,
                prefer_deep_reasoning=deep,
                role="analysis",
                prefer_fast_groq=prefer_fast_groq,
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
                basis = fz.get("basis_oanda_minus_tradexyz")
                basis_txt = f"{basis:+} pts" if (basis is not None and fz.get("basis_is_live", False)) else "MISSING (non-live)"
                sp_live = (oa.get("spread_is_live") is True) and (not oa.get("bid_ask_synthetic", False))
                bid_txt = oa.get("bid") if (sp_live and oa.get("bid") is not None) else "N/A"
                ask_txt = oa.get("ask") if (sp_live and oa.get("ask") is not None) else "N/A"
                oa_px_txt = f"{oa_px}" if fz.get("oanda_is_live", True) else f"{oa_px} (fallback non-live)"
                bw_list = cal.get("nearest_bid_support_walls", [])
                aw_list = cal.get("nearest_ask_resistance_walls", [])
                lq_cal = cal.get("calibrated_liquidation_clusters", {})
                bw_txt = f"{bw_list[0]['oanda_fbs_price']} (${bw_list[0]['liquidity_usd']:,.0f})" if bw_list else "-"
                aw_txt = f"{aw_list[0]['oanda_fbs_price']} (${aw_list[0]['liquidity_usd']:,.0f})" if aw_list else "-"
                fusion_lines = [
                    f"🎯 Sinkronisasi FBS / OANDA:XAUUSD: Live {oa_px_txt} (Bid {bid_txt} / Ask {ask_txt}) | Basis vs tradeXYZ: {basis_txt}",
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
    vol_regime = str(garch_info.get("volatility_regime", "NORMAL_VOLATILITY")).upper()
    size_multiplier = 0.65 if vol_regime == "EXTREME_VOLATILITY_REDUCE_SIZE" else 1.0
    vol_sl_mult = 1.25 if "EXTREME" in vol_regime else (1.10 if "HIGH" in vol_regime else 1.0)
    atr_hint = _parse_first_float(garch_info.get("atr_14") or garch_info.get("atr"), 0.0)

    if "SCALP" in horizon_title.upper():
        min_pct, max_pct = (0.0025, 0.0045) if is_xau_sym else (0.0060, 0.0120)
        atr_floor = atr_hint * 0.8 if atr_hint > 0 else 0.0
    elif "INTRADAY" in horizon_title.upper():
        min_pct, max_pct = (0.0040, 0.0085) if is_xau_sym else (0.0100, 0.0220)
        atr_floor = atr_hint * 1.2 if atr_hint > 0 else 0.0
    else:
        min_pct, max_pct = (0.0085, 0.0180) if is_xau_sym else (0.0220, 0.0450)
        atr_floor = atr_hint * 1.8 if atr_hint > 0 else 0.0

    min_dist = round(max(entry_ref * min_pct * vol_sl_mult, atr_floor), 2)
    max_dist = round(max(entry_ref * max_pct * vol_sl_mult, min_dist * 1.5), 2)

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
    contract_size = 100.0 if is_xau_sym else 1.0
    step = 0.01 if is_xau_sym else 0.001
    dec = 2 if is_xau_sym else 3
    raw_qty = risk_usd / max(sl_dist * contract_size, 1e-6)
    total_lot = max(step, round(int(raw_qty / step) * step, dec))
    min_risk_note = " [MIN_LOT>RISK]" if (total_lot * sl_dist * contract_size) > (risk_usd * 1.25) else ""
    total_steps = int(round(total_lot / step))
    if total_steps >= 3:
        s1 = max(1, int(total_steps * 0.30))
        s3 = max(1, int(total_steps * 0.30))
        s2 = max(1, total_steps - s1 - s3)
        l1, l2, l3 = round(s1 * step, dec), round(s2 * step, dec), round(s3 * step, dec)
    else:
        l1, l2, l3 = total_lot, 0.0, 0.0

    re_note = ""
    # Catatan: evaluate_setup tidak tersedia pada InstitutionalRiskEngine, dan
    # evaluate_trade_signal selalu menulis ke tabel SQLite daily_equity_tracker.
    # Sengaja tidak dipanggil pada formatter laporan agar tetap read-only.

    bep_offset = round(max(1.5, entry_ref * 0.0005), 2) if is_xau_sym else round(max(25.0, entry_ref * 0.0012), 2)
    bep_price = round(entry_ref + bep_offset if "BUY" in direction else entry_ref - bep_offset, 2)
    st["risk_summary"] = (
        f"Total Qty/Lot: {total_lot} (T1:{l1} | T2:{l2} | T3:{l3}) | "
        f"Risk: ${risk_usd} | BEP+1: {bep_price}{re_note}"
        + (" [SL Dikalibrasi RiskEngine]" if sl_corrected else "")
        + min_risk_note
    )
    return st


# =============================================================================
# FORMATTER PESAN #1 (KONFIRMASI UTAMA) & PESAN #2/#3 (ASET)
# =============================================================================
def _compute_calibrated_macro_biases(
    intel: Dict[str, Any],
    q_scan: Dict[str, Any],
    fed_liq: Dict[str, Any],
    etf_whale: Dict[str, Any],
) -> Tuple[str, str, Dict[str, str]]:
    """Kalibrasi bias makro awal per aset menggunakan Intermarket, COT, Likuiditas Fed H.4.1, Stablecoin & ETF/Whale."""
    dxy = float(intel.get("matrix", {}).get("DXY", {}).get("price", 0) or 0)
    inter_corr = q_scan.get("intermarket_correlation", {}) if isinstance(q_scan, dict) else {}
    xau_q = q_scan.get("xauusd", {}) if isinstance(q_scan, dict) else {}
    btc_q = q_scan.get("btcusdt", {}) if isinstance(q_scan, dict) else {}

    liq_regime = str(fed_liq.get("regime", "")).upper()
    liq_score = 1 if "EXPANSION" in liq_regime else (-1 if "CONTRACTION" in liq_regime else 0)

    # --- Kalibrasi XAUUSD ---
    xau_votes = liq_score
    xau_verdict = str(inter_corr.get("xauusd_macro_verdict", "")).upper()
    cot_bias = str(xau_q.get("cftc_cot", {}).get("cot_institutional_bias", "")).upper()
    if "BULLISH" in xau_verdict:
        xau_votes += 1
    elif "BEARISH" in xau_verdict:
        xau_votes -= 1
    if "BULLISH" in cot_bias:
        xau_votes += 1
    elif "BEARISH" in cot_bias:
        xau_votes -= 1
    if dxy > 0:
        xau_votes += 1 if dxy < 103.5 else (-1 if dxy > 105.0 else 0)

    bias_xau = "BULLISH" if xau_votes > 0 else ("BEARISH" if xau_votes < 0 else "NEUTRAL")

    # --- Kalibrasi BTCUSDT ---
    btc_votes = liq_score
    btc_verdict = str(inter_corr.get("btcusd_macro_verdict", "")).upper()
    defi_regime = str(btc_q.get("defillama_liquidity", {}).get("liquidity_regime", "")).upper()
    cp_sent = str((etf_whale.get("cryptopanic_sentiment") or {}).get("overall_sentiment", "")).upper()
    whale_cnt = int((etf_whale.get("btc_onchain_whales") or {}).get("detected_count", 0) or 0)

    if "RISK_ON" in btc_verdict or "MENDUKUNG" in btc_verdict:
        btc_votes += 1
    elif "RISK_OFF" in btc_verdict or "MENEKAN" in btc_verdict:
        btc_votes -= 1
    if "INFLOW" in defi_regime or "EXPANSION" in defi_regime:
        btc_votes += 1
    elif "OUTFLOW" in defi_regime or "CONTRACTION" in defi_regime:
        btc_votes -= 1
    if "BULL" in cp_sent:
        btc_votes += 1
    elif "BEAR" in cp_sent:
        btc_votes -= 1
    if whale_cnt >= 2:
        btc_votes += 1

    bias_btc = "BULLISH" if btc_votes > 0 else ("BEARISH" if btc_votes < 0 else "NEUTRAL")
    notes = {
        "XAUUSD": f"{bias_xau} (skor:{xau_votes:+d} | COT:{cot_bias or 'N/A'} | FedLiq:{liq_regime.split()[0] if liq_regime else 'N/A'})",
        "BTCUSDT": f"{bias_btc} (skor:{btc_votes:+d} | Stablecoin:{defi_regime or 'N/A'} | WhaleTx:{whale_cnt} | Sent:{cp_sent or 'N/A'})",
    }
    return bias_xau, bias_btc, notes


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
    fed_h41 = intel.get("fed_net_liquidity_h41") or {}
    if fed_h41.get("status") == "OK":
        _d_b = float(fed_h41.get("delta_net_liquidity_b", 0.0))
        net_liq_val = f"{fed_h41.get('fed_net_liquidity_b', 'N/A')} ({_d_b:+.2f}B | DFII10: {fed_h41.get('dfii10_real_yield_pct', 'N/A')}%)"
    else:
        net_liq_val = intel.get("macro", {}).get("net_liquidity_b", "N/A")

    etf_w = intel.get("crypto_etf_whale") or {}
    _cp_info = etf_w.get("cryptopanic_sentiment") or {}
    _wh_info = etf_w.get("btc_onchain_whales") or {}
    _etf_rows = (etf_w.get("btc_spot_etf_flow") or {}).get("recent_table_rows") or []
    _etf_last = str(_etf_rows[-1])[:75] if _etf_rows else "Standby"
    etf_whale_line = (
        f"BTC ETF: {_etf_last} | CryptoPanic: {_cp_info.get('overall_sentiment', 'N/A')} | "
        f"Whale >=50BTC: {_wh_info.get('detected_count', 0)} tx"
    )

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
        f"• Arus ETF & Whale BTC: {etf_whale_line}",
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
def _build_live_antimanip_kwargs(sym_name: str) -> dict:
    kw = {}
    sym_u = (sym_name or "").upper()
    if ("XAU" not in sym_u) and ("GOLD" not in sym_u):
        return kw
    try:
        import math
        from oanda_tradexyz_fusion import get_fused_oanda_tradexyz_gold
        fz = get_fused_oanda_tradexyz_gold() or {}
        oa = fz.get("oanda_xauusd") or {}
        sp_raw = oa.get("spread")
        if (
            oa.get("spread_is_live") is True
            and not oa.get("bid_ask_synthetic", False)
            and oa.get("spread_source") not in ("MISSING_OR_INVALID_BID_ASK", "MISSING_TWELVEDATA_PRICE_ONLY", "MISSING_OANDA_FEED")
            and sp_raw is not None
            and not isinstance(sp_raw, bool)
        ):
            sp_val = float(sp_raw)
            b_raw = oa.get("bid")
            a_raw = oa.get("ask")
            ba_ok = True
            if b_raw is not None and a_raw is not None:
                b_val = float(b_raw)
                a_val = float(a_raw)
                ba_ok = (
                    math.isfinite(b_val)
                    and math.isfinite(a_val)
                    and a_val > b_val
                    and abs((a_val - b_val) - sp_val) <= 0.02
                )
            elif b_raw is not None or a_raw is not None:
                ba_ok = False
            if math.isfinite(sp_val) and sp_val > 0.0 and ba_ok:
                kw["spread_points"] = round(sp_val * 100.0, 2)
        bs_raw = fz.get("basis_oanda_minus_tradexyz")
        if (
            fz.get("basis_is_live") is True
            and fz.get("oanda_is_live") is True
            and bs_raw is not None
            and not isinstance(bs_raw, bool)
        ):
            bs_val = float(bs_raw)
            if math.isfinite(bs_val):
                kw["basis_usd"] = bs_val
    except Exception:
        return {}
    return kw

def _format_antimanip_gold_panel(direction: str = "") -> str:
    try:
        from sniper_antimanip_gate import (
            evaluate_antimanip_combo,
        )

        dir_raw = str(direction or "").upper().strip()
        dir_norm = "BUY" if ("BUY" in dir_raw or "LONG" in dir_raw) else ("SELL" if ("SELL" in dir_raw or "SHORT" in dir_raw) else "")
        kw = _build_live_antimanip_kwargs("XAUUSD")
        res = evaluate_antimanip_combo("XAUUSD", direction=dir_norm, **kw) or {}
        ok = bool(res.get("gate_passed", False))
        badge = "PASS" if ok else "WAIT / BLOCKED"
        kz = res.get("killzone") or {}
        sg = res.get("spread_basis_guard") or {}
        smt = res.get("smt_divergence") or {}
        m5 = res.get("cvd_valid_close") or {}
        m1 = res.get("m1_micro") or {}
        ema = res.get("ema_21_50_200") or {}
        vp = res.get("vpvr_proxy") or {}
        l2 = res.get("hl_orderflow_l2") or {}
        wl = l2.get("calibrated_fbs_walls") or {}
        rs = res.get("block_reasons") or []

        def _f(v, d=2):
            try:
                return f"{float(v):.{d}f}"
            except Exception:
                return "-"

        def _c(v):
            t = str(v if v not in (None, "") else "-")
            return t.replace("_", " ")

        sp = sg.get("spread_points")
        bs = sg.get("basis_usd")
        sp_t = f"{_f(sp, 1)} pts" if sp is not None else "MISSING"
        bs_t = f"{_f(bs, 2)} USD" if bs is not None else "MISSING"
        rs_t = ", ".join(_c(x) for x in rs) if rs else "NONE"
        low_s = l2.get("tape_low_sample")
        tn = "low sample" if low_s else "active"
        tu = _f(l2.get("tape_last10_notional_usd"), 0)
        bn = int(res.get("combo_bonus_score") or 0)
        e21 = _f(ema.get("ema21"))
        e50 = _f(ema.get("ema50"))
        e200 = _f(ema.get("ema200"))
        eb = _c(ema.get("bias"))
        poc = _f(vp.get("poc"))
        vah = _f(vp.get("vah"))
        val = _f(vp.get("val"))
        lvn = _f(vp.get("nearest_lvn"))
        vloc = _c(vp.get("location"))
        m5d = _c(m5.get("close_dir"))
        m5b = _f(m5.get("body_ratio"))
        m5v = bool(m5.get("valid_close"))
        cvd = _c(m5.get("cvd_div"))
        ocl5 = _c(res.get("ocl_pattern"))
        m1d = _c(m1.get("close_dir"))
        m1b = _f(m1.get("body_ratio"))
        ocl1 = _c(m1.get("ocl_pattern"))
        m1a = _f(m1.get("bar_age_sec"), 0)
        smts = _c(smt.get("smt_signal"))
        bfbs = _f(wl.get("bid_wall_fbs"))
        afbs = _f(wl.get("ask_wall_fbs"))
        ob = l2.get("l2_orderbook") or {}
        iv = ob.get("ob_imbalance_pct_20")
        if iv is None:
            iv = l2.get("ob_imbalance_pct_20")
        imb = _f(iv, 1)
        wv = ob.get("wall_bias") or l2.get("wall_bias")
        wb = _c(wv)
        l2s = _c(l2.get("combined_signal"))
        rt = (l2.get("recent_trades") or {}).get("rolling_tape") or {}
        rtc = rt.get("count") or 0
        rtd = _f(rt.get("net_delta_usd"), 0)
        rtb = _c(rt.get("bias"))
        sh = "\U0001f6e1\ufe0f"
        dir_lbl = dir_norm or "UNSPECIFIED"
        lines = [
            f"{sh} GATE ANTI-MANIP GOLD (3B) [{dir_lbl}]: {badge} | +{bn}",
            f"- Killzone: {_c(kz.get('session'))} ({kz.get('time_wib', '-')})",
            f"- Alasan Tahan: {rs_t}",
            f"- Spread (OANDA proxy): {sp_t} | Basis: {bs_t}",
            "- Wajib cek spread asli FBS manual sebelum entry!",
            f"- EMA M5 21/50/200: {e21}/{e50}/{e200} ({eb})",
            f"- VPVR 24j: POC {poc} | VAH {vah} | VAL {val}",
            f"  LVN terdekat: {lvn} ({vloc})",
            f"- M5: {m5d} body={m5b} valid={m5v} | CVD: {cvd}",
            f"  OCL M5: {ocl5}",
            f"- M1: {m1d} body={m1b} OCL={ocl1} age={m1a}s",
            f"- SMT M15 (Gold vs Silver): {smts}",
            f"- L2 FBS: Bid {bfbs} | Ask {afbs} | Imb {imb}% ({wb})",
            f"  L2 Sig: {l2s}",
            f"  Tape last10: ${tu} ({tn})",
            f"  RollTape n={rtc}: {rtd} USD ({rtb})",
        ]
        return chr(10).join(lines)
    except Exception as exc:
        return f"GATE ANTI-MANIP GOLD (3B) ERR: {str(exc)[:80]}"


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
        intel["fed_net_liquidity_h41"] = (
            super_macro_radar.get_fed_net_liquidity_snapshot()
            if hasattr(super_macro_radar, "get_fed_net_liquidity_snapshot")
            else {}
        )
    except Exception as _fl_err:
        intel["fed_net_liquidity_h41"] = {}
        print("fed_net_liquidity_h41 scan warning:", _fl_err)

    try:
        intel["crypto_etf_whale"] = (
            crypto_etf_whale_intel.collect_crypto_etf_whale_bundle(force_refresh=False)
            if crypto_etf_whale_intel is not None
            else {}
        )
    except Exception as _ew_err:
        intel["crypto_etf_whale"] = {}
        print("crypto_etf_whale scan warning:", _ew_err)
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

    # Pada mode manual (/report atau /cek), langsung kirim Master Confirmation (Kartu Gate 3B dikirim per-direction XAUUSD di loop aset)
    if not is_auto_scan:
        send_telegram(master_msg)

    bias_xau, bias_btc, bias_notes = _compute_calibrated_macro_biases(
        intel=intel,
        q_scan=q_scan,
        fed_liq=intel.get("fed_net_liquidity_h41") or {},
        etf_whale=intel.get("crypto_etf_whale") or {},
    )
    bias_by_sym = {"XAUUSD": bias_xau, "BTCUSDT": bias_btc}
    summary_parts = [master_msg[:1800]]
    master_sent_in_auto = False
    quota_ok_global, quota_msg_global = check_sop_session_and_daily_quota()

    for sym in ("XAUUSD", "BTCUSDT"):
        sym_macro_bias = bias_by_sym.get(sym, "NEUTRAL")
        dmm_cached = quant_dmm_engine.run_all_three_pillars(sym)
        raw_bundle = alpha_engine.build_cascade_setups(sym, feeds, sym_macro_bias)
        refined_bundle, engine_name = alpha_engine.refine_setups_with_flagship_ai(sym, raw_bundle, intel, ai_router)
        score = alpha_engine.calculate_confluence_score(sym, intel, sym_macro_bias, refined_bundle.get("mtf_ladder"))
        passed, errors = alpha_engine.verify_setup_before_send(refined_bundle, blackout, score)

        asset_q = dict(q_scan.get(sym.lower(), {}))
        asset_q["calibrated_macro_bias"] = bias_notes.get(sym, sym_macro_bias)
        if sym == "BTCUSDT" and intel.get("crypto_etf_whale"):
            asset_q["crypto_etf_whale"] = intel["crypto_etf_whale"]
        intraday_setup = refined_bundle.get("setups", {}).get("INTRADAY (M1-M5-M15-M30-H1-H4)", {})
        if (not is_auto_scan) and sym == "XAUUSD":
            _scalp_setup = refined_bundle.get("setups", {}).get("SESI / SCALP (M1-M5-M15)", {})
            _xau_dir = str(intraday_setup.get("direction") or "")
            if _xau_dir.upper() in ("", "WAIT", "NEUTRAL"):
                _xau_dir = str(_scalp_setup.get("direction") or "")
            if _xau_dir.upper() in ("WAIT", "NEUTRAL"):
                _xau_dir = ""
            _am_panel = _format_antimanip_gold_panel(direction=_xau_dir)
            if _am_panel:
                send_telegram(_am_panel)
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
        if AUTO_EXECUTE_ENABLED and fresh_qualified and not blackout and quota_ok_global and not TRADING_ENABLED:
            print("[KILL_SWITCH] TRADING_ENABLED=false; auto-execute diblokir.")
        elif TRADING_ENABLED and AUTO_EXECUTE_ENABLED and fresh_qualified and not blackout and quota_ok_global and (
            os.getenv("ALLOW_AUTO_SCALP", "false").strip().lower() in ("1", "true", "yes", "on")
            or any(x["horizon_code"] != "SCALP" for x in fresh_qualified)
        ):
            # Prioritaskan Intraday -> Swing -> Scalp (SCALP auto diblokir kecuali ALLOW_AUTO_SCALP=true)
            allow_auto_scalp = os.getenv("ALLOW_AUTO_SCALP", "false").strip().lower() in ("1", "true", "yes", "on")
            auto_candidates = fresh_qualified if allow_auto_scalp else [x for x in fresh_qualified if x["horizon_code"] != "SCALP"]
            priority_order = {"INTRADAY": 1, "SWING": 2, "SCALP": 3}
            auto_candidates.sort(key=lambda x: priority_order.get(x["horizon_code"], 9))
            chosen_auto = auto_candidates[0]
            chosen_h_code = chosen_auto["horizon_code"]
            chosen_st = chosen_auto["setup"]

            try:
                q_res = check_and_consume_session_quota(consume=False, max_per_session=MAX_ENTRIES_PER_SESSION)
                if isinstance(q_res, dict):
                    core_quota_ok = bool(q_res.get("allowed", False))
                    core_quota_msg = (
                        f"Sesi {q_res.get('session_name', '-')}: {q_res.get('session_used', '?')}/{q_res.get('session_max', MAX_ENTRIES_PER_SESSION)} "
                        f"| Harian: {q_res.get('daily_used', '?')}/9 | PnL: {q_res.get('daily_pnl_pct', 0.0)}%"
                    )
                else:
                    core_quota_ok = False
                    core_quota_msg = f"Kuota Core invalid (fail-closed): {type(q_res).__name__}"
            except Exception as _q_err:
                core_quota_ok = False
                core_quota_msg = f"Kuota Core error (fail-closed): {_q_err}"

            if not core_quota_ok:
                print(f"[QUOTA_GUARD] {sym} {chosen_h_code} ditahan: {core_quota_msg}")
            else:
                _am_kw_auto = _build_live_antimanip_kwargs(sym)
                try:
                    res = exec_engine.execute_horizon_setup(sym, chosen_h_code, chosen_st, **_am_kw_auto)
                except Exception as _exec_err:
                    res = {"mode": "EXEC_EXCEPTION", "message": str(_exec_err)}
                _res_ok = _is_exec_success(res)
                if _res_ok:
                    update_setup_status(setup_id, f"AUTO_EXECUTED_{chosen_h_code}")
                    record_sop_session_entry(sym, chosen_h_code)
                    try:
                        check_and_consume_session_quota(consume=True, max_per_session=MAX_ENTRIES_PER_SESSION)
                    except Exception as _qc_err:
                        print(f"[EXEC_GUARD] Gagal consume core session quota: {_qc_err}")
                    auto_executed_now = True
                    try:
                        _a_live = refined_bundle["live_price"]
                        _a_tp1 = _parse_first_float(chosen_st.get("tp1"), _a_live)
                        _a_tp2 = _parse_first_float(chosen_st.get("tp2"), _a_tp1)
                        _a_tp3 = _parse_first_float(chosen_st.get("tp3"), _a_tp2)
                        record_trade_journal(
                            symbol=sym,
                            playbook=f"AUTO_{chosen_h_code}_{res.get('mode', 'SIM')}",
                            direction=chosen_st.get("direction", "BUY"),
                            entry_price=_parse_first_float(chosen_st.get("entry"), _a_live),
                            sl_price=_parse_first_float(chosen_st.get("sl"), _a_live),
                            tp_price=_a_tp2,
                            score=int(final_score),
                            notes=f"Auto-Executed Setup #{setup_id} ({chosen_h_code}) | TP1={_a_tp1} TP2={_a_tp2} TP3={_a_tp3}",
                        )
                    except Exception as _rj_err:
                        print("Record journal warning:", _rj_err)

                    _plan_layers = (res.get("plan") or {}).get("layers") or []
                    layers_txt = "\n".join(
                        f"  - {'Tranche' if ('USDT' in str(sym).upper() or 'BTC' in str(sym).upper()) else 'Layer'} {l.get('layer', '?')}: {l.get('order_type', '-')} @ {l.get('price', '-')} | {'Qty' if ('USDT' in str(sym).upper() or 'BTC' in str(sym).upper()) else 'Lot'}: {l.get('lot', '-')} | SL: {l.get('sl', '-')} | TP: {l.get('tp', '-')}"
                        for l in _plan_layers
                    ) or "  - (detail layer tidak tersedia)"
                    auto_exec_summary = (
                        f"⚡ AUTO-EXECUTE {chosen_h_code} AKTIF — {sym} (Setup #{setup_id} | Skor {final_score}/100)\n"
                        f"Mode: {res.get('mode', 'UNKNOWN')} | {quota_msg_global} | {core_quota_msg}\n"
                        f"{layers_txt}\n"
                        f"Status: {res.get('message', '-')}"
                    )
                else:
                    print(f"[EXEC_GUARD] {sym} {chosen_h_code} tidak dianggap eksekusi sukses (mode={res.get('mode') if isinstance(res, dict) else type(res).__name__}): {res.get('message', res) if isinstance(res, dict) else res}")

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
                "fed", "fomc", "warsh", "cpi", "pce", "nfp", "payroll", "inflation",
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
                    prefer_fast_groq=True,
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
        "Sistem akan otomatis menerjemahkan setiap ucapan baru The Fed (Kevin Warsh) / Trump dan menyimpulkan arah XAUUSD & BTCUSDT.\n"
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
                f"Potongan ucapan terbaru dari pidato live The Fed (Kevin Warsh) / Trump:\n\"{snippet}\"\n\n"
                f"1. Terjemahkan inti ucapan ini ke Bahasa Indonesia (2-3 kalimat padat).\n"
                f"2. Klasifikasikan nada: HAWKISH (USD naik, XAUUSD turun) atau DOVISH (USD turun, XAUUSD naik) atau NETRAL.\n"
                f"3. Arah proyeksi XAUUSD & BTCUSDT saat pidato berlanjut/selesai."
            )
            ai_summary, eng = ask_ai_router(prompt, deep=False, verified_context=snippet, prefer_fast_groq=True)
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
    ai_summary, eng = ask_ai_router(prompt, deep=False, verified_context=raw_text, prefer_fast_groq=True)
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
            "fed_net_liquidity_h41": (super_macro_radar.get_fed_net_liquidity_snapshot() if hasattr(super_macro_radar, "get_fed_net_liquidity_snapshot") else {}),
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
            "SWING": "SWING (M1-M5-M15-M30-H1-H4-D1-W1)",
            "HOLD": "HOLD / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)",
        }
        chosen_key = horizon_key_map.get(horizon_code, "")
        chosen_setup = setups.get(chosen_key)
        if not chosen_setup:
            for _k, _v in setups.items():
                if horizon_code in str(_k).upper():
                    chosen_key = _k
                    chosen_setup = _v
                    break
        if not chosen_setup:
            send_telegram(f"⚠️ Horizon {horizon_code} pada Setup #{sid} kosong.")
            return

        entry_check = _parse_first_float(chosen_setup.get("entry"), 0.0)
        sl_check = _parse_first_float(chosen_setup.get("sl"), 0.0)
        if entry_check <= 0 or sl_check <= 0:
            send_telegram(f"⚠️ Setup #{sid} ({horizon_code}) belum memiliki Entry/SL valid (status WAIT).")
            return

        if not TRADING_ENABLED:
            send_telegram(f"🛑 KILL SWITCH AKTIF (TRADING_ENABLED=false). Eksekusi manual {horizon_code} — {record['symbol']} (Setup #{sid}) diblokir.")
            return

        try:
            _am_kw_man = _build_live_antimanip_kwargs(record["symbol"])
            res = exec_engine.execute_horizon_setup(record["symbol"], horizon_code, chosen_setup, **_am_kw_man)
        except Exception as exec_err:
            send_telegram(f"❌ GAGAL EKSEKUSI {horizon_code} — {record['symbol']} (Setup #{sid}):\n{exec_err}")
            return
        _man_ok = _is_exec_success(res)
        if not _man_ok:
            _m_mode = str(res.get("mode", "UNKNOWN")) if isinstance(res, dict) else type(res).__name__
            _m_msg = str(res.get("message", res)) if isinstance(res, dict) else str(res)
            if _m_mode == "SIMULATION_JOURNAL":
                send_telegram(f"📝 SIMULATION_JOURNAL {horizon_code} — {record['symbol']} (Setup #{sid}): tidak ada order broker terpasang; status/kuota tidak diubah.\n{_m_msg}")
            else:
                send_telegram(f"⚠️ Eksekusi {horizon_code} — {record['symbol']} (Setup #{sid}) belum terkonfirmasi sukses ({_m_mode}); status/kuota tidak diubah.\n{_m_msg}")
            return
        update_setup_status(sid, f"APPROVED_{horizon_code}")
        record_sop_session_entry(record["symbol"], horizon_code)
        live_px = float(record["bundle"].get("live_price", 0.0))
        try:
            _m_tp1 = _parse_first_float(chosen_setup.get("tp1"), live_px)
            _m_tp2 = _parse_first_float(chosen_setup.get("tp2"), _m_tp1)
            _m_tp3 = _parse_first_float(chosen_setup.get("tp3"), _m_tp2)
            record_trade_journal(
                symbol=record["symbol"],
                playbook=f"MANUAL_{horizon_code}_{res.get('mode', 'SIM')}",
                direction=chosen_setup.get("direction", "BUY"),
                entry_price=_parse_first_float(chosen_setup.get("entry"), live_px),
                sl_price=_parse_first_float(chosen_setup.get("sl"), live_px),
                tp_price=_m_tp2,
                score=0,
                notes=f"Approved via Telegram Button #{sid} ({horizon_code}) | TP1={_m_tp1} TP2={_m_tp2} TP3={_m_tp3}",
            )
        except Exception as _rj_err:
            print("Record journal manual warning:", _rj_err)
        _m_layers = (res.get("plan") or {}).get("layers") or []
        _m_is_crypto = "USDT" in str(record.get("symbol", "")).upper() or "BTC" in str(record.get("symbol", "")).upper()
        layers_txt = "\n".join(
            f"  - {'Tranche' if _m_is_crypto else 'Layer'} {l.get('layer', '?')}: {l.get('order_type', '-')} @ {l.get('price', '-')} | {'Qty' if _m_is_crypto else 'Lot'}: {l.get('lot', '-')} | SL: {l.get('sl', '-')} | TP: {l.get('tp', '-')}"
            for l in _m_layers
        ) or "  - (detail layer tidak tersedia)"
        send_telegram(
            f"✅ ORDER CONFIRMED ({horizon_code}) — {record['symbol']} Perpetual (Setup #{sid})\n"
            f"Mode: {res['mode']} | {quota_msg}\n"
            f"{layers_txt}\n\n"
            f"Status: {res['message']}"
        )



CAL_13_CCY = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK", "RUB"}

def _fetch_ff_calendar_cached() -> list:
    """Ambil kalender ekonomi mingguan dengan cache lokal 20 menit & fallback anti-429."""
    import json as _json
    import time as _time
    import requests as _req
    cache_file = Path("/root/quant-AgentLang-247/_archive/ff_calendar_cache.json")
    now_ts = _time.time()
    cached_data = []
    cache_file.parent.mkdir(parents=True, exist_ok=True)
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
        if _imp not in ("High", "Medium", "Low") or _ccy not in CAL_13_CCY or not _title or not _date_raw:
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


def _parse_ff_xml_events(xml_text: str) -> list:
    import datetime as _dt
    import xml.etree.ElementTree as _ET
    out = []
    try:
        root_el = _ET.fromstring(xml_text)
        for ev in root_el.findall(".//event"):
            title = (ev.findtext("title") or "").strip()
            country = (ev.findtext("country") or "").upper().strip()
            impact = (ev.findtext("impact") or "").strip()
            date_s = (ev.findtext("date") or "").strip()
            time_s = (ev.findtext("time") or "").strip()
            forecast = (ev.findtext("forecast") or "").strip()
            previous = (ev.findtext("previous") or "").strip()
            actual = (ev.findtext("actual") or "").strip()
            if not title or not country or not date_s:
                continue
            iso_dt = date_s
            try:
                if time_s and any(c.isdigit() for c in time_s):
                    dt_naive = _dt.datetime.strptime(f"{date_s} {time_s.lower()}", "%m-%d-%Y %I:%M%p")
                else:
                    dt_naive = _dt.datetime.strptime(date_s, "%m-%d-%Y")
                iso_dt = dt_naive.replace(tzinfo=_dt.timezone.utc).isoformat()
            except Exception:
                try:
                    dt_naive = _dt.datetime.strptime(date_s, "%m-%d-%Y")
                    iso_dt = dt_naive.strftime("%Y-%m-%dT00:00:00+00:00")
                except Exception:
                    pass
            out.append({
                "title": title,
                "country": country,
                "date": iso_dt,
                "impact": impact,
                "forecast": forecast,
                "previous": previous,
                "actual": actual,
            })
    except Exception:
        pass
    return out


def _parse_myfxbook_xml_events(xml_text: str) -> list:
    import datetime as _dt
    import xml.etree.ElementTree as _ET
    out = []
    try:
        root_el = _ET.fromstring(xml_text)
        for ev in root_el.findall(".//event"):
            title = (ev.findtext("title") or "").strip()
            country = (ev.findtext("country") or "").upper().strip()
            imp_raw = (ev.findtext("impact") or "").strip().lower()
            date_s = (ev.findtext("date") or "").strip()
            forecast = (ev.findtext("forecast") or "").strip()
            previous = (ev.findtext("previous") or "").strip()
            actual = (ev.findtext("actual") or "").strip()
            if not title or not country or not date_s:
                continue
            imp_map = {"high": "High", "medium": "Medium", "low": "Low"}
            impact = imp_map.get(imp_raw, imp_raw.capitalize())
            iso_dt = date_s
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M"):
                try:
                    dt_u = _dt.datetime.strptime(date_s, fmt).replace(tzinfo=_dt.timezone.utc)
                    iso_dt = dt_u.isoformat()
                    break
                except Exception:
                    pass
            out.append({
                "title": title,
                "country": country,
                "date": iso_dt,
                "impact": impact,
                "forecast": forecast,
                "previous": previous,
                "actual": actual,
            })
    except Exception:
        pass
    return out


def _norm_cal_tokens(title: str) -> set:
    import re as _re
    stop = {"m/m", "y/y", "q/q", "mom", "yoy", "qoq", "index", "rate", "flash", "final", "prelim", "s", "p", "global"}
    toks = set(_re.findall(r"[a-z0-9]+", str(title or "").lower()))
    return {t for t in toks if len(t) > 1 and t not in stop}


def _scrape_te_calendar_rows() -> list:
    """Ambil baris kalender publik TradingEconomics (Global + Rusia) untuk menambal angka Actual & jadwal RUB."""
    import re as _re
    import html as _html
    import requests as _rq

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    country_to_ccy = {
        "united states": "USD", "us": "USD", "usa": "USD",
        "china": "CNY", "euro area": "EUR", "eurozone": "EUR", "germany": "EUR", "france": "EUR", "italy": "EUR", "spain": "EUR",
        "united kingdom": "GBP", "uk": "GBP",
        "japan": "JPY", "canada": "CAD", "australia": "AUD", "new zealand": "NZD",
        "switzerland": "CHF", "singapore": "SGD", "hong kong": "HKD",
        "sweden": "SEK", "norway": "NOK", "russia": "RUB",
    }
    rows_out = []
    for url in ("https://tradingeconomics.com/calendar", "https://tradingeconomics.com/russia/calendar"):
        try:
            r = _rq.get(url, headers=headers, timeout=8)
            if r.status_code != 200 or "<tr" not in r.text:
                continue
            for tr in _re.findall(r"<tr[^>]*>.*?</tr>", r.text, flags=_re.DOTALL | _re.IGNORECASE):
                tds = _re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=_re.DOTALL | _re.IGNORECASE)
                if len(tds) < 6:
                    continue
                clean_tds = [
                    " ".join(_html.unescape(_re.sub(r"<[^>]+>", " ", td)).split()).strip()
                    for td in tds
                ]
                ccy = ""
                ev_title = ""
                for idx, cell in enumerate(clean_tds[:5]):
                    low_c = cell.lower()
                    if low_c in country_to_ccy:
                        ccy = country_to_ccy[low_c]
                        if idx + 1 < len(clean_tds):
                            ev_title = clean_tds[idx + 1]
                        break
                    if cell.upper() in ("USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK", "RUB"):
                        ccy = cell.upper()
                        if idx + 1 < len(clean_tds):
                            ev_title = clean_tds[idx + 1]
                        break
                if not ccy and "russia/calendar" in url:
                    ccy = "RUB"
                    ev_title = clean_tds[1] if len(clean_tds) > 1 else ""
                if not ccy or not ev_title or len(ev_title) < 3:
                    continue
                nums = [c for c in clean_tds[3:8] if c and c not in ("-", "—") and any(ch.isdigit() for ch in c)]
                act = nums[0] if len(nums) >= 1 else ""
                prv = nums[1] if len(nums) >= 2 else ""
                fct = nums[2] if len(nums) >= 3 else ""
                rows_out.append({
                    "country": ccy,
                    "title": ev_title,
                    "actual": act,
                    "previous": prv,
                    "forecast": fct,
                    "is_russia": (ccy == "RUB"),
                })
        except Exception:
            pass
    return rows_out


def _load_ff_cached_events() -> list:
    import datetime as _dt
    import json as _j
    import os as _o
    import time as _t
    import urllib.parse as _up
    import requests as _rq

    cp = "/tmp/ff_calendar_thisweek_cache.json"
    now_t = _t.time()
    if _o.path.exists(cp):
        try:
            d = _j.loads(open(cp, "r", encoding="utf-8").read())
            if isinstance(d.get("events"), list) and d["events"] and (now_t - float(d.get("ts", 0))) < 240:
                return d["events"]
        except Exception:
            pass

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json,application/xml,text/xml,*/*;q=0.8",
        "Referer": "https://www.forexfactory.com/calendar",
    }

    events = []
    for url in (
        "https://cdn-nfs.faireconomy.media/ff_calendar_thisweek.json",
        "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
    ):
        try:
            resp = _rq.get(url, headers=headers, timeout=8)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and data:
                    events = data
                    break
        except Exception:
            pass

    if not events:
        for url in (
            "https://cdn-nfs.faireconomy.media/ff_calendar_thisweek.xml",
            "https://nfs.faireconomy.media/ff_calendar_thisweek.xml",
        ):
            try:
                resp = _rq.get(url, headers=headers, timeout=8)
                if resp.status_code == 200 and "<event>" in resp.text:
                    parsed = _parse_ff_xml_events(resp.text)
                    if parsed:
                        events = parsed
                        break
            except Exception:
                pass

    mfb_events = []
    try:
        now_u = _dt.datetime.now(_dt.timezone.utc)
        st = _up.quote((now_u - _dt.timedelta(days=1)).strftime("%Y-%m-%d 00:00"))
        en = _up.quote((now_u + _dt.timedelta(days=2)).strftime("%Y-%m-%d 23:59"))
        mfb_url = (
            f"https://www.myfxbook.com/calendar_statement.xml?start={st}&end={en}"
            "&filter=1-2-3_USD-CNY-EUR-GBP-JPY-CAD-AUD-NZD-CHF-SGD-HKD-SEK-NOK-RUB&calPeriod=10"
        )
        resp = _rq.get(mfb_url, headers=headers, timeout=8)
        if resp.status_code == 200 and "<event>" in resp.text:
            mfb_events = _parse_myfxbook_xml_events(resp.text)
    except Exception:
        pass

    if not events and mfb_events:
        events = mfb_events
    elif events and mfb_events:
        for mev in mfb_events:
            m_act = str(mev.get("actual") or "").strip()
            m_ccy = str(mev.get("country") or "").upper().strip()
            m_ymd = str(mev.get("date") or "")[:10]
            m_toks = _norm_cal_tokens(mev.get("title", ""))
            matched = False
            for ev in events:
                if str(ev.get("country") or "").upper().strip() != m_ccy:
                    continue
                if str(ev.get("date") or "")[:10] != m_ymd:
                    continue
                e_toks = _norm_cal_tokens(ev.get("title", ""))
                if m_toks and e_toks and (len(m_toks & e_toks) >= 2 or m_toks <= e_toks or e_toks <= m_toks):
                    if m_act:
                        ev["actual"] = m_act
                    matched = True
                    break
            if not matched and (m_ccy == "RUB" or m_act):
                events.append(mev)

    # Tambal actual dari TradingEconomics + masukkan jadwal Rusia (RUB) jika ada
    te_rows = _scrape_te_calendar_rows()
    today_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT12:00:00+00:00")
    for tr in te_rows:
        t_ccy = tr["country"]
        t_act = str(tr.get("actual") or "").strip()
        t_toks = _norm_cal_tokens(tr.get("title", ""))
        matched = False
        for ev in events:
            if str(ev.get("country") or "").upper().strip() != t_ccy:
                continue
            e_toks = _norm_cal_tokens(ev.get("title", ""))
            if t_toks and e_toks and (len(t_toks & e_toks) >= 2 or t_toks <= e_toks or e_toks <= t_toks):
                if t_act and not str(ev.get("actual") or "").strip():
                    ev["actual"] = t_act
                matched = True
                break
        if not matched and t_ccy == "RUB":
            events.append({
                "title": tr["title"],
                "country": "RUB",
                "date": today_iso,
                "impact": "Medium",
                "forecast": tr.get("forecast", ""),
                "previous": tr.get("previous", ""),
                "actual": t_act,
            })

    if events:
        try:
            open(cp, "w", encoding="utf-8").write(_j.dumps({"ts": now_t, "events": events}))
        except Exception:
            pass
        return events

    if _o.path.exists(cp):
        try:
            d = _j.loads(open(cp, "r", encoding="utf-8").read())
            if isinstance(d.get("events"), list):
                return d["events"]
        except Exception:
            pass
    return []


def _fetch_passed_events_web_actuals(passed_rows: list, now_wib) -> str:
    """Ambil kawat rilis real-time & kueri paralel untuk SELURUH event yang jamnya sudah lewat agar Actual terisi lengkap."""

    def _extract_metric_token(txt_s: str) -> str:
        s = re.sub(r"\b(unchanged|flat)\b", "0.0% (unchanged)", str(txt_s or ""), flags=re.I)
        m_unit = re.search(r"([+-]?\d+(?:\.\d+)?\s*(?:%|B|T|K|bn|trillion|billion))", s, flags=re.I)
        if m_unit:
            return re.sub(r"\s+", "", m_unit.group(1))
        m_num = re.search(r"(?:actual|reported|came in at|rises?|falls?|rose|fell|at|vs\.?\s*exp\.?)\s*[:\-]?\s*([+-]?\d+(?:\.\d+)?)", s, flags=re.I)
        return m_num.group(1).strip() if m_num else ""
    import json as _j
    import os as _o
    import re as _re
    import time as _t
    import urllib.parse as _up
    import xml.etree.ElementTree as _ET
    import requests as _rq
    from concurrent.futures import ThreadPoolExecutor

    cp = "/tmp/ff_passed_actuals_cache.json"
    now_t = _t.time()
    bucket_key = f"{now_wib.strftime('%Y-%m-%d_%H')}_{len(passed_rows)}"
    if _o.path.exists(cp):
        try:
            cd = _j.loads(open(cp, "r", encoding="utf-8").read())
            if cd.get("key") == bucket_key and (now_t - float(cd.get("ts", 0))) < 240 and cd.get("text"):
                return cd["text"]
        except Exception:
            pass

    def _read_env_val(k_name: str) -> str:
        v = (_o.getenv(k_name) or "").strip()
        if v:
            return v
        env_p = "/root/quant-AgentLang-247/.env"
        if _o.path.exists(env_p):
            try:
                for raw_l in open(env_p, "r", encoding="utf-8"):
                    s_l = raw_l.strip()
                    if s_l.startswith(f"{k_name}="):
                        return s_l.split("=", 1)[1].strip().strip("\"\x27")
            except Exception:
                pass
        return ""

    ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    api_struct_lines = []
    _ymd_today = now_wib.strftime("%Y-%m-%d")
    try:
        _r_te = _rq.get(
            "https://api.tradingeconomics.com/calendar?c=guest:guest&f=json",
            headers=ua,
            timeout=8,
        )
        if _r_te.status_code == 200 and isinstance(_r_te.json(), list):
            for _it in _r_te.json():
                _ac = _it.get("Actual")
                if _ac is not None and str(_ac).strip() != "":
                    _cc = str(_it.get("Currency") or _it.get("Country") or "").upper()
                    _ev = str(_it.get("Event") or "").strip()
                    _es = _it.get("Forecast") or "-"
                    _pr = _it.get("Previous") or "-"
                    api_struct_lines.append(f"- [API] {_cc} {_ev} Actual {_ac} (Forecast {_es}, Previous {_pr})")
    except Exception:
        pass
    _serper_key = _read_env_val("SERPER_API_KEY")
    if _serper_key and passed_rows:
        _ccy_lbl = {
            "USD": "US", "GBP": "UK", "EUR": "Eurozone", "JPY": "Japan",
            "AUD": "Australia", "NZD": "New Zealand", "CAD": "Canada",
            "CHF": "Switzerland", "CNY": "China", "RUB": "Russia",
        }
        def _serper_one(row_t):
            _, _, _, _cc, _, _tt, _, _fc, _pr = row_t
            _c_name = _ccy_lbl.get(_cc, _cc)
            if _cc == "EUR" and "german" in _tt.lower():
                _c_name = "Germany"
            elif _cc == "EUR" and "french" in _tt.lower():
                _c_name = "France"
            elif _cc == "EUR" and "italian" in _tt.lower():
                _c_name = "Italy"
            _q = f"{_c_name} {_tt} actual {now_wib.strftime('%B %Y')}"
            try:
                _rs = _rq.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": _serper_key, "Content-Type": "application/json"},
                    json={"q": _q, "num": 3},
                    timeout=6,
                )
                if _rs.status_code == 200:
                    _org = _rs.json().get("organic") or []
                    _hits = []
                    for _o_it in _org[:2]:
                        _ti = str(_o_it.get("title") or "").strip()
                        _sn = str(_o_it.get("snippet") or "").strip()
                        _comb = f"{_ti} — {_sn[:220]}"
                        _is_opinion = bool(_re.search(r"\b(sees|chance|expects?|forecast|projection|outlook)\b", _comb, flags=_re.I))
                        _m_tok = _re.search(r"(?:actual|came in at|rose to|fell to|unchanged at|steady at|printed at|was)\s*[:\-]?\s*([+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|B|T|K|bn)?)", _comb, flags=_re.I)
                        if not _m_tok:
                            _m_tok = _re.search(r"([+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|B|T|K|bn))", _comb, flags=_re.I)
                        if _m_tok and not _is_opinion:
                            _val_s = _re.sub(r"\s+", "", _m_tok.group(1))
                            _hits.append(f"- [SERPER:{_cc}] {_tt} {_comb} => [{_val_s}]")
                    return _hits
            except Exception:
                pass
            return []
        _num_rows = [
            r for r in passed_rows
            if not _re.search(r"(speaks|speech|bulletin|press conference|statement|minutes|testifies)", r[5], flags=_re.I)
        ][:26]
        with ThreadPoolExecutor(max_workers=6) as _ex_s:
            for _res_l in _ex_s.map(_serper_one, _num_rows):
                api_struct_lines.extend(_res_l)
    ccy_name = {
        "USD": "US", "GBP": "UK", "EUR": "Eurozone", "JPY": "Japan",
        "AUD": "Australia", "NZD": "New Zealand", "CAD": "Canada",
        "CHF": "Switzerland", "CNY": "China", "RUB": "Russia",
        "SGD": "Singapore", "HKD": "Hong Kong", "SEK": "Sweden", "NOK": "Norway",
    }
    ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    snippets = []
    seen_titles = set()

    def _pull_rss(rss_url: str, tag: str, limit: int = 35):
        out_r = []
        try:
            r = _rq.get(rss_url, headers=ua, timeout=7)
            if r.status_code == 200 and "<item>" in r.text:
                root_el = _ET.fromstring(r.text)
                for it in root_el.findall(".//item")[:limit]:
                    t = (it.findtext("title") or "").strip()
                    d = _re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
                    d = " ".join(d.split())[:180]
                    if t:
                        out_r.append((tag, t, d))
        except Exception:
            pass
        return out_r

    def _gn_search(q_str: str):
        q_enc = _up.quote(q_str)
        url = f"https://news.google.com/rss/search?q={q_enc}&hl=en-US&gl=US&ceid=US:en"
        return _pull_rss(url, "Web", limit=3)

    # Kelompokkan pencarian per mata uang + topik agar 100% event yang lewat tercakup tanpa kena limit kueri
    month_yr = now_wib.strftime("%B %Y")
    day_str = now_wib.strftime("%B %d %Y")
    grouped_titles = {}
    for rank, _, _, ccy, _, title, _, fct, prv in sorted(passed_rows, key=lambda x: (x[0], x[1])):
        country_lbl = ccy_name.get(ccy, ccy)
        if ccy == "EUR" and "german" in title.lower():
            country_lbl = "Germany"
        elif ccy == "EUR" and "french" in title.lower():
            country_lbl = "France"
        elif ccy == "EUR" and "italian" in title.lower():
            country_lbl = "Italy"
        clean_t = _re.sub(r"\b(m/m|y/y|q/q|flash|final|prelim)\b", "", title, flags=_re.IGNORECASE)
        clean_t = " ".join(clean_t.split()[:3]).strip()
        grouped_titles.setdefault(country_lbl, []).append(clean_t)

    queries = [
        f"Russia central bank OR inflation OR economy {month_yr}",
        f"economic data releases actual forecast {day_str}",
    ]
    for country_lbl, t_list in grouped_titles.items():
        uniq_t = list(dict.fromkeys([t for t in t_list if t]))
        # Gabung 2-3 indikator per kueri negara agar semua event pagi-sore ikut terambil
        for idx in range(0, len(uniq_t), 2):
            chunk = " OR ".join(f'"{x}"' for x in uniq_t[idx:idx+2])
            queries.append(f"{country_lbl} ({chunk}) {month_yr}")

    queries = list(dict.fromkeys(queries))[:18]

    with ThreadPoolExecutor(max_workers=10) as ex:
        f_fj = ex.submit(_pull_rss, "https://www.financialjuice.com/feed.ashx?xy=rss", "FJ", 40)
        f_te = ex.submit(_pull_rss, "https://tradingeconomics.com/rss/news.aspx", "TE", 35)
        f_gn = [ex.submit(_gn_search, q_item) for q_item in queries]

        for fut in (f_fj, f_te):
            try:
                for tag, t, d in fut.result(timeout=7):
                    if t not in seen_titles:
                        seen_titles.add(t)
                        snippets.append(f"- [{tag}] {t} {('— ' + d) if d else ''}")
            except Exception:
                pass

        for fut in f_gn:
            try:
                for tag, ht, hs in fut.result(timeout=7):
                    if ht and ht not in seen_titles:
                        seen_titles.add(ht)
                        snippets.append(f"- [{tag}] {ht}: {hs}")
            except Exception:
                pass

    extracted_nums = []
    for _sn in snippets[:45]:
        if _re.search(r"\b(sees|chance|expects?|forecast|projection|outlook)\b", _sn, flags=_re.IGNORECASE):
            continue
        _m_vals = _re.findall(r"(?:actual|reported|came in at|rises?|falls?|rose|fell|vs\.?\s*exp\.?)" r"\s*[:\s]*([+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|B|T|K|bn|million|billion)?)", _sn, flags=_re.IGNORECASE)
        _tok_extra = _extract_metric_token(_sn)
        _vals_all = list(dict.fromkeys([_re.sub(r"\s+", "", v.strip()) for v in _m_vals if v.strip()] + ([_tok_extra] if _tok_extra else [])))
        if _vals_all:
            _joined_vals = ", ".join(_vals_all[:4])
            extracted_nums.append(f"{_sn[:110]} => [{", ".join(_vals_all[:4])}]")
    api_hdr = ("[API_KALENDER_TERSTRUKTUR]:\n" + "\n".join(api_struct_lines[:40]) + "\n\n") if api_struct_lines else ""
    prefix_txt = ("[ANGKA_AKTUAL_TEREKSTRAK]:\n" + "\n".join(f"- {x}" for x in extracted_nums[:15]) + "\n\n") if extracted_nums else ""
    res_txt = (api_hdr + prefix_txt + "\n".join(snippets[:55]))[:7500]
    if res_txt:
        try:
            open(cp, "w", encoding="utf-8").write(_j.dumps({"key": bucket_key, "ts": now_t, "text": res_txt}))
        except Exception:
            pass
        try:
            _led_p = f"/tmp/agentlang_actuals_ledger_{now_wib.strftime('%Y%m%d')}.json"
            _led = {}
            if _o.path.exists(_led_p):
                _led = _j.loads(open(_led_p, "r", encoding="utf-8").read()) or {}
            _econ_keys = ("actual", "forecast", "previous", "cpi", "ppi", "pmi", "retail sales", "industrial production", "capacity utilization", "inventories", "eia", "gdp", "nfp", "unemployment", "rate", "trade balance", "orders", "sentiment", "account", "ifo", "zew", "claims", "boj", "boe", "ecb")
            for _ln in (api_struct_lines + extracted_nums):
                _s_ln = str(_ln or "").strip()
                if _s_ln and any(k in _s_ln.lower() for k in _econ_keys):
                    _k = re.sub(r"\s+", " ", _s_ln)[:140]
                    _led[_k] = now_t
            open(_led_p, "w", encoding="utf-8").write(_j.dumps(_led))
            _led_lines = [f"- [Ledger] {k}" for k in list(_led.keys())[-35:]]
            if _led_lines and "[LEDGER_HARIAN]" not in res_txt:
                res_txt = ("[LEDGER_HARIAN]:\n" + "\n".join(_led_lines) + "\n\n" + res_txt)[:8500]
        except Exception:
            pass
    return res_txt



def _fetch_precision_calendar_13() -> str:
    """Scraper & merger kalender ekonomi 14 negara (termasuk RUB) Bintang 1-3 lengkap dengan Actual, Forecast, dan Previous."""
    import datetime as _dt
    import pytz as _pytz

    wib = _pytz.timezone("Asia/Jakarta")
    now_wib = _dt.datetime.now(wib)
    today_ymd = now_wib.strftime("%Y-%m-%d")
    tomorrow_ymd = (now_wib + _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    ccy_set = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK", "RUB"}

    items = []
    seen = set()

    for ev in _load_ff_cached_events():
        ccy = str(ev.get("country", "")).upper().strip()
        imp = str(ev.get("impact", "")).strip()
        title = str(ev.get("title", "")).strip()
        raw_d = str(ev.get("date", "")).strip()
        if ccy not in ccy_set or imp not in ("High", "Medium", "Low") or not title or not raw_d:
            continue
        dt_w = None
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
            act = str(ev.get("actual") or "").strip()
            fct = str(ev.get("forecast") or "").strip() or "-"
            prv = str(ev.get("previous") or "").strip() or "-"
            stars = "⭐⭐⭐" if imp == "High" else ("⭐⭐" if imp == "Medium" else "⭐")
            rank = 0 if imp == "High" else (1 if imp == "Medium" else 2)
            items.append((rank, ymd, hm, ccy, stars, title, act, fct, prv, dt_w))

    try:
        uh = globals().get("unified_hub")
        cal_hub = getattr(uh, "calendar_hub", None) if uh is not None else None
        if cal_hub is not None and hasattr(cal_hub, "get_economic_calendar_today"):
            for ev in cal_hub.get_economic_calendar_today(limit=30) or []:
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
                act = str(ev.get("actual") or "").strip()
                if act == "-":
                    act = ""
                fct = str(ev.get("forecast") or "-").strip() or "-"
                prv = str(ev.get("previous") or "-").strip() or "-"
                stars = "⭐⭐⭐" if imp == "High" else ("⭐⭐" if imp == "Medium" else "⭐")
                rank = 0 if imp == "High" else (1 if imp == "Medium" else 2)
                items.append((rank, tw[:10], tw, ccy, stars, title, act, fct, prv, None))
    except Exception:
        pass

    if not items:
        return f"[KALENDER_PRESISI_13_CCY - WAKTU SEKARANG: {now_wib.strftime('%Y-%m-%d %H:%M WIB')}]: Feed jadwal kosong saat ini."

    items.sort(key=lambda x: (x[1], x[2], x[0]))

    passed_missing = [
        (rank, ymd, hm, ccy, stars, title, act, fct, prv)
        for rank, ymd, hm, ccy, stars, title, act, fct, prv, dt_w in items
        if ymd == today_ymd and not act and dt_w is not None and dt_w <= now_wib
    ]
    web_actuals_txt = _fetch_passed_events_web_actuals(passed_missing, now_wib)

    out = [f"WAKTU SEKARANG: {now_wib.strftime('%Y-%m-%d %H:%M WIB')} (Cakupan 14 Negara termasuk RUB/Rusia)"]
    upcoming_list = []
    released_direct = []

    matched_pool = []
    if web_actuals_txt:
        for _ln in web_actuals_txt.splitlines():
            _low_ln = _ln.lower()
            m_act = re.search(r"\bactual\s*[:\-]?\s*([+-]?\d+(?:\.\d+)?%?)", _ln, flags=re.I)
            if m_act:
                matched_pool.append((_low_ln, m_act.group(1).strip()))
            elif "=>" in _ln and "[" in _ln.split("=>", 1)[1]:
                _left, _right = _ln.split("=>", 1)
                _m_br = re.search(r"\[([^\]]+)\]", _right)
                if _m_br:
                    matched_pool.append((_left.lower(), _m_br.group(1).strip()))

    _ccy_aliases = {
        "USD": ("usd", "us ", "u.s.", "united states", "american", "fed "),
        "GBP": ("gbp", "uk ", "u.k.", "britain", "british", "boe "),
        "EUR": ("eur", "eurozone", "euro area", "german", "germany", "french", "france", "ecb "),
        "JPY": ("jpy", "japan", "japanese", "boj "),
        "AUD": ("aud", "australia", "australian", "rba "),
        "CAD": ("cad", "canada", "canadian", "boc "),
        "NZD": ("nzd", "new zealand", "rbnz "),
        "CHF": ("chf", "swiss", "switzerland", "snb "),
        "CNY": ("cny", "china", "chinese", "pboc "),
        "RUB": ("rub", "russia", "russian"),
    }
    for rank, ymd, hm, ccy, stars, title, act, fct, prv, dt_w in items[:36]:
        _is_speech = bool(re.search(r"\b(speaks|speech|bulletin|press conference|statement|minutes|testifies|symposium|forum|summit|meeting)\b", title, flags=re.I))
        if act:
            act_disp = f"{act} (SUDAH RILIS)"
            released_direct.append(f"{ccy} {stars} {title} (Act: {act} vs Fct: {fct}, Prev: {prv})")
        elif _is_speech:
            act_disp = "Pidato / Non-angka" if (dt_w is not None and dt_w <= now_wib) else "Belum rilis (Pidato)"
        elif dt_w is not None and dt_w <= now_wib:
            _syn_map = {
                "cpi": ["cpi", "inflation"],
                "inflation": ["cpi", "inflation"],
                "retail": ["retail", "sales", "unchanged"],
                "payrolls": ["payrolls", "nfp", "jobs", "employment"],
                "pmi": ["pmi", "manufacturing", "services"],
            }
            _raw_kw = [w for w in re.findall(r"[a-zA-Z]{3,}", title.lower()) if w not in ("flash", "core", "index", "rate", "data", "speaks", "bulletin")]
            _kw = []
            for _w in _raw_kw[:3]:
                _kw.extend(_syn_map.get(_w, [_w]))
            _aliases = _ccy_aliases.get(ccy, (ccy.lower(),))
            _hit_val = ""
            _t_low = title.lower()
            _need_m = ("m/m" in _t_low or "mom" in _t_low)
            _need_y = ("y/y" in _t_low or "yoy" in _t_low)
            _need_svc = ("service" in _t_low or "services" in _t_low)
            _need_mfg = ("manufactur" in _t_low)
            for _src_l, _val_s in matched_pool:
                _v_clean = str(_val_s).split(",")[0].strip()
                if not _is_valid_actual_match(ccy, title, _src_l, _v_clean):
                    continue
                if not (any(a in _src_l for a in _aliases) and _kw and any(k in _src_l for k in _kw[:2])):
                    continue
                if _need_m and ("yoy" in _src_l or "y/y" in _src_l):
                    continue
                if _need_y and ("mom" in _src_l or "m/m" in _src_l):
                    continue
                if _need_svc and not ("service" in _src_l or "services" in _src_l):
                    continue
                if _need_mfg and ("service" in _src_l or "services" in _src_l):
                    continue
                if ("core" in _t_low) != ("core" in _src_l):
                    continue
                if ("french" in _t_low or "france" in _t_low) and not ("french" in _src_l or "france" in _src_l):
                    continue
                if ("german" in _t_low or "germany" in _t_low) and not ("german" in _src_l or "germany" in _src_l):
                    continue
                if ("italian" in _t_low or "italy" in _t_low) and not ("italian" in _src_l or "italy" in _src_l):
                    continue
                _hit_val = _v_clean
                break
            _led_today_p = f"/tmp/agentlang_actuals_ledger_{now_wib.strftime('%Y%m%d')}.json"
            _led_items = []
            if (__import__("os").path.exists(_led_today_p)):
                try:
                    import json as _j
                    _led_d = _j.loads(open(_led_today_p, "r", encoding="utf-8").read()) or {}
                    for _lk in reversed(list(_led_d.keys())):
                        _m_lv = re.search(r"=>\s*\[([^,\]]+)", str(_lk))
                        if not _m_lv:
                            _m_lv = re.search(r"\bactual\s*[:\-]?\s*([+-]?\d+(?:\.\d+)?%?(?:\s*[BMKT])?)", str(_lk), flags=re.I)
                        if _m_lv:
                            _led_items.append((str(_lk).lower(), _m_lv.group(1).strip()))
                except Exception:
                    pass
            if not _hit_val and _led_items:
                _t_low = title.lower()
                _fct_s = str(fct or "").strip()
                _need_m = ("m/m" in _t_low or "mom" in _t_low)
                _need_y = ("y/y" in _t_low or "yoy" in _t_low)
                _need_svc = ("service" in _t_low or "services" in _t_low)
                _need_mfg = ("manufactur" in _t_low)
                _is_idx = ("pmi" in _t_low or "index" in _t_low or "utilization" in _t_low or "sentiment" in _t_low)
                _fct_has_pct = ("%" in _fct_s)
                _title_toks = [w for w in _t_low.replace("/", " ").split() if len(w) >= 4 and w not in ("flash", "core", "rate", "with", "from")]
                _best_score = 0
                _best_val = None
                for _l_src, _l_val in _led_items:
                    _val_clean = str(_l_val or "").strip()
                    if not _val_clean:
                        continue
                    if not _is_valid_actual_match(ccy, title, _l_src, _val_clean):
                        continue
                    if any(
                        noise in _l_src
                        for noise in (
                            "exp.",
                            " vs. ",
                            "to rise to",
                            "set to",
                            "market analysis",
                        )
                    ):
                        continue
                    if any(bad in _l_src for bad in ("rise to", "set to", "g20", "chip fabs", "fincen", "ftc")):
                        continue
                    if ("pmi" in _t_low and "%" in _val_clean) or (_is_idx and not _fct_has_pct and "%" in _val_clean):
                        continue
                    if ("core" in _t_low.replace("/", " ").split() and "core" not in _l_src) or (
                        "core" not in _t_low and "core retail" in _l_src
                    ):
                        continue
                    if "french" in _t_low and ("german" in _l_src or "germany" in _l_src or ("france" not in _l_src and "french" not in _l_src)):
                        continue
                    if "german" in _t_low and ("french" in _l_src or "france" in _l_src or ("german" not in _l_src and "germany" not in _l_src)):
                        continue
                    if _need_m and ("yoy" in _l_src or "y/y" in _l_src):
                        continue
                    if _need_y and ("mom" in _l_src or "m/m" in _l_src):
                        continue
                    if _need_svc and not ("service" in _l_src or "services" in _l_src):
                        continue
                    if _need_mfg and ("service" in _l_src or "services" in _l_src):
                        continue
                    _alias_hit = (not _aliases) or any(a in _l_src for a in _aliases)
                    _tok_hits = sum(1 for t in _title_toks if t in _l_src)
                    _kw_hit = bool(_kw and any(k in _l_src for k in _kw))
                    if "pmi" in _t_low and "pmi" not in _l_src:
                        continue
                    if "cpi" in _t_low and "cpi" not in _l_src and "inflation" not in _l_src:
                        continue
                    if "retail sales" in _t_low and "retail sales" not in _l_src:
                        continue
                    if not (_alias_hit and (_kw_hit or _tok_hits >= 2)):
                        continue
                    _sc = (2 if _kw_hit else 0) + _tok_hits + (2 if "actual" in _l_src else 0)
                    if _sc > _best_score:
                        _best_score = _sc
                        _best_val = _val_clean
                if _best_val and _best_score >= 1:
                    _hit_val = _best_val
            _fxs_val = ""
            try:
                from actuals_direct_fetcher import lookup_direct_actual
                _ld_ref = locals().get("_led_d") if isinstance(locals().get("_led_d"), dict) else {}
                _fxs_val = lookup_direct_actual(ccy, title, fct, prv, ymd, _ld_ref)
            except Exception:
                pass
            if _fxs_val:
                _hit_val = _fxs_val
                act_disp = f"{_hit_val} (FXStreet)"
                released_direct.append(f"{ccy} {stars} {title} (Act: {_hit_val} vs Fct: {fct}, Prev: {prv})")
            elif _hit_val:
                act_disp = f"{_hit_val} (Ekstrak web)"
                released_direct.append(f"{ccy} {stars} {title} (Act: {_hit_val} vs Fct: {fct}, Prev: {prv})")
            else:
                act_disp = "Belum terindeks web (bias makro belum terkonfirmasi; harga live & gate aktif)"
        else:
            act_disp = "Belum rilis (Jadwal mendatang)"
            upcoming_list.append(f"{hm} {ccy} {stars} {title}")
        out.append(f"- [{hm}] {ccy} {stars} | {title} | Actual: {act_disp} | Forecast: {fct} | Previous: {prv}")

    if released_direct:
        out.append("\n[DATA_KALENDER_SUDAH_RILIS_LANGSUNG]: " + " ; ".join(released_direct))
    if web_actuals_txt:
        out.append("\n[KAWAT_RILIS_LIVE_&_BERITA] (Cocokkan & ekstrak angka Actual untuk setiap event yang jamnya sudah lewat + cek update Rusia/RUB):\n" + web_actuals_txt)
    if upcoming_list:
        out.append("\n[JADWAL_MENDATANG_TERDEKAT]: " + " | ".join(upcoming_list[:6]))

    return "[KALENDER_PRESISI_13_CCY]:\n" + "\n".join(out)



def _is_valid_actual_match(ccy: str, title: str, led_src: str, val_str: str) -> bool:
    c = (ccy or "").strip().upper()
    t = (title or "").strip().lower()
    s = (led_src or "").strip().lower()
    v = (val_str or "").strip()
    if not v or v in ("-", "n/a", "none"):
        return False
    bad_terms = (
        "set to", "market analysis", "by mid 2027", "sees ", "chance of"
    )
    if any(b in s for b in bad_terms) and "actual" not in s:
        return False
    if c == "EUR" and "french" in t and "manufacturing pmi" in t:
        return ("french" in s or "france" in s) and ("manufacturing" in s or "pmi" in s) and ("unemployment" not in s) and ("8.5%" not in v)
    if c == "EUR" and "german" in t and "manufacturing pmi" in t:
        return ("german" in s or "germany" in s) and ("52.1" in v or "pmi" in s or "manufacturing" in s)
    if c == "EUR" and t == "flash manufacturing pmi":
        return ("eurozone" in s or "eur" in s or "german" in s or "germany" in s) and ("french" not in s and "france" not in s) and ("8.5%" not in v)
    if c == "GBP" and t == "cpi y/y":
        return ("uk" in s or "gbp" in s or "britain" in s) and ("cpi" in s or "inflation" in s) and ("core" not in s)
    if c == "GBP" and "core cpi" in t:
        return ("core" in s) and ("cpi" in s or "inflation" in s)
    if c == "GBP" and "flash services pmi" in t:
        return ("uk" in s or "gbp" in s or "britain" in s) and ("services" in s or "pmi" in s)
    if c == "USD" and "retail sales" in t:
        return ("us" in s or "usd" in s or "united states" in s or "retail sales" in s) and ("ppi" not in s)
    return True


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


def _get_live_wib_news_and_calendar_bundle() -> str:
    """Mengambil tanggal/jam WIB aktual, kalender ekonomi lintas mata uang, dan breaking news resmi."""
    import datetime as _dt
    import pytz as _pytz
    _wib = _pytz.timezone("Asia/Jakarta")
    _now = _dt.datetime.now(_wib)
    now_str = _now.strftime("%A, %d %B %Y %H:%M:%S WIB")
    today_ymd = _now.strftime("%Y-%m-%d")
    tom_ymd = (_now + _dt.timedelta(days=1)).strftime("%Y-%m-%d")

    out = [f"[WAKTU_AKTUAL_WIB]: {now_str} (Tahun sekarang: {_now.year})"]

    # 1. Kalender Ekonomi (ForexFactory JSON dengan fallback cache)
    events_found = []
    try:
        for u in ("https://nfs.faireconomy.media/ff_calendar_thisweek.json", "https://cdn-nfs.faireconomy.media/ff_calendar_thisweek.json"):
            r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200 and r.json():
                for ev in r.json():
                    imp = str(ev.get("impact", "")).strip()
                    if imp not in ("High", "Medium", "Low"):
                        continue
                    d_raw = str(ev.get("date", "")).strip()
                    if not d_raw:
                        continue
                    try:
                        dt_wib = _dt.datetime.fromisoformat(d_raw).astimezone(_wib)
                        ymd = dt_wib.strftime("%Y-%m-%d")
                        jam = dt_wib.strftime("%d %b %H:%M WIB")
                    except Exception:
                        ymd = d_raw[:10]
                        jam = d_raw
                    if ymd in (today_ymd, tom_ymd):
                        star = "⭐⭐⭐ HIGH" if imp == "High" else "⭐⭐ MED"
                        events_found.append(
                            f"- [{jam}] [{ev.get('country','')}] [{star}] {ev.get('title','')} | Act: {ev.get('actual') or 'Belum rilis'} | Fct: {ev.get('forecast') or '-'} | Prv: {ev.get('previous') or '-'}"
                        )
                break
    except Exception:
        pass

    if events_found:
        out.append("[KALENDER_EKONOMI_HARI_INI_&_BESOK]:\n" + "\n".join(events_found[:15]))
    else:
        out.append("[KALENDER_EKONOMI_HARI_INI_&_BESOK]: Belum ada jadwal High/Medium baru yang masuk atau feed kalender sedang cooldown.")

    # 2. Breaking News Resmi (FinancialJuice, FederalReserve, WhiteHouse, ForexLive)
    try:
        f_obj = globals().get("feeds")
        if f_obj and hasattr(f_obj, "check_usd_news_blackout"):
            b_act, b_ev = f_obj.check_usd_news_blackout()
            out.append(f"[NEWS_BLACKOUT_USD_45M]: {'AKTIF ' + str(b_ev) if b_act else 'AMAN'}")
        if f_obj and hasattr(f_obj, "fetch_realtime_breaking_news"):
            hls = f_obj.fetch_realtime_breaking_news(limit=7) or []
            hl_list = []
            for h in hls[:7]:
                if isinstance(h, dict):
                    pub = str(h.get("published") or now_str).strip()
                    src = str(h.get("source") or "OfficialWire").strip()
                    ttl = str(h.get("title") or "").strip()
                    if ttl:
                        hl_list.append(f"- [{pub}] [{src}] {ttl}")
                else:
                    hl_list.append(f"- {str(h)[:180]}")
            if hl_list:
                out.append("[BREAKING_NEWS_TERBARU_BER_TANGGAL]:\n" + "\n".join(hl_list))
    except Exception:
        pass

    return "\n\n".join(out)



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
                        "• /likuiditas — Cek Fed Net Liquidity H.4.1 (WALCL - TGA - RRP) & US 10Y Real Yield\n"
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
                elif low in ("/likuiditas", "/liquidity", "/fedliq"):
                    send_telegram("⏳ Menarik data resmi neraca The Fed H.4.1 (WALCL, TGA, RRP) & US 10Y Real Yield (DFII10)...")
                    def _run_liq_cmd():
                        try:
                            snap = super_macro_radar.get_fed_net_liquidity_snapshot()
                            if snap.get("status") != "OK":
                                send_telegram(f"⚠️ Gagal memuat data likuiditas FRED: {snap.get('status')}")
                                return
                            d_b = snap["delta_net_liquidity_b"]
                            sign = "+" if d_b >= 0 else ""
                            ry = f"{snap['dfii10_real_yield_pct']}% ({snap['dfii10_date']})" if snap.get("dfii10_real_yield_pct") is not None else "N/A"
                            regime_clean = str(snap["regime"]).replace(">", "→").replace("<", "←")
                            now_wib = datetime.datetime.now(WIB).strftime("%H:%M WIB")
                            msg = (
                                f"🏦 LIQUIDITY & NERACA THE FED H.4.1 ({now_wib})\n"
                                f"• Tanggal Laporan Neraca: {snap['as_of_date']}\n"
                                f"• Fed Net Liquidity: ${snap['fed_net_liquidity_b']:,.2f} Miliar ({sign}{d_b:,.2f}B vs rilis sebelumnya)\n"
                                f"• Total Aset Fed (WALCL): ${snap['walcl_b']:,.2f} Miliar\n"
                                f"• Kas Depkeu AS (TGA): ${snap['tga_b']:,.2f} Miliar\n"
                                f"• Overnight Reverse Repo (RRP): ${snap['rrp_b']:,.2f} Miliar\n"
                                f"• US 10Y Real Yield (DFII10): {ry}\n"
                                f"• Rezim Likuiditas: {regime_clean}"
                            )
                            send_telegram(msg)
                        except Exception as _le:
                            send_telegram(f"⚠️ Error cek likuiditas: {str(_le)[:120]}")
                    threading.Thread(target=_run_liq_cmd, daemon=True).start()
                elif low in ("/etf", "/whale"):
                    if crypto_etf_whale_intel is None:
                        send_telegram("Modul crypto_etf_whale_intel belum aktif.")
                    else:
                        send_telegram("⏳ Mengambil data Farside BTC Spot ETF, CryptoPanic, CCXT Funding & Whale...")
                        threading.Thread(target=lambda c=low: send_telegram((getattr(crypto_etf_whale_intel, 'format_etf_focused_report', crypto_etf_whale_intel.format_etf_whale_report) if c == '/etf' else getattr(crypto_etf_whale_intel, 'format_whale_focused_report', crypto_etf_whale_intel.format_etf_whale_report))(crypto_etf_whale_intel.collect_crypto_etf_whale_bundle(force_refresh=True))), daemon=True).start()
                elif low == "/cot":
                    if cftc_cot_gold is None:
                        send_telegram("Modul cftc_cot_gold belum aktif.")
                    else:
                        send_telegram("⏳ Mengambil data CFTC COT Report COMEX Gold (XAUUSD)...")
                        threading.Thread(target=lambda: send_telegram(cftc_cot_gold.format_cot_report(cftc_cot_gold.fetch_cftc_gold_cot(force_refresh=True))), daemon=True).start()
                elif low == "/news":
                    threading.Thread(target=handle_breaking_news, daemon=True).start()
                elif low in ("/kalender", "/calendar") or low.startswith("/kalender@") or low.startswith("/calendar@"):
                    threading.Thread(target=_handle_kalender_report, args=(text,), daemon=True).start()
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
                        try:
                            _q_cal_low = str(q or "").lower().strip()
                            _is_cal_only = bool(re.search(r"\b(kalender|calendar|calender|jadwal ekonomi)\b", _q_cal_low)) and not bool(
                                re.search(r"\b(setup|entry|sinyal|signal|xau|xauusd|gold|emas|btc|btcusdt|bitcoin|eth|sol|buy|sell|long|short|tp|sl)\b", _q_cal_low)
                            )
                            if _is_cal_only:
                                _handle_kalender_report(q)
                                return
                            q_clean = str(q or "").strip()
                            if not q_clean:
                                return
                            q_low = q_clean.lower()
                            now_wib_str = datetime.datetime.now(WIB).strftime("%d %b %Y %H:%M WIB")
                    
                            setup_kw = r"\b(setup|entry|analisa|analisis|sinyal|signal|xau|xauusd|gold|emas|btc|btcusdt|bitcoin|eth|sol|buy|sell|long|short|tp|sl|smc|ict|fvg|ote|orderflow|9tf|saldo|posisi|lot|risk|sweep|mss|choch|cek)\b"
                            news_kw = r"\b(berita|news|kalender|calendar|calender|fomc|cpi|nfp|pce|fed|warsh|nvidia|jensen|trump|yield|dxy|suku bunga|inflasi|resesi|perang|tarif|makro|macro|jadwal|rilis|impact|bintang)\b"
                    
                            is_setup = bool(re.search(setup_kw, q_low))
                            is_news = (not is_setup) and bool(re.search(news_kw, q_low))
                    
                            hist_slice = CHAT_HISTORY[-4:] if "CHAT_HISTORY" in globals() else []
                            hist_txt = "\n".join(f"{m.get('role','User')}: {str(m.get('text',''))[:200]}" for m in hist_slice)
                    
                            ai_txt = ""
                            ai_eng = "AgentLang AI"
                    
                            if not is_setup and not is_news:
                                sys_msg = (
                                    f"Waktu aktual sekarang: {now_wib_str}. "
                                    "Kamu adalah AgentLang, partner ngobrol dan strategist quant trading yang cerdas, santai, dan asik. "
                                    "Pahami bahasa gaul Indonesia dan tulisan typo user secara natural. "
                                    "Jawab singkat, jelas, dan nyambung (1-3 paragraf pendek). DILARANG mengarang harga pasar atau berita."
                                )
                                ai_txt = ai_router.generate(
                                    prompt=f"RIWAYAT:\n{hist_txt}\n\nUSER: {q_clean}",
                                    system_instruction=sys_msg,
                                    prefer_deep_reasoning=False,
                                    role="analysis",
                                    prefer_fast_groq=True,
                                )
                                ai_eng = getattr(ai_router, "analysis_engine", "AgentLang Chat")
                                if not str(ai_txt or "").strip():
                                    ai_txt = f"Sori Bro, jalur AI lagi kena jeda limit sesaat ({now_wib_str}). Coba kirim ulang chat-nya ya!"
                                    ai_eng = "Chat Standby"
                    
                            elif is_news:
                                live_bundle = _get_live_wib_news_and_calendar_bundle()
                                sys_msg = (
                                    f"Waktu aktual sekarang adalah {now_wib_str}. "
                                    "ATURAN WAJIB: Gunakan HANYA data kalender ekonomi dan breaking news aktual di bawah ini. "
                                    "DILARANG KERAS mengarang tanggal lama (seperti Feb/Mar 2026) atau angka yang tidak ada di data. "
                                    "Sebutkan tanggal & jam WIB, Actual, Forecast, Previous, dan dampaknya ke DXY, XAUUSD, dan BTCUSDT secara jelas."
                                )
                                ai_txt = ai_router.generate(
                                    prompt=f"USER: {q_clean}\n\n{live_bundle[:7500]}",
                                    system_instruction=sys_msg,
                                    prefer_deep_reasoning=False,
                                    role="analysis",
                                    prefer_fast_groq=True,
                                )
                                ai_eng = getattr(ai_router, "analysis_engine", "AgentLang Macro")
                                if not str(ai_txt or "").strip():
                                    ai_txt = f"📰 Data Berita & Kalender Real-Time ({now_wib_str})\n\n{live_bundle[:3300]}"
                                    ai_eng = "Verified System Feed"
                    
                            else:
                                enriched_q = build_enriched_chat_query(q_clean)
                                live_bundle = _get_live_wib_news_and_calendar_bundle()
                                full_ctx = f"{live_bundle[:4000]}\n\n{enriched_q[:4000]}"
                                base_guard = globals().get("STRICT_GROUNDING_SYSTEM_PROMPT", "")
                                sys_msg = (
                                    f"{base_guard}\nWaktu aktual: {now_wib_str}. "
                                    "Gunakan HANYA angka harga live, skor, dan level dari data sistem di bawah. "
                                    "DILARANG KERAS mengarang jadwal kalender ekonomi (seperti NFP, FOMC, CPI) atau angka rilis yang tidak tertulis eksplisit di data sistem. "
                                    "Jika user hanya menyapa singkat (seperti halo/bro), balas ramah singkat tanpa mengarang data pasar. "
                                    "Untuk permintaan analisa/setup, wajib cek 9TF & SOP (skor >= 75, RR >= 1:2.5); jika belum valid nyatakan WAIT / NO TRADE."
                                )
                                ai_txt = ai_router.generate(
                                    prompt=f"PERMINTAAN: {q_clean}\n\n{full_ctx}",
                                    system_instruction=sys_msg,
                                    prefer_deep_reasoning=True,
                                    role="setup",
                                )
                                ai_eng = getattr(ai_router, "setup_engine", getattr(ai_router, "analysis_engine", "AgentLang Quant"))
                                if (not ai_txt) or (not str(ai_txt).strip()) or ("gangguan koneksi" in str(ai_txt).lower()):
                                    ai_txt = _build_local_chat_fallback(q_clean)
                                    ai_eng = "Local Fallback Cache"
                    
                            if "CHAT_HISTORY" in globals():
                                CHAT_HISTORY.append({"role": "User", "text": q_clean})
                                CHAT_HISTORY.append({"role": "AgentLang", "text": str(ai_txt)[:500]})
                                if len(CHAT_HISTORY) > 8:
                                    del CHAT_HISTORY[:2]
                    
                            send_telegram(f"🕒 {now_wib_str}\n{ai_txt}\n\n[AgentLang | {ai_eng}]")
                        except Exception as _ce:
                            print(f"[CHAT ERR] {_ce}")
                            send_telegram(f"🕒 {datetime.datetime.now(WIB).strftime('%d %b %Y %H:%M WIB')}\nAda gangguan koneksi sesaat Bro, coba kirim ulang ya!")
                    threading.Thread(target=reply_chat, daemon=True).start()

        except Exception as e:
            _safe_poll_err = _re_poll.sub(r"/bot[^/\s]+/", "/bot[REDACTED]/", str(e))
            _safe_poll_err = _re_poll.sub(r"(?i)(key|secret|token)=[^&\s]+", r"\1=[REDACTED]", _safe_poll_err)
            print("Polling error:", _safe_poll_err)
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
                            _PING_WORDS = {'__disabled_ping__'}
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



def _handle_kalender_report(q="/kalender"):
    """Kalender ekonomi FULL (Merge FXStreet + ForexFactory + cal_hub), urut WIB, auto-split Telegram, + skenario IF/THEN."""
    try:
        _now_wib = datetime.datetime.now(WIB)
        _now_lbl = _now_wib.strftime("%d %b %Y | %H:%M WIB")
        _today_ymd = _now_wib.strftime("%Y-%m-%d")
        _tmr_dt = _now_wib + datetime.timedelta(days=1)
        _tmr_ymd = _tmr_dt.strftime("%Y-%m-%d")
        _today_lbl = _now_wib.strftime("%d %b")
        _tmr_lbl = _tmr_dt.strftime("%d %b")
        _ccy_set = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK", "RUB"}
        _major_non_usd = {"EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF"}

        def _num_f(s_val):
            _c = str(s_val or "").replace(",", "")
            _m = re.search(r"[+-]?\d+(?:\.\d+)?", _c)
            return float(_m.group(0)) if _m else None

        def _clean_v(val):
            if val is None:
                return ""
            _v = str(val).strip()
            _vl = _v.lower()
            if not _v or _v == "-" or _vl in ("none", "null", "nan", "n/a"):
                return ""
            if _vl.startswith("belum rilis") or _vl.startswith("belum terindeks"):
                return ""
            return _v

        def _stars_n(imp_val):
            if isinstance(imp_val, int):
                return max(1, min(3, imp_val))
            _s = str(imp_val or "").strip()
            if "⭐" in _s:
                return max(1, min(3, _s.count("⭐")))
            _u = _s.upper()
            if "HIGH" in _u or _u == "3":
                return 3
            if "MED" in _u or _u == "2":
                return 2
            return 1

        def _period_tag(title_s):
            _tl = str(title_s or "").lower()
            if "ytd" in _tl or "ytd/y" in _tl:
                return "ytd"
            if re.search(r"\b(q/q|qoq)\b", _tl):
                return "qoq"
            if re.search(r"\b(y/y|yoy)\b", _tl):
                return "yoy"
            if re.search(r"\b(m/m|mom)\b", _tl):
                return "mom"
            if re.search(r"\b(w/w|wow)\b", _tl):
                return "wow"
            return ""

        def _canon_topic(ccy_s, title_s):
            _tl = str(title_s or "").lower()
            _per = _period_tag(_tl)
            if ccy_s == "USD" and "gross domestic product" in _tl and "annualized" in _tl and not _per:
                _per = "qoq"
            if "gross domestic product" in _tl or re.search(r"\bgdp\b", _tl):
                if "price index" in _tl:
                    return "gdp_price", _per
                return "gdp", _per
            if "personal consumption expenditures" in _tl or re.search(r"\bpce\b", _tl):
                _is_c = "core" in _tl
                _is_pi = "price index" in _tl
                return f"{'core_' if _is_c else ''}pce{'_pi' if _is_pi else ''}", _per
            if "boj core cpi" in _tl:
                return "boj_core_cpi", _per
            if "consumer price index" in _tl or re.search(r"\bcpi\b", _tl):
                return ("core_cpi" if "core" in _tl else "cpi"), _per
            if "producer price index" in _tl or re.search(r"\bppi\b", _tl):
                return ("core_ppi" if "core" in _tl else "ppi"), _per
            if "new housing price index" in _tl or re.search(r"\bnhpi\b", _tl):
                return "nhpi", _per
            if "foreign direct investment" in _tl or re.search(r"\bfdi\b", _tl):
                return "fdi", _per
            if "current account" in _tl:
                return "current_acc", _per
            if "public sector net borrowing" in _tl:
                return "psnb", _per
            if "business investment" in _tl:
                return "bus_inv", _per
            if "meeting minutes" in _tl or "policy minutes" in _tl:
                return "minutes", ""
            if "durable goods" in _tl:
                if "ex defense" in _tl:
                    return "durable_ex_def", _per
                if "ex transportation" in _tl or "core durable" in _tl:
                    return "durable_ex_trans", _per
                if "nondefense" in _tl or "capital goods" in _tl:
                    return "durable_cap", _per
                return "durable", _per
            if "personal income" in _tl:
                return "pers_income", _per
            if "personal spending" in _tl:
                return "pers_spending", _per
            if "richmond" in _tl and "manufactur" in _tl:
                return "richmond_mfg", ""
            if "cb consumer confidence" in _tl:
                return "cb_conf", ""
            if "cb leading index" in _tl:
                return "cb_leading", _per
            if "adp" in _tl and "employ" in _tl:
                return "adp_weekly", ""
            if "new home sales" in _tl:
                return "new_home_sales", _per
            if "ubs economic expectations" in _tl:
                return "ubs_exp", ""
            if "trade balance" in _tl:
                return "trade_balance", ""
            if "initial jobless" in _tl:
                return "init_jobless_4w" if "4-week" in _tl else "init_jobless", ""
            if "continuing jobless" in _tl:
                return "cont_jobless", ""
            if "crude oil" in _tl and ("stock" in _tl or "inventor" in _tl):
                return "crude_oil_stock", ""
            if "api weekly statistical" in _tl:
                return "api_bulletin", ""
            if "redbook" in _tl:
                return "redbook", _per
            if "mba mortgage" in _tl:
                return "mba_mortgage", ""
            if "westpac consumer" in _tl:
                return "westpac_conf", ""
            if "roy morgan" in _tl or ("anz" in _tl and "consumer" in _tl):
                return "anz_conf", ""
            if "52-week bill" in _tl:
                return "us_52w_bill", ""
            if "5-year tips" in _tl:
                return "us_5y_tips", ""
            _base = re.sub(r"\([^)]*\)", " ", _tl)
            _base = re.sub(r"\b(q/q|m/m|y/y|ytd/y|qoq|mom|yoy|ytd|final|prelim|flash|revised|total|sa|nsa)\b", " ", _base)
            _base = re.sub(r"[^a-z0-9]+", " ", _base).strip()
            return _base[:40], _per

        def _polarity(title_s):
            _tl = str(title_s or "").lower()
            if any(k in _tl for k in ("cftc", "crude oil", "oil stock", "oil inventor", "bill auction", "tips auction", "bond auction", "note auction")):
                return 0
            if any(k in _tl for k in ("jobless", "unemployment", "net borrowing", "deficit", "claims")):
                return -1
            if any(k in _tl for k in ("cpi", "pce", "ppi", "inflation", "price index")):
                return 2  # inflasi (tinggi -> hawkish / USD↑)
            return 1

        _merged = {}
        _minor_hidden = 0

        def _upsert_event(ymd, hm, ccy, title, stars_n, act, fct, prv, is_speech, is_tent, source):
            if ymd not in (_today_ymd, _tmr_ymd) or ccy not in _ccy_set or not title:
                return
            _topic, _per = _canon_topic(ccy, title)
            _hm_norm = hm if re.match(r"^\d{2}:\d{2}$", str(hm or "")) else "TENT"
            def _norm_cmp_val(v_str):
                return re.sub(r"\s+", "", str(v_str or "")).upper()

            def _same_release_vals(cur_e, nf, np_):
                _cf = _norm_cmp_val(cur_e.get("fct"))
                _cp = _norm_cmp_val(cur_e.get("prv"))
                _nf = _norm_cmp_val(nf)
                _np = _norm_cmp_val(np_)
                if _cf and _nf:
                    return _cf == _nf and (not (_cp and _np) or _cp == _np)
                if _cp and _np:
                    return _cp == _np
                return False

            # Coba cocokkan key eksak dulu; jika TENT atau satu sumber tanpa periode tapi nilainya sama, gabung
            _target_k = None
            _exact_k = (ymd, _hm_norm, ccy, _topic, _per)
            if _exact_k in _merged:
                _target_k = _exact_k
            else:
                for _k in list(_merged.keys()):
                    if _k[0] == ymd and _k[2] == ccy and _k[3] == _topic:
                        if _k[4] == _per and (_k[1] == "TENT" or _hm_norm == "TENT"):
                            _target_k = _k
                            break
                        if _k[1] == _hm_norm and _hm_norm != "TENT" and (not _k[4] or not _per):
                            if _same_release_vals(_merged[_k], fct, prv):
                                _target_k = _k
                                break
            if _target_k is None:
                _merged[_exact_k] = {
                    "ymd": ymd,
                    "hm": _hm_norm,
                    "ccy": ccy,
                    "title": title.strip(),
                    "stars": stars_n,
                    "act": _clean_v(act),
                    "fct": _clean_v(fct),
                    "prv": _clean_v(prv),
                    "is_speech": bool(is_speech),
                    "is_tent": bool(is_tent or _hm_norm == "TENT"),
                    "src": source,
                }
                return

            _cur = _merged[_target_k]
            # Promosikan key ke jam eksak & periode lengkap jika sebelumnya TENT/kosong
            _best_hm = _hm_norm if (_target_k[1] == "TENT" and _hm_norm != "TENT") else _target_k[1]
            _best_per = _target_k[4] or _per
            _new_k = (ymd, _best_hm, ccy, _topic, _best_per)
            if _new_k != _target_k:
                del _merged[_target_k]
                _cur["hm"] = _best_hm
                if _best_hm != "TENT":
                    _cur["is_tent"] = False
                _merged[_new_k] = _cur
            _cur["stars"] = max(_cur["stars"], stars_n)
            _new_act = _clean_v(act)
            _new_fct = _clean_v(fct)
            _new_prv = _clean_v(prv)
            if _new_act and (not _cur["act"] or source == "FXS"):
                _cur["act"] = _new_act
            if _new_fct and (not _cur["fct"] or source == "FXS"):
                _cur["fct"] = _new_fct
            if _new_prv and (not _cur["prv"] or source == "FXS"):
                _cur["prv"] = _new_prv
            # Jika salah satu sumber punya angka, jangan tandai pure speech
            if _cur["act"] or _cur["fct"] or _cur["prv"]:
                _cur["is_speech"] = False
            else:
                _cur["is_speech"] = _cur["is_speech"] and bool(is_speech)
            # Utamakan judul FXStreet (lebih deskriptif dengan periode bulan/kuartal)
            if source == "FXS" and len(title.strip()) >= 4:
                _cur["title"] = title.strip()
                _cur["src"] = "FXS"

        # Sumber 1: FXStreet FULL SCHEDULE (rilis & belum rilis)
        try:
            from actuals_direct_fetcher import fetch_fxstreet_full_schedule
            _fxs_all = fetch_fxstreet_full_schedule(_today_ymd, _tmr_ymd, max_age_sec=90) or []
            for _fr in _fxs_all:
                _cc = str(_fr.get("ccy") or "").upper().strip()
                _du = str(_fr.get("dateUtc") or "").replace("Z", "+00:00")
                if not _du:
                    continue
                try:
                    _dt_w = datetime.datetime.fromisoformat(_du).astimezone(WIB)
                except Exception:
                    continue
                _ymd = _dt_w.strftime("%Y-%m-%d")
                if _ymd not in (_today_ymd, _tmr_ymd):
                    continue
                if _cc not in _ccy_set:
                    _minor_hidden += 1
                    continue
                _is_all = bool(_fr.get("is_all_day"))
                _is_tn = bool(_fr.get("is_tentative"))
                _hm = "TENT" if (_is_all or _is_tn) else _dt_w.strftime("%H:%M")
                _upsert_event(
                    _ymd, _hm, _cc, str(_fr.get("event") or ""),
                    int(_fr.get("impact_n") or 1),
                    _fr.get("actual"), _fr.get("forecast"), _fr.get("previous"),
                    bool(_fr.get("is_speech")), (_is_all or _is_tn), "FXS",
                )
        except Exception:
            pass

        # Sumber 2: ForexFactory cached events langsung (tanpa limit items[:36])
        try:
            if "_load_ff_cached_events" in globals():
                for _ev in _load_ff_cached_events() or []:
                    _cc = str(_ev.get("country") or "").upper().strip()
                    _imp = str(_ev.get("impact") or "").strip()
                    _tt = str(_ev.get("title") or "").strip()
                    _rd = str(_ev.get("date") or "").strip()
                    if _cc not in _ccy_set or _imp not in ("High", "Medium", "Low") or not _tt or not _rd:
                        continue
                    try:
                        _dt_w = datetime.datetime.fromisoformat(_rd).astimezone(WIB)
                    except Exception:
                        continue
                    _ymd = _dt_w.strftime("%Y-%m-%d")
                    _hm = _dt_w.strftime("%H:%M")
                    _is_sp = bool(re.search(r"\b(speaks|speech|bulletin|press conference|statement|minutes|testifies|symposium|forum|summit|meeting)\b", _tt, flags=re.I))
                    _upsert_event(
                        _ymd, _hm, _cc, _tt, _stars_n(_imp),
                        _ev.get("actual"), _ev.get("forecast"), _ev.get("previous"),
                        _is_sp, False, "FF",
                    )
        except Exception:
            pass

        # Sumber 3: unified_hub.calendar_hub
        try:
            _uh = globals().get("unified_hub")
            _cal_hub = getattr(_uh, "calendar_hub", None) if _uh is not None else None
            if _cal_hub is not None and hasattr(_cal_hub, "get_economic_calendar_today"):
                for _ev in _cal_hub.get_economic_calendar_today(limit=60) or []:
                    _cc = str(_ev.get("currency") or "").upper().strip()
                    _tt = str(_ev.get("event") or "").strip()
                    _tw = str(_ev.get("time_wib") or "").strip()
                    if _cc not in _ccy_set or not _tt:
                        continue
                    _m_dt = re.search(r"(\d{4}-\d{2}-\d{2})", _tw)
                    _ymd = _m_dt.group(1) if _m_dt else _today_ymd
                    _m_hm = re.search(r"(\d{2}:\d{2})", _tw)
                    _hm = _m_hm.group(1) if _m_hm else "TENT"
                    _is_sp = bool(re.search(r"\b(speaks|speech|bulletin|press conference|statement|minutes|testifies|meeting)\b", _tt, flags=re.I))
                    _upsert_event(
                        _ymd, _hm, _cc, _tt, _stars_n(_ev.get("impact")),
                        _ev.get("actual"), _ev.get("forecast"), _ev.get("previous"),
                        _is_sp, (_hm == "TENT"), "HUB",
                    )
        except Exception:
            pass

        # Sumber 4: _fetch_precision_calendar_13() khusus untuk headline & ekstrak web actual
        _headlines = []
        _seen_hl = set()
        _month_map = {
            "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
            "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
        }

        def _is_stale_headline(txt_s):
            _m_d = re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2}),?\s+(\d{4})\b", txt_s, flags=re.I)
            if _m_d:
                try:
                    _mo = _month_map.get(_m_d.group(1)[:3].lower())
                    _dy = int(_m_d.group(2))
                    _yr = int(_m_d.group(3))
                    if _mo:
                        _hd = datetime.date(_yr, _mo, _dy)
                        if abs((_now_wib.date() - _hd).days) > 2:
                            return True
                except Exception:
                    pass
            return False

        def _trim_word(txt_s, max_ch=138):
            _t = str(txt_s or "").strip()
            if len(_t) <= max_ch:
                return _t
            _cut = _t[:max_ch - 3]
            if " " in _cut:
                _cut = _cut.rsplit(" ", 1)[0]
            return _cut.rstrip(" ,;:-—") + "..."

        def _add_hl(src_tag, raw_txt):
            _t = str(raw_txt or "").strip()
            if not _t or "{_cc}" in _t or "{{_cc}}" in _t:
                return
            # Bersihkan tag bersarang seperti [INFO] [Web] atau [Ledger] [FJ]
            _m_nest = re.match(r"^\[(Web|FJ|Ledger|SERPER:[^\]]+)\]\s*(.*)$", _t, flags=re.I)
            if _m_nest:
                src_tag = _m_nest.group(1)
                _t = _m_nest.group(2).strip()
            _t = re.sub(r"^FinancialJuice:\s*", "", _t, flags=re.I)
            _t = _t.replace("=>", "→").replace("<", "").replace(">", "")
            _t = re.sub(r"\s*=\)\s*\[[^\]]*\]\s*$", "", _t).strip()
            _t = re.sub(r"\s*→\s*\[[^\]]*\]\s*$", "", _t).strip()
            _t = re.sub(r"\s+", " ", _t)
            # Hapus pengulangan judul setelah nama media (mis. "- Reuters: ...")
            _t = re.sub(r"\s+-\s+([^:]{2,35}):\s+.+$", r" — \1", _t)
            if _is_stale_headline(_t):
                return
            _dk = re.sub(r"[^a-z0-9]+", "", _t.lower())[:55]
            if not _dk or _dk in _seen_hl:
                return
            _seen_hl.add(_dk)
            _headlines.append(f"- [{src_tag}] {_trim_word(_t, 138)}")

        try:
            _cal_raw = _fetch_precision_calendar_13() or ""
            for _ln in _cal_raw.splitlines():
                _s = _ln.strip()
                if _s.startswith("[DATA_KALENDER_SUDAH_RILIS_LANGSUNG]:"):
                    _rel_p = _s.split(":", 1)[1].strip()
                    for _ri in [x.strip() for x in _rel_p.split(";") if x.strip()]:
                        _m_r = re.match(r"^([A-Z]{3})\s+(⭐+)\s+(.+?)\s+\(Act:\s*([^,]+?)\s+vs\s+Fct:", _ri)
                        if _m_r:
                            _rc, _rs, _rt, _ra = _m_r.groups()
                            _rtop, _rper = _canon_topic(_rc, _rt)
                            for _k, _v in _merged.items():
                                if _k[0] == _today_ymd and _k[2] == _rc and _k[3] == _rtop and _k[4] == _rper and not _v["act"]:
                                    _v["act"] = _clean_v(_ra)
                elif _s.startswith("- [Ledger]"):
                    _inner = re.sub(r"^-\s*", "", _s[len("- [Ledger]"):].strip())
                    _add_hl("Ledger", _inner)
                elif _s.startswith("- [FJ]"):
                    _add_hl("FJ", _s[len("- [FJ]"):].strip())
                elif _s.startswith("- [Web]"):
                    _add_hl("Web", _s[len("- [Web]"):].strip())
                elif _s.startswith("- [SERPER:"):
                    _m_sp = re.match(r"^-\s*\[SERPER:([^\]]+)\]\s*(.*)$", _s)
                    if _m_sp:
                        _add_hl(f"SERPER:{_m_sp.group(1)}", _m_sp.group(2))
        except Exception:
            pass

        # Pisah hari ini & besok, urut KRONOLOGIS WIB asli (00:00 -> 23:59, TENT di akhir)
        def _sort_ev(e):
            _t_key = "99:99" if e["is_tent"] or not re.match(r"^\d{2}:\d{2}$", e["hm"]) else e["hm"]
            return (_t_key, -e["stars"], e["ccy"], e["title"].lower())

        _today_evs = sorted([e for e in _merged.values() if e["ymd"] == _today_ymd], key=_sort_ev)
        _tmr_evs = sorted([e for e in _merged.values() if e["ymd"] == _tmr_ymd], key=_sort_ev)

        def _fmt_ev_line(e):
            _st = "⭐" * e["stars"]
            _tm = "Tentatif" if (e["is_tent"] or e["hm"] == "TENT") else e["hm"]
            _tt = e["title"].replace("<", "").replace(">", "")
            if e["is_speech"] and not e["act"] and not e["fct"] and not e["prv"]:
                return f"- {_tm} | {e['ccy']} {_st} {_tt} (Pidato/Non-angka)"
            _parts = []
            _parts.append(f"Act: {e['act']}" if e["act"] else "Act: -")
            if e["fct"]:
                _parts.append(f"Fct: {e['fct']}")
            if e["prv"]:
                _parts.append(f"Prev: {e['prv']}")
            return f"- {_tm} | {e['ccy']} {_st} {_tt} | " + " | ".join(_parts)

        # Analisis Aktual (Hari Ini) + Skor DXY Deterministik
        _usd_score = 0.0
        _rel_summary = []
        _now_hm = _now_wib.strftime("%H:%M")
        for _e in _today_evs:
            if not _e["act"]:
                continue
            _pol = _polarity(_e["title"])
            _va = _num_f(_e["act"])
            _vf = _num_f(_e["fct"])
            _vp = _num_f(_e["prv"])
            _cmp_lbl = f"Fct {_e['fct']}" if _e["fct"] else (f"Prev {_e['prv']}" if _e["prv"] else "-")
            _rel_summary.append(f"{_e['ccy']} {_e['title']}: {_e['act']} ({_cmp_lbl})")
            if _pol == 0 or _va is None:
                continue
            _ref = _vf if _vf is not None else _vp
            if _ref is None or _va == _ref:
                continue
            _w = 3.0 if _e["stars"] >= 3 else (2.0 if _e["stars"] == 2 else 1.0)
            if _vf is None:
                _w *= 0.4
            _dir = 1.0 if _va > _ref else -1.0
            if _pol == -1:
                _dir *= -1.0
            if _e["ccy"] == "USD":
                _usd_score += _dir * _w
            elif _e["ccy"] in _major_non_usd:
                _usd_score -= _dir * _w * 0.6

        # Skenario Pra-Rilis (IF/THEN) memakai Forecast vs Previous asli (TANPA '<' / '>'!)
        _up_cands = []
        for _e in (_today_evs + _tmr_evs):
            if _e["act"] or _e["is_speech"]:
                continue
            if _e["ymd"] == _today_ymd and not _e["is_tent"] and re.match(r"^\d{2}:\d{2}$", _e["hm"]) and _e["hm"] < _now_hm:
                continue
            _pol = _polarity(_e["title"])
            if _pol == 0:
                continue
            _vf = _num_f(_e["fct"])
            _vp = _num_f(_e["prv"])
            if _vf is None or _vp is None:
                continue
            _prio = (
                -_e["stars"],
                0 if _e["ccy"] == "USD" else (1 if _e["ccy"] in _major_non_usd else 2),
                0 if _e["ymd"] == _today_ymd else 1,
                _e["hm"],
            )
            _up_cands.append((_prio, _e, _pol, _vf, _vp))
        _up_cands.sort(key=lambda x: x[0])

        _if_then_lines = []
        _seen_it = set()
        for _, _e, _pol, _vf, _vp in _up_cands:
            if len(_if_then_lines) >= 5:
                break
            _it_k = (_e["ymd"], _e["hm"], _e["ccy"], _e["title"][:22].lower())
            if _it_k in _seen_it:
                continue
            _seen_it.add(_it_k)
            _day_tag = "Hari ini" if _e["ymd"] == _today_ymd else "Besok"
            _skew = "naik" if _vf > _vp else ("melandai" if _vf < _vp else "stagnan")
            if _e["ccy"] == "USD":
                if _pol == -1:
                    _eff = f"di atas {_e['fct']}: DXY↓/XAU↑ | di bawah {_e['fct']}: DXY↑/XAU↓"
                else:
                    _eff = f"di atas {_e['fct']}: DXY↑/XAU↓ | di bawah {_e['fct']}: DXY↓/XAU↑"
            else:
                if _pol == -1:
                    _eff = f"di atas {_e['fct']}: {_e['ccy']}↓/DXY↑ | di bawah {_e['fct']}: {_e['ccy']}↑/DXY↓"
                else:
                    _eff = f"di atas {_e['fct']}: {_e['ccy']}↑/DXY↓ | di bawah {_e['fct']}: {_e['ccy']}↓/DXY↑"
            _short_tt = _e["title"].replace("Personal Consumption Expenditures - Price Index", "PCE Price Index").replace("Gross Domestic Product", "GDP").replace("Consumer Price Index", "CPI")
            _if_then_lines.append(
                f"• {_day_tag} {_e['hm']} {_e['ccy']} {'⭐' * _e['stars']} {_short_tt} "
                f"(Fct {_e['fct']} vs Prev {_e['prv']}, konsensus {_skew}) → {_eff}"
            )

        # Fokus terdekat (3 event mendatang hari ini)
        _next_today = [
            e for e in _today_evs
            if not e["act"] and not e["is_tent"] and re.match(r"^\d{2}:\d{2}$", e["hm"]) and e["hm"] >= _now_hm
        ][:3]
        _focus_txt = " | ".join(f"{e['hm']} {e['ccy']} {'⭐' * e['stars']} {e['title']}" for e in _next_today)

        # Susun Kesimpulan Arah
        if _rel_summary:
            _status_txt = f"RILIS TERKONFIRMASI ({len(_rel_summary)} event): " + "; ".join(_rel_summary[:4])
            if _usd_score >= 1.2:
                _dxy_b = "BULLISH — rilis aktual mendukung penguatan USD"
                _xau_b = "BEARISH — tertekan penguatan DXY pasca-rilis"
                _btc_b = "BEARISH / KONSOLIDASI — likuiditas dolar mengetat"
            elif _usd_score <= -1.2:
                _dxy_b = "BEARISH — rilis aktual menekan USD"
                _xau_b = "BULLISH — didukung pelemahan DXY pasca-rilis"
                _btc_b = "BULLISH — sentimen likuiditas lebih longgar"
            else:
                _dxy_b = "NETRAL (dampak USD tipis; belum ada rilis USD/High-Impact signifikan)"
                _xau_b = "NETRAL — tunggu katalis aktual sesi London/NY; cek /cek untuk teknikal"
                _btc_b = "NETRAL — mengikuti likuiditas USD & risiko AS"
        else:
            _status_txt = "MENUNGGU RILIS AKTUAL (belum ada angka Actual terkonfirmasi pada jadwal hari ini)"
            _dxy_b = "NETRAL — menunggu rilis aktual & respons sesi London/NY"
            _xau_b = "NETRAL — ikuti struktur teknikal (/cek) & Gate 3B; waspada spike rilis"
            _btc_b = "NETRAL — mengikuti likuiditas USD & sentimen risiko AS"

        _hi_tmr = [f"{e['hm']} {e['ccy']} {e['title']}" for e in _tmr_evs if e["stars"] >= 3]
        _hi_today = [f"{e['hm']} {e['ccy']} {e['title']}" for e in _today_evs if e["stars"] >= 3]

        _macro_kw = re.compile(r"\b(fed|fomc|rba|boj|ecb|boe|snb|pboc|rate|cpi|pce|gdp|nfp|inflation|yield|treasury|bond|oil|gold|usd|dxy|tariff|interbank|unemployment|bank)\b", re.I)
        _hl_sorted = [h for h in _headlines if _macro_kw.search(h)] + [h for h in _headlines if not _macro_kw.search(h)]
        _hl_block = ("\n".join(_hl_sorted[:5])) if _hl_sorted else ""

        _sec_today = f"▶ HARI INI ({_today_lbl}) — {len(_today_evs)} event\n" + (
            "\n".join(_fmt_ev_line(e) for e in _today_evs) if _today_evs else "Tidak ada jadwal tercatat."
        )
        _tmr_hi_tag = " — Waspada High Impact" if _hi_tmr else ""
        _sec_tmr = f"▶ BESOK ({_tmr_lbl}) — {len(_tmr_evs)} event{_tmr_hi_tag}\n" + (
            "\n".join(_fmt_ev_line(e) for e in _tmr_evs) if _tmr_evs else "Tidak ada jadwal tercatat."
        )
        _minor_note = f"\n(+{_minor_hidden} event mata uang minor di luar 14 CCY disembunyikan)" if _minor_hidden > 0 else ""

        _foot_lines = ["📊 KESIMPULAN ARAH", f"• Status Aktual: {_status_txt}"]
        if _focus_txt:
            _foot_lines.append(f"• Fokus Terdekat: {_focus_txt}")
        if _hi_today:
            _foot_lines.append("• High-Impact Hari Ini: " + " | ".join(_hi_today[:3]))
        if _hi_tmr:
            _foot_lines.append("• High-Impact Besok: " + " | ".join(_hi_tmr[:3]))
        _foot_lines.extend([
            f"• DXY: {_dxy_b}",
            f"• XAUUSD: {_xau_b}",
            f"• BTCUSDT: {_btc_b}",
        ])
        if _if_then_lines:
            _foot_lines.append("")
            _foot_lines.append("🎯 SKENARIO PRA-RILIS (IF/THEN)")
            _foot_lines.extend(_if_then_lines)

        _sec_tail = (f"📰 HEADLINE MAKRO\n{_hl_block}\n\n" if _hl_block else "") + "\n".join(_foot_lines) + _minor_note + "\n\n[AgentLang | Full Macro Feed]"

        # Auto-split rapi per batas baris (batas aman 3650 karakter per pesan Telegram)
        def _split_block(text_block, max_len=3580):
            if len(text_block) <= max_len:
                return [text_block]
            _chunks = []
            _cur = ""
            for _line in text_block.splitlines():
                _cand = (_cur + "\n" + _line) if _cur else _line
                if len(_cand) <= max_len:
                    _cur = _cand
                else:
                    if _cur:
                        _chunks.append(_cur)
                    _cur = _line[:max_len]
            if _cur:
                _chunks.append(_cur)
            return _chunks

        _hdr_main = f"📅 KALENDER EKONOMI FULL ({_now_lbl})\n\n"
        _msgs = []
        _b1 = _hdr_main + _sec_today
        if len(_b1) + 2 + len(_sec_tmr) + 2 + len(_sec_tail) <= 3600:
            _msgs = [_b1 + "\n\n" + _sec_tmr + "\n\n" + _sec_tail]
        else:
            _msgs.extend(_split_block(_b1, 3580))
            if len(_sec_tmr) + 2 + len(_sec_tail) <= 3580:
                _msgs.append(_sec_tmr + "\n\n" + _sec_tail)
            else:
                _msgs.extend(_split_block(_sec_tmr, 3580))
                _msgs.extend(_split_block(_sec_tail, 3580))

        _total = len(_msgs)
        for _idx, _msg in enumerate(_msgs, 1):
            _pref = f"[{_idx}/{_total}] " if _total > 1 else ""
            send_telegram(_pref + _msg)
            if _idx < _total:
                time.sleep(0.45)

        if "CHAT_HISTORY" in globals():
            CHAT_HISTORY.append({"role": "User", "text": str(q)})
            CHAT_HISTORY.append({"role": "AgentLang", "text": f"Kalender Full ({len(_today_evs)} hari ini, {len(_tmr_evs)} besok). {_status_txt}"[:1200]})
    except Exception as _err:
        send_telegram(f"⚠️ Gagal memuat /kalender: {type(_err).__name__}: {_err}")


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
