import json
import pytz
from apscheduler.schedulers.background import BackgroundScheduler

WIB = pytz.timezone("Asia/Jakarta")
_SCHEDULER = None

def run_periodic_outcome_audit(outcome_verifier, send_telegram_fn=None) -> None:
    if outcome_verifier is None:
        return
    try:
        res = outcome_verifier.verify_all_pending_and_approved()
        if not isinstance(res, dict):
            return

        updated_items = res.get("updated") or res.get("newly_resolved") or []
        wins = int(res.get("wins", 0) or 0)
        losses = int(res.get("losses", 0) or 0)
        print(f"[APSCHEDULER AUDIT] Selesai | Updated={len(updated_items)} | Wins={wins} | Losses={losses}")

        if updated_items:
            summary_str = json.dumps(updated_items[:5], default=str)[:500]
            try:
                import agent_brain
                agent_brain.remember_lesson(
                    f"Auto-Audit TP/SL: {len(updated_items)} setup selesai ({summary_str})",
                    category="trade_evaluation",
                    symbol="ALL",
                    importance=4,
                )
            except Exception:
                pass

            if callable(send_telegram_fn):
                send_telegram_fn(
                    f"🔄 AUTO-AUDIT EVALUASI SINYAL (APScheduler):\n"
                    f"• Setup Selesai: {len(updated_items)} | Total Win: {wins} | Total Loss: {losses}\n"
                    f"• Detail: {summary_str}\n"
                    f"• Pelajaran otomatis tersimpan ke memori agent."
                )
    except Exception as e:
        print(f"[APSCHEDULER AUDIT ERR] {e}")

def start_auto_audit_scheduler(outcome_verifier, send_telegram_fn=None):
    global _SCHEDULER
    if _SCHEDULER is not None:
        return _SCHEDULER
    sched = BackgroundScheduler(timezone=WIB)
    sched.add_job(
        run_periodic_outcome_audit,
        "interval",
        hours=1,
        args=[outcome_verifier, send_telegram_fn],
        id="hourly_tp_sl_audit",
        replace_existing=True,
    )
    sched.start()
    _SCHEDULER = sched
    print("[APSCHEDULER] Auto-Audit TP/SL aktif (interval setiap 1 jam WIB)")
    return sched
