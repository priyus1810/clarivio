"""Single local Ollama wrapper for the CLARIVIO AI engine.

All AI agents communicate with Qwen 3.5 4B through this module so model
settings, thinking control, JSON schema enforcement, retries, and errors
are handled consistently in one place.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
import re
import time
from typing import Any, TypeVar

import httpx
import ollama
from pydantic import BaseModel, ValidationError

from ai_engine.config import AIConfig, DEFAULT_CONFIG, resolve_cloud_llm_settings

T = TypeVar("T", bound=BaseModel)

_ACTIVE_AI_PREFERENCES: ContextVar[dict[str, Any] | None] = ContextVar(
    "clarivio_active_ai_preferences", default=None
)

_RESPONSE_STYLE_DIRECTIVES: dict[str, str] = {
    "Professional": (
        "Adopt a structured, clear, client-ready freelancer tone suitable for "
        "agency proposals, specifications, and executive briefs."
    ),
    "Friendly": (
        "Adopt a warm, approachable, collaborative tone with encouraging, "
        "easy-to-read client phrasing while remaining completely accurate."
    ),
    "Formal": (
        "Adopt a formal, contract-grade executive tone with precise, "
        "authoritative specification language."
    ),
    "Creative": (
        "Adopt an expressive, idea-rich, exploratory design and strategy tone "
        "that surfaces imaginative product angles and visual concepts."
    ),
}


@contextmanager
def use_ai_preferences(prefs: dict[str, Any] | None) -> Iterator[None]:
    """Bind per-request user AI preferences (responseStyle, creativityLevel, etc.) cleanly."""
    if not isinstance(prefs, dict) or not prefs:
        yield
        return
    token = _ACTIVE_AI_PREFERENCES.set(dict(prefs))
    try:
        yield
    finally:
        _ACTIVE_AI_PREFERENCES.reset(token)


def _apply_active_ai_preferences(
    system_prompt: str,
    chosen_temp: float,
    factual_default: float,
) -> tuple[str, float]:
    """Apply active user AI Response Style, Creativity Level, and instructions safely."""
    prefs = _ACTIVE_AI_PREFERENCES.get()
    if not isinstance(prefs, dict) or not prefs:
        return system_prompt, chosen_temp

    next_temp = chosen_temp
    if prefs.get("creativityLevel") is not None:
        try:
            creativity = max(0.0, min(1.0, float(prefs["creativityLevel"])))
            if chosen_temp <= factual_default + 0.05:
                # Keep extraction/classification JSON valid while scaling nuance with creativity
                next_temp = round(min(0.65, creativity * 0.65), 2)
            else:
                next_temp = round(creativity, 2)
        except (TypeError, ValueError):
            pass

    directives: list[str] = []
    style = str(prefs.get("responseStyle") or "").strip()
    if style in _RESPONSE_STYLE_DIRECTIVES:
        directives.append(
            f"- Response style ({style}): {_RESPONSE_STYLE_DIRECTIVES[style]}"
        )
    if prefs.get("evidenceStrictMode") is False:
        directives.append(
            "- Evidence mode: When helpful, clearly separate direct quotes from practical project inferences."
        )
    behavior = str(prefs.get("defaultBehavior") or "").strip()
    if behavior:
        directives.append(f"- User guidance: {behavior[:320]}")

    if not directives:
        return system_prompt, next_temp

    styled_prompt = (
        f"{system_prompt.rstrip()}\n\n"
        "ACTIVE WORKSPACE AI PREFERENCES:\n"
        + "\n".join(directives)
    )
    return styled_prompt, next_temp


class OllamaConnectionError(RuntimeError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaTimeoutError(OllamaConnectionError):
    """Raised when local Ollama inference exceeds the configured timeout."""


class ModelNotAvailableError(RuntimeError):
    """Raised when the configured Ollama model is not downloaded locally."""


class StructuredOutputError(ValueError):
    """Raised when the model fails to produce valid schema-compliant JSON."""


def _extract_json_text(raw_text: str) -> str:
    """Strip accidental markdown code fences, think blocks, or prose around a JSON payload."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    if not cleaned.startswith("{") and not cleaned.startswith("["):
        first_obj = cleaned.find("{")
        last_obj = cleaned.rfind("}")
        if first_obj != -1 and last_obj > first_obj:
            return cleaned[first_obj : last_obj + 1]
    return cleaned


def _compact_json_schema(node: Any, *, inside_properties: bool = False) -> Any:
    """Remove redundant JSON Schema title strings without stripping model properties named title."""
    if isinstance(node, dict):
        compacted: dict[str, Any] = {}
        for k, v in node.items():
            if not inside_properties and k == "title" and isinstance(v, str):
                continue
            compacted[k] = _compact_json_schema(v, inside_properties=(k == "properties"))
        return compacted
    if isinstance(node, list):
        return [_compact_json_schema(item, inside_properties=False) for item in node]
    return node


def _build_messages(
    system_prompt: str,
    user_prompt: str,
    history: Sequence[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Build an Ollama chat message list with optional conversation history."""
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt.strip()}]
    if history:
        for item in history:
            role = item.get("role", "user")
            content = item.get("content", "").strip()
            if content:
                messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_prompt.strip()})
    return messages


class OllamaModelClient:
    """Wrapper around Ollama and OpenAI-compatible cloud LLM endpoints for CLARIVIO."""

    def __init__(
        self,
        config: AIConfig = DEFAULT_CONFIG,
        client: Any | None = None,
    ) -> None:
        self.config = config
        self._custom_client = client is not None
        runtime_provider, runtime_key, runtime_url, runtime_model = resolve_cloud_llm_settings()
        use_runtime_cloud = (
            client is None
            and config.llm_provider != "openai_compatible"
            and runtime_provider == "openai_compatible"
            and bool(runtime_key)
        )
        self._cloud_provider = (
            "openai_compatible"
            if (config.llm_provider == "openai_compatible" and config.llm_api_key.strip()) or use_runtime_cloud
            else "ollama"
        )
        self._cloud_api_key = (
            config.llm_api_key.strip() if config.llm_api_key.strip() else runtime_key
        )
        self._cloud_base_url = (
            config.llm_base_url.strip().rstrip("/")
            if config.llm_api_key.strip()
            else runtime_url
        )
        self._cloud_model = (
            config.llm_model.strip()
            or runtime_model
            or config.effective_model_name
        )
        self._use_cloud_llm = (
            client is None
            and self._cloud_provider == "openai_compatible"
            and bool(self._cloud_api_key)
        )
        self._groq_fallback_pool = [
            "openai/gpt-oss-20b",
            "openai/gpt-oss-120b",
            "qwen/qwen3.8-27b",
        ]

        if client is not None:
            self._client = client
        elif self._use_cloud_llm:
            self._client = None
        else:
            ollama_headers: dict[str, str] = {}
            if config.ollama_api_key.strip():
                ollama_headers["Authorization"] = f"Bearer {config.ollama_api_key.strip()}"
            self._client = ollama.Client(
                host=config.ollama_host,
                timeout=config.request_timeout_seconds,
                headers=ollama_headers or None,
            )

    @property
    def _active_model_name(self) -> str:
        return self._cloud_model if self._use_cloud_llm else self.config.effective_model_name

    def _cloud_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._cloud_api_key}",
            "Content-Type": "application/json",
        }

    def list_models(self) -> list[str]:
        """Return available models from the active cloud API or local Ollama instance."""
        if self._use_cloud_llm:
            try:
                with httpx.Client(timeout=20.0) as client:
                    resp = client.get(
                        f"{self._cloud_base_url}/models",
                        headers=self._cloud_headers(),
                    )
                if resp.status_code in {401, 403}:
                    raise OllamaConnectionError(
                        f"Cloud LLM authentication failed at {self._cloud_base_url} (HTTP {resp.status_code}). Check your API key."
                    )
                if resp.status_code in {404, 405}:
                    return [self._active_model_name]
                resp.raise_for_status()
                payload = resp.json()
                data = payload.get("data") if isinstance(payload, dict) else []
                names = [
                    str(item["id"])
                    for item in (data or [])
                    if isinstance(item, dict) and item.get("id")
                ]
                return names or [self._active_model_name]
            except OllamaConnectionError:
                raise
            except Exception as exc:
                raise OllamaConnectionError(
                    f"Could not connect to cloud LLM API at {self._cloud_base_url}: {exc}"
                ) from exc

        try:
            response = self._client.list()
        except Exception as exc:
            vercel_hint = (
                " On Vercel, set GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY, or CLARIVIO_LLM_API_KEY in Project Environment Variables."
                if os.getenv("VERCEL") and "127.0.0.1" in self.config.ollama_host
                else ""
            )
            raise OllamaConnectionError(
                f"Could not connect to Ollama at {self.config.ollama_host}. "
                f"Make sure Ollama is installed and running.{vercel_hint}"
            ) from exc

        models = getattr(response, "models", None)
        if models is None and isinstance(response, dict):
            models = response.get("models", [])

        names: list[str] = []
        for entry in models or []:
            name = getattr(entry, "model", None) or getattr(entry, "name", None)
            if name is None and isinstance(entry, dict):
                name = entry.get("model") or entry.get("name")
            if name:
                names.append(str(name))
        return names

    def check_health(self, *, require_model: bool = False) -> dict[str, Any]:
        """Verify LLM connectivity and check whether the target model exists."""
        available_models = self.list_models()
        target = self._active_model_name
        if self._use_cloud_llm:
            model_available = target in available_models or any(
                m.endswith(f"/{target}") or m.split("/")[-1] == target
                for m in available_models
            )
            if not model_available and available_models == [target]:
                model_available = True
            return {
                "connected": True,
                "provider": "openai_compatible",
                "host": self._cloud_base_url,
                "model_name": target,
                "model_available": model_available if not require_model else True,
                "available_models": available_models,
            }

        model_available = target in available_models or (
            ":" not in target and f"{target}:latest" in available_models
        )

        if require_model and not model_available:
            raise ModelNotAvailableError(
                f"Model '{target}' was not found in Ollama. "
                f"Available models: {available_models}. "
                f"Run `ollama pull {target}` to download it."
            )

        return {
            "connected": True,
            "provider": "ollama",
            "host": self.config.ollama_host,
            "model_name": target,
            "model_available": model_available,
            "available_models": available_models,
        }

    @staticmethod
    def _parse_retry_after_seconds(resp: httpx.Response) -> float:
        """Extract wait duration in seconds from HTTP 429 headers or Groq error text."""
        header_val = resp.headers.get("retry-after", "").strip()
        if header_val:
            try:
                return max(0.5, min(float(header_val), 10.0))
            except ValueError:
                pass
        match = re.search(r"try again in\s+(?:(\d+)m)?([\d.]+)s", resp.text, re.IGNORECASE)
        if match:
            mins = int(match.group(1) or 0)
            secs = float(match.group(2) or 0.0)
            return max(0.5, min(mins * 60.0 + secs + 0.35, 10.0))
        return 2.5

    def _candidate_cloud_models(self) -> list[str]:
        """Return ordered candidate models, rotating across Groq models when rate-limited."""
        primary = self._active_model_name
        candidates = [primary]
        if "groq.com" in self._cloud_base_url.lower():
            for fallback in self._groq_fallback_pool:
                if fallback not in candidates:
                    candidates.append(fallback)
        return candidates

    def _chat_openai_compatible(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        response_format: dict[str, Any] | str | None = None,
        num_predict: int | None = None,
    ) -> str:
        """Execute a chat completion against an OpenAI-compatible HTTP endpoint."""
        prepared_messages = [dict(m) for m in messages]
        if isinstance(response_format, dict) and prepared_messages:
            schema_text = json.dumps(response_format, separators=(",", ":"))
            schema_instruction = (
                "\n\nReturn ONLY a valid JSON object matching this exact JSON Schema (no markdown fences, no commentary):\n"
                f"{schema_text}"
            )
            if prepared_messages[0].get("role") == "system":
                prepared_messages[0]["content"] = (
                    prepared_messages[0].get("content", "") + schema_instruction
                )
            else:
                prepared_messages.insert(
                    0, {"role": "system", "content": schema_instruction.strip()}
                )

        timeout = httpx.Timeout(
            timeout=min(self.config.request_timeout_seconds, 120.0),
            connect=10.0,
        )
        candidates = self._candidate_cloud_models()
        resp: httpx.Response | None = None
        last_model = self._active_model_name

        try:
            with httpx.Client(timeout=timeout) as client:
                for round_idx in range(3):
                    wait_suggestion = 2.5
                    rate_limited_all = False
                    for model_id in candidates:
                        last_model = model_id
                        body: dict[str, Any] = {
                            "model": model_id,
                            "messages": prepared_messages,
                            "temperature": temperature,
                            "stream": False,
                        }
                        if num_predict is not None and num_predict > 0:
                            body["max_tokens"] = max(num_predict, 1024)
                        if response_format is not None:
                            body["response_format"] = {"type": "json_object"}

                        resp = client.post(
                            f"{self._cloud_base_url}/chat/completions",
                            headers=self._cloud_headers(),
                            json=body,
                        )
                        if resp.status_code == 400 and "response_format" in body:
                            fallback_body = dict(body)
                            fallback_body.pop("response_format", None)
                            resp = client.post(
                                f"{self._cloud_base_url}/chat/completions",
                                headers=self._cloud_headers(),
                                json=fallback_body,
                            )

                        if resp.status_code == 429:
                            rate_limited_all = True
                            wait_suggestion = min(
                                wait_suggestion,
                                self._parse_retry_after_seconds(resp),
                            )
                            continue
                        if resp.status_code == 404:
                            continue

                        self._cloud_model = model_id
                        break

                    if resp is not None and resp.status_code < 400:
                        break
                    if not rate_limited_all or round_idx >= 2:
                        break
                    time.sleep(wait_suggestion)
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(
                f"Cloud LLM timed out after {self.config.request_timeout_seconds:.0f}s "
                f"for model '{last_model}'."
            ) from exc
        except Exception as exc:
            raise OllamaConnectionError(
                f"Cloud LLM request failed for model '{last_model}' "
                f"at {self._cloud_base_url}: {exc}"
            ) from exc

        if resp is None or resp.status_code >= 400:
            status_code = resp.status_code if resp is not None else 503
            err_body = resp.text[:300] if resp is not None else "No response"
            raise OllamaConnectionError(
                f"Cloud LLM returned HTTP {status_code} for model '{last_model}': "
                f"{err_body}"
            )

        payload = resp.json()
        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not choices or not isinstance(choices, list):
            return ""
        msg = choices[0].get("message") if isinstance(choices[0], dict) else {}
        content = msg.get("content", "") if isinstance(msg, dict) else ""
        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            )
        return str(content or "").strip()

    def _chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        think: bool,
        response_format: dict[str, Any] | str | None = None,
        num_predict: int | None = None,
    ) -> str:
        """Execute a single chat call against the active cloud API or local Ollama."""
        if self._use_cloud_llm:
            return self._chat_openai_compatible(
                messages,
                temperature=temperature,
                response_format=response_format,
                num_predict=num_predict,
            )

        options: dict[str, Any] = {
            "temperature": temperature,
            "num_ctx": self.config.num_ctx,
        }
        if num_predict is not None and num_predict > 0:
            options["num_predict"] = num_predict
        try:
            response = self._client.chat(
                model=self.config.model_name,
                messages=messages,
                stream=False,
                think=think,
                keep_alive=self.config.keep_alive,
                format=response_format,
                options=options,
            )
        except httpx.ReadTimeout as exc:
            raise OllamaTimeoutError(
                f"Ollama timed out after {self.config.request_timeout_seconds:.0f}s "
                f"for model '{self.config.model_name}'. Increase CLARIVIO_OLLAMA_TIMEOUT "
                "or reduce prompt/output size."
            ) from exc
        except Exception as exc:
            vercel_hint = (
                " On Vercel, set GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY, or CLARIVIO_LLM_API_KEY in Project Environment Variables."
                if os.getenv("VERCEL") and "127.0.0.1" in self.config.ollama_host
                else ""
            )
            raise OllamaConnectionError(
                f"Ollama chat request failed for model '{self.config.model_name}' "
                f"at {self.config.ollama_host}: {exc}{vercel_hint}"
            ) from exc

        message = getattr(response, "message", None)
        if message is None and isinstance(response, dict):
            message = response.get("message", {})

        content = getattr(message, "content", None)
        if content is None and isinstance(message, dict):
            content = message.get("content", "")

        return (content or "").strip()

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        think: bool | None = None,
        history: Sequence[dict[str, str]] | None = None,
        num_predict: int | None = None,
    ) -> str:
        """Generate a plain-text response from the configured local model."""
        chosen_temp = (
            self.config.factual_temperature if temperature is None else temperature
        )
        styled_system, chosen_temp = _apply_active_ai_preferences(
            system_prompt, chosen_temp, self.config.factual_temperature
        )
        chosen_think = self.config.default_think if think is None else think
        messages = _build_messages(styled_system, user_prompt, history=history)
        return self._chat(
            messages,
            temperature=chosen_temp,
            think=chosen_think,
            response_format=None,
            num_predict=num_predict,
        )

    def is_live_ollama_client(self) -> bool:
        """Return True when backed by a live Ollama or cloud LLM client rather than an offline stub."""
        return self._use_cloud_llm or isinstance(self._client, ollama.Client)

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        *,
        temperature: float | None = None,
        think: bool | None = None,
        history: Sequence[dict[str, str]] | None = None,
        max_retries: int | None = None,
        num_predict: int | None = None,
    ) -> T:
        """Generate and validate JSON output matching a Pydantic schema."""
        chosen_temp = (
            self.config.factual_temperature if temperature is None else temperature
        )
        styled_system, chosen_temp = _apply_active_ai_preferences(
            system_prompt, chosen_temp, self.config.factual_temperature
        )
        chosen_think = self.config.default_think if think is None else think
        retries = self.config.max_retries if max_retries is None else max_retries

        schema = _compact_json_schema(response_model.model_json_schema())
        messages = _build_messages(styled_system, user_prompt, history=history)
        last_error: Exception | None = None
        current_num_predict = num_predict

        for attempt in range(retries + 1):
            raw_output = self._chat(
                messages,
                temperature=chosen_temp,
                think=chosen_think,
                response_format=schema,
                num_predict=current_num_predict,
            )
            cleaned_json = _extract_json_text(raw_output)
            try:
                return response_model.model_validate_json(cleaned_json)
            except (ValidationError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt >= retries:
                    break
                if current_num_predict is not None and "EOF" in str(exc):
                    current_num_predict = min(2400, int(current_num_predict * 1.5))
                messages.append({"role": "assistant", "content": raw_output})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your previous JSON output did not match the required schema. "
                            f"Validation error: {exc}. "
                            "Return ONLY valid JSON matching the exact schema."
                        ),
                    }
                )

        raise StructuredOutputError(
            f"Failed to parse valid {response_model.__name__} JSON after "
            f"{retries + 1} attempt(s): {last_error}"
        )

    def preload_model(self) -> bool:
        """Warm Qwen weights into Ollama memory; no-op for remote cloud APIs."""
        if self._use_cloud_llm:
            return True
        try:
            generate_fn = getattr(self._client, "generate", None)
            if callable(generate_fn):
                generate_fn(
                    model=self.config.model_name,
                    prompt="",
                    keep_alive=self.config.keep_alive,
                )
            else:
                self._chat(
                    [{"role": "user", "content": "ok"}],
                    temperature=0.0,
                    think=False,
                    num_predict=1,
                )
            return True
        except Exception:
            return False

