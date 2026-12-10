import io
import csv
import time
import requests
from typing import Dict, Any

_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
CACHE_TTL_SEC = 3600  # 1 jam (data COT rilis mingguan tiap Jumat)

def fetch_cftc_gold_cot(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Menarik data CFTC Commitment of Traders (COT) resmi untuk COMEX Gold (kode kontrak 088691).
    """
    now = time.time()
    if not force_refresh and _CACHE["data"] and (now - _CACHE["ts"]) < CACHE_TTL_SEC:
        return _CACHE["data"]

    url = "https://www.cftc.gov/dea/newcot/deacom.txt"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(url, headers=headers, timeout=18)
        r.raise_for_status()
        reader = csv.reader(io.StringIO(r.text))
        gold_row = None
        for row in reader:
            if not row:
                continue
            joined = " ".join(row[:5]).upper()
            if "088691" in joined or ("GOLD" in joined and "COMMODITY EXCHANGE" in joined):
                gold_row = row
                break

        if not gold_row or len(gold_row) < 16:
            return {"status": "NOT_FOUND", "message": "Baris COMEX Gold (088691) tidak ditemukan di feed CFTC."}

        def _to_int(idx: int) -> int:
            try:
                return int(float(str(gold_row[idx]).strip().replace(",", "")))
            except Exception:
                return 0

        contract_name = gold_row[0].strip().strip('"')
        report_date = gold_row[2].strip().strip('"')
        open_interest = _to_int(7)
        noncomm_long = _to_int(8)
        noncomm_short = _to_int(9)
        noncomm_spread = _to_int(10)
        comm_long = _to_int(11)
        comm_short = _to_int(12)

        net_noncomm = noncomm_long - noncomm_short
        net_comm = comm_long - comm_short
        tot_noncomm = noncomm_long + noncomm_short
        long_ratio_pct = round((noncomm_long / tot_noncomm) * 100, 1) if tot_noncomm > 0 else 50.0

        bias = (
            "INSTITUTIONAL_BULLISH (Net Long Dominan)"
            if net_noncomm > 50000
            else ("INSTITUTIONAL_BEARISH (Net Short Dominan)" if net_noncomm < -10000 else "NEUTRAL_BALANCED")
        )

        result = {
            "status": "OK",
            "source": "CFTC Official Legacy Futures-Only (deacom.txt)",
            "contract": contract_name,
            "report_date": report_date,
            "open_interest": open_interest,
            "non_commercial_speculators": {
                "long": noncomm_long,
                "short": noncomm_short,
                "spreading": noncomm_spread,
                "net_position": net_noncomm,
                "long_ratio_pct": long_ratio_pct,
            },
            "commercial_hedgers": {
                "long": comm_long,
                "short": comm_short,
                "net_position": net_comm,
            },
            "institutional_bias": bias,
        }
        _CACHE["ts"] = now
        _CACHE["data"] = result
        return result
    except Exception as e:
        return {"status": "ERROR", "message": f"Gagal menarik CFTC COT: {str(e)[:90]}"}

def format_cot_report(data: Dict[str, Any]) -> str:
    if data.get("status") != "OK":
        return f"⚠️ CFTC COT Gold: {data.get('message', data.get('status'))}"
    nc = data["non_commercial_speculators"]
    cm = data["commercial_hedgers"]
    return (
        f"🏛️ CFTC COT REPORT — COMEX GOLD (XAUUSD)\n"
        f"• Tanggal Laporan CFTC: {data['report_date']}\n"
        f"• Open Interest: {data['open_interest']:,} kontrak\n\n"
        f"1️⃣ Hedge Fund / Non-Commercial:\n"
        f"• Long: {nc['long']:,} | Short: {nc['short']:,}\n"
        f"• Net Position: {nc['net_position']:+,} kontrak ({nc['long_ratio_pct']}% Long)\n\n"
        f"2️⃣ Commercial Hedgers:\n"
        f"• Long: {cm['long']:,} | Short: {cm['short']:,}\n"
        f"• Net Position: {cm['net_position']:+,} kontrak\n\n"
        f"📌 Bias Institusi Mingguan: {data['institutional_bias']}"
    )

if __name__ == "__main__":
    import json
    res = fetch_cftc_gold_cot(force_refresh=True)
    print(json.dumps(res, indent=2))
