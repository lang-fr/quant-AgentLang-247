
try:
    from sniper_antimanip_gate import evaluate_antimanip_combo
except Exception:
    evaluate_antimanip_combo = None
import os
import time
import math
import hmac
import hashlib
from typing import Any, Optional
from urllib.parse import urlencode
import requests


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


class InstitutionalExecutionEngine:
    def __init__(self):
        self.balance = float(os.getenv("ACCOUNT_BALANCE", "10000.0"))
        self.risk_pct = float(os.getenv("RISK_PER_TRADE_PCT", "1.0"))
        self.max_layers = int(os.getenv("MAX_LAYERS_PER_SETUP", "3"))
        self.metaapi_token = os.getenv("METAAPI_TOKEN", "").strip()
        self.metaapi_account_id = os.getenv("METAAPI_ACCOUNT_ID", "").strip()

        # Konfigurasi Binance USD-M Futures (Testnet / Live) dengan fallback key
        _demo_flag = os.getenv("BINANCE_DEMO_MODE", "").strip().lower() in ("1", "true", "yes", "on")
        self.binance_use_testnet = _demo_flag or (os.getenv("BINANCE_USE_TESTNET", "true").strip().lower() != "false")
        if self.binance_use_testnet:
            self.binance_api_key = (
                os.getenv("BINANCE_DEMO_API_KEY", "").strip()
                or os.getenv("BINANCE_TESTNET_API_KEY", "").strip()
                or os.getenv("BINANCE_API_KEY", "").strip()
            )
            self.binance_api_secret = (
                os.getenv("BINANCE_DEMO_SECRET", "").strip()
                or os.getenv("BINANCE_TESTNET_SECRET", "").strip()
                or os.getenv("BINANCE_API_SECRET", "").strip()
            )
            self.binance_base_urls = [
                "https://demo-fapi.binance.com",
                "https://testnet.binancefuture.com",
            ]
        else:
            self.binance_api_key = os.getenv("BINANCE_API_KEY", "").strip()
            self.binance_api_secret = os.getenv("BINANCE_API_SECRET", "").strip()
            self.binance_base_urls = ["https://fapi.binance.com"]

        self.binance_leverage = int(os.getenv("BINANCE_MAX_LEVERAGE", "2"))
        self._time_offset_ms = 0

    def calculate_position_layers(self, symbol: str, setup: dict) -> dict:
        entry = _safe_float(setup.get("entry"), 0.0)
        sl = _safe_float(setup.get("sl"), entry)
        tp1 = _safe_float(setup.get("tp1"), entry)
        tp2 = _safe_float(setup.get("tp2"), tp1)
        tp3 = _safe_float(setup.get("tp3"), tp2)
        direction = str(setup.get("direction", "BUY")).upper()

        if entry <= 0 or sl <= 0 or abs(entry - sl) < 0.01:
            return {
                "symbol": symbol,
                "direction": direction,
                "risk_usd": 0.0,
                "total_lot": 0.0,
                "layers": [],
                "guard_error": f"Entry/SL tidak valid (entry={entry}, sl={sl})",
            }

        risk_usd = round(self.balance * (self.risk_pct / 100.0), 2)
        sl_dist = max(abs(entry - sl), 0.01)

        is_xau = "XAU" in symbol.upper()
        contract_mult = 100.0 if is_xau else 1.0
        total_lot = max(0.01, round(risk_usd / (sl_dist * contract_mult), 2))

        layers_count = min(self.max_layers, 3) if total_lot >= 0.03 else 1
        lot_per_layer = max(0.01, round(total_lot / layers_count, 2))

        ote_offsets = [0.05, 0.18, 0.32]
        is_buy = "BUY" in direction
        tps = [tp1, tp2, tp3]
        layers = []

        for idx in range(layers_count):
            offset = round(sl_dist * ote_offsets[idx % len(ote_offsets)], 2)
            px = round(entry - offset, 2) if is_buy else round(entry + offset, 2)
            layers.append(
                {
                    "layer": idx + 1,
                    "order_type": "BUY LIMIT" if is_buy else "SELL LIMIT",
                    "price": px,
                    "sl": round(sl, 2),
                    "tp": round(tps[idx % len(tps)], 2),
                    "lot": lot_per_layer,
                }
            )

        return {
            "symbol": symbol,
            "direction": direction,
            "risk_usd": risk_usd,
            "total_lot": total_lot,
            "layers": layers,
        }

    # =========================================================================
    # HELPER SINKRONISASI WAKTU, SALDO & EKSEKUSI 1 POSISI NET BINANCE FUTURES
    # =========================================================================
    def _sync_binance_time(self, base_url: str) -> None:
        try:
            r = requests.get(f"{base_url}/fapi/v1/time", timeout=6)
            if r.status_code == 200:
                server_ms = int(r.json().get("serverTime", 0))
                if server_ms > 0:
                    local_ms = int(time.time() * 1000)
                    self._time_offset_ms = server_ms - local_ms
        except Exception:
            pass

    def _binance_request(self, method: str, path: str, params: Optional[dict] = None) -> dict:
        if not (self.binance_api_key and self.binance_api_secret):
            return {"ok": False, "error": "BINANCE_KEY_MISSING (Isi BINANCE_TESTNET_API_KEY & SECRET)"}

        headers = {"X-MBX-APIKEY": self.binance_api_key}
        base_params = dict(params or {})
        last_error = "BINANCE_API_UNREACHABLE"

        for base in self.binance_base_urls:
            for attempt in range(2):
                try:
                    p = dict(base_params)
                    p["timestamp"] = int(time.time() * 1000) + self._time_offset_ms
                    p["recvWindow"] = 10000
                    qs = urlencode(p)
                    sig = hmac.new(
                        self.binance_api_secret.encode("utf-8"),
                        qs.encode("utf-8"),
                        hashlib.sha256,
                    ).hexdigest()
                    url = f"{base}{path}?{qs}&signature={sig}"
                    r = requests.request(method, url, headers=headers, timeout=12)
                    try:
                        data = r.json()
                    except Exception:
                        data = {"msg": (r.text or "").strip()[:200]}

                    if r.status_code == 200:
                        return {"ok": True, "data": data, "endpoint": base}

                    code = data.get("code", "") if isinstance(data, dict) else ""
                    msg = data.get("msg", r.text[:160]) if isinstance(data, dict) else str(data)[:160]
                    last_error = f"HTTP_{r.status_code} [{code}]: {msg} ({base})"

                    if str(code) == "-1021" and attempt == 0:
                        self._sync_binance_time(base)
                        continue
                    break
                except Exception as e:
                    last_error = f"{type(e).__name__}: {str(e)[:140]} ({base})"
                    break

        return {"ok": False, "error": last_error}

    def get_binance_usdt_balance(self) -> dict:
        mode = "TESTNET" if self.binance_use_testnet else "LIVE"
        res = self._binance_request("GET", "/fapi/v2/balance")
        if not res.get("ok"):
            return {
                "connected": False,
                "mode": mode,
                "usdt_balance": 0.0,
                "available_balance": 0.0,
                "detail": res.get("error"),
            }

        for item in res.get("data", []):
            if item.get("asset") == "USDT":
                return {
                    "connected": True,
                    "mode": mode,
                    "endpoint": res.get("endpoint", ""),
                    "usdt_balance": round(float(item.get("balance", 0.0)), 2),
                    "available_balance": round(float(item.get("availableBalance", 0.0)), 2),
                }
        return {
            "connected": True,
            "mode": mode,
            "usdt_balance": 0.0,
            "available_balance": 0.0,
            "detail": "Saldo USDT 0 (klaim faucet di Binance Futures Testnet)",
        }

    def get_balance_summary(self) -> str:
        b = self.get_binance_usdt_balance()
        if not b.get("connected"):
            return f"Binance {b['mode']}: Belum Terhubung ({b.get('detail', 'Cek API Key')})"
        return f"Binance {b['mode']}: Total ${b['usdt_balance']:.2f} USDT (Tersedia: ${b['available_balance']:.2f})"


    def _place_conditional_order(self, params: dict) -> dict:
        """Pasang STOP_MARKET / TAKE_PROFIT_MARKET lewat Algo Order API (2026) dengan validasi aman & fallback legacy."""
        if not isinstance(params, dict):
            return {"ok": False, "error": f"INVALID_ORDER_PARAMS type={type(params).__name__}"}

        order_type = str(params.get("type") or "").upper()
        cond_types = ("STOP_MARKET", "TAKE_PROFIT_MARKET", "STOP", "TAKE_PROFIT", "TRAILING_STOP_MARKET")
        if order_type not in cond_types:
            print(f"[COND_GUARD] Bypass non-conditional type={order_type} keys={sorted(params.keys())}")
            return self._binance_request("POST", "/fapi/v1/order", params)

        trigger = params.get("stopPrice") or params.get("triggerPrice") or params.get("activatePrice")
        if trigger is None or str(trigger).strip() == "":
            msg = f"MISSING_TRIGGER_PRICE type={order_type} keys={sorted(params.keys())}"
            print(f"[COND_GUARD] {msg}")
            return {"ok": False, "error": msg}

        algo_params = {
            "algoType": "CONDITIONAL",
            "symbol": params.get("symbol"),
            "side": params.get("side"),
            "type": order_type,
            "triggerPrice": trigger,
            "workingType": params.get("workingType", "MARK_PRICE"),
        }
        if "positionSide" in params:
            algo_params["positionSide"] = params["positionSide"]
        if "closePosition" in params and str(params["closePosition"]).lower() == "true":
            algo_params["closePosition"] = "true"
        else:
            if "quantity" in params:
                algo_params["quantity"] = params["quantity"]
            if "reduceOnly" in params:
                algo_params["reduceOnly"] = params["reduceOnly"]
        if "price" in params:
            algo_params["price"] = params["price"]
        if "timeInForce" in params:
            algo_params["timeInForce"] = params["timeInForce"]

        try:
            res = self._binance_request("POST", "/fapi/v1/algoOrder", algo_params)
            if res.get("ok"):
                return res
            print(f"[ALGO_ORDER_FAIL] {order_type} {params.get('symbol')}: {res}")
        except Exception as exc:
            print(f"[ALGO_ORDER_EXC] {order_type} {params.get('symbol')}: {exc}")

        try:
            fb = self._binance_request("POST", "/fapi/v1/order", params)
            if not fb.get("ok"):
                print(f"[LEGACY_COND_FAIL] {order_type} {params.get('symbol')}: {fb}")
            return fb
        except Exception as exc:
            return {"ok": False, "error": f"COND_ORDER_EXC: {exc}"}

    def _execute_binance_net_horizon(self, symbol: str, horizon_label: str, setup: dict, plan: dict) -> dict:
        clean_sym = "BTCUSDT"
        bal = self.get_binance_usdt_balance()
        avail = float(bal.get("available_balance", 0.0))
        mode_label = f"BINANCE_FUTURES_{bal['mode']}"

        if not bal.get("connected") or avail < 15.0:
            return {
                "mode": mode_label,
                "horizon": horizon_label,
                "plan": plan,
                "message": (
                    f"Eksekusi Binance {bal['mode']} ({horizon_label}) ditahan: "
                    f"Saldo USDT Futures tersedia ${avail:.2f} (minimal $15.00 | {bal.get('detail', 'OK')})."
                ),
            }

        side = "BUY" if "BUY" in plan["direction"].upper() else "SELL"
        opp_side = "SELL" if side == "BUY" else "BUY"
        entry_px = _safe_float(setup.get("entry"), 0.0)
        sl_px = _safe_float(setup.get("sl"), entry_px)
        tp1_px = _safe_float(setup.get("tp1"), entry_px)
        sl_dist = max(abs(entry_px - sl_px), 1.0)

        # Wajib >= 110 USDT agar tidak pernah ditolak MIN_NOTIONAL ($100) jika BTC < $50k
        risk_usd = round(avail * (self.risk_pct / 100.0), 2)
        min_notional_qty = math.ceil((110.0 / max(entry_px, 1.0)) * 1000.0) / 1000.0
        net_qty = round(max(risk_usd / sl_dist, 0.002, min_notional_qty), 3)

        # Pastikan One-Way Mode aktif (mencegah error -4061 Position side mismatch) & set leverage
        self._binance_request("POST", "/fapi/v1/positionSide/dual", {"dualSidePosition": "false"})
        self._binance_request("POST", "/fapi/v1/leverage", {"symbol": clean_sym, "leverage": self.binance_leverage})

        order_res = self._binance_request("POST", "/fapi/v1/order", {"symbol": clean_sym, "side": side, "type": "MARKET", "quantity": net_qty})
        if not order_res.get("ok"):
            return {
                "mode": mode_label,
                "horizon": horizon_label,
                "plan": plan,
                "message": f"Order Binance {bal['mode']} gagal: {order_res.get('error')}",
            }

        sl_res = self._place_conditional_order({
                "symbol": clean_sym,
                "side": opp_side,
                "type": "STOP_MARKET",
                "stopPrice": round(sl_px, 1),
                "closePosition": "true",
                "workingType": "MARK_PRICE",
            })
        if not sl_res.get("ok"):
            self._binance_request("POST", "/fapi/v1/order", {
                    "symbol": clean_sym,
                    "side": opp_side,
                    "type": "MARKET",
                    "quantity": net_qty,
                    "reduceOnly": "true",
                })
            return {
                "mode": mode_label,
                "horizon": horizon_label,
                "plan": plan,
                "message": f"DARURAT: Posisi {side} langsung ditutup karena Hard SL gagal terpasang ({sl_res.get('error', '')[:60]}).",
            }
            
        tp2_px = _safe_float(setup.get("tp2"), tp1_px)
        tp3_px = _safe_float(setup.get("tp3"), tp2_px)
        q1 = round(net_qty * 0.50, 3)
        q2 = round(net_qty * 0.30, 3)
        q3 = round(max(net_qty - q1 - q2, 0.0), 3)

        sl_tag = "OK" if sl_res.get("ok") else f"Err:{sl_res.get('error', '')[:40]}"
        if q1 >= 0.002 and q2 >= 0.002 and q3 >= 0.002 and round(tp2_px, 1) != round(tp1_px, 1):
            tp_legs = [("TP1(50%)", tp1_px, q1), ("TP2(30%)", tp2_px, q2), ("TP3(20%)", tp3_px, q3)]
            tp_statuses = []
            for lbl, tpx, tqty in tp_legs:
                r_tp = self._place_conditional_order({
                        "symbol": clean_sym,
                        "side": opp_side,
                        "type": "TAKE_PROFIT_MARKET",
                        "stopPrice": round(tpx, 1),
                        "quantity": tqty,
                        "reduceOnly": "true",
                        "workingType": "MARK_PRICE",
                    })
                st_lbl = "OK" if r_tp.get("ok") else f"Err:{r_tp.get('error', '')[:25]}"
                tp_statuses.append(f"{lbl}@{round(tpx, 1)}[{st_lbl}]")
            tp_summary = " | ".join(tp_statuses)
        else:
            tp_res = self._place_conditional_order({
                    "symbol": clean_sym,
                    "side": opp_side,
                    "type": "TAKE_PROFIT_MARKET",
                    "stopPrice": round(tp1_px, 1),
                    "closePosition": "true",
                    "workingType": "MARK_PRICE",
                })
            tp_tag = "OK" if tp_res.get("ok") else f"Err:{tp_res.get('error', '')[:40]}"
            tp_summary = f"TP1(100%)@{round(tp1_px, 1)}[{tp_tag}]"

        return {
            "mode": mode_label,
            "horizon": horizon_label,
            "plan": plan,
            "message": (
                f"Eksekusi Binance {bal['mode']} ({horizon_label}): 1 Posisi Net {side} {net_qty} BTC "
                f"(Saldo: ${avail:.2f} | Risk: ${risk_usd} | Hard SL {round(sl_px, 1)} [{sl_tag}] | {tp_summary})."
            ),
        }


    def monitor_and_apply_auto_bep(self, notify_fn=None) -> list[str]:
        """Pantau posisi terbuka di MetaApi (MT5) & Binance Futures; geser SL ke BEP+1 setelah TP1 tercapai."""
        moved_msgs: list[str] = []
        if not hasattr(self, "_bep_moved_keys"):
            self._bep_moved_keys = set()

        try:
            import sqlite3
            db_path = Path("/root/quant-AgentLang-247/quant_agentlang_247.db")
            if not db_path.exists():
                return moved_msgs
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, symbol, horizon, direction, entry, sl, tp1, status FROM trade_journal WHERE status LIKE 'OPEN%' OR status LIKE 'EXECUTED%' OR status LIKE 'APPROVED%' OR status LIKE 'AUTO%'"
            ).fetchall()
            conn.close()
        except Exception:
            rows = []

        # Cek posisi aktif di Binance Futures Testnet / Live
        if self.binance_api_key and self.binance_api_secret:
            try:
                pos_res = self._binance_request("GET", "/fapi/v2/positionRisk", {"symbol": "BTCUSDT"})
                if pos_res.get("ok") and isinstance(pos_res.get("data"), list):
                    for p in pos_res["data"]:
                        amt = float(p.get("positionAmt", 0.0) or 0.0)
                        if abs(amt) <= 0:
                            continue
                        entry_px = float(p.get("entryPrice", 0.0) or 0.0)
                        mark_px = float(p.get("markPrice", 0.0) or 0.0)
                        if entry_px <= 0 or mark_px <= 0:
                            continue
                        is_long = amt > 0
                        # Cari TP1 dari journal jika ada, fallback ke 1.5x estimasi buffer
                        tp1_target = None
                        for r in rows:
                            if "BTC" in str(r["symbol"]).upper() and float(r["tp1"] or 0.0) > 0:
                                tp1_target = float(r["tp1"])
                                break
                        bep_plus = round(entry_px + max(entry_px * 0.0004, 15.0), 1) if is_long else round(entry_px - max(entry_px * 0.0004, 15.0), 1)
                        key = f"BIN_BTC_{round(entry_px, 1)}_{'L' if is_long else 'S'}"
                        tp1_hit = (mark_px >= tp1_target) if (tp1_target and is_long) else ((mark_px <= tp1_target) if tp1_target else False)
                        if tp1_hit and key not in self._bep_moved_keys:
                            opp_side = "SELL" if is_long else "BUY"
                            # Batalkan STOP_MARKET lama lalu pasang BEP+1 baru
                            open_ords = self._binance_request("GET", "/fapi/v1/openOrders", {"symbol": "BTCUSDT"})
                            if open_ords.get("ok") and isinstance(open_ords.get("data"), list):
                                for o in open_ords["data"]:
                                    if o.get("type") == "STOP_MARKET" and o.get("orderId"):
                                        self._binance_request("DELETE", "/fapi/v1/order", {"symbol": "BTCUSDT", "orderId": o["orderId"]})
                            # Binance 2026: STOP_MARKET berada di openAlgoOrders (cancel via DELETE /fapi/v1/algoOrder)
                            open_algos = self._binance_request("GET", "/fapi/v1/openAlgoOrders", {"symbol": "BTCUSDT"})
                            if open_algos.get("ok"):
                                _ao_data = open_algos.get("data")
                                _ao_list = _ao_data if isinstance(_ao_data, list) else (_ao_data.get("orders", []) if isinstance(_ao_data, dict) else [])
                                for ao in _ao_list:
                                    _ao_type = str(ao.get("orderType") or ao.get("type") or "").upper()
                                    if _ao_type == "STOP_MARKET" and ao.get("algoId"):
                                        self._binance_request("DELETE", "/fapi/v1/algoOrder", {"symbol": "BTCUSDT", "algoId": ao["algoId"]})
                            sl_bep = self._place_conditional_order({
                                    "symbol": "BTCUSDT",
                                    "side": opp_side,
                                    "type": "STOP_MARKET",
                                    "stopPrice": bep_plus,
                                    "closePosition": "true",
                                    "workingType": "MARK_PRICE",
                                })
                            if sl_bep.get("ok"):
                                self._bep_moved_keys.add(key)
                                msg = f"🛡️ AUTO-BEP BINANCE BTCUSDT: TP1 ({tp1_target}) tercapai -> SL digeser ke BEP+1 ({bep_plus})"
                                moved_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-BEP BINANCE ERR]", e)

        # Cek posisi terbuka di MetaApi (MT5)
        metaapi_enabled = str(os.getenv("METAAPI_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
        if metaapi_enabled and self.metaapi_token and self.metaapi_account_id:
            try:
                region = os.getenv("METAAPI_REGION", "london").strip() or "london"
                base_url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}"
                headers = {"auth-token": self.metaapi_token}
                pr = requests.get(f"{base_url}/positions", headers=headers, timeout=10)
                if pr.status_code == 200 and isinstance(pr.json(), list):
                    for pos in pr.json():
                        pos_id = str(pos.get("id", ""))
                        sym = str(pos.get("symbol", ""))
                        p_type = str(pos.get("type", ""))
                        open_px = float(pos.get("openPrice", 0.0) or 0.0)
                        cur_px = float(pos.get("currentPrice", 0.0) or 0.0)
                        cur_sl = float(pos.get("stopLoss", 0.0) or 0.0)
                        tp_val = float(pos.get("takeProfit", 0.0) or 0.0)
                        if not pos_id or open_px <= 0 or cur_px <= 0 or pos_id in self._bep_moved_keys:
                            continue
                        is_buy = "BUY" in p_type.upper()
                        bep_plus = round(open_px + 0.25, 2) if is_buy else round(open_px - 0.25, 2)
                        already_at_bep = (cur_sl >= bep_plus - 0.02) if is_buy else (cur_sl > 0 and cur_sl <= bep_plus + 0.02)
                        tp1_reached = (tp_val > 0 and ((is_buy and cur_px >= tp_val) or ((not is_buy) and cur_px <= tp_val)))
                        if tp1_reached and not already_at_bep:
                            mr = requests.post(
                                f"{base_url}/trade",
                                headers={**headers, "Content-Type": "application/json"},
                                json={
                                    "actionType": "POSITION_MODIFY",
                                    "positionId": pos_id,
                                    "stopLoss": bep_plus,
                                    "takeProfit": tp_val,
                                },
                                timeout=10,
                            )
                            if mr.status_code in (200, 201):
                                self._bep_moved_keys.add(pos_id)
                                msg = f"🛡️ AUTO-BEP MT5 {sym}: TP1 ({tp_val}) tercapai -> SL digeser ke BEP+1 ({bep_plus})"
                                moved_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-BEP METAAPI ERR]", e)

        return moved_msgs


    def cleanup_stale_pending_orders(self, notify_fn=None) -> list[str]:
        """Hapus pending order kadaluwarsa (lewat batas waktu atau harga terbang jauh) di MT5 & Binance Futures."""
        cleaned_msgs: list[str] = []
        if not hasattr(self, "_order_birth_ts"):
            self._order_birth_ts = {}

        now = time.time()
        default_ttl_sec = 90 * 60  # 90 menit default

        # 1. Bersihkan pending order kadaluwarsa di MetaApi (MT5)
        metaapi_enabled = str(os.getenv("METAAPI_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
        if metaapi_enabled and self.metaapi_token and self.metaapi_account_id:
            try:
                region = os.getenv("METAAPI_REGION", "london").strip() or "london"
                base_url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}"
                headers = {"auth-token": self.metaapi_token}

                cur_px = 0.0
                for sym_try in ("XAUUSD", "#GOLD", "XAUUSDm"):
                    sr = requests.get(f"{base_url}/symbols/{sym_try}/current-price", headers=headers, timeout=8)
                    if sr.status_code == 200:
                        raw_d = sr.json()
                        d = (raw_d[0] if raw_d and isinstance(raw_d[0], dict) else {}) if isinstance(raw_d, list) else (raw_d if isinstance(raw_d, dict) else {})
                        bid = float(d.get("bid", 0.0) or 0.0)
                        ask = float(d.get("ask", 0.0) or 0.0)
                        if bid > 0 and ask > 0:
                            cur_px = round((bid + ask) / 2.0, 2)
                            break

                r_ord = requests.get(f"{base_url}/orders", headers=headers, timeout=10)
                if r_ord.status_code == 200 and isinstance(r_ord.json(), list):
                    for o in r_ord.json():
                        if not isinstance(o, dict):
                            continue
                        oid = str(o.get("id", ""))
                        comment = str(o.get("comment", ""))
                        if not oid or ("QuantLang" not in comment and "L" not in comment):
                            continue
                        birth = self._order_birth_ts.setdefault(f"MT5_{oid}", now)
                        age_sec = now - birth
                        open_px = float(o.get("openPrice", 0.0) or 0.0)
                        sl_px = float(o.get("stopLoss", 0.0) or 0.0)
                        sl_band = max(abs(open_px - sl_px), 4.0) if (open_px > 0 and sl_px > 0) else 6.0
                        runaway = (cur_px > 0 and open_px > 0 and abs(cur_px - open_px) > (sl_band * 1.5))
                        expired = age_sec >= default_ttl_sec

                        if expired or runaway:
                            reason = f"umur {int(age_sec // 60)}m" if expired else f"harga lari ke {cur_px} (limit {open_px})"
                            dr = requests.post(
                                f"{base_url}/trade",
                                headers={**headers, "Content-Type": "application/json"},
                                json={"actionType": "ORDER_CANCEL", "orderId": oid},
                                timeout=10,
                            )
                            if dr.status_code in (200, 201):
                                self._order_birth_ts.pop(f"MT5_{oid}", None)
                                msg = f"🧹 AUTO-CANCEL MT5 {o.get('symbol', 'XAUUSD')} #{oid} ({o.get('type', '')} @{open_px}) dihapus — {reason}."
                                cleaned_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-CANCEL METAAPI ERR]", e)

        # 2. Bersihkan open order yang belum terisi & sudah kadaluwarsa di Binance Futures
        if self.binance_api_key and self.binance_api_secret:
            try:
                mark_px = 0.0
                pr = self._binance_request("GET", "/fapi/v2/positionRisk", {"symbol": "BTCUSDT"})
                if pr.get("ok") and isinstance(pr.get("data"), list) and pr["data"]:
                    mark_px = float(pr["data"][0].get("markPrice", 0.0) or 0.0)

                oor = self._binance_request("GET", "/fapi/v1/openOrders", {"symbol": "BTCUSDT"})
                if oor.get("ok") and isinstance(oor.get("data"), list):
                    for o in oor.json() if hasattr(oor, "json") else oor["data"]:
                        oid = o.get("orderId")
                        otype = str(o.get("type", ""))
                        # Jangan hapus STOP_MARKET / TAKE_PROFIT_MARKET proteksi posisi aktif
                        if not oid or otype in ("STOP_MARKET", "TAKE_PROFIT_MARKET"):
                            continue
                        upd_ms = int(o.get("updateTime") or o.get("time") or 0)
                        age_sec = ((now * 1000.0 - upd_ms) / 1000.0) if upd_ms > 0 else (now - self._order_birth_ts.setdefault(f"BIN_{oid}", now))
                        px_ref = float(o.get("price", 0.0) or o.get("stopPrice", 0.0) or 0.0)
                        runaway_pct = (abs(mark_px - px_ref) / max(px_ref, 1.0)) if (mark_px > 0 and px_ref > 0) else 0.0
                        expired = age_sec >= default_ttl_sec
                        runaway = runaway_pct > 0.012

                        if expired or runaway:
                            reason = f"umur {int(age_sec // 60)}m" if expired else f"harga lari {runaway_pct * 100:.2f}% dari {px_ref}"
                            cr = self._binance_request("DELETE", "/fapi/v1/order", {"symbol": "BTCUSDT", "orderId": oid})
                            if cr.get("ok"):
                                self._order_birth_ts.pop(f"BIN_{oid}", None)
                                msg = f"🧹 AUTO-CANCEL BINANCE BTCUSDT #{oid} ({otype} @{px_ref}) dibatalkan — {reason}."
                                cleaned_msgs.append(msg)
                                if notify_fn:
                                    notify_fn(msg)
            except Exception as e:
                print("[AUTO-CANCEL BINANCE ERR]", e)

        return cleaned_msgs

    # =========================================================================
    # FUNGSI UTAMA EKSEKUSI (BTC -> BINANCE FUTURES | XAU -> METAAPI / AUDIT)
    # =========================================================================
    def execute_horizon_setup(
        self,
        symbol: str,
        horizon_label: str,
        setup: dict,
        spread_points: float | None = None,
        basis_usd: float | None = None,
    ) -> dict:
        plan = self.calculate_position_layers(symbol, setup)
        antimanip_ctx = None
        _is_gold_sym = ("XAU" in symbol.upper()) or ("GOLD" in symbol.upper())
        if _is_gold_sym or spread_points is not None or basis_usd is not None:
            _dir_hint = str(
                (plan.get("direction") if isinstance(plan, dict) else "")
                or (setup.get("direction") if isinstance(setup, dict) else "")
                or ""
            )
            _fn_am = globals().get("evaluate_antimanip_combo")
            if callable(_fn_am):
                try:
                    antimanip_ctx = _fn_am(
                        symbol=symbol,
                        spread_points=(float(spread_points) if spread_points is not None else None),
                        basis_usd=(float(basis_usd) if basis_usd is not None else None),
                        direction=_dir_hint,
                    )
                except TypeError:
                    antimanip_ctx = _fn_am(
                        symbol=symbol,
                        spread_points=(float(spread_points) if spread_points is not None else None),
                        basis_usd=(float(basis_usd) if basis_usd is not None else None),
                    )
            else:
                kw_ctx = {"symbol": symbol}
                if spread_points is not None:
                    kw_ctx["spread_points"] = float(spread_points)
                if basis_usd is not None:
                    kw_ctx["basis_usd"] = float(basis_usd)
                antimanip_ctx = get_antimanip_context(**kw_ctx)
            if isinstance(plan, dict):
                plan["antimanip_context"] = antimanip_ctx

        max_hard_lot = float(os.getenv("HARD_MAX_LOT_CAP", "0.50"))
        total_lot_chk = float(plan.get("total_lot", 0.0))
        layers_chk = plan.get("layers") or []
        if (
            plan.get("guard_error")
            or not layers_chk
            or total_lot_chk <= 0.0
            or total_lot_chk > max_hard_lot
            or any(float(l.get("lot", 0.0)) <= 0.0 or float(l.get("lot", 0.0)) > max_hard_lot for l in layers_chk)
        ):
            return {
                "mode": "LOT_GUARD_BLOCKED",
                "horizon": horizon_label,
                "plan": plan,
                "placed": [],
                "errors": [f"Lot tidak valid / di luar batas aman (total_lot={total_lot_chk}, max={max_hard_lot})"],
                "message": f"🛑 GUARD MUTLAK: Eksekusi {horizon_label} ({symbol}) diblokir karena lot {total_lot_chk} tidak valid atau melewati batas aman ({max_hard_lot} lot).",
            }

        _am_hard_block = str(os.getenv("ANTIMANIP_HARD_BLOCK", "true")).strip().lower() in ("1", "true", "yes", "on")
        _am_block_all = str(os.getenv("ANTIMANIP_BLOCK_ALL_HORIZONS", "false")).strip().lower() in ("1", "true", "yes", "on")
        _hl_u = (horizon_label or "").upper()
        _is_micro_hl = any(k in _hl_u for k in ("SCALP", "M1", "M5"))
        if _is_gold_sym and _am_hard_block and (_am_block_all or _is_micro_hl):
            if isinstance(antimanip_ctx, dict) and not antimanip_ctx.get("gate_passed", False):
                _reasons = antimanip_ctx.get("block_reasons") or ["GATE_FAILED"]
                return {
                    "mode": "ANTIMANIP_GATE_BLOCKED",
                    "horizon": horizon_label,
                    "plan": plan,
                    "placed": [],
                    "errors": _reasons,
                    "message": (
                        f"🛑 ANTI-MANIP GATE BLOCKED: Eksekusi {horizon_label} ({symbol}) ditahan. "
                        f"Alasan: {', '.join(str(r) for r in _reasons)}."
                    ),
                }

        if "BTC" in symbol.upper() and (self.binance_api_key and self.binance_api_secret):
            return self._execute_binance_net_horizon(symbol, horizon_label, setup, plan)

        if not (self.metaapi_token and self.metaapi_account_id):
            return {
                "mode": "SIMULATION_JOURNAL",
                "horizon": horizon_label,
                "plan": plan,
                "message": (
                    f"Order {horizon_label} ({plan['direction']}) dicatat ke Jurnal Audit & Outcome Verifier "
                    f"(Total {plan['total_lot']} lot dalam {len(plan['layers'])} layer | Risiko ${plan['risk_usd']})."
                ),
            }

        metaapi_enabled = str(os.getenv("METAAPI_ENABLED", "false")).strip().lower() in ("1", "true", "yes", "on")
        metaapi_auto_exec = str(os.getenv("METAAPI_AUTO_EXECUTE", "false")).strip().lower() in ("1", "true", "yes", "on")
        max_lot = float(os.getenv("METAAPI_MAX_LOT", "0.10"))

        if not (metaapi_enabled and metaapi_auto_exec):
            return {
                "mode": "METAAPI_GUARD_BLOCKED",
                "horizon": horizon_label,
                "plan": plan,
                "placed": [],
                "errors": ["METAAPI_ENABLED atau METAAPI_AUTO_EXECUTE masih false"],
                "message": (
                    f"Guard aktif: order {horizon_label} ({plan['direction']}) diblokir sebelum kirim ke MetaApi "
                    f"(enabled={metaapi_enabled}, auto_execute={metaapi_auto_exec})."
                ),
            }

        if max_lot < 0.01:
            raise ValueError(f"METAAPI_MAX_LOT tidak valid ({max_lot}).")

        for lyr in plan["layers"]:
            vol = float(lyr.get("lot", 0.0))
            px = float(lyr.get("price", 0.0))
            sl_val = float(lyr.get("sl", 0.0))
            if vol <= 0:
                raise ValueError(f"Lot layer tidak valid ({vol}).")
            if vol > max_lot:
                lyr["lot"] = round(max_lot, 2)
            if px <= 0 or sl_val == px:
                raise ValueError(f"Harga/SL layer tidak valid (price={px}, sl={sl_val}).")
        plan["total_lot"] = round(sum(float(l["lot"]) for l in plan["layers"]), 2)

        region = os.getenv("METAAPI_REGION", "london").strip() or "london"
        url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{self.metaapi_account_id}/trade"
        headers = {"auth-token": self.metaapi_token, "Content-Type": "application/json"}
        placed = []
        errors = []

        for lyr in plan["layers"]:
            action_type = "ORDER_TYPE_BUY_LIMIT" if "BUY" in lyr["order_type"] else "ORDER_TYPE_SELL_LIMIT"
            payload = {
                "actionType": action_type,
                "symbol": symbol,
                "volume": float(lyr["lot"]),
                "openPrice": round(float(lyr["price"]), 2),
                "stopLoss": round(float(lyr["sl"]), 2),
                "takeProfit": round(float(lyr["tp"]), 2),
                "comment": f"QuantLang-{horizon_label[:5]}-L{lyr['layer']}",
            }
            try:
                r = requests.post(url, headers=headers, json=payload, timeout=12)
                if r.status_code in (200, 201):
                    placed.append(f"L{lyr['layer']}@{lyr['price']}({lyr['lot']})")
                else:
                    errors.append(f"L{lyr['layer']}:HTTP{r.status_code}:{r.text[:100]}")
            except Exception as e:
                errors.append(f"L{lyr['layer']}:{str(e)[:40]}")

        return {
            "mode": "METAAPI_MT5_DEMO",
            "horizon": horizon_label,
            "plan": plan,
            "placed": placed,
            "errors": errors,
            "message": (
                f"Eksekusi MetaApi MT5 Demo ({horizon_label}): Sukses {len(placed)}/{len(plan['layers'])} layer "
                f"({', '.join(placed) if placed else 'Gagal: ' + ', '.join(errors)})"
            ),
        }

def get_antimanip_context(symbol: str = 'XAUUSD', spread_points: float = 18.0, basis_usd: float = 0.8) -> dict:
    if callable(globals().get('evaluate_antimanip_combo')):
        try:
            return evaluate_antimanip_combo(symbol=symbol, spread_points=spread_points, basis_usd=basis_usd)
        except Exception as exc:
            return {'symbol': symbol, 'gate_passed': False, 'error': str(exc)}
    return {'symbol': symbol, 'gate_passed': False, 'error': 'gate_unavailable'}
