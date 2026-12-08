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
