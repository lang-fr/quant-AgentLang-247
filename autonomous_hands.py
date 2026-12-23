import os
import ast
import io
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Tuple
import requests
from dotenv import load_dotenv

BASE_DIR = Path("/root/quant-AgentLang-247")
load_dotenv(BASE_DIR / ".env")

PENDING_PATCHES: Dict[str, Dict[str, Any]] = {}


def tool_read_vps_logs(lines: int = 35) -> str:
    """Membaca log terbaru agentlang.service untuk mendeteksi error atau warning."""
    try:
        n = max(10, min(int(lines), 100))
        out = subprocess.check_output(
            ["journalctl", "-u", "agentlang.service", "-n", str(n), "--no-pager"],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=10,
        )
        return out[-3500:]
    except Exception as e:
        return f"Gagal membaca log service: {e}"


def tool_inspect_project_file(filename: str, start_line: int = 1, end_line: int = 120) -> str:
    """Membaca isi file kode Python di folder proyek secara aman (read-only)."""
    clean_name = Path(filename).name
    if not clean_name.endswith((".py", ".txt", ".md")) or ".env" in clean_name:
        return "Akses ditolak: hanya file .py, .txt, atau .md non-rahasia yang boleh dibaca."
    target = BASE_DIR / clean_name
    if not target.exists():
        return f"File {clean_name} tidak ditemukan di {BASE_DIR}."
    lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
    s = max(1, int(start_line))
    e = min(len(lines), max(s, int(end_line)))
    numbered = [f"{i}: {lines[i - 1]}" for i in range(s, e + 1)]
    return "\n".join(numbered)[:3500]


def tool_read_pdf_url(url: str, max_pages: int = 5) -> str:
    """Mengunduh dan mengekstrak teks bersih dari dokumen PDF publik (FOMC/riset makro)."""
    try:
        from pypdf import PdfReader
        r = requests.get(url.strip(), headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        reader = PdfReader(io.BytesIO(r.content))
        pages_txt = []
        for idx, page in enumerate(reader.pages[: max(1, min(int(max_pages), 10))], 1):
            pages_txt.append(f"--- Halaman {idx} ---\n{(page.extract_text() or '').strip()}")
        return "\n\n".join(pages_txt)[:3800] or "PDF kosong atau berbasis gambar scan."
    except Exception as e:
        return f"Gagal membaca PDF: {e}"


def tool_live_market_intel(topic: str = "all") -> str:
    """Mengambil data intelijen gabungan terbaru: ETF BTC, CryptoPanic, CCXT, Whale, CFTC COT, & Memori SOP."""
    res: Dict[str, Any] = {}
    t = (topic or "all").lower()
    try:
        import agent_brain
        agent_brain.init_brain_db()
        conn = agent_brain.get_db()
        rows = conn.execute(
            "SELECT id, category, symbol, content FROM agent_memory ORDER BY importance DESC, id DESC LIMIT 8"
        ).fetchall()
        conn.close()
        res["sop_and_memory"] = [dict(r) for r in rows]
    except Exception as e:
        res["sop_error"] = str(e)

    if any(k in t for k in ("all", "btc", "crypto", "etf", "whale", "funding")):
        try:
            import crypto_etf_whale_intel
            res["crypto_etf_whale"] = crypto_etf_whale_intel.collect_crypto_etf_whale_bundle()
        except Exception as e:
            res["crypto_error"] = str(e)

    if any(k in t for k in ("all", "xau", "gold", "emas", "cot")):
        try:
            import cftc_cot_gold
            res["cftc_cot_gold"] = cftc_cot_gold.fetch_cftc_gold_cot()
        except Exception as e:
            res["cot_error"] = str(e)

    if any(k in t for k in ("all", "news", "web", "makro", "fed", "cpi", "nfp")):
        try:
            import web_intel_engine
            res["web_search"] = web_intel_engine.search_live_internet(topic, max_items=4)
        except Exception as e:
            res["web_error"] = str(e)

    return json.dumps(res, default=str)[:4500]


def tool_save_memory_lesson(lesson: str, symbol: str = "ALL", category: str = "sop_user") -> str:
    """Menyimpan pelajaran evaluasi trading atau aturan SOP baru dari user ke memori SQLite."""
    try:
        import agent_brain
        return agent_brain.remember_lesson(lesson, category=category, symbol=symbol, importance=4)
    except Exception as e:
        return f"Gagal menyimpan memori: {e}"


def tool_propose_code_patch(
    filename: str,
    target_snippet: str,
    replacement_snippet: str,
    reason: str,
    send_telegram_with_buttons_fn=None,
) -> str:
    """
    Menyiapkan perbaikan kode Python, memvalidasi sintaks AST, dan mengirim tombol konfirmasi ke Telegram
    agar user bisa menyetujui atau menolak perubahan sebelum diterapkan.
    """
    clean_name = Path(filename).name
    if not clean_name.endswith(".py") or clean_name == ".env":
        return "Patch ditolak: hanya file .py di direktori bot yang diizinkan."
    target_file = BASE_DIR / clean_name
    if not target_file.exists():
        return f"File {clean_name} tidak ditemukan."

    original_code = target_file.read_text(encoding="utf-8")
    if target_snippet not in original_code:
        return f"Potongan kode target tidak ditemukan persis di {clean_name}. Baca file dulu dengan tool_inspect_project_file."

    candidate_code = original_code.replace(target_snippet, replacement_snippet, 1)
    try:
        ast.parse(candidate_code)
    except SyntaxError as se:
        return f"Patch dibatalkan otomatis karena gagal uji sintaks AST: {se}"

    patch_id = datetime.now().strftime("%H%M%S")
    PENDING_PATCHES[patch_id] = {
        "filename": clean_name,
        "candidate_code": candidate_code,
        "reason": reason,
    }

    if callable(send_telegram_with_buttons_fn):
        msg = (
            f"🛠️ USULAN PERBAIKAN KODE MANDIRI (Patch #{patch_id})\n"
            f"• File: {clean_name}\n"
            f"• Alasan: {reason}\n"
            f"• Validasi AST Syntax: LOLOS ✅\n\n"
            f"Kode Lama:\n{target_snippet[:350]}\n\n"
            f"Kode Baru:\n{replacement_snippet[:350]}"
        )
        buttons = [[
            {"text": "✅ Approve & Terapkan Patch", "callback_data": f"patch_ok:{patch_id}"},
            {"text": "❌ Tolak", "callback_data": f"patch_no:{patch_id}"},
        ]]
        send_telegram_with_buttons_fn(msg, buttons)

    return f"Usulan Patch #{patch_id} untuk {clean_name} sudah lolos uji AST dan tombol konfirmasi dikirim ke Telegram."


def apply_approved_patch(patch_id: str) -> Tuple[bool, str]:
    """Menerapkan patch yang sudah disetujui user via tombol Telegram, backup, commit, dan restart."""
    item = PENDING_PATCHES.pop(patch_id, None)
    if not item:
        return False, f"Patch #{patch_id} tidak ditemukan atau sudah kedaluwarsa."

    clean_name = item["filename"]
    target_file = BASE_DIR / clean_name
    archive_dir = BASE_DIR / "_archive"
    archive_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(target_file, archive_dir / f"{clean_name}.{ts}.bak_autopatch")

    target_file.write_text(item["candidate_code"], encoding="utf-8")
    try:
        subprocess.run(
            ["git", "add", clean_name],
            cwd=str(BASE_DIR),
            check=False,
            timeout=10,
        )
        subprocess.run(
            ["git", "commit", "-m", f"agent-self-heal: {item['reason'][:60]}"],
            cwd=str(BASE_DIR),
            check=False,
            timeout=10,
        )
    except Exception:
        pass

    return True, f"✅ Patch #{patch_id} berhasil diterapkan pada {clean_name} (backup tersimpan di _archive/)."

def _run_groq_tools_turn(
    user_message: str,
    enriched_context: str = "",
    send_telegram_with_buttons_fn=None,
) -> str:
    """Fallback Groq Function Calling saat Gemini 429 agar baca file & tombol patch tetap jalan."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not groq_key:
        return ""

    tools_schema = [
        {
            "type": "function",
            "function": {
                "name": "tool_inspect_project_file",
                "description": "Membaca isi file kode Python asli di folder proyek bot.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string"},
                        "start_line": {"type": "integer"},
                        "end_line": {"type": "integer"},
                    },
                    "required": ["filename"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "tool_read_vps_logs",
                "description": "Membaca log terbaru agentlang.service di VPS.",
                "parameters": {
                    "type": "object",
                    "properties": {"lines": {"type": "integer"}},
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "tool_save_memory_lesson",
                "description": "Menyimpan aturan SOP atau pelajaran trading baru ke SQLite.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lesson": {"type": "string"},
                        "symbol": {"type": "string"},
                        "category": {"type": "string"},
                    },
                    "required": ["lesson"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "tool_propose_code_patch",
                "description": "Mengajukan patch kode Python, uji sintaks AST, dan mengirim tombol inline Approve/Reject ke Telegram.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string"},
                        "target_snippet": {"type": "string"},
                        "replacement_snippet": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["filename", "target_snippet", "replacement_snippet", "reason"],
                },
            },
        },
    ]

    sys_msg = (
        "Kamu adalah Autonomous Engineering Agent untuk bot trading Quant AgentLang. "
        "Kalau user minta baca file kode, cek log, simpan SOP, atau bikin usulan patch kode, "
        "WAJIB panggil tool yang tersedia dulu. JANGAN ngarang isi file tanpa baca pakai tool_inspect_project_file. "
        "Untuk usulan patch, selalu panggil tool_propose_code_patch dengan target_snippet persis sama dari file asli supaya tombol approval terkirim ke Telegram. "
        "Kalau user cuma ngobrol bebas atau tanya market biasa tanpa butuh aksi file/log/patch/memori, jangan panggil tool apa pun."
    )

    messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_message},
    ]
    used_any_tool = False

    for _ in range(5):
        choice = None
        for mdl in ("llama-3.3-70b-versatile", "openai/gpt-oss-120b"):
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": mdl,
                        "messages": messages,
                        "tools": tools_schema,
                        "tool_choice": "auto",
                        "temperature": 0.1,
                        "max_tokens": 1100,
                    },
                    timeout=25,
                )
                if r.status_code == 200:
                    choice = r.json()["choices"][0]["message"]
                    break
            except Exception:
                pass

        if choice is None:
            return ""

        tool_calls = choice.get("tool_calls") or []
        if not tool_calls:
            return (choice.get("content") or "").strip() if used_any_tool else ""

        used_any_tool = True
        messages.append(choice)
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                args = {}

            if fn_name == "tool_inspect_project_file":
                out = tool_inspect_project_file(args.get("filename", ""), args.get("start_line", 1), args.get("end_line", 120))
            elif fn_name == "tool_read_vps_logs":
                out = tool_read_vps_logs(args.get("lines", 35))
            elif fn_name == "tool_save_memory_lesson":
                out = tool_save_memory_lesson(args.get("lesson", ""), args.get("symbol", "ALL"), args.get("category", "sop_user"))
            elif fn_name == "tool_propose_code_patch":
                out = tool_propose_code_patch(
                    filename=args.get("filename", ""),
                    target_snippet=args.get("target_snippet", ""),
                    replacement_snippet=args.get("replacement_snippet", ""),
                    reason=args.get("reason", ""),
                    send_telegram_with_buttons_fn=send_telegram_with_buttons_fn,
                )
            else:
                out = f"Tool {fn_name} tidak dikenal."

            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": str(out)[:3000]})

    return ""


def run_autonomous_agent_turn(
    user_message: str,
    enriched_context: str = "",
    send_telegram_with_buttons_fn=None,
) -> str:
    """
    Menjalankan siklus mikir + pilih alat otomatis (Gemini Function Calling) sebelum menjawab user.
    Mengembalikan string kosong jika kuota Gemini sedang limit agar fallback router utama mengambil alih.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return _run_groq_tools_turn(user_message, enriched_context, send_telegram_with_buttons_fn)

    tool_declarations = [{
        "functionDeclarations": [
            {
                "name": "tool_read_vps_logs",
                "description": "Baca log service systemd bot untuk mengecek error, crash, atau warning.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"lines": {"type": "INTEGER", "description": "Jumlah baris log (10-100)"}},
                },
            },
            {
                "name": "tool_inspect_project_file",
                "description": "Baca isi kode Python di direktori bot untuk audit bug atau struktur kode.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "filename": {"type": "STRING", "description": "Nama file .py, misal main.py"},
                        "start_line": {"type": "INTEGER"},
                        "end_line": {"type": "INTEGER"},
                    },
                    "required": ["filename"],
                },
            },
            {
                "name": "tool_read_pdf_url",
                "description": "Unduh dan baca isi dokumen PDF dari link URL.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"url": {"type": "STRING"}, "max_pages": {"type": "INTEGER"}},
                    "required": ["url"],
                },
            },
            {
                "name": "tool_live_market_intel",
                "description": "Ambil data ETF BTC Spot, CryptoPanic, CCXT funding, Whale BTC, CFTC COT Emas, berita web, dan memori SOP.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"topic": {"type": "STRING", "description": "Topik riset, misal btc, xau, news, all"}},
                },
            },
            {
                "name": "tool_save_memory_lesson",
                "description": "Simpan aturan SOP baru atau pelajaran evaluasi trading ke database memori permanen.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "lesson": {"type": "STRING"},
                        "symbol": {"type": "STRING"},
                        "category": {"type": "STRING"},
                    },
                    "required": ["lesson"],
                },
            },
            {
                "name": "tool_propose_code_patch",
                "description": "Ajukan perbaikan kode Python setelah membaca file dan log, lalu kirim tombol konfirmasi ke Telegram.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "filename": {"type": "STRING"},
                        "target_snippet": {"type": "STRING"},
                        "replacement_snippet": {"type": "STRING"},
                        "reason": {"type": "STRING"},
                    },
                    "required": ["filename", "target_snippet", "replacement_snippet", "reason"],
                },
            },
        ]
    }]

    sys_inst = (
        "Kamu adalah AgentLang, asisten Quant Trading & System Engineer otonom milik user. "
        "Kamu punya akses ke alat (function calling) untuk mengecek log VPS, membaca kode, menarik data pasar/ETF/COT/berita, "
        "membaca PDF, menyimpan pelajaran SOP ke memori permanen, dan mengusulkan perbaikan kode dengan persetujuan user. "
        "Gunakan alat bila user meminta pemeriksaan sistem, riset mendalam, penyimpanan aturan SOP, atau perbaikan kode. "
        "Jawab dalam bahasa Indonesia yang lugas, jujur, dan berbasis data aktual tanpa mengarang angka."
    )

    prompt_body = user_message
    if enriched_context:
        prompt_body = f"{user_message}\n\n[RINGKASAN KONTEKS PASAR LIVE]:\n{enriched_context[:3500]}"

    try:
        from ai_router import (
            get_active_gemini_models,
            is_model_ready,
            mark_model_failure,
            mark_model_success,
            _is_quota_exhausted_body,
        )
        _active_g = get_active_gemini_models(prefer_deep=False)
    except Exception:
        _active_g = ["gemini-3.5-flash-lite"]
        is_model_ready = lambda _m: True
        mark_model_failure = lambda _m, _c, _b="", _h=None: (0, 0)
        mark_model_success = lambda _m: None
        _is_quota_exhausted_body = lambda _b: False

    _chosen_g = next((m for m in _active_g if is_model_ready(f"g1:{m}")), None)
    if (not is_model_ready("gkey:1")) or (not _chosen_g):
        return _run_groq_tools_turn(user_message, enriched_context, send_telegram_with_buttons_fn)

    _cd_key = f"g1:{_chosen_g}"
    contents = [{"role": "user", "parts": [{"text": prompt_body}]}]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{_chosen_g}:generateContent?key={api_key}"

    for _step in range(4):
        payload = {
            "systemInstruction": {"parts": [{"text": sys_inst}]},
            "contents": contents,
            "tools": tool_declarations,
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
        }
        try:
            r = requests.post(url, json=payload, timeout=35)
            if r.status_code >= 400:
                if r.status_code in (401, 403) or (r.status_code == 429 and _is_quota_exhausted_body(r.text)):
                    mark_model_failure("gkey:1", r.status_code, r.text, r.headers)
                if r.status_code in (404, 429, 500, 502, 503, 504):
                    mark_model_failure(_cd_key, r.status_code, r.text, r.headers)
                return _run_groq_tools_turn(user_message, enriched_context, send_telegram_with_buttons_fn)
            mark_model_success(_cd_key)
            mark_model_success("gkey:1")
            data = r.json()
            cand = (data.get("candidates") or [{}])[0]
            model_content = cand.get("content") or {}
            parts = model_content.get("parts") or []
            if not parts:
                return _run_groq_tools_turn(user_message, enriched_context, send_telegram_with_buttons_fn)

            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fn_calls:
                texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
                return "\n".join(texts).strip()

            contents.append(model_content)
            fn_responses = []
            for fc in fn_calls:
                fname = fc.get("name", "")
                fargs = fc.get("args") or {}
                if fname == "tool_read_vps_logs":
                    out = tool_read_vps_logs(**fargs)
                elif fname == "tool_inspect_project_file":
                    out = tool_inspect_project_file(**fargs)
                elif fname == "tool_read_pdf_url":
                    out = tool_read_pdf_url(**fargs)
                elif fname == "tool_live_market_intel":
                    out = tool_live_market_intel(**fargs)
                elif fname == "tool_save_memory_lesson":
                    out = tool_save_memory_lesson(**fargs)
                elif fname == "tool_propose_code_patch":
                    out = tool_propose_code_patch(
                        **fargs,
                        send_telegram_with_buttons_fn=send_telegram_with_buttons_fn,
                    )
                else:
                    out = f"Fungsi {fname} tidak dikenali."

                fn_responses.append({
                    "functionResponse": {
                        "name": fname,
                        "response": {"result": out},
                    }
                })
            contents.append({"role": "user", "parts": fn_responses})
        except Exception:
            return _run_groq_tools_turn(user_message, enriched_context, send_telegram_with_buttons_fn)

    _gf = _groq_fallback_chat(prompt_body, sys_inst)
    if _gf:
        return _gf
    return _run_groq_tools_turn(user_message, enriched_context, send_telegram_with_buttons_fn)

def _groq_fallback_chat(prompt_txt: str, sys_txt: str) -> str:
    gkey = os.getenv('GROQ_API_KEY', '').strip()
    if not gkey:
        return ''
    try:
        r = requests.post(
            'https://api.groq.com/openai/v1/chat/completions',
            headers={'Authorization': f'Bearer {gkey}', 'Content-Type': 'application/json'},
            json={
                'model': os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile'),
                'messages': [
                    {'role': 'system', 'content': sys_txt},
                    {'role': 'user', 'content': prompt_txt[:6000]},
                ],
                'temperature': 0.2,
                'max_tokens': 1200,
            },
            timeout=25,
        )
        if r.status_code < 400:
            ch = (r.json().get('choices') or [{}])[0]
            return ((ch.get('message') or {}).get('content') or '').strip()
    except Exception:
        pass
    return ''
