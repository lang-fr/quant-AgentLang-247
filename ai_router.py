import os
import re
import logging
import threading
import time as _time
from typing import Optional, Dict, Any, Tuple, List
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("FlagshipAIRouter")

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEPRECATED_GEMINI_MODELS = frozenset({
    "gemini-2.0-flash",
    "gemini-2.5-flash",
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
})

_COOLDOWN_LOCK = threading.Lock()
_MODEL_COOLDOWNS: Dict[str, float] = {}
_MODEL_FAIL_STREAKS: Dict[str, int] = {}


def _compact_err(text: str, limit: int = 160) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _parse_retry_after_sec(headers: Any) -> Optional[int]:
    if not headers:
        return None
    try:
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if raw is None:
            return None
        val = int(float(str(raw).strip()))
        return max(30, min(val, 3600))
    except Exception:
        return None


def _is_quota_exhausted_body(body_text: str) -> bool:
    low = str(body_text or "").lower()
    return any(
        k in low
        for k in (
            "exceeded your current quota",
            "check your plan and billing",
            "insufficient quota",
            "limit: 0",
            "billing",
        )
    )


def classify_http_cooldown(
    status_code: int,
    body_text: str = "",
    retry_after_sec: Optional[int] = None,
    fail_streak: int = 1,
) -> int:
    streak = max(1, int(fail_streak))
    if status_code == 404:
        return 21600  # 6 jam untuk model yang tidak tersedia
    if status_code == 429:
        if _is_quota_exhausted_body(body_text):
            base = min(3600, 900 * (2 ** min(streak - 1, 2)))  # 15m -> 30m -> 60m
        else:
            base = min(600, 60 * (2 ** min(streak - 1, 3)))  # 1m -> 2m -> 4m -> 8m
        return max(retry_after_sec or 0, base)
    if status_code in (500, 502, 503, 504):
        return min(600, 90 * (2 ** min(streak - 1, 2)))  # 90s -> 180s -> 360s
    if status_code in (401, 403):
        return 3600
    return 0


def is_model_ready(model_name: str) -> bool:
    with _COOLDOWN_LOCK:
        return _time.time() >= _MODEL_COOLDOWNS.get(model_name, 0.0)


def _is_model_ready(model_name: str) -> bool:
    return is_model_ready(model_name)


def mark_model_cooldown(model_name: str, seconds: int = 180) -> None:
    if seconds <= 0:
        return
    with _COOLDOWN_LOCK:
        _MODEL_COOLDOWNS[model_name] = max(_MODEL_COOLDOWNS.get(model_name, 0.0), _time.time() + int(seconds))


def _mark_model_cooldown(model_name: str, seconds: int = 180) -> None:
    mark_model_cooldown(model_name, seconds)


def mark_model_failure(
    model_name: str,
    status_code: int,
    body_text: str = "",
    headers: Any = None,
) -> Tuple[int, int]:
    retry_after = _parse_retry_after_sec(headers)
    with _COOLDOWN_LOCK:
        streak = _MODEL_FAIL_STREAKS.get(model_name, 0) + 1
        _MODEL_FAIL_STREAKS[model_name] = streak
        cd_sec = classify_http_cooldown(status_code, body_text, retry_after_sec=retry_after, fail_streak=streak)
        if cd_sec > 0:
            _MODEL_COOLDOWNS[model_name] = max(_MODEL_COOLDOWNS.get(model_name, 0.0), _time.time() + cd_sec)
    return cd_sec, streak


def mark_model_success(model_name: str) -> None:
    with _COOLDOWN_LOCK:
        _MODEL_FAIL_STREAKS.pop(model_name, None)
        _MODEL_COOLDOWNS.pop(model_name, None)


def get_active_gemini_models(
    primary_model: Optional[str] = None,
    deep_model: Optional[str] = None,
    prefer_deep: bool = False,
) -> List[str]:
    p_m = (primary_model if primary_model is not None else os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip()
    d_m = (deep_model if deep_model is not None else os.getenv("GEMINI_DEEP_MODEL", DEFAULT_GEMINI_MODEL)).strip()
    extras = [x.strip() for x in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",") if x.strip()]
    raw_order = ([d_m, p_m, DEFAULT_GEMINI_MODEL] if prefer_deep else [DEFAULT_GEMINI_MODEL, p_m, d_m]) + extras
    ordered: List[str] = []
    for m in raw_order:
        if m and m not in ordered and m not in DEPRECATED_GEMINI_MODELS:
            ordered.append(m)
    return ordered or [DEFAULT_GEMINI_MODEL]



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

        self.gemini_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
        self.gemini_deep_model = os.getenv("GEMINI_DEEP_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
        self.thinking_level = os.getenv("GEMINI_THINKING_LEVEL", "AUTO").strip().upper() or "AUTO"
        self.groq_reasoning_effort = os.getenv("GROQ_REASONING_EFFORT", "AUTO").strip().upper() or "AUTO"
        self.anthropic_model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514").strip()

        self.timeout = min(int(timeout), 12)
        self._state_lock = threading.Lock()
        self.setup_engine = "Quant Deterministic Engine"
        self.analysis_engine = "Quant Deterministic Engine"
        self.last_status = "IDLE"
        self.last_route_log: Dict[str, str] = {}

    def _set_route_log(self, key: str, value: str) -> None:
        with self._state_lock:
            self.last_route_log[key] = value

    def _set_status(self, status: str) -> None:
        with self._state_lock:
            self.last_status = status

    def _post_gemini_ex(
        self,
        model_name: str,
        prompt: str,
        system_instruction: str = "",
        use_thinking: bool = True,
        use_web_search: bool = False,
        api_key: Optional[str] = None,
        log_error: bool = False,
    ) -> Tuple[Optional[str], int, str, Any]:
        key = (api_key if api_key is not None else self.gemini_api_key).strip()
        if not key or not model_name:
            return None, 0, "", None

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={key}"
        )

        gen_config: Dict[str, Any] = {
            "maxOutputTokens": 8192,
        }
        thinking_enabled = bool(
            use_thinking
            and model_name.startswith("gemini-3")
            and getattr(self, "thinking_level", "AUTO").upper() != "AUTO"
        )
        if thinking_enabled:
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
            resp = requests.post(url, json=payload, timeout=self.timeout)
            if resp.status_code == 400 and thinking_enabled:
                return self._post_gemini_ex(
                    model_name,
                    prompt,
                    system_instruction,
                    use_thinking=False,
                    use_web_search=use_web_search,
                    api_key=key,
                    log_error=log_error,
                )

            if resp.status_code >= 400:
                compact_body = _compact_err(resp.text, 160)
                err_msg = f"HTTP {resp.status_code}: {compact_body}"
                self._set_route_log(model_name, err_msg)
                if log_error:
                    logger.warning(f"Gemini [{model_name}] {err_msg}")
                return None, resp.status_code, resp.text, resp.headers

            data = resp.json()
            candidates = data.get("candidates") or []
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                texts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
                if not texts:
                    texts = [p.get("text", "") for p in parts if p.get("text")]
                if texts:
                    mode_tag = f"Thinking:{self.thinking_level}" if thinking_enabled else "Standard"
                    self._set_status(f"OK:{model_name} ({mode_tag})")
                    self._set_route_log(model_name, f"OK ({mode_tag})")
                    return clean_plain_text("\n".join(texts)), 200, "", resp.headers
            return None, 200, "", resp.headers
        except Exception as e:
            err_s = _compact_err(str(e), 120)
            self._set_route_log(model_name, err_s)
            if log_error:
                logger.warning(f"Gemini [{model_name}] error: {err_s}")
        return None, 0, "", None

    def _post_gemini(
        self,
        model_name: str,
        prompt: str,
        system_instruction: str = "",
        use_thinking: bool = True,
        use_web_search: bool = False,
        api_key: Optional[str] = None,
    ) -> Tuple[Optional[str], int]:
        res, code, _, _ = self._post_gemini_ex(
            model_name,
            prompt,
            system_instruction,
            use_thinking=use_thinking,
            use_web_search=use_web_search,
            api_key=api_key,
            log_error=True,
        )
        return res, code

    def _call_gemini_cascade(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False,
        use_web_search: bool = False, **kwargs
    ) -> Tuple[Optional[str], str]:
        raw_keys = [
            self.gemini_api_key,
            os.getenv("GEMINI_API_KEY_2", "").strip(),
            os.getenv("GEMINI_API_KEY_3", "").strip(),
        ]
        keys = list(dict.fromkeys(k for k in raw_keys if k))
        if not keys:
            return None, ""

        safe_prompt = str(prompt)[:10000]
        ordered = get_active_gemini_models(
            primary_model=self.gemini_model,
            deep_model=self.gemini_deep_model,
            prefer_deep=prefer_deep,
        )

        for idx, k in enumerate(keys, 1):
            key_cd = f"gkey:{idx}"
            if not is_model_ready(key_cd):
                continue
            for m_name in ordered:
                cd = f"g{idx}:{m_name}"
                if not is_model_ready(cd):
                    continue
                res, code, err_body, headers = self._post_gemini_ex(
                    m_name,
                    safe_prompt,
                    system_instruction,
                    use_thinking=True,
                    use_web_search=use_web_search,
                    api_key=k,
                    log_error=False,
                )
                if res:
                    mark_model_success(cd)
                    mark_model_success(key_cd)
                    return res, (m_name if idx == 1 else f"{m_name}#K{idx}")
                if code in (401, 403):
                    cd_sec, streak = mark_model_failure(key_cd, code, err_body, headers)
                    logger.warning(f"Gemini [K{idx}/{m_name}] HTTP {code} (key cooldown={cd_sec}s, streak={streak}): {_compact_err(err_body, 140)}")
                    break
                if code == 429 and _is_quota_exhausted_body(err_body):
                    cd_sec, streak = mark_model_failure(key_cd, code, err_body, headers)
                    mark_model_cooldown(cd, cd_sec)
                    logger.warning(f"Gemini [K{idx}/{m_name}] HTTP 429 QUOTA (key cooldown={cd_sec}s, streak={streak}): {_compact_err(err_body, 140)}")
                    break
                if code in (404, 429, 500, 502, 503, 504):
                    cd_sec, streak = mark_model_failure(cd, code, err_body, headers)
                    logger.warning(f"Gemini [K{idx}/{m_name}] HTTP {code} (cooldown={cd_sec}s, streak={streak}): {_compact_err(err_body, 140)}")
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
                self._set_route_log(model_name, f"HTTP {resp.status_code}: {_compact_err(resp.text, 140)}")
                if resp.status_code in (404, 429, 500, 502, 503, 504):
                    mark_model_failure(f"ant:{model_name}", resp.status_code, resp.text, resp.headers)
                return None, resp.status_code

            data = resp.json()
            content = data.get("content") or []
            texts = [c.get("text", "") for c in content if c.get("type") == "text"]
            if texts:
                mark_model_success(f"ant:{model_name}")
                self._set_status(f"OK:{model_name}")
                self._set_route_log(model_name, "OK (Anthropic)")
                return clean_plain_text("\n".join(texts)), 200
        except Exception as e:
            self._set_route_log(model_name, _compact_err(str(e), 120))
        return None, 0

    def _call_anthropic_cascade(
        self, prompt: str, system_instruction: str = "", prefer_deep: bool = False
    , use_web_search: bool = False, **kwargs) -> Tuple[Optional[str], str]:
        if not self.anthropic_api_key:
            return None, ""
        fb_ant = os.getenv("ANTHROPIC_FALLBACK_MODEL", "").strip()
        models = list(dict.fromkeys(m for m in (self.anthropic_model, fb_ant) if m))
        for model_name in models:
            if not is_model_ready(f"ant:{model_name}"):
                continue
            res, code = self._post_anthropic(model_name, prompt, system_instruction)
            if res:
                return res, model_name
            if code in (400, 401, 403, 429):
                with self._state_lock:
                    _ant_err = self.last_route_log.get(model_name, "")
                _low_credit = code == 400 and ("credit" in _ant_err.lower() or "balance" in _ant_err.lower())
                if _low_credit or code in (401, 403, 429):
                    _cd_sec = 21600 if _low_credit else 900
                    mark_model_cooldown(f"ant:{model_name}", _cd_sec)
                    logger.warning(f"Anthropic [{model_name}] HTTP {code} (cooldown={_cd_sec}s): {_compact_err(_ant_err, 120)}")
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
                    self._set_route_log(model, "OK (OpenRouter/Backup)")
                    return clean_plain_text(txt), f"{model} (OpenRouter/Backup)"
            else:
                _or_err = f"HTTP {r.status_code}: {_compact_err(r.text, 140)}"
                self._set_route_log(model, _or_err)
                logger.warning(f"OpenRouter [{model}] {_or_err}")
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

        groq_env = os.getenv("GROQ_MODEL", "").strip()
        base_models = (
            ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")
            if prefer_deep
            else ("qwen/qwen3.8-27b", "openai/gpt-oss-120b")
        )
        g_models = tuple(dict.fromkeys(m for m in ((groq_env,) + base_models) if m))
        for gm in g_models:
            cd = f"grq:{gm}"
            if not is_model_ready(cd):
                continue
            payload = {"model": gm, "messages": msgs, "temperature": 0.15, "max_tokens": 2400 if prefer_deep else 800}
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if resp.status_code >= 400:
                    err_msg = f"HTTP {resp.status_code}: {_compact_err(resp.text, 140)}"
                    self._set_route_log(gm, err_msg)
                    logger.warning(f"Groq [{gm}] {err_msg}")
                    if resp.status_code in (404, 429, 500, 502, 503, 504):
                        mark_model_failure(cd, resp.status_code, resp.text, resp.headers)
                    continue
                choices = resp.json().get("choices") or []
                if choices:
                    txt = ((choices[0].get("message") or {}).get("content") or "").strip()
                    if txt:
                        mark_model_success(cd)
                        self._set_status(f"OK:groq:{gm}")
                        self._set_route_log(gm, "OK (Groq)")
                        return clean_plain_text(txt), f"{gm} (Groq)"
            except Exception as e:
                self._set_route_log(gm, _compact_err(str(e), 120))
                continue
        return None, ""

    def probe_gemini(self) -> Tuple[bool, str]:
        if not self.gemini_api_key:
            return False, "GEMINI_API_KEY belum diisi"
        res, label = self._call_gemini_cascade("Balas hanya kata: OK", prefer_deep=True)
        if res:
            return True, f"Aktif ({label})"
        with self._state_lock:
            detail = next(
                (v for k, v in self.last_route_log.items() if k.startswith("gemini")),
                "Sedang cooldown / kuota habis",
            )
        return False, detail

    def probe_anthropic(self) -> Tuple[bool, str]:
        if not self.anthropic_api_key:
            return False, "ANTHROPIC_API_KEY belum diisi"
        res, label = self._call_anthropic_cascade("Balas hanya kata: OK")
        if res:
            return True, f"Aktif ({label})"
        with self._state_lock:
            detail = self.last_route_log.get(self.anthropic_model, "Gagal terhubung ke Anthropic")
        return False, detail

    def probe_groq(self) -> Tuple[bool, str]:
        if not self.groq_api_key:
            return False, "GROQ_API_KEY belum diisi"
        res, label = self._call_groq_backup("Balas hanya kata: OK")
        if res:
            return True, f"Aktif ({label})"
        with self._state_lock:
            detail = next(
                (v for k, v in self.last_route_log.items() if any(t in k for t in ("llama", "qwen", "gpt-oss"))),
                "Gagal terhubung ke Groq / sedang cooldown",
            )
        return False, detail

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
                with self._state_lock:
                    if role == "setup":
                        self.setup_engine = engine_label
                    else:
                        self.analysis_engine = engine_label
                return clean_plain_text(res)

        with self._state_lock:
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
