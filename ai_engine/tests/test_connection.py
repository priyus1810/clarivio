"""Phase 1 tests: verify Python configuration, model wrapper, and live Ollama connection."""

from types import SimpleNamespace

from pydantic import BaseModel
import pytest

from ai_engine.config import AIConfig, DEFAULT_CONFIG
from ai_engine.model import (
    ModelNotAvailableError,
    OllamaConnectionError,
    OllamaModelClient,
    StructuredOutputError,
    _extract_json_text,
)


class _PingSchema(BaseModel):
    status: str
    model_ack: str
    number: int


class _FakeBrokenClient:
    def list(self):
        raise ConnectionError("Ollama is not running")

    def chat(self, **kwargs):
        raise ConnectionError("Ollama is not running")


class _FakeInvalidJsonClient:
    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

    def chat(self, **kwargs):
        return SimpleNamespace(message=SimpleNamespace(content="not valid json"))


def test_default_config_targets_qwen35_4b():
    """Verify default model config matches local Qwen 3.5 4B setup."""
    assert DEFAULT_CONFIG.model_name == "qwen3.5:4b"
    assert DEFAULT_CONFIG.factual_temperature == 0.0
    assert DEFAULT_CONFIG.default_think is False


def test_extract_json_text_strips_markdown_fences():
    """Verify markdown fences around JSON are stripped cleanly."""
    fenced = '```json\n{"status": "ok"}\n```'
    assert _extract_json_text(fenced) == '{"status": "ok"}'


def test_connection_error_raises_friendly_exception():
    """Verify unreachable Ollama raises OllamaConnectionError."""
    wrapper = OllamaModelClient(config=AIConfig(), client=_FakeBrokenClient())
    with pytest.raises(OllamaConnectionError):
        wrapper.check_health()


def test_missing_model_raises_friendly_exception():
    """Verify missing target model raises ModelNotAvailableError when required."""
    wrapper = OllamaModelClient(
        config=AIConfig(model_name="nonexistent-model:1b"),
        client=_FakeInvalidJsonClient(),
    )
    with pytest.raises(ModelNotAvailableError):
        wrapper.check_health(require_model=True)


def test_invalid_structured_output_raises_after_retries():
    """Verify invalid JSON raises StructuredOutputError when retries exhaust."""
    wrapper = OllamaModelClient(
        config=AIConfig(max_retries=1),
        client=_FakeInvalidJsonClient(),
    )
    with pytest.raises(StructuredOutputError):
        wrapper.generate_structured(
            system_prompt="Return JSON.",
            user_prompt="Say ok.",
            response_model=_PingSchema,
        )


@pytest.mark.live
def test_live_ollama_health_and_model_available():
    """Live test: confirm local Ollama is running and qwen3.5:4b is installed."""
    client = OllamaModelClient()
    health = client.check_health(require_model=True)
    assert health["connected"] is True
    assert health["model_available"] is True
    assert "qwen3.5:4b" in health["available_models"]


@pytest.mark.live
def test_live_ollama_text_generation():
    """Live test: confirm Qwen 3.5 4B replies to a simple plain-text prompt."""
    client = OllamaModelClient()
    reply = client.generate_text(
        system_prompt="You are a concise assistant.",
        user_prompt="Reply with exactly the single word: READY",
        temperature=0.0,
        think=False,
    )
    assert "READY" in reply.upper()


@pytest.mark.live
def test_live_ollama_structured_json_generation():
    """Live test: confirm Qwen 3.5 4B returns schema-validated structured JSON."""
    client = OllamaModelClient()
    result = client.generate_structured(
        system_prompt=(
            "You output strictly valid JSON matching the requested schema. "
            "Do not invent extra keys."
        ),
        user_prompt='Return status="ok", model_ack="qwen3.5:4b", and number=42.',
        response_model=_PingSchema,
        temperature=0.0,
        think=False,
    )
    assert result.status.lower() == "ok"
    assert result.number == 42
    assert "qwen" in result.model_ack.lower()

