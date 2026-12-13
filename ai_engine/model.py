"""Single local Ollama wrapper for the CLARIVIO AI engine.

All AI agents communicate with Qwen 3.5 4B through this module so model
settings, thinking control, JSON schema enforcement, retries, and errors
are handled consistently in one place.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
import re
from typing import Any, TypeVar

import httpx
import ollama
from pydantic import BaseModel, ValidationError

from ai_engine.config import AIConfig, DEFAULT_CONFIG

T = TypeVar("T", bound=BaseModel)


class OllamaConnectionError(RuntimeError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaTimeoutError(OllamaConnectionError):
    """Raised when local Ollama inference exceeds the configured timeout."""


class ModelNotAvailableError(RuntimeError):
    """Raised when the configured Ollama model is not downloaded locally."""


class StructuredOutputError(ValueError):
    """Raised when the model fails to produce valid schema-compliant JSON."""


def _extract_json_text(raw_text: str) -> str:
    """Strip accidental markdown code fences or prose around a JSON payload."""
    cleaned = raw_text.strip()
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
    """Wrapper around the official Ollama client configured for CLARIVIO."""

    def __init__(
        self,
        config: AIConfig = DEFAULT_CONFIG,
        client: Any | None = None,
    ) -> None:
        self.config = config
        self._client = client or ollama.Client(
            host=config.ollama_host,
            timeout=config.request_timeout_seconds,
        )

    def list_models(self) -> list[str]:
        """Return the names of models currently available in local Ollama."""
        try:
            response = self._client.list()
        except Exception as exc:
            raise OllamaConnectionError(
                f"Could not connect to Ollama at {self.config.ollama_host}. "
                "Make sure Ollama is installed and running."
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
        """Verify Ollama connectivity and check whether the target model exists."""
        available_models = self.list_models()
        target = self.config.model_name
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
            "host": self.config.ollama_host,
            "model_name": target,
            "model_available": model_available,
            "available_models": available_models,
        }

    def _chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        think: bool,
        response_format: dict[str, Any] | str | None = None,
        num_predict: int | None = None,
    ) -> str:
        """Execute a single chat call against local Ollama and return message text."""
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
            raise OllamaConnectionError(
                f"Ollama chat request failed for model '{self.config.model_name}' "
                f"at {self.config.ollama_host}: {exc}"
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
        chosen_think = self.config.default_think if think is None else think
        messages = _build_messages(system_prompt, user_prompt, history=history)
        return self._chat(
            messages,
            temperature=chosen_temp,
            think=chosen_think,
            response_format=None,
            num_predict=num_predict,
        )

    def is_live_ollama_client(self) -> bool:
        """Return True when backed by a real ollama.Client rather than an offline test stub."""
        return isinstance(self._client, ollama.Client)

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
        chosen_think = self.config.default_think if think is None else think
        retries = self.config.max_retries if max_retries is None else max_retries

        schema = _compact_json_schema(response_model.model_json_schema())
        messages = _build_messages(system_prompt, user_prompt, history=history)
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
        """Warm Qwen weights into Ollama memory so user requests skip cold-load delay."""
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

