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
        elif 13 <= hr < 19:
            session = "LONDON_KILLZONE"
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
                return None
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

        # Hitung penyesuaian skor objektif (cap hallucination_penalty & parse hanya baris Putusan Hakim)
        hallucination_penalty = min(len(fabricated_all) * 6, 18)
        _verdict_seg = ""
        _jlines = [ln.strip() for ln in (judge_text or "").splitlines() if ln.strip()]
        for _ln in reversed(_jlines):
            if re.search(r"\bPUTUSAN\b", _ln, re.IGNORECASE):
                if ":" in _ln:
                    _after = _ln.rsplit(":", 1)[-1].strip()
                    if _after:
                        _verdict_seg = _after
                        break
                _verdict_seg = re.sub(r"\([^)]*LANJUT[^)]*TAHAN[^)]*\)", "", _ln, flags=re.IGNORECASE)
                break
        if not _verdict_seg:
            _non_inv = [
                _ln for _ln in _jlines
                if not re.search(r"SYARAT\s+BATAL|PRE-MORTEM", _ln, re.IGNORECASE)
            ]
            if _non_inv:
                _verdict_seg = _non_inv[-1]
        _vu = _verdict_seg.upper()
        if not _vu:
            judge_veto = False
        elif re.search(r"\b(TAHAN|VETO)\b", _vu):
            judge_veto = True
        elif re.match(r"^\s*LANJUT\b", _vu):
            judge_veto = False
        else:
            judge_veto = bool(re.search(r"\bBATAL\b", _vu))
        veto_penalty = 10 if judge_veto else 0

        total_penalty = grounding["grounding_penalty"] + hallucination_penalty + veto_penalty
        critical_score = max(0, min(100, int(base_score) - total_penalty))
        if total_penalty > 0:
            logger.warning(
                f"[CT_PENALTY] {symbol} base={base_score} -> critical={critical_score} "
                f"(grounding=-{grounding['grounding_penalty']}, halluc=-{hallucination_penalty} {fabricated_all[:5]}, veto=-{veto_penalty})"
            )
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
