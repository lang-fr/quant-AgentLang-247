try:
    from dotenv import load_dotenv
    load_dotenv('/root/quant-AgentLang-247/.env', override=True)
except Exception:
    pass

try:
    from dotenv import load_dotenv
    load_dotenv('/root/quant-AgentLang-247/.env')
except Exception:
    pass

import os
from typing import Dict, Any, Optional
import requests


class MetaApiGuardError(RuntimeError):
    """Dilempar saat guard keamanan MetaApi menahan eksekusi order."""


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key, "").strip().lower()
    if not val:
        return default
    return val in ("1", "true", "yes", "on")


def get_metaapi_config() -> Dict[str, Any]:
    return {
        "token": os.getenv("METAAPI_TOKEN", "").strip(),
        "account_id": os.getenv("METAAPI_ACCOUNT_ID", "300e0231-4593-48d6-b783-75a9d4ca72da").strip(),
        "client_api_url": os.getenv("METAAPI_CLIENT_URL", "https://mt-client-api-v1.london.agiliumtrade.ai").strip(),
        "enabled": _env_bool("METAAPI_ENABLED", False),
        "auto_execute": _env_bool("METAAPI_AUTO_EXECUTE", False),
        "max_lot": float(os.getenv("METAAPI_MAX_LOT", "0.10")),
        "min_sl_pts": float(os.getenv("METAAPI_MIN_SL_PTS", "2.20")),
    }


def get_account_status() -> Dict[str, Any]:
    cfg = get_metaapi_config()
    if not cfg["token"] or not cfg["account_id"]:
        return {
            "ok": False,
            "error": "METAAPI_TOKEN atau METAAPI_ACCOUNT_ID belum diset di environment/.env",
            "account_id": cfg["account_id"],
            "enabled": cfg["enabled"],
            "auto_execute": cfg["auto_execute"],
        }

    url = f"https://mt-provisioning-api-v1.agiliumtrade.agiliumtrade.ai/users/current/accounts/{cfg['account_id']}"
    headers = {"auth-token": cfg["token"], "Accept": "application/json"}
    try:
        r = requests.get(url, headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        return {
            "ok": True,
            "account_id": cfg["account_id"],
            "state": data.get("state"),
            "connection_status": data.get("connectionStatus"),
            "server": data.get("server"),
            "login": data.get("login"),
            "enabled": cfg["enabled"],
            "auto_execute": cfg["auto_execute"],
            "max_lot": cfg["max_lot"],
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc)[:160],
            "account_id": cfg["account_id"],
            "enabled": cfg["enabled"],
            "auto_execute": cfg["auto_execute"],
        }


def validate_order_guards(
    symbol: str,
    volume: float,
    entry_price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
) -> Dict[str, Any]:
    cfg = get_metaapi_config()

    if not cfg["enabled"]:
        raise MetaApiGuardError("METAAPI_ENABLED belum aktif (set METAAPI_ENABLED=true setelah uji aman).")
    if not cfg["auto_execute"]:
        raise MetaApiGuardError("METAAPI_AUTO_EXECUTE masih false (mode dry-run / blokir order aktif).")
    if not cfg["token"] or not cfg["account_id"]:
        raise MetaApiGuardError("METAAPI_TOKEN atau METAAPI_ACCOUNT_ID kosong.")
    if volume <= 0:
        raise MetaApiGuardError(f"Lot tidak valid ({volume}).")
    if volume > cfg["max_lot"]:
        raise MetaApiGuardError(f"Lot {volume} melebihi batas keras METAAPI_MAX_LOT ({cfg['max_lot']}).")
    if entry_price is not None and stop_loss is not None:
        sl_dist = abs(float(entry_price) - float(stop_loss))
        if sl_dist < cfg["min_sl_pts"]:
            raise MetaApiGuardError(
                f"Jarak SL {sl_dist:.2f} pts terlalu sempit (< minimum {cfg['min_sl_pts']:.2f} pts)."
            )

    return {
        "ok": True,
        "symbol": symbol,
        "volume": round(float(volume), 2),
        "entry_price": entry_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
    }


def execute_market_order(
    symbol: str,
    side: str,
    volume: float,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    comment: str = "AgentLang-MetaApi",
) -> Dict[str, Any]:
    """
    Mengirim order ke MetaApi hanya jika seluruh guard keamanan lolos.
    """
    validated = validate_order_guards(
        symbol=symbol,
        volume=volume,
        stop_loss=stop_loss,
        take_profit=take_profit,
    )
    cfg = get_metaapi_config()
    action_type = "ORDER_TYPE_BUY" if side.upper() == "BUY" else "ORDER_TYPE_SELL"
    url = f"{cfg['client_api_url']}/users/current/accounts/{cfg['account_id']}/trade"
    payload: Dict[str, Any] = {
        "actionType": action_type,
        "symbol": symbol,
        "volume": validated["volume"],
        "comment": comment[:31],
    }
    if stop_loss is not None:
        payload["stopLoss"] = float(stop_loss)
    if take_profit is not None:
        payload["takeProfit"] = float(take_profit)

    headers = {
        "auth-token": cfg["token"],
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    r = requests.post(url, json=payload, headers=headers, timeout=12)
    r.raise_for_status()
    return {"ok": True, "order_response": r.json()}
