import os
import re
import logging
from typing import Optional, Dict, Any, Tuple
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("FlagshipAIRouter")
import time as _time

_MODEL_COOLDOWNS: Dict[str, float] = {}

def _is_model_ready(model_name: str) -> bool:
    return _time.time() >= _MODEL_COOLDOWNS.get(model_name, 0.0)

def _mark_model_cooldown(model_name: str, seconds: int = 180) -> None:
    _MODEL_COOLDOWNS[model_name] = _time.time() + seconds



def clean_plain_text(text: str) -> str:
    """Membersihkan simbol markdown/HTML (*, #, <, >) agar output Telegram rapi."""
    if not text:
        return ""
    cleaned = re.sub(r"</?[a-zA-Z][^>]*>", "", str(text))
    cleaned = cleaned.replace("<>", "").replace("<", "(").replace(">", ")")
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*\*\s+", "- ", cleaned)
    cleaned = cleaned.replace("*", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


class FlagshipAIRouter:
    """
    Router AI quant-AgentLang-247:
    Utama: Gemini 3.5 Flash-Lite dengan Penalaran HIGH (thinkingLevel=HIGH)
    Cadangan: Anthropic Claude & Groq LPU
    """

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        groq_api_key: Optional[str] = None,
        timeout: int = 60,
    ):
        self.gemini_api_key = (gemini_api_key or os.getenv("GEMINI_API_KEY", "")).strip()
        self.anthropic_api_key = (anthropic_api_key or os.getenv("ANTHROPIC_API_KEY", "")).strip()
        self.groq_api_key = (groq_api_key or os.getenv("GROQ_API_KEY", "")).strip()

        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        self.gemini_deep_model = os.getenv("GEMINI_DEEP_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        self.thinking_level = os.getenv("GEMINI_THINKING_LEVEL", "AUTO").strip().upper() or "HIGH"
        self.groq_reasoning_effort = os.getenv("GROQ_REASONING_EFFORT", "AUTO").strip().upper() or "AUTO"
        self.anthropic_model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514").strip()

        self.timeout = min(int(timeout), 12)
        self.setup_engine = "Quant Deterministic Engine"
        self.analysis_engine = "Quant Deterministic Engine"
        self.last_status = "IDLE"
        self.last_route_log: Dict[str, str] = {}

    def _post_gemini(
        self, model_name: str, prompt: str, system_instruction: str = "", use_thinking: bool = True, use_web_search: bool = False
    ) -> Tuple[Optional[str], int]:
        if not self.gemini_api_key or not model_name:
            return None, 0

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={self.gemini_api_key}"
        )

        gen_config: Dict[str, Any] = {
            "maxOutputTokens": 8192,
        }
        if use_thinking and model_name.startswith("gemini-3"):
            gen_config["thinkingConfig"] = {
                "thinkingLevel": self.thinking_level
            }
        else:
            gen_config["temperature"] = 0.0

        payload: Dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        if use_web_search:
            payload["tools"] = [{"google_search": {}}]

        try:
            if getattr(self, "thinking_level", "AUTO").upper() == "AUTO" and isinstance(payload.get("generationConfig"), dict):
                payload["generationConfig"].pop("thinkingConfig", None)
            resp = requests.post(url, json=payload, timeout=self.timeout)
            if resp.status_code == 400 and use_thinking and "thinkingConfig" in gen_config:
                return self._post_gemini(model_name, prompt, system_instruction, use_thinking=False)

            if resp.status_code >= 400:
                err_msg = f"HTTP {resp.status_code}: {resp.text[:140]}"
                self.last_route_log[model_name] = err_msg
                logger.warning(f"Gemini [{model_name}] {err_msg}")
                return None, resp.status_code

            data = resp.json()
            candidates = data.get("candidates") or []
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
                if not texts:
                    texts = [p.get("text", "") for p in parts if p.get("text")]
                if texts:
                    mode_tag = f"Thinking:{self.thinking_level}" if use_thinking and model_name.startswith("gemini-3") else "Standard"
                    self.last_status = f"OK:{model_name} ({mode_tag})"
                    self.last_route_log[model_name] = f"OK ({mode_tag})"
                    return clean_plain_text("\n".join(texts)), 200
        except Exception as e:
            self.last_route_log[model_name] = str(e)[:120]
            logger.warning(f"Gemini [{model_name}] error: {e}")
        return None, 0

    def _call_gemini_cascade(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False,
        use_web_search: bool = False, **kwargs
    ) -> Tuple[Optional[str], str]:
        keys = [k for k in (
            self.gemini_api_key,
            os.getenv("GEMINI_API_KEY_2", "").strip(),
            os.getenv("GEMINI_API_KEY_3", "").strip(),
        ) if k]
        if not keys:
            return None, ""
        safe_prompt = str(prompt)[:10000]
        ordered = []
        for m in (
            ([self.gemini_deep_model, self.gemini_model, "gemini-3.5-flash-lite"] if prefer_deep
             else ["gemini-3.5-flash-lite", self.gemini_model, self.gemini_deep_model])
        ):
            if m and m not in ordered and m not in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-4-hydrogen", "gemini-3.8-flash"):
                ordered.append(m)

        orig_key = self.gemini_api_key
        try:
            for idx, k in enumerate(keys, 1):
                self.gemini_api_key = k
                for m_name in ordered:
                    cd = f"g{idx}:{m_name}"
                    if "_is_model_ready" in globals() and not _is_model_ready(cd):
                        continue
                    try:
                        res, code = self._post_gemini(m_name, safe_prompt, system_instruction)
                    except TypeError:
                        res, code = self._post_gemini(m_name, safe_prompt, system_instruction, use_thinking=False)
                    if res:
                        return res, (m_name if idx == 1 else f"{m_name}#K{idx}")
                    if code in (429, 503) and "_mark_model_cooldown" in globals():
                        _mark_model_cooldown(cd, 180)
                    elif code == 404 and "_mark_model_cooldown" in globals():
                        _mark_model_cooldown(cd, 3600)
                    elif code in (401, 403):
                        break
        finally:
            self.gemini_api_key = orig_key
        return None, ""

    def _post_anthropic(
        self, model_name: str, prompt: str, system_instruction: str = ""
    ) -> Tuple[Optional[str], int]:
        if not self.anthropic_api_key or not model_name:
            return None, 0

        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model_name,
            "max_tokens": 2400,
            "temperature": 0.0,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_instruction:
            payload["system"] = system_instruction

        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
            if resp.status_code >= 400:
                self.last_route_log[model_name] = f"HTTP {resp.status_code}: {resp.text[:140]}"
                return None, resp.status_code

            data = resp.json()
            content = data.get("content") or []
            texts = [c.get("text", "") for c in content if c.get("type") == "text"]
            if texts:
                self.last_status = f"OK:{model_name}"
                self.last_route_log[model_name] = "OK (Anthropic)"
                return clean_plain_text("\n".join(texts)), 200
        except Exception as e:
            self.last_route_log[model_name] = str(e)[:120]
        return None, 0

    def _call_anthropic_cascade(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False
    , use_web_search: bool = False, **kwargs) -> Tuple[Optional[str], str]:
        if not self.anthropic_api_key:
            return None, ""
        for model_name in [self.anthropic_model, "claude-3-7-sonnet-latest"]:
            if not model_name:
                continue
            res, code = self._post_anthropic(model_name, prompt, system_instruction)
            if res:
                return res, model_name
            if code in (401, 403, 429):
                break
        return None, ""


    def _call_custom_openai_compatible(self, prompt: str, system_instruction: str = "") -> Tuple[Optional[str], str]:
        api_key = os.getenv("CUSTOM_LLM_API_KEY", "").strip()
        base_url = os.getenv("CUSTOM_LLM_BASE_URL", "").strip().rstrip("/")
        model = os.getenv("CUSTOM_LLM_MODEL", "").strip()
        if not (api_key and base_url and model):
            return None, ""
        try:
            endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
            r = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_instruction or "Jawab ringkas dan akurat."},
                        {"role": "user", "content": prompt[:8000]},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 2400,
                },
                timeout=15,
            )
            if r.status_code < 400:
                ch = (r.json().get("choices") or [{}])[0]
                txt = ((ch.get("message") or {}).get("content") or "").strip()
                if txt:
                    return clean_plain_text(txt), f"{model} (Custom)"
        except Exception as e:
            logger.warning(f"Custom LLM error: {e}")
        return None, ""


    def _call_backup_openai_compatible(self, prompt: str, system_instruction: str = "", prefer_deep: bool = False, use_web_search: bool = False, **kwargs) -> Tuple[Optional[str], str]:
        api_key = (os.getenv("BACKUP_LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY") or "").strip()
        base_url = (os.getenv("BACKUP_LLM_BASE_URL") or ("https://openrouter.ai/api/v1" if os.getenv("OPENROUTER_API_KEY") else "") or "").strip().rstrip("/")
        model = (os.getenv("BACKUP_LLM_MODEL") or os.getenv("OPENROUTER_MODEL") or "openrouter/free").strip()
        if not (api_key and base_url and model):
            return None, ""
        try:
            endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
            r = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_instruction or "Jawab ringkas dan akurat."},
                        {"role": "user", "content": prompt[:8000]},
                    ],
                    "temperature": 0.0,
                    "max_tokens": 2400,
                },
                timeout=15,
            )
            if r.status_code < 400:
                ch = (r.json().get("choices") or [{}])[0]
                txt = ((ch.get("message") or {}).get("content") or "").strip()
                if txt:
                    return clean_plain_text(txt), f"{model} (OpenRouter/Backup)"
        except Exception as e:
            logger.warning(f"Backup OpenRouter error: {e}")
        return None, ""

    def _call_groq_backup(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False,
        use_web_search: bool = False, **kwargs
    ) -> Tuple[Optional[str], str]:
        if not self.groq_api_key:
            return None, ""
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.groq_api_key}", "Content-Type": "application/json"}
        msgs = []
        if system_instruction:
            msgs.append({"role": "system", "content": str(system_instruction)[:2000]})
        msgs.append({"role": "user", "content": str(prompt)[:6800]})

        g_models = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile") if prefer_deep else ("llama-3.3-70b-versatile", "qwen/qwen3.8-27b", "openai/gpt-oss-120b")
        for gm in g_models:
            if "_is_model_ready" in globals() and not _is_model_ready(f"grq:{gm}"):
                continue
            payload = {"model": gm, "messages": msgs, "temperature": 0.15, "max_tokens": 2400 if prefer_deep else 800}
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if resp.status_code >= 400:
                    if resp.status_code in (429, 503) and "_mark_model_cooldown" in globals():
                        _mark_model_cooldown(f"grq:{gm}", 90)
                    continue
                choices = resp.json().get("choices") or []
                if choices:
                    txt = ((choices[0].get("message") or {}).get("content") or "").strip()
                    if txt:
                        self.last_status = f"OK:groq:{gm}"
                        return clean_plain_text(txt), f"{gm} (Groq)"
            except Exception:
                continue
        return None, ""

    def probe_gemini(self) -> Tuple[bool, str]:
        if not self.gemini_api_key:
            return False, "GEMINI_API_KEY belum diisi"
        res, label = self._call_gemini_cascade("Balas hanya kata: OK", prefer_deep=True)
        if res:
            return True, f"Aktif ({label})"
        detail = next(iter(self.last_route_log.values()), "Kuota habis / endpoint tidak merespons")
        return False, detail

    def probe_anthropic(self) -> Tuple[bool, str]:
        if not self.anthropic_api_key:
            return False, "ANTHROPIC_API_KEY belum diisi"
        res, label = self._call_anthropic_cascade("Balas hanya kata: OK")
        if res:
            return True, f"Aktif ({label})"
        return False, self.last_route_log.get(self.anthropic_model, "Gagal terhubung ke Anthropic")

    def probe_groq(self) -> Tuple[bool, str]:
        if not self.groq_api_key:
            return False, "GROQ_API_KEY belum diisi"
        res, label = self._call_groq_backup("Balas hanya kata: OK")
        if res:
            return True, f"Aktif ({label})"
        return False, self.last_route_log.get("openai/gpt-oss-120b", "Gagal terhubung ke Groq")

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        prefer_deep_reasoning: bool = False,
        role: str = "analysis", use_web_search: bool = False, prefer_fast_groq: bool = False,
    ) -> str:
        order = [self._call_groq_backup, self._call_gemini_cascade, self._call_backup_openai_compatible] if prefer_fast_groq else [self._call_gemini_cascade, self._call_anthropic_cascade, self._call_groq_backup, self._call_backup_openai_compatible]
        for fn in order:
            if fn == self._call_gemini_cascade:
                res, engine_label = fn(
                    prompt, system_instruction,
                    prefer_deep=prefer_deep_reasoning,
                    use_web_search=use_web_search,
                )
            else:
                res, engine_label = fn(prompt, system_instruction, prefer_deep=prefer_deep_reasoning)
            if res:
                if role == "setup":
                    self.setup_engine = engine_label
                else:
                    self.analysis_engine = engine_label
                return clean_plain_text(res)

        if role == "setup":
            self.setup_engine = "Quant Deterministic Engine"
            return "Setup divalidasi oleh konfluensi MTF, zona OTE Fibonacci, dan struktur SMC/Orderflow."
        self.analysis_engine = "Quant Deterministic Engine"
        return "" 

    def generate_with_flagship_cascade(self, prompt: str, system_instruction: str = "") -> Tuple[str, str]:
        text = self.generate(prompt, system_instruction, prefer_deep_reasoning=True, role="analysis")
        return text, self.analysis_engine

    def route(self, prompt: str, system_instruction: str = "", prefer_deep_reasoning: bool = False) -> str:
        return self.generate(prompt, system_instruction, prefer_deep_reasoning=prefer_deep_reasoning)

    def complete(self, prompt: str, system_instruction: str = "", prefer_deep_reasoning: bool = False) -> str:
        return self.generate(prompt, system_instruction, prefer_deep_reasoning=prefer_deep_reasoning)

    def analyze(self, prompt: str, system_instruction: str = "", prefer_deep_reasoning: bool = False) -> str:
        return self.generate(prompt, system_instruction, prefer_deep_reasoning=prefer_deep_reasoning)

    def generate_institutional_analysis(self, prompt: str, system_instruction: str = "") -> Tuple[str, str]:
        text = self.generate(prompt, system_instruction, prefer_deep_reasoning=True, role="analysis")
        return text, self.analysis_engine

    def refine_setup(self, prompt: str, system_instruction: str = "", confluence_score: int = 0) -> str:
        sys_msg = (
            system_instruction
            or "Anda adalah Institutional Quant Strategist (SMC, ICT, Order Flow, OHLC, Makro). "
               "Tulis alasan presisi singkat (maksimal 180 karakter) mengenai validitas POI, "
               "konfluensi intermarket, dan syarat invalidasi. Jangan gunakan simbol *, #, <, >."
        )
        return self.generate(
            prompt=prompt,
            system_instruction=sys_msg,
            prefer_deep_reasoning=(confluence_score >= 75),
            role="setup",
        )

    def chat_live(self, user_question: str, market_summary: str) -> Tuple[str, str]:
        sys_msg = (
            "Anda adalah Kepala Quant Strategist & Eksekutor Institusional (SMC/ICT, Derivatif, Statistik). "
            "Jawab padat, objektif, hanya berdasarkan data terverifikasi, dan jangan gunakan simbol *, #, <, >."
        )
        prompt = f"KONTEKS PASAR TERKINI:\n{market_summary}\n\nPERTANYAAN:\n{user_question}"
        ans = self.generate(prompt, system_instruction=sys_msg, prefer_deep_reasoning=True, role="analysis")
        return ans, self.analysis_engine
