import os
import base64
import requests
from typing import Optional
from dotenv import load_dotenv

load_dotenv("/root/quant-AgentLang-247/.env")

def _get_live_grounding_notes(live_summary: str = "") -> str:
    notes = []
    if live_summary and "Belum ada" not in live_summary:
        notes.append(f"DATA PASAR LIVE TERAKHIR:\n{live_summary[:1400]}")
    try:
        import agent_brain
        agent_brain.init_brain_db()
        conn = agent_brain.get_db()
        rows = conn.execute(
            "SELECT category, symbol, content FROM agent_memory ORDER BY importance DESC, id DESC LIMIT 6"
        ).fetchall()
        conn.close()
        if rows:
            mem_txt = "\n".join(f"- [{r['symbol']}|{r['category']}] {r['content']}" for r in rows)
            notes.append(f"ATURAN SOP & MEMORI AGENT:\n{mem_txt}")
    except Exception:
        pass
    return "\n\n".join(notes)

def analyze_telegram_chart(
    bot_token: str,
    file_id: str,
    caption: str = "",
    live_summary: str = "",
) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return "GEMINI_API_KEY belum terisi di .env VPS, fitur baca chart belum bisa jalan."

    # 1. Ambil path file foto dari Telegram Bot API
    try:
        r_info = requests.get(
            f"https://api.telegram.org/bot{bot_token}/getFile",
            params={"file_id": file_id},
            timeout=12,
        )
        r_info.raise_for_status()
        file_path = r_info.json().get("result", {}).get("file_path", "")
        if not file_path:
            return "Gagal mengambil file_path foto dari Telegram."

        r_img = requests.get(
            f"https://api.telegram.org/file/bot{bot_token}/{file_path}",
            timeout=20,
        )
        r_img.raise_for_status()
        img_b64 = base64.b64encode(r_img.content).decode("utf-8")
        mime_type = "image/png" if file_path.lower().endswith(".png") else "image/jpeg"
    except Exception as e:
        return f"Gagal mengunduh gambar dari Telegram: {e}"

    grounding = _get_live_grounding_notes(live_summary)
    user_note = caption.strip() or "Analisa struktur market, likuiditas, orderblock/FVG, serta skenario entry/SL/TP dari chart ini."

    prompt_text = (
        "Kamu adalah Kepala Quant & Institutional SMC/ICT Strategist.\n"
        "Tugasmu membaca screenshot chart/heatmap yang dikirim trader secara presisi tanpa mengarang angka yang tidak terlihat di gambar.\n\n"
        f"PERMINTAAN / CATATAN TRADER:\n{user_note}\n\n"
        f"{grounding}\n\n"
        "FORMAT ANALISA WAJIB:\n"
        "1. Identifikasi Pair, Timeframe, & Struktur Tren (HH/HL atau LH/LL) yang terlihat di gambar.\n"
        "2. Peta Likuiditas & POI (BSL/SSL, Liquidity Sweep, Order Block, FVG, atau Heatmap Wall yang tampak).\n"
        "3. Skenario Eksekusi Sesuai SOP (Bias Utama, Area Konfirmasi Entry, Batas Invalidasi/SL, dan Target TP).\n"
        "4. Catatan Risiko & Peringatan (jika struktur masih choppy atau melawan arus HTF)."
    )

    try:
        from ai_router import (
            get_active_gemini_models,
            is_model_ready,
            mark_model_failure,
            mark_model_success,
            _is_quota_exhausted_body,
        )
        gemini_models = get_active_gemini_models(prefer_deep=False)
    except Exception:
        gemini_models = ["gemini-3.5-flash-lite"]
        is_model_ready = lambda _m: True
        mark_model_failure = lambda _m, _c, _b="", _h=None: (0, 0)
        mark_model_success = lambda _m: None
        _is_quota_exhausted_body = lambda _b: False

    last_err = "Semua model Vision sedang cooldown" if not is_model_ready("gkey:1") else ""
    if is_model_ready("gkey:1"):
        for model_name in gemini_models:
            cd = f"g1:{model_name}"
            if not is_model_ready(cd):
                last_err = f"{model_name} cooldown"
                continue
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            payload = {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt_text},
                            {"inline_data": {"mime_type": mime_type, "data": img_b64}},
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": 0.0,
                    "maxOutputTokens": 2048,
                },
            }
            try:
                resp = requests.post(url, json=payload, timeout=45)
                if resp.status_code >= 400:
                    last_err = f"{model_name} HTTP {resp.status_code}"
                    if resp.status_code in (401, 403) or (resp.status_code == 429 and _is_quota_exhausted_body(resp.text)):
                        mark_model_failure("gkey:1", resp.status_code, resp.text, resp.headers)
                        mark_model_failure(cd, resp.status_code, resp.text, resp.headers)
                        break
                    if resp.status_code in (404, 429, 500, 502, 503, 504):
                        mark_model_failure(cd, resp.status_code, resp.text, resp.headers)
                    continue
                data = resp.json()
                parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
                if texts:
                    mark_model_success(cd)
                    mark_model_success("gkey:1")
                    result_txt = "\n".join(texts).strip()
                    try:
                        import agent_brain
                        agent_brain.remember_lesson(
                            f"Vision Chart ({user_note[:60]}): {result_txt[:260]}",
                            category="vision_chart",
                            symbol="ALL",
                            importance=3,
                        )
                    except Exception:
                        pass
                    return f"👁️ ANALISA GEMINI VISION ({model_name}):\n\n{result_txt}"
            except Exception as e:
                last_err = f"{model_name} err: {str(e)[:80]}"

    return f"Model Vision sedang sibuk/limit ({last_err}). Coba kirim ulang gambar beberapa saat lagi."
