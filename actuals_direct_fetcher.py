import datetime as _dt
import json
import re
import time
from pathlib import Path
import requests

CACHE_PATH = Path("/tmp/agentlang_direct_actuals_cache.json")
FXS_TABLE_CACHE = Path("/tmp/agentlang_fxstreet_table_cache.json")

NON_NUMERIC_RE = re.compile(
    r"\b(speaks|speech|bulletin|press conference|statement|minutes|testifies|"
    r"symposium|forum|summit|meeting|letter|summary|forecasts?|auction)\b",
    flags=re.I,
)

def is_non_numeric_event(title: str) -> bool:
    return bool(NON_NUMERIC_RE.search(title or ""))

def _load_json(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8")) or {}
        except Exception:
            return {}
    return {}

def _save_json(path: Path, data: dict) -> None:
    try:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

def _fmt_num(val, unit: str = "") -> str:
    if val is None or val == "":
        return ""
    s = str(val).strip()
    if s.lower() in ("none", "null", "nan", "-"):
        return ""
    u = (unit or "").strip()
    if u and u not in s and u in ("%", "K", "M", "B", "T"):
        return f"{s}{u}"
    return s

def fetch_fxstreet_rows(ymd: str, max_age_sec: int = 90) -> list[dict]:
    """Ambil langsung baris kalender terstruktur dari FXStreet Calendar API (200 OK tanpa Cloudflare)."""
    cached = _load_json(FXS_TABLE_CACHE)
    if cached.get("ymd") == ymd and (time.time() - float(cached.get("ts", 0))) < max_age_sec:
        return cached.get("rows") or []

    rows: list[dict] = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Origin": "https://www.fxstreet.com",
        "Referer": "https://www.fxstreet.com/",
        "Accept": "application/json",
    }
    try:
        d0 = _dt.date.fromisoformat(ymd)
        start_s = f"{(d0 - _dt.timedelta(days=1)).isoformat()}T17:00:00Z"  # 00:00 WIB
        end_s = f"{d0.isoformat()}T23:59:59Z"
        url = f"https://calendar-api.fxstreet.com/en/api/v1/eventDates/{start_s}/{end_s}"
        r = requests.get(url, headers=headers, timeout=12)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                for it in data:
                    unit = str(it.get("unit") or "").strip()
                    act = _fmt_num(it.get("actual"), unit)
                    if not act:
                        continue
                    rows.append({
                        "ccy": str(it.get("currencyCode") or "").upper().strip(),
                        "event": str(it.get("name") or "").strip(),
                        "actual": act,
                        "forecast": _fmt_num(it.get("consensus"), unit),
                        "previous": _fmt_num(it.get("previous"), unit),
                        "dateUtc": str(it.get("dateUtc") or ""),
                    })
    except Exception:
        pass

    if rows:
        _save_json(FXS_TABLE_CACHE, {"ymd": ymd, "ts": time.time(), "rows": rows})
    return rows

def _norm_tokens(s: str) -> set[str]:
    s = (s or "").lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = s.replace("gross domestic product", "gdp").replace("consumer price index", "cpi")
    s = s.replace("producer price index", "ppi").replace("purchasing managers index", "pmi")
    s = re.sub(r"\b(q/q|m/m|y/y|qoq|mom|yoy|final|flash|prelim|sa|nsa|the|and|for)\b", " ", s)
    return {w for w in re.findall(r"[a-z]{3,}", s)}

def lookup_direct_actual(ccy: str, title: str, fct: str, prv: str, ymd: str, ledger_dict: dict | None = None) -> str:
    """Ambil 1 angka Actual langsung dari FXStreet Calendar API yang cocok ccy + judul."""
    if is_non_numeric_event(title):
        return ""

    ccy_u = (ccy or "").upper().strip()
    cache_key = f"{ymd}|{ccy_u}|{title.strip().lower()}"
    cache = _load_json(CACHE_PATH)
    if cache_key in cache and cache[cache_key]:
        return str(cache[cache_key])

    rows = fetch_fxstreet_rows(ymd)
    if not rows:
        return ""

    want_tok = _norm_tokens(title)
    if not want_tok:
        return ""

    best_val = ""
    best_score = 0
    tl = title.lower()
    for row in rows:
        if row["ccy"] != ccy_u:
            continue
        act_v = (row.get("actual") or "").strip()
        if not act_v:
            continue
        el = (row.get("event") or "").lower()
        if ("y/y" in tl or "yoy" in tl) and ("mom" in el or "m/m" in el):
            continue
        if ("m/m" in tl or "mom" in tl) and ("yoy" in el or "y/y" in el):
            continue
        if "employment change" in tl and "unemployment" in el:
            continue
        if "unemployment rate" in tl and "unemployment" not in el:
            continue
        have_tok = _norm_tokens(row.get("event") or "")
        if not have_tok:
            continue
        overlap = len(want_tok & have_tok)
        if overlap == 0:
            continue
        # Bonus kecil kalau satuan sama (%/K/M/B)
        score = overlap * 10
        if ("%" in fct or "%" in prv) and "%" in act_v:
            score += 3
        if score > best_score:
            best_score = score
            best_val = act_v

    if best_val:
        cache[cache_key] = best_val
        _save_json(CACHE_PATH, cache)
        return best_val
    return ""


FXS_FULL_CACHE = Path("/tmp/agentlang_fxstreet_full_cache.json")

def _fmt_fxs_val(val, unit: str = "", potency: str = "") -> str:
    if val is None or isinstance(val, bool):
        return ""
    u = str(unit or "").strip()
    p = str(potency or "").strip().upper()
    if p in ("ZERO", "NONE", "NULL", "-"):
        p = ""
    if isinstance(val, float) and val.is_integer() and u != "%":
        s = str(int(val))
    else:
        s = str(val).strip()
    if not s or s.lower() in ("none", "null", "nan", "-"):
        return ""
    sign = ""
    body = s
    if body.startswith("-") and len(body) > 1:
        sign = "-"
        body = body[1:]
    elif body.startswith("+") and len(body) > 1:
        sign = "+"
        body = body[1:]

    suf = ""
    if p in ("K", "M", "B", "T") and not body.upper().endswith(p):
        suf = p
    elif not p and u in ("K", "M", "B", "T") and not body.upper().endswith(u):
        suf = u
    if u == "%" and not body.endswith("%"):
        suf = "%"
    pre = ""
    if u in ("$", "£", "€", "¥") and not body.startswith(u):
        pre = u
    return f"{sign}{pre}{body}{suf}"

def _fxs_impact_n(vol_raw) -> int:
    if isinstance(vol_raw, bool) or vol_raw is None:
        return 1
    if isinstance(vol_raw, (int, float)):
        v = int(vol_raw)
        if v >= 3:
            return 3
        if v == 2:
            return 2
        return 1
    s = str(vol_raw).strip().upper()
    if "HIGH" in s or s == "3":
        return 3
    if "MED" in s or s == "2":
        return 2
    return 1

def fetch_fxstreet_full_schedule(ymd_start: str, ymd_end: str | None = None, max_age_sec: int = 90) -> list[dict]:
    """Ambil SELURUH jadwal FXStreet (rilis & belum rilis) pada rentang WIB ymd_start..ymd_end."""
    ymd_end = ymd_end or ymd_start
    cache_key = f"{ymd_start}_{ymd_end}"
    cached = _load_json(FXS_FULL_CACHE)
    if cached.get("key") == cache_key and (time.time() - float(cached.get("ts", 0))) < max_age_sec:
        return cached.get("rows") or []

    rows: list[dict] = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Origin": "https://www.fxstreet.com",
        "Referer": "https://www.fxstreet.com/",
        "Accept": "application/json",
    }
    try:
        d0 = _dt.date.fromisoformat(ymd_start)
        d1 = _dt.date.fromisoformat(ymd_end)
        # 00:00 WIB d0 == (d0-1)T17:00:00Z | 23:59:59 WIB d1 == d1T16:59:59Z
        start_s = f"{(d0 - _dt.timedelta(days=1)).isoformat()}T17:00:00Z"
        end_s = f"{d1.isoformat()}T16:59:59Z"
        url = f"https://calendar-api.fxstreet.com/en/api/v1/eventDates/{start_s}/{end_s}"
        r = requests.get(url, headers=headers, timeout=14)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                for it in data:
                    name = str(it.get("name") or "").strip()
                    ccy = str(it.get("currencyCode") or "").upper().strip()
                    if not name or not ccy:
                        continue
                    unit = str(it.get("unit") or "").strip()
                    potency = str(it.get("potency") or "").strip()
                    vol_raw = it.get("volatility") if it.get("volatility") is not None else it.get("impact")
                    act = _fmt_fxs_val(it.get("actual"), unit, potency)
                    fct = _fmt_fxs_val(it.get("consensus"), unit, potency)
                    prv = _fmt_fxs_val(it.get("previous"), unit, potency)
                    is_sp = bool(it.get("isSpeech") or it.get("isReport"))
                    rows.append({
                        "ccy": ccy,
                        "event": name,
                        "actual": act,
                        "forecast": fct,
                        "previous": prv,
                        "dateUtc": str(it.get("dateUtc") or ""),
                        "impact_n": _fxs_impact_n(vol_raw),
                        "is_speech": is_sp,
                        "is_all_day": bool(it.get("isAllDay")),
                        "is_tentative": bool(it.get("isTentative")),
                        "raw_vol": str(vol_raw or ""),
                    })
    except Exception:
        pass

    if rows:
        _save_json(FXS_FULL_CACHE, {"key": cache_key, "ts": time.time(), "rows": rows})
        return rows
    if cached.get("key") == cache_key and cached.get("rows"):
        return cached.get("rows") or []
    return []
