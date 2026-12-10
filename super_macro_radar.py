import datetime
import hashlib
import re
import sqlite3
import time
import pytz
import requests

WIB = pytz.timezone("Asia/Jakarta")
DB_PATH = "/root/quant-AgentLang-247/quant_agentlang_247.db"
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

MAJOR_CCY = {"USD", "CNY", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "SGD", "HKD", "SEK", "NOK"}

NOISE_WORDS = (
    "$amzn", "$aapl", "$tsla", "$msft", "$meta", "$googl", "$nflx", "$nvda",
    "earnings", "eps ", "dividend", "stock split", "box office", "quarterly",
    "interest rate probabilities",
)

SUPERPOWERS = (
    "united states", "u.s.", "us ", "america", "white house", "fed ",
    "federal reserve", "fomc", "powell", "treasury", "bessent", "yellen",
    "trump", "china", "chinese", "pboc", "beijing", "xi jinping",
    "russia", "russian", "putin", "kremlin", "moscow", "ukraine", "iran",
    "israel", "gaza", "lebanon", "syria", "taiwan", "north korea", "hormuz",
    "red sea", "opec", "nato", "brics", "boj", "ueda", "ecb", "lagarde",
    "boe", "bailey", "snb", "elon musk", "musk",
)

CATALYSTS = (
    "war", "missile", "airstrike", "strike", "attack", "invasion", "nuclear",
    "sanction", "tariff", "trade war", "embargo", "blockade", "emergency",
    "crisis", "crash", "default", "bank run", "recession", "stagflation",
    "rate hike", "rate cut", "interest rate", "cpi", "inflation", "nfp",
    "payroll", "pce", "gdp", "unemployment", "yield", "qe", "qt",
    "intervention", "live", "speaks", "speech", "press conference",
    "testifies", "address", "statement",
)

VIP_PEOPLE = (
    "powell", "fed ", "fomc", "trump", "elon musk", "musk",
    "white house", "putin", "xi jinping",
)

LIVE_WORDS = (
    "live", "speaks", "speech", "press conference", "presser", "testifies",
    "address", "emergency", "announcement", "town hall", "x space",
)

EXPLAINER_SYSTEM = (
    "Kamu adalah AgentLang, analis pasar bergaya tongkrongan yang jago ngejelasin berita ekonomi dan perang "
    "pakai 'bahasa bayi' yang super gampang dicerna orang awam sekalipun, dibumbui analogi kocak, gaul, dan "
    "keren. Setiap istilah ribet langsung terjemahin ke logika sehari-hari (kenapa orang rebutan dolar, kenapa "
    "emas ditinggalin atau diborong). Dilarang pakai simbol markdown seperti *, #, <, atau >."
)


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
        return False, False
    has_power = any(p in low for p in SUPERPOWERS)
    has_cat = any(c in low for c in CATALYSTS)
    is_live = any(p in low for p in VIP_PEOPLE) and any(e in low for e in LIVE_WORDS)
    return (has_power and has_cat) or is_live, is_live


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


def check_superpower_news(feeds, ai_router, send_telegram, start_speech_fn=None):
    if not hasattr(feeds, "fetch_realtime_breaking_news"):
        return
    items = feeds.fetch_realtime_breaking_news(limit=12) or []
    hits, live_hits = [], []

    for it in items:
        title = (it.get("title") or "").strip()
        src = (it.get("source") or "GlobalWire").strip()
        if not title:
            continue
        ok, is_live = _classify_news(title)
        if not ok:
            continue
        digest = hashlib.sha256(" ".join(title.lower().split()).encode()).hexdigest()
        if _already_sent("news_" + digest):
            continue
        hits.append((src, title))
        if is_live:
            live_hits.append((src, title))

    if not hits:
        return

    raw_lines = "\n".join(f"- [{s}] {t}" for s, t in hits[:3])
    tag = (
        "🎙️🚨 LIVE VIP / DARURAT TERDETEKSI"
        if live_hits
        else "🚨 BREAKING SUPERPOWER / KRISIS HIGH-IMPACT"
    )
    ai_note = _ai_brief(
        ai_router,
        f"Berita penting baru saja rilis:\n{raw_lines}\n\n"
        "Buat penjelasan yang gampang dicerna dengan format persis seperti ini:\n"
        "1. INTI BERITA:\n"
        "Jelaskan maksud berita ini dalam 1-2 kalimat bahasa Indonesia yang sederhana.\n\n"
        "2. KENAPA BISA BULLISH / BEARISH / NETRAL:\n"
        "- DXY (Dolar AS): [BULLISH / BEARISH / NETRAL] — Jelaskan alasan sebab-akibatnya dengan bahasa mudah.\n"
        "- XAUUSD (Emas): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa harga emas terdorong naik, turun, atau diam.\n"
        "- BTCUSDT (Bitcoin): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa pasar kripto bereaksi seperti itu.\n"
        "Catatan: Jika berita ini efeknya kecil ke salah satu aset, tulis NETRAL dan jelaskan kenapa.",
    )
    now_wib = datetime.datetime.now(WIB).strftime("%H:%M:%S WIB")
    msg = (
        f"{tag} ({now_wib})\n\n{raw_lines}\n\n"
        f"📊 PENJELASAN & DAMPAK PASAR:\n{ai_note or 'Waspada lonjakan volatilitas pasar.'}"
    )

    if live_hits:
        yt = _find_yt(raw_lines)
        if yt and callable(start_speech_fn):
            start_speech_fn(yt)
            msg += f"\n\n▶️ Transkrip live otomatis aktif: {yt}"
        else:
            msg += "\n\n💡 Kirim /pantau_pidato <link_youtube> kalau mau terjemahan live otomatis."

    send_telegram(msg)


def check_bintang3_calendar(ai_router, send_telegram):
    try:
        resp = requests.get(FF_URL, timeout=10)
        resp.raise_for_status()
        events = resp.json()
    except Exception:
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
            for k in ("emergency", "fomc", "powell", "trump", "rate decision")
        )
        if impact != "High" and not is_emerg:
            continue
        if ccy not in MAJOR_CCY and not is_emerg:
            continue

        try:
            ev_dt = datetime.datetime.fromisoformat(date_str).astimezone(
                datetime.timezone.utc
            )
        except Exception:
            continue

        ev_wib = ev_dt.astimezone(WIB).strftime("%H:%M WIB")
        mins_diff = (ev_dt - now_utc).total_seconds() / 60.0

        if 1.0 <= mins_diff <= 16.0:
            pre_key = f"cal_pre_{ccy}_{title}_{date_str}"
            if not _already_sent(pre_key):
                send_telegram(
                    f"⏰ KALENDER BINTANG 3 ({ccy}) DALAM {int(round(mins_diff))} MENIT ({ev_wib})\n"
                    f"• Event: {title}\n"
                    f"• Forecast: {forecast} | Previous: {previous}\n"
                    "• Mode Siaga: Tahan entry dulu sampai angka aktual rilis biar nggak kena sweep."
                )

        if actual and actual not in ("-", "None", "null") and -20.0 <= mins_diff <= 5.0:
            act_key = f"cal_act_{ccy}_{title}_{date_str}_{actual}"
            if not _already_sent(act_key):
                ai_note = _ai_brief(
                    ai_router,
                    f"Data Ekonomi Bintang 3 ({ccy}) baru rilis:\n"
                    f"Event: {title} | Hasil Aktual: {actual} | Perkiraan (Forecast): {forecast} | Sebelumnya: {previous}.\n\n"
                    "Buat penjelasan yang gampang dicerna dengan format persis seperti ini:\n"
                    "1. ARTI ANGKA RILIS:\n"
                    "Jelaskan apakah hasil aktual ini lebih kuat, lebih lemah, atau sesuai perkiraan dan apa artinya.\n\n"
                    "2. KENAPA BISA BULLISH / BEARISH / NETRAL:\n"
                    "- DXY (Dolar AS): [BULLISH / BEARISH / NETRAL] — Jelaskan alasan sebab-akibatnya dengan bahasa mudah.\n"
                    "- XAUUSD (Emas): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa emas naik, turun, atau netral.\n"
                    "- BTCUSDT (Bitcoin): [BULLISH / BEARISH / NETRAL] — Jelaskan kenapa kripto bereaksi seperti itu.",
                )
                send_telegram(
                    f"🔥 RILIS AKTUAL BINTANG 3 ({ccy} | {ev_wib})\n"
                    f"• Event: {title}\n"
                    f"• Actual: {actual} | Forecast: {forecast} | Previous: {previous}\n\n"
                    f"📊 PENJELASAN & ANALISA REAKSI PASAR:\n{ai_note or 'Cek candle M5 sebelum eksekusi.'}"
                )


def run_super_macro_radar_loop(feeds, ai_router, send_telegram, start_speech_fn=None):
    _init_db()
    try:
        for it in (feeds.fetch_realtime_breaking_news(limit=12) or []):
            t = (it.get("title") or "").strip()
            if t:
                d = hashlib.sha256(" ".join(t.lower().split()).encode()).hexdigest()
                _already_sent("news_" + d)
    except Exception:
        pass

    while True:
        try:
            check_superpower_news(feeds, ai_router, send_telegram, start_speech_fn)
            check_bintang3_calendar(ai_router, send_telegram)
        except Exception as e:
            print(f"[SUPER_RADAR_ERR] {e}")
        time.sleep(45)
