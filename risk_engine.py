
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
