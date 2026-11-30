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
