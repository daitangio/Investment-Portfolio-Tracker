"""
Shared LLM call infrastructure for the multi-agent pipeline.

Provides:
  • Pydantic output models for each specialist agent
  • Parameterised low-level LLM runners (Gemini, OpenAI, Claude, Ollama, Mistral) with model override
  • call_cheap_llm()     — auto-selects cheapest available provider
  • call_synthesis_llm() — uses user-chosen provider with best model
"""
from __future__ import annotations

import json
import logging
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

Provider = Literal["claude", "openai", "gemini", "ollama", "lmstudio", "mistral"]


# ─── Pydantic output models ───────────────────────────────────────────────────

class TechAgentOutput(BaseModel):
    """Output of the Technical Analysis specialist agent."""
    model_config = ConfigDict(extra="allow")
    trend: str = "UNKNOWN"
    momentum_signal: str = ""
    support_levels: list[float] = []
    resistance_levels: list[float] = []
    patterns: str = "None detected"
    entry_zone: str = ""
    stop_zone: float | None = None
    tech_score: int = 50


class NewsAgentOutput(BaseModel):
    """Output of the News & Sentiment specialist agent."""
    model_config = ConfigDict(extra="allow")
    overall_sentiment: str = "NEUTRAL"   # BULLISH | BEARISH | MIXED | NEUTRAL
    catalysts: list[str] = []
    risks: list[str] = []
    news_score: int = 50                 # 0-100, 50=neutral
    macro_regime: str = ""


class FundAgentOutput(BaseModel):
    """Output of the Fundamental Analysis specialist agent."""
    model_config = ConfigDict(extra="allow")
    fair_value_estimate: str = "N/A"
    valuation_label: str = "UNKNOWN"     # UNDERVALUED | FAIR_VALUE | OVERVALUED | SPECULATIVE
    growth_outlook: str = ""
    competitive_position: str = ""
    key_risks: list[str] = []
    fund_score: int = 50                 # 0-100


# ─── JSON extraction ──────────────────────────────────────────────────────────

def extract_json(text: str) -> dict | None:
    """Extract the first valid JSON object from LLM text output."""
    cleaned = re.sub(r"```json?|```", "", text).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None


# ─── Error formatters ─────────────────────────────────────────────────────────

def _anthropic_error(resp: httpx.Response) -> str:
    try:
        msg = resp.json().get("error", {}).get("message", "")
        if "credit balance is too low" in msg:
            return "Anthropic API credits depleted — please top up at console.anthropic.com/settings/billing"
        if msg:
            return f"Anthropic API error: {msg[:300]}"
    except Exception:
        pass
    return f"Anthropic API returned {resp.status_code}"


def _gemini_error(resp: httpx.Response) -> str:
    try:
        msg = resp.json().get("error", {}).get("message", "")
        if resp.status_code == 429:
            return "Gemini rate limit or free-tier quota exceeded — please wait or enable billing at ai.google.dev"
        if resp.status_code == 503:
            return "Gemini temporarily unavailable — please retry"
        if msg:
            return f"Gemini API error: {msg[:200]}"
    except Exception:
        pass
    return f"Gemini API returned {resp.status_code}"


def _openai_error(resp: httpx.Response) -> str:
    if resp.status_code == 401:
        return "OpenAI API key invalid — check OPENAI_API_KEY in .env"
    if resp.status_code == 429:
        return "OpenAI rate limit or quota exceeded — please retry or check your plan at platform.openai.com"
    return f"OpenAI API returned {resp.status_code}"


def _mistral_error(resp: httpx.Response) -> str:
    try:
        msg = resp.json().get("message", "") or resp.json().get("error", {}).get("message", "")
        if resp.status_code == 401:
            return "Mistral API key invalid or missing — get one at console.mistral.ai"
        if resp.status_code == 429:
            return "Mistral rate limit exceeded — please retry or upgrade your plan at console.mistral.ai"
        if resp.status_code >= 500:
            return "Mistral service temporarily unavailable — please retry"
        if msg:
            return f"Mistral API error: {msg[:300]}"
    except Exception:
        pass
    return f"Mistral API returned {resp.status_code}"


def _mistral_content_text(content) -> str:
    """Extract text from Mistral's message content.

    Newer Mistral models (with reasoning) return content as a list of blocks
    like [{'type': 'thinking', 'thinking': [{'type': 'text', 'text': '...'}]},
    {'type': 'text', 'text': '...'}]. Older models return a plain string.

    If the response has no text block at all (reasoning consumed the whole
    token budget, so no final answer block was emitted), fall back to the
    thinking blocks' text instead of returning an empty string.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = [
            b.get("text", "") for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        ]
        if texts:
            return " ".join(texts)
        parts = []
        for b in content:
            if isinstance(b, dict) and b.get("type") == "thinking":
                inner = b.get("thinking", [])
                if isinstance(inner, list):
                    parts.extend(
                        p.get("text", "") for p in inner
                        if isinstance(p, dict) and p.get("type") == "text"
                    )
                elif isinstance(inner, str):
                    parts.append(inner)
        return " ".join(parts)
    return str(content) if content is not None else ""


# ─── Parameterised LLM runners ────────────────────────────────────────────────

async def _run_gemini_model(
    system: str,
    user_msg: str,
    model: str,
    api_key: str,
    max_tokens: int,
) -> dict | None:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    base_payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"parts": [{"text": user_msg}]}],
        "generationConfig": {"maxOutputTokens": max_tokens},
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        # Try with JSON mode first (not all Gemma models support responseMimeType)
        payload = {**base_payload, "generationConfig": {**base_payload["generationConfig"], "responseMimeType": "application/json"}}
        resp = await client.post(url, params={"key": api_key}, json=payload)
        if resp.status_code == 400:
            err = resp.json().get("error", {}).get("message", "")
            if "responseMimeType" in err or "not supported" in err.lower():
                logger.debug("JSON mode unsupported for %s — retrying without responseMimeType", model)
                resp = await client.post(url, params={"key": api_key}, json=base_payload)
        if not resp.is_success:
            raise RuntimeError(_gemini_error(resp))
        data = resp.json()

    candidates = data.get("candidates", [])
    if not candidates:
        return None
    text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
    return extract_json(text)


async def _run_openai_model(
    system: str,
    user_msg: str,
    model: str,
    api_key: str,
    max_tokens: int,
) -> dict | None:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    return extract_json(data["choices"][0]["message"]["content"])


# ─── Mistral AI (La Plateforme — OpenAI-compatible) ──────────────────────────

def _mistral_warn_if_truncated(data: dict, caller: str) -> None:
    """Log a warning when the completion was cut off by the shared max_tokens budget.

    reasoning tokens count against max_tokens, so a reasoning-heavy response can
    end with finish_reason "length" and a truncated answer.
    """
    try:
        finish_reason = data["choices"][0].get("finish_reason")
    except (KeyError, IndexError, AttributeError):
        return
    if finish_reason == "length":
        logger.warning(
            "[Mistral] %s response TRUNCATED (finish_reason=length) — max_tokens budget exhausted, "
            "reasoning tokens may have consumed it. usage=%s",
            caller, data.get("usage", {}),
        )


async def _mistral_post(client: httpx.AsyncClient, api_key: str, payload: dict) -> httpx.Response:
    """POST a chat-completions payload to Mistral.

    Payloads carry "thinking": {"type": "disabled"} (magistral) and
    "reasoning_effort": "none" (mistral-large-4 family, what mistral-large-latest
    resolves to) so reasoning models spend the token budget on the answer, not
    on reasoning. Models reject unsupported parameters with HTTP 400/422, so
    retry (at most twice, once per reasoning-control field) dropping or
    downgrading only the field named in the error body:
    - "thinking" extra_forbidden → drop it.
    - "reasoning_effort" rejected with "not supported" (live model supports only
      high/low/medium — "none" is not accepted) → downgrade once to "low";
      if rejected again → drop it.
    If both are rejected the call proceeds with reasoning on, relying on the
    larger max_tokens budget, the finish_reason truncation warning, and the
    thinking-text fallback.
    """
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    url = "https://api.mistral.ai/v1/chat/completions"
    resp = await client.post(url, headers=headers, json=payload)
    downgraded = False
    for _ in range(2):
        if resp.status_code not in (400, 422):
            break
        body = resp.text
        retry_payload = dict(payload)
        changed = False
        if "thinking" in body:
            retry_payload.pop("thinking", None)
            changed = True
        if "reasoning_effort" in body:
            if not downgraded and "low" in body:
                retry_payload["reasoning_effort"] = "low"
                downgraded = True
            else:
                retry_payload.pop("reasoning_effort", None)
            changed = True
        if not changed:
            break
        logger.debug("[Mistral] status=%d rejected reasoning params — retrying with payload keys %s",
                     resp.status_code, sorted(retry_payload))
        payload = retry_payload
        resp = await client.post(url, headers=headers, json=retry_payload)
    return resp


async def _run_mistral_model(
    system: str,
    user_msg: str,
    model: str,
    api_key: str,
    max_tokens: int,
) -> dict | None:
    """Structured JSON extraction via Mistral's OpenAI-compatible chat completions endpoint."""
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "thinking": {"type": "disabled"},
        "reasoning_effort": "none",
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
    }
    if _debug():
        logger.info("[Mistral] model REQUEST payload=%s", json.dumps(payload, default=str)[:4000])
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await _mistral_post(client, api_key, payload)
        if not resp.is_success:
            logger.error("[Mistral] model FAILED: status=%d body=%s", resp.status_code, resp.text[:500])
            raise RuntimeError(_mistral_error(resp))
        data = resp.json()
    _mistral_warn_if_truncated(data, "model")
    raw_content = data["choices"][0]["message"]["content"]
    text = _mistral_content_text(raw_content)
    if _debug():
        logger.info(
            "[Mistral] model RESPONSE: content_type=%s raw=%s extracted_len=%d extracted=%s usage=%s",
            type(raw_content).__name__,
            repr(raw_content)[:2000],
            len(text),
            text[:500],
            data.get("usage", {}),
        )
    result = extract_json(text)
    if result is None:
        logger.warning("[Mistral] model returned unparseable JSON! extracted_text=%s", text[:500])
    return result


async def _run_claude_model(
    system: str,
    user_msg: str,
    model: str,
    api_key: str,
    max_tokens: int,
    use_web_search: bool = False,
) -> dict | None:
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user_msg}],
    }
    if use_web_search:
        headers["anthropic-beta"] = "web-search-2025-03-05"
        payload["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages", headers=headers, json=payload
        )
        if resp.status_code == 400:
            try:
                err_msg = resp.json().get("error", {}).get("message", "")
                if "credit" in err_msg.lower():
                    raise ValueError(_anthropic_error(resp))
            except ValueError:
                raise
            except Exception:
                pass
            # Web search beta unavailable — retry without it
            if use_web_search:
                logger.warning("Web search beta unavailable, retrying without tool")
                headers.pop("anthropic-beta", None)
                payload.pop("tools", None)
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages", headers=headers, json=payload
                )
        if not resp.is_success:
            raise RuntimeError(_anthropic_error(resp))
        data = resp.json()

    text = next(
        (b["text"] for b in data.get("content", []) if b.get("type") == "text"), ""
    )
    return extract_json(text)


# ─── Ollama (local) runner ────────────────────────────────────────────────────

async def _resolve_ollama_model(host: str, preferred: str, fallback: str) -> str:
    """Return the first available model from Ollama's model list."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{host}/api/tags")
            if resp.is_success:
                names = {m["name"] for m in resp.json().get("models", [])}
                if preferred in names:
                    return preferred
                if fallback in names:
                    logger.info("Ollama model %r not found, using fallback %r", preferred, fallback)
                    return fallback
                if names:
                    chosen = next(iter(names))
                    logger.info("Ollama preferred/fallback not found, using %r", chosen)
                    return chosen
    except Exception as exc:
        logger.debug("Ollama model resolution failed: %s", exc)
    return preferred  # Best guess — let the call fail naturally


async def _run_ollama_model(
    system: str,
    user_msg: str,
    model: str,
    host: str,
    max_tokens: int,
) -> dict | None:
    """
    Call a locally running Ollama model via its OpenAI-compatible chat endpoint.
    Runs fully on-device — no data leaves the machine.
    """
    payload = {
        "model": model,
        "stream": False,
        "options": {"num_predict": max_tokens},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user_msg},
        ],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            resp = await client.post(f"{host}/api/chat", json=payload)
        except httpx.ConnectError:
            raise RuntimeError("Ollama is not running — start it with: ollama serve")
        if not resp.is_success:
            raise RuntimeError(f"Ollama returned {resp.status_code}: {resp.text[:200]}")
        data = resp.json()

    text = data.get("message", {}).get("content", "")
    return extract_json(text)


# ─── LM Studio (local OpenAI-compatible server) ──────────────────────────────

async def _resolve_lmstudio_model(host: str, preferred: str) -> str:
    """Return the first model loaded in LM Studio, or preferred if specified."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{host}/v1/models")
            if resp.is_success:
                models = resp.json().get("data", [])
                if models:
                    ids = [m["id"] for m in models]
                    if preferred and preferred in ids:
                        return preferred
                    return ids[0]
    except Exception as exc:
        logger.debug("LM Studio model resolution failed: %s", exc)
    return preferred or "local-model"


async def _run_lmstudio_model(
    system: str,
    user_msg: str,
    model: str,
    host: str,
    max_tokens: int,
) -> dict | None:
    """
    Call a locally running LM Studio model via its OpenAI-compatible API.
    No API key required. Runs fully on-device.
    """
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user_msg},
        ],
    }
    async with httpx.AsyncClient(timeout=180.0) as client:
        try:
            resp = await client.post(f"{host}/v1/chat/completions", json=payload)
        except httpx.ConnectError:
            raise RuntimeError("LM Studio server not running — enable it in LM Studio → Local Server tab")
        if not resp.is_success:
            raise RuntimeError(f"LM Studio returned {resp.status_code}: {resp.text[:200]}")
        data = resp.json()

    text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    return extract_json(text)


async def _run_lmstudio_chat(
    messages: list[dict],
    system: str,
    host: str,
    model: str,
    max_tokens: int,
) -> str:
    """Multi-turn chat via LM Studio OpenAI-compatible endpoint."""
    msgs = [{"role": "system", "content": system}] + messages
    payload = {"model": model, "max_tokens": max_tokens, "messages": msgs}
    async with httpx.AsyncClient(timeout=180.0) as client:
        try:
            resp = await client.post(f"{host}/v1/chat/completions", json=payload)
        except httpx.ConnectError:
            raise RuntimeError("LM Studio server not running — enable it in LM Studio → Local Server tab")
        if not resp.is_success:
            raise RuntimeError(f"LM Studio returned {resp.status_code}: {resp.text[:200]}")
    return resp.json()["choices"][0]["message"]["content"]


# ─── Multi-turn chat callers (for advisor & conversational use) ───────────────

async def _run_openai_chat(
    messages: list[dict],
    system: str,
    model: str,
    api_key: str,
    max_tokens: int,
    base_url: str = "https://api.openai.com/v1",
) -> str:
    """Multi-turn chat via OpenAI-compatible endpoint."""
    msgs = [{"role": "system", "content": system}] + messages
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "max_tokens": max_tokens, "messages": msgs},
        )
        if not resp.is_success:
            raise RuntimeError(_openai_error(resp))
    return resp.json()["choices"][0]["message"]["content"]


async def _run_mistral_chat(
    messages: list[dict],
    system: str,
    model: str,
    api_key: str,
    max_tokens: int,
) -> str:
    """Multi-turn chat via Mistral's OpenAI-compatible chat completions endpoint."""
    msgs = [{"role": "system", "content": system}] + messages
    payload = {"model": model, "max_tokens": max_tokens, "thinking": {"type": "disabled"}, "reasoning_effort": "none", "messages": msgs}
    if _debug():
        logger.info("[Mistral] chat REQUEST: model=%s max_tokens=%d payload=%s",
                    model, max_tokens, json.dumps(payload, default=str)[:6000])
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await _mistral_post(client, api_key, payload)
        if not resp.is_success:
            logger.error("[Mistral] chat FAILED: status=%d body=%s", resp.status_code, resp.text[:500])
            raise RuntimeError(_mistral_error(resp))
        data = resp.json()
    _mistral_warn_if_truncated(data, "chat")
    raw_content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    if _debug():
        logger.info(
            "[Mistral] chat RESPONSE: content_type=%s raw=%s usage=%s",
            type(raw_content).__name__,
            repr(raw_content)[:3000],
            usage,
        )
    text = _mistral_content_text(raw_content)
    if _debug():
        logger.info("[Mistral] chat extracted text: len=%d preview=%s", len(text), text[:500])
    if not text:
        logger.warning("[Mistral] chat returned EMPTY text! raw_content=%s", repr(raw_content)[:500])
    return text


async def _run_gemini_chat(
    messages: list[dict],
    system: str,
    model: str,
    api_key: str,
    max_tokens: int,
) -> str:
    """Multi-turn chat via Gemini generateContent API."""
    contents = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        if not resp.is_success:
            raise RuntimeError(_gemini_error(resp))
    return resp.json()["candidates"][0]["content"]["parts"][0]["text"]


async def _run_claude_chat(
    messages: list[dict],
    system: str,
    model: str,
    api_key: str,
    max_tokens: int,
) -> str:
    """Multi-turn chat via Anthropic Messages API (httpx, no SDK)."""
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={"model": model, "max_tokens": max_tokens, "system": system, "messages": messages},
        )
        if not resp.is_success:
            raise RuntimeError(_anthropic_error(resp))
    text = next(
        (b["text"] for b in resp.json().get("content", []) if b.get("type") == "text"), ""
    )
    return text


async def _run_ollama_chat(
    messages: list[dict],
    system: str,
    model: str,
    host: str,
    max_tokens: int,
) -> str:
    """Multi-turn chat via Ollama /api/chat endpoint."""
    payload = {
        "model": model,
        "stream": False,
        "options": {"num_predict": max_tokens},
        "messages": [{"role": "system", "content": system}] + messages,
    }
    async with httpx.AsyncClient(timeout=180.0) as client:
        try:
            resp = await client.post(f"{host}/api/chat", json=payload)
        except httpx.ConnectError:
            raise RuntimeError("Ollama is not running — start it with: ollama serve")
        if not resp.is_success:
            raise RuntimeError(f"Ollama returned {resp.status_code}: {resp.text[:200]}")
    return resp.json().get("message", {}).get("content", "")


async def call_chat_llm(
    messages: list[dict],
    system: str,
    provider: Provider,
    max_tokens: int = 2000,
) -> str:
    """
    Multi-turn chat call using any supported provider.

    messages: [{"role": "user"|"assistant", "content": str}, ...]
    Returns the assistant's text response as a string.
    """
    if provider == "gemini":
        api_key = settings.gemini_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("Gemini API key not configured")
        return await _run_gemini_chat(messages, system, settings.gemini_model, api_key, max_tokens)

    elif provider == "openai":
        api_key = settings.openai_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("OpenAI API key not configured")
        return await _run_openai_chat(messages, system, settings.openai_model, api_key, max_tokens)

    elif provider == "mistral":
        api_key = settings.mistral_api_key.get_secret_value()
        key_ok = _key_valid(api_key)
        if _debug():
            logger.info("[Mistral] call_chat_llm: key_valid=%s key_prefix=%s model=%s",
                        key_ok, api_key[:8] + "..." if api_key else "NONE", settings.mistral_model)
        if not key_ok:
            raise ValueError("Mistral API key not configured — set MISTRAL_API_KEY in .env (get one at console.mistral.ai)")
        return await _run_mistral_chat(messages, system, settings.mistral_model, api_key, max_tokens)

    elif provider == "claude":
        api_key = settings.anthropic_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("Anthropic API key not configured")
        return await _run_claude_chat(messages, system, settings.claude_model, api_key, max_tokens)

    elif provider == "ollama":
        model = await _resolve_ollama_model(
            settings.ollama_host, settings.ollama_model, settings.ollama_model_fallback
        )
        return await _run_ollama_chat(messages, system, model, settings.ollama_host, max_tokens)

    elif provider == "lmstudio":
        model = await _resolve_lmstudio_model(settings.lmstudio_host, settings.lmstudio_model)
        return await _run_lmstudio_chat(messages, system, settings.lmstudio_host, model, max_tokens)

    else:
        raise ValueError(f"Unknown provider: {provider}")


# ─── Unified callers ──────────────────────────────────────────────────────────

def _key_valid(key: str) -> bool:
    return bool(key) and len(key) > 10 and not key.startswith("your-") and key != "sk-..."


def _debug() -> bool:
    """True when AI_ADVISOR_DEBUG=true — gates verbose LLM request/response logging."""
    return settings.ai_advisor_debug


async def call_cheap_llm(
    system: str,
    user_msg: str,
    synthesis_provider: Provider,
    max_tokens: int = 800,
) -> dict | None:
    """
    Call the cheapest available LLM for specialist agent work.

    Priority order:
      1. Ollama (local)    — if synthesis provider is 'ollama'
      2. Gemini/Gemma API  — free tier, preferred for structured extraction
      3. GPT-4o-mini       — if OpenAI key available
      4. Synthesis provider fallback (user's chosen model, reduced tokens)

    Returns None if all attempts fail — callers should use their default output.
    """
    # 1. Local models — always first when selected (free, private, on-device)
    if synthesis_provider == "lmstudio":
        try:
            model = await _resolve_lmstudio_model(settings.lmstudio_host, settings.lmstudio_model)
            result = await _run_lmstudio_model(system, user_msg, model, settings.lmstudio_host, max_tokens)
            if result is not None:
                return result
        except Exception as exc:
            logger.debug("Cheap LM Studio call failed: %s", exc)

    if synthesis_provider == "ollama":
        try:
            model = await _resolve_ollama_model(
                settings.ollama_host, settings.ollama_model_cheap, settings.ollama_model_fallback
            )
            result = await _run_ollama_model(system, user_msg, model, settings.ollama_host, max_tokens)
            if result is not None:
                return result
        except Exception as exc:
            logger.debug("Cheap Ollama call failed: %s", exc)

    # 2. Gemini/Gemma (Google API)
    gemini_key = settings.gemini_api_key.get_secret_value()
    if _key_valid(gemini_key):
        try:
            result = await _run_gemini_model(
                system, user_msg, settings.agent_model_cheap, gemini_key, max_tokens
            )
            if result is not None:
                return result
        except Exception as exc:
            logger.debug("Cheap Gemini call failed: %s", exc)

    # 3. GPT-4o-mini
    openai_key = settings.openai_api_key.get_secret_value()
    if _key_valid(openai_key):
        try:
            result = await _run_openai_model(
                system, user_msg, "gpt-4o-mini", openai_key, max_tokens
            )
            if result is not None:
                return result
        except Exception as exc:
            logger.debug("Cheap GPT-4o-mini call failed: %s", exc)

    # 3.5 Mistral Ministrail 8B (paid, but cheap)
    mistral_key = settings.mistral_api_key.get_secret_value()
    if _key_valid(mistral_key):
        try:
            result = await _run_mistral_model(
                system, user_msg, "ministral-8b-latest", mistral_key, max_tokens
            )
            if result is not None:
                return result
        except Exception as exc:
            logger.debug("Cheap Mistral call failed: %s", exc)

    # 4. Fallback to synthesis provider
    try:
        if synthesis_provider == "gemini" and _key_valid(gemini_key):
            return await _run_gemini_model(
                system, user_msg, settings.gemini_model, gemini_key, max_tokens
            )
        elif synthesis_provider == "openai" and _key_valid(openai_key):
            return await _run_openai_model(
                system, user_msg, settings.openai_model, openai_key, max_tokens
            )
        elif synthesis_provider == "claude":
            claude_key = settings.anthropic_api_key.get_secret_value()
            if _key_valid(claude_key):
                return await _run_claude_model(
                    system, user_msg, settings.agent_model_synthesis, claude_key, max_tokens
                )
        elif synthesis_provider == "mistral" and _key_valid(mistral_key):
            return await _run_mistral_model(
                system, user_msg, settings.mistral_model, mistral_key, max_tokens
            )
    except ValueError:
        raise  # Credits error — propagate
    except Exception as exc:
        logger.debug("Cheap fallback call failed: %s", exc)

    return None


async def call_synthesis_llm(
    system: str,
    user_msg: str,
    provider: Provider,
    max_tokens: int = 4000,
) -> dict | None:
    """
    Call the synthesis (best) LLM using the user-selected provider.
    Claude synthesis includes web search capability.
    Ollama runs fully locally — no data leaves the machine.
    """
    if provider == "lmstudio":
        model = await _resolve_lmstudio_model(settings.lmstudio_host, settings.lmstudio_model)
        logger.info("Synthesis via local LM Studio model: %s", model)
        return await _run_lmstudio_model(system, user_msg, model, settings.lmstudio_host, max_tokens)
    elif provider == "ollama":
        model = await _resolve_ollama_model(
            settings.ollama_host, settings.ollama_model, settings.ollama_model_fallback
        )
        logger.info("Synthesis via local Ollama model: %s", model)
        return await _run_ollama_model(system, user_msg, model, settings.ollama_host, max_tokens)
    elif provider == "claude":
        api_key = settings.anthropic_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("Anthropic API key not configured")
        return await _run_claude_model(
            system, user_msg, settings.agent_model_synthesis, api_key, max_tokens,
            use_web_search=True,
        )
    elif provider == "openai":
        api_key = settings.openai_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("OpenAI API key not configured")
        return await _run_openai_model(
            system, user_msg, settings.openai_model, api_key, max_tokens
        )
    elif provider == "mistral":
        api_key = settings.mistral_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("Mistral API key not configured — set MISTRAL_API_KEY in .env (get one at console.mistral.ai)")
        return await _run_mistral_model(
            system, user_msg, settings.mistral_model, api_key, max_tokens
        )
    elif provider == "gemini":
        api_key = settings.gemini_api_key.get_secret_value()
        if not _key_valid(api_key):
            raise ValueError("Gemini API key not configured")
        return await _run_gemini_model(
            system, user_msg, settings.gemini_model, api_key, max_tokens
        )
    else:
        raise ValueError(f"Unknown provider: {provider}")


# ─── Ollama availability check (for frontend status) ─────────────────────────

async def get_ollama_status() -> dict:
    """Check Ollama availability and return available models."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.ollama_host}/api/tags")
            if resp.is_success:
                models = [m["name"] for m in resp.json().get("models", [])]
                return {"available": True, "models": models, "host": settings.ollama_host}
    except Exception:
        pass
    return {"available": False, "models": [], "host": settings.ollama_host}


async def get_lmstudio_status() -> dict:
    """Check LM Studio server availability and return loaded models."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.lmstudio_host}/v1/models")
            if resp.is_success:
                data = resp.json().get("data", [])
                models = [m["id"] for m in data]
                return {
                    "available": True,
                    "models": models,
                    "active_model": models[0] if models else None,
                    "host": settings.lmstudio_host,
                }
    except Exception:
        pass
    return {"available": False, "models": [], "active_model": None, "host": settings.lmstudio_host}
