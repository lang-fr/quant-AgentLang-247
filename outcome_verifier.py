import os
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
            df = pd.DataFrame()
            for _p in ("60d", "30d", "5d"):
                _cand = yf.Ticker(yf_ticker).history(period=_p, interval="15m")
                if _cand is not None and not _cand.empty:
                    df = _cand
                    break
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

    def _evaluate_single_asset(
        self,
        setup: Optional[dict],
        df_after: pd.DataFrame,
        created_dt: Optional[datetime.datetime] = None,
        max_wait_hours: int = 24,
    ) -> Tuple[str, float]:
        if not setup or df_after.empty:
            return "OPEN", 0.0

        direction = str(setup.get("direction", "BUY")).upper()
        is_sell = "SELL" in direction
        entry = _safe_float(setup.get("entry"), 0.0)
        sl = _safe_float(setup.get("sl"), entry)
        tp1 = _safe_float(setup.get("tp1"), entry)
        tp2 = _safe_float(setup.get("tp2"), tp1)
        tp3 = _safe_float(setup.get("tp3"), tp2)

        if entry <= 0 or abs(entry - sl) < 1e-6:
            return "INVALID", 0.0

        risk_dist = abs(entry - sl)
        r_tp1 = abs(tp1 - entry) / risk_dist
        r_tp2 = abs(tp2 - entry) / risk_dist
        r_tp3 = abs(tp3 - entry) / risk_dist

        triggered = False
        tp1_hit = False
        tp2_hit = False
        expire_dt = (created_dt + datetime.timedelta(hours=max_wait_hours)) if created_dt is not None else None

        for ts, bar in df_after.iterrows():
            hi = float(bar["High"])
            lo = float(bar["Low"])

            if not triggered:
                if expire_dt is not None and ts > expire_dt:
                    return "EXPIRED", 0.0
                if not ((hi >= entry) if is_sell else (lo <= entry)):
                    continue
                triggered = True
                # Konservatif pada candle fill yang sama: cek SL dulu tanpa instant-BEP
                if (hi >= sl) if is_sell else (lo <= sl):
                    return "SL_LOSS", -1.0
            else:
                # Cek stop dari status proteksi akhir candle SEBELUMNYA (anti instant-BEP intra-bar)
                if tp2_hit:
                    if (hi >= tp1) if is_sell else (lo <= tp1):
                        return "TP2_THEN_TP1SL", round(0.5 * r_tp1 + 0.3 * r_tp2 + 0.2 * r_tp1, 2)
                elif tp1_hit:
                    if (hi >= entry) if is_sell else (lo <= entry):
                        return "BEP_AFTER_TP1", round(0.5 * r_tp1, 2)
                else:
                    if (hi >= sl) if is_sell else (lo <= sl):
                        return "SL_LOSS", -1.0

            # Update TP setelah lolos cek stop candle berjalan (skema partial 50/30/20 konsisten)
            if (lo <= tp3) if is_sell else (hi >= tp3):
                return "TP3_BLENDED", round(0.5 * r_tp1 + 0.3 * r_tp2 + 0.2 * r_tp3, 2)
            if not tp2_hit and ((lo <= tp2) if is_sell else (hi >= tp2)):
                tp1_hit = True
                tp2_hit = True
            elif not tp1_hit and ((lo <= tp1) if is_sell else (hi >= tp1)):
                tp1_hit = True

        if tp2_hit:
            return "TP2_ACTIVE", round(0.5 * r_tp1 + 0.3 * r_tp2 + 0.2 * r_tp1, 2)
        if tp1_hit:
            return "TP1_ACTIVE", round(0.5 * r_tp1, 2)
        if triggered:
            return "OPEN", 0.0
        if expire_dt is not None and df_after.index[-1] > expire_dt:
            return "EXPIRED", 0.0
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
            if outcome_status in (
                "TP3_WON", "TP3_BLENDED", "SL_LOSS", "BEP_CLOSED",
                "BEP_AFTER_TP1", "TP2_THEN_TP1SL", "EXPIRED", "INVALID",
            ):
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

            max_wait_h = 72 if "SWING" in str(status).upper() else 24
            new_outcome, new_r = self._evaluate_single_asset(
                setup, df_after, created_dt=created_dt, max_wait_hours=max_wait_h
            )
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
        risk_pct_cfg = float(os.getenv("RISK_PER_TRADE_PCT", "0.5"))
        daily_pnl_pct = round(today_r * risk_pct_cfg, 2)

        return {
            "total_approved": total_approved,
            "wins": wins,
            "losses": losses,
            "win_rate_pct": win_rate,
            "total_r": round(total_r, 2),
            "daily_pnl_pct": daily_pnl_pct,
        }
