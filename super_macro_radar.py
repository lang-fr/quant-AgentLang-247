import datetime
import hashlib
import os
import re
import sqlite3
import time
import pytz
import requests

WIB = pytz.timezone("Asia/Jakarta")
DB_PATH = "/root/quant-AgentLang-247/quant_agentlang_247.db"
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

MAJOR_CCY = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK", "RUB"}

NOISE_WORDS = (
    "$amzn", "$aapl", "$tsla", "$msft", "$meta", "$googl", "$nflx", "$nvda",
    "earnings", "eps ", "dividend", "stock split", "box office", "quarterly",
    "interest rate probabilities", "horoscope", "lifestyle", "celebrity",
)

SUPERPOWERS = (
    "united states", "u.s.", "us ", "america", "white house", "fed ", "fomc",
    "federal reserve", "powell", "warsh", "treasury", "bessent", "yellen",
    "trump", "china", "chinese", "pboc", "beijing", "xi jinping",
    "russia", "russian", "putin", "kremlin", "moscow", "ukraine", "iran",
    "israel", "gaza", "lebanon", "syria", "taiwan", "north korea", "hormuz",
    "red sea", "opec", "nato", "brics", "boj", "ueda", "ecb", "lagarde",
    "boe", "bailey", "snb", "elon musk", "musk", "nvidia", "jensen",
)

GEOPOLITICS_WORDS = (
    "war", "missile", "airstrike", "strike", "attack", "invasion", "nuclear",
    "sanction", "tariff", "trade war", "embargo", "blockade", "hormuz",
    "red sea", "opec", "iran", "israel", "ukraine", "russia", "putin",
    "taiwan", "north korea", "ceasefire", "retaliation", "military",
)

POLICY_REPORT_WORDS = (
    "fed ", "federal reserve", "fomc", "powell", "warsh", "rate hike", "rate cut",
    "interest rate", "qe", "qt", "balance sheet", "h.4.1", "treasury",
    "bessent", "yellen", "refunding", "pboc", "xi jinping", "boj", "ueda",
    "ecb", "lagarde", "boe", "bailey", "snb", "cpi", "ppi", "inflation", "nfp",
    "non-farm", "payroll", "pce", "gdp", "yield", "timiraos", "nikkei",
    "securities times", "beige book", "minutes", "dot plot", "intervention",
    "unemployment", "jobless claims", "retail sales", "ism ", "pmi",
)

STANDALONE_HIGH_IMPACT = (
    "cpi ", "core cpi", "nfp ", "non-farm", "nonfarm", "fomc", "rate decision",
    "interest rate", "rate cut", "rate hike", "pce ", "core pce", "ppi ",
    "gdp ", "powell", "warsh", "emergency", "tariff", "airstrike", "missile",
    "nuclear", "hormuz", "opec", "gold surges", "gold plunges", "gold hits",
    "bitcoin surges", "bitcoin plunges", "btc surges", "btc plunges",
    "dxy surges", "dxy plunges", "yields surge", "yields plunge",
)

CATALYSTS = GEOPOLITICS_WORDS + POLICY_REPORT_WORDS + (
    "emergency", "crisis", "crash", "default", "bank run", "recession",
    "stagflation", "unemployment", "live", "speaks", "speech",
    "press conference", "testifies", "address", "statement", "breaking",
)

VIP_PEOPLE = (
    "powell", "warsh", "fed ", "fomc", "trump", "elon musk", "musk",
    "white house", "putin", "xi jinping", "bessent", "ueda", "lagarde", "jensen",
)

LIVE_WORDS = (
    "live", "speaks", "speech", "press conference", "presser", "testifies",
    "address", "emergency", "announcement", "town hall", "x space", "keynote",
)

EXPLAINER_SYSTEM = (
    "Kamu adalah AgentLang, analis makro dan geopolitik kuantitatif yang menjelaskan berita kebijakan, "
    "neraca bank sentral, dan geopolitik secara tajam, objektif, dan mudah dipahami dalam Bahasa Indonesia. "
    "Dilarang memakai simbol markdown seperti *, #, <, atau >."
)

_LAST_FRED_CHECK_TS = 0.0
_FRED_CHECK_INTERVAL_SEC = 1800.0
_FF_CACHE = {"ts": 0.0, "events": []}
_FF_CACHE_TTL_SEC = 300.0


def _load_fred_key() -> str:
    key = os.getenv("FRED_API_KEY", "").strip()
    if key:
        return key
    env_path = "/root/quant-AgentLang-247/.env"
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if s.startswith("FRED_API_KEY="):
                        return s.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


def _init_db():
    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS super_radar_seen "
            "(item_key TEXT PRIMARY KEY, created_ts REAL)"
        )


def _already_sent(key: str) -> bool:
    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        row = conn.execute(
            "SELECT 1 FROM super_radar_seen WHERE item_key = ?", (key,)
        ).fetchone()
        if row:
            return True
        conn.execute(
            "INSERT INTO super_radar_seen (item_key, created_ts) VALUES (?, ?)",
            (key, time.time()),
        )
        return False


def _classify_news(title: str):
    low = f" {title.lower()} "
    if any(b in low for b in NOISE_WORDS):
        return False, "", False

    has_power = any(p in low for p in SUPERPOWERS)
    has_geo = any(g in low for g in GEOPOLITICS_WORDS)
    has_policy = any(p in low for p in POLICY_REPORT_WORDS)
    has_cat = any(c in low for c in CATALYSTS)
    has_standalone = any(s in low for s in STANDALONE_HIGH_IMPACT)
    is_live = any(p in low for p in VIP_PEOPLE) and any(e in low for e in LIVE_WORDS)
    is_nvda_vip = any(k in low for k in ("jensen huang", "jensen", "nvidia", "nvda")) and (
        has_cat or any(k in low for k in ("ceo", "chip", "ai", "china", "tariff", "ban", "deal", "revenue"))
    )

    if is_live:
        return True, "🎙️🚨 [TIER 1: LIVE VIP / KEYNOTE & PIDATO DARURAT]", True
    if is_nvda_vip:
        return True, "🟢⚡ [TIER 1/2: NVIDIA & JENSEN HUANG AI CATALYST]", False
    if has_geo and (has_power or has_standalone):
        return True, "🌍🔥 [TIER 1: GEOPOLITIK, TARIF & ENERGI]", False
    if has_policy and (has_power or has_standalone):
        return True, "🏛️📊 [TIER 2/3: KEBIJAKAN BANK SENTRAL & LAPORAN MAKRO]", False
    if has_standalone or (has_power and has_cat):
        return True, "🚨 [HIGH-IMPACT MACRO & MARKET]", False
    return False, "", False


def _find_yt(text: str) -> str:
    m = re.search(r"(https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[^\s]+)", text)
    return m.group(1) if m else ""


def _ai_brief(ai_router, prompt: str) -> str:
    try:
        out = ai_router.generate(
            prompt=prompt,
            system_instruction=EXPLAINER_SYSTEM,
            prefer_deep_reasoning=False,
            role="news",
            prefer_fast_groq=True,
        )
        return (out or "").strip()
    except Exception:
        return ""


def _fetch_fred_latest_two(series_id: str, api_key: str):
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 6,
    }
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    obs = r.json().get("observations") or []
    valid = []
    for o in obs:
        val_str = str(o.get("value", "")).strip()
        if val_str and val_str != ".":
            try:
                valid.append((str(o.get("date", "")), float(val_str)))
            except ValueError:
                continue
        if len(valid) >= 2:
            break
    return valid


def get_fed_net_liquidity_snapshot() -> dict:
    api_key = _load_fred_key()
    if not api_key:
        return {"status": "NO_FRED_KEY"}
    try:
        walcl = _fetch_fred_latest_two("WALCL", api_key)
        tga = _fetch_fred_latest_two("WTREGEN", api_key)
        rrp = _fetch_fred_latest_two("RRPONTSYD", api_key)
        dfii10 = _fetch_fred_latest_two("DFII10", api_key)

        if not (walcl and tga and rrp):
            return {"status": "INCOMPLETE_FRED_SERIES"}

        walcl_now_b = walcl[0][1] / 1000.0
        tga_now_b = tga[0][1] / 1000.0
        rrp_now_b = rrp[0][1]
        net_liq_now_b = round(walcl_now_b - tga_now_b - rrp_now_b, 2)

        walcl_prev_b = (walcl[1][1] if len(walcl) > 1 else walcl[0][1]) / 1000.0
        tga_prev_b = (tga[1][1] if len(tga) > 1 else tga[0][1]) / 1000.0
        rrp_prev_b = rrp[1][1] if len(rrp) > 1 else rrp[0][1]
        net_liq_prev_b = round(walcl_prev_b - tga_prev_b - rrp_prev_b, 2)

        delta_b = round(net_liq_now_b - net_liq_prev_b, 2)
        real_yield = dfii10[0][1] if dfii10 else None
        real_yield_date = dfii10[0][0] if dfii10 else "-"

        if delta_b >= 15.0:
            regime = "EXPANSION_DOVISH (Likuiditas Mengembang -> Dukung XAUUSD & BTCUSDT)"
        elif delta_b <= -15.0:
            regime = "CONTRACTION_HAWKISH (Likuiditas Menyusut -> Tekan Aset Berisiko & Dukung DXY)"
        else:
            regime = "STABLE_NEUTRAL (Likuiditas Relatif Stabil)"

        return {
            "status": "OK",
            "as_of_date": walcl[0][0],
            "walcl_b": round(walcl_now_b, 2),
            "tga_b": round(tga_now_b, 2),
            "rrp_b": round(rrp_now_b, 2),
            "fed_net_liquidity_b": net_liq_now_b,
            "delta_net_liquidity_b": delta_b,
            "dfii10_real_yield_pct": real_yield,
            "dfii10_date": real_yield_date,
            "regime": regime,
        }
    except Exception as exc:
        return {"status": f"ERR:{exc}"}


def check_fed_balance_sheet_liquidity(ai_router, send_telegram):
    global _LAST_FRED_CHECK_TS
    now_ts = time.time()
    if (now_ts - _LAST_FRED_CHECK_TS) < _FRED_CHECK_INTERVAL_SEC:
        return
    _LAST_FRED_CHECK_TS = now_ts

    snap = get_fed_net_liquidity_snapshot()
    if snap.get("status") != "OK":
        return

    as_of = snap["as_of_date"]
    net_b = snap["fed_net_liquidity_b"]
    delta_b = snap["delta_net_liquidity_b"]
    dedup_key = f"fed_net_liq_{as_of}_{net_b}"
    if _already_sent(dedup_key):
        return

    sign = "+" if delta_b >= 0 else ""
    ry_txt = f"{snap['dfii10_real_yield_pct']}% ({snap['dfii10_date']})" if snap.get("dfii10_real_yield_pct") is not None else "N/A"
    now_wib = datetime.datetime.now(WIB).strftime("%H:%M:%S WIB")

    msg = (
        f"🏦📑 [TIER 3: BALANCE SHEET & NERACA THE FED H.4.1] ({now_wib})\n"
        f"• Tanggal Laporan Neraca: {as_of}\n"
        f"• Fed Net Liquidity: ${net_b:,.2f} Miliar ({sign}{delta_b:,.2f}B vs rilis sebelumnya)\n"
        f"• Komponen: Total Aset Fed (WALCL) ${snap['walcl_b']:,.2f}B | Kas TGA ${snap['tga_b']:,.2f}B | Reverse Repo (RRP) ${snap['rrp_b']:,.2f}B\n"
        f"• US 10Y Real Yield (DFII10): {ry_txt}\n"
        f"• Rezim Likuiditas: {snap['regime']}"
    )
    send_telegram(msg)


def _fetch_extra_rss_headlines(limit: int = 45) -> list:
    import html as _html
    extra_feeds = [
        ("FinancialJuice", "https://www.financialjuice.com/feed.ashx?xy=rss"),
        ("ForexLive", "https://www.forexlive.com/feed/news"),
        ("FedPress", "https://www.federalreserve.gov/feeds/press_all.xml"),
        ("CNBC_Markets", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"),
        ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines"),
        ("Bloomberg_Markets", "https://feeds.bloomberg.com/markets/news.rss"),
        ("Bloomberg_Economics", "https://feeds.bloomberg.com/economics/news.rss"),
        ("ECB_Press", "https://www.ecb.europa.eu/rss/pub.html"),
        ("Bank_of_Japan", "https://www.boj.or.jp/en/rss/whatsnew.xml"),
        ("FXStreet_Macro", "https://xml.fxstreet.com/news/forex-news/index.xml"),
        ("Financial_Times", "https://www.ft.com/?format=rss"),
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    }
    out = []
    for src_name, url in extra_feeds:
        try:
            r = requests.get(url, headers=headers, timeout=8)
            if r.status_code != 200 or not r.text:
                continue
            entries = re.findall(r"<(?:item|entry)\b[^>]*>(.*?)</(?:item|entry)>", r.text, flags=re.DOTALL | re.IGNORECASE)
            count = 0
            for block in entries:
                m = re.search(r"<title\b[^>]*>(?:<!\[CDATA\[(.*?)\]\]>|(.*?))</title>", block, flags=re.DOTALL | re.IGNORECASE)
                if not m:
                    continue
                t = (m.group(1) or m.group(2) or "").strip()
                t = _html.unescape(re.sub(r"<[^>]+>", "", t))
                t = re.sub(r"\s+", " ", t).strip()
                if not t or len(t) < 18:
                    continue
                out.append({"source": src_name, "title": t})
                count += 1
                if count >= 3:
                    break
        except Exception:
            continue
    return out[:limit]


def check_superpower_news(feeds, ai_router, send_telegram, start_speech_fn=None):
    items = []
    if hasattr(feeds, "fetch_realtime_breaking_news"):
        try:
            items.extend(feeds.fetch_realtime_breaking_news(limit=15) or [])
        except Exception as e:
            print(f"[SUPER_RADAR_FEEDS_ERR] {e}")
    items.extend(_fetch_extra_rss_headlines(limit=45))

    hits, live_hits = [], []
    chosen_tag = "🚨 [HIGH-IMPACT MACRO & MARKET]"

    for it in items:
        title = (it.get("title") or "").strip()
        src = (it.get("source") or "GlobalWire").strip()
        if not title:
            continue
        ok, cat_tag, is_live = _classify_news(title)
        if not ok:
            continue
        digest = hashlib.sha256(" ".join(title.lower().split()).encode()).hexdigest()
        if _already_sent("news_" + digest):
            continue
        hits.append((cat_tag, src, title))
        if is_live:
            live_hits.append((src, title))
        if "TIER 1" in cat_tag:
            chosen_tag = cat_tag
        elif chosen_tag == "🚨 [HIGH-IMPACT MACRO & MARKET]":
            chosen_tag = cat_tag

    if not hits:
        return

    raw_lines = "\n".join(f"- {ct} [{s}] {t}" for ct, s, t in hits[:3])
    ai_note = _ai_brief(
        ai_router,
        f"Berita kebijakan/geopolitik/ekonomi penting baru saja rilis:\n{raw_lines}\n\n"
        "Buat ringkasan analisis dengan format persis seperti ini:\n"
        "1. INTI KEBIJAKAN / KEJADIAN:\n"
        "Jelaskan maksud berita ini dalam 1-2 kalimat bahasa Indonesia yang padat.\n\n"
        "2. SKOR ARAH KEBIJAKAN (-1.0 Dovish s/d +1.0 Hawkish):\n"
        "Tulis angka skor antara -1.00 sampai +1.00 beserta label (HAWKISH / DOVISH / NETRAL) dan alasan kontekstualnya.\n\n"
        "3. DAMPAK KE ASET UTAMA:\n"
        "- DXY (Dolar AS): [BULLISH / BEARISH / NETRAL] — Alasan singkat.\n"
        "- XAUUSD (Emas): [BULLISH / BEARISH / NETRAL] — Alasan singkat.\n"
        "- BTCUSDT (Bitcoin): [BULLISH / BEARISH / NETRAL] — Alasan singkat.",
    )
    now_wib = datetime.datetime.now(WIB).strftime("%H:%M:%S WIB")
    msg = (
        f"{chosen_tag} ({now_wib})\n\n{raw_lines}\n\n"
        f"📊 ANALISIS KEBIJAKAN & DAMPAK PASAR:\n{ai_note or 'Waspada lonjakan volatilitas pasar.'}"
    )

    if live_hits:
        yt = _find_yt(raw_lines)
        if yt and callable(start_speech_fn):
            start_speech_fn(yt)
            msg += f"\n\n▶️ Transkrip live otomatis aktif: {yt}"
        else:
            msg += "\n\n💡 Kirim /pantau_pidato <link_youtube> untuk terjemahan live otomatis."

    send_telegram(msg)


def _get_calendar_events_cached():
    now_ts = time.time()
    if _FF_CACHE["events"] and (now_ts - _FF_CACHE["ts"]) < _FF_CACHE_TTL_SEC:
        return _FF_CACHE["events"]
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "application/json,text/plain,*/*",
        }
        resp = requests.get(FF_URL, headers=headers, timeout=12)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list) and data:
            _FF_CACHE["events"] = data
            _FF_CACHE["ts"] = now_ts
            return data
    except Exception as e:
        print(f"[SUPER_RADAR_CALENDAR_WARN] {e}")
    return _FF_CACHE["events"]


def check_bintang3_calendar(ai_router, send_telegram):
    events = _get_calendar_events_cached()
    if not events:
        return

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    for ev in events:
        ccy = str(ev.get("country", "")).upper().strip()
        impact = str(ev.get("impact", "")).strip()
        title = str(ev.get("title", "")).strip()
        date_str = str(ev.get("date", "")).strip()
        actual = str(ev.get("actual", "")).strip()
        forecast = str(ev.get("forecast", "-")).strip() or "-"
        previous = str(ev.get("previous", "-")).strip() or "-"

        if not title or not date_str:
            continue

        is_emerg = any(
            k in title.lower()
            for k in ("emergency", "fomc", "powell", "warsh", "trump", "rate decision", "speaks", "press conference")
        )
        if impact != "High" and not is_emerg:
            continue
        if ccy not in MAJOR_CCY and not is_emerg:
            continue

        try:
            ev_dt = datetime.datetime.fromisoformat(date_str.replace("Z", "+00:00")).astimezone(
                datetime.timezone.utc
            )
        except Exception:
            continue

        ev_wib = ev_dt.astimezone(WIB).strftime("%H:%M WIB")
        mins_diff = (ev_dt - now_utc).total_seconds() / 60.0

        if 1.0 <= mins_diff <= 20.0:
            pre_key = f"cal_pre_{ccy}_{title}_{date_str}"
            if not _already_sent(pre_key):
                send_telegram(
                    f"⏰ [KALENDER BINTANG 3 / VIP] ({ccy}) DALAM {int(round(mins_diff))} MENIT ({ev_wib})\n"
                    f"• Event: {title}\n"
                    f"• Forecast: {forecast} | Previous: {previous}\n"
                    "• Mode Siaga: Tahan entry baru sampai angka aktual/pernyataan rilis agar terhindar dari sweep."
                )

        if actual and actual not in ("-", "None", "null") and -45.0 <= mins_diff <= 5.0:
            act_key = f"cal_act_{ccy}_{title}_{date_str}_{actual}"
            if not _already_sent(act_key):
                ai_note = _ai_brief(
                    ai_router,
                    f"Data Ekonomi Bintang 3 ({ccy}) baru rilis:\n"
                    f"Event: {title} | Hasil Aktual: {actual} | Perkiraan (Forecast): {forecast} | Sebelumnya: {previous}.\n\n"
                    "Buat penjelasan yang gampang dicerna dengan format persis seperti ini:\n"
                    "1. ARTI ANGKA RILIS:\n"
                    "Jelaskan apakah hasil aktual ini lebih kuat, lebih lemah, atau sesuai perkiraan dan apa artinya.\n\n"
                    "2. DAMPAK KE ASET UTAMA:\n"
                    "- DXY (Dolar AS): [BULLISH / BEARISH / NETRAL] — Jelaskan alasan sebab-akibatnya.\n"
                    "- XAUUSD (Emas): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa emas naik, turun, atau netral.\n"
                    "- BTCUSDT (Bitcoin): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa kripto bereaksi seperti itu.",
                )
                send_telegram(
                    f"🔥 [RILIS AKTUAL BINTANG 3] ({ccy} | {ev_wib})\n"
                    f"• Event: {title}\n"
                    f"• Actual: {actual} | Forecast: {forecast} | Previous: {previous}\n\n"
                    f"📊 PENJELASAN & ANALISA REAKSI PASAR:\n{ai_note or 'Cek candle M5 sebelum eksekusi.'}"
                )


def run_super_macro_radar_loop(feeds, ai_router, send_telegram, start_speech_fn=None):
    _init_db()
    print("[SUPER_RADAR] Loop radar berita otomatis & kalender Bintang 3 aktif (interval 45s).")
    while True:
        try:
            check_superpower_news(feeds, ai_router, send_telegram, start_speech_fn)
            check_bintang3_calendar(ai_router, send_telegram)
            check_fed_balance_sheet_liquidity(ai_router, send_telegram)
        except Exception as e:
            print(f"[SUPER_RADAR_ERR] {e}")
        time.sleep(45)
