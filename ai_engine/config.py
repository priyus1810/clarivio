"""Central configuration for the CLARIVIO AI engine.

Every setting can be overridden with environment variables so the AI engine
stays easy to configure across local development and future backend integration.
"""

from dataclasses import dataclass, field
import os
from pathlib import Path

_AI_ENGINE_DIR = Path(__file__).resolve().parent
_DEFAULT_DATA_DIR = (
    Path("/tmp/clarivio_ai_data")
    if os.getenv("VERCEL")
    else (_AI_ENGINE_DIR / ".local_data")
)


def resolve_cloud_llm_settings() -> tuple[str, str, str, str]:
    """Resolve (provider, api_key, base_url, model) from environment variables."""
    explicit_provider = os.getenv("CLARIVIO_LLM_PROVIDER", "auto").strip().lower()
    explicit_key = os.getenv("CLARIVIO_LLM_API_KEY", "").strip()
    explicit_url = os.getenv("CLARIVIO_LLM_BASE_URL", "").strip().rstrip("/")
    explicit_model = os.getenv("CLARIVIO_LLM_MODEL", "").strip()

    provider_presets = [
        (
            "GROQ_API_KEY",
            "https://api.groq.com/openai/v1",
            "openai/gpt-oss-20b",
        ),
        (
            "GEMINI_API_KEY",
            "https://generativelanguage.googleapis.com/v1beta/openai",
            "gemini-2.5-flash",
        ),
        (
            "OPENROUTER_API_KEY",
            "https://openrouter.ai/api/v1",
            "openai/gpt-4o-mini",
        ),
        (
            "OPENAI_API_KEY",
            "https://api.openai.com/v1",
            "gpt-4o-mini",
        ),
    ]

    detected_key = explicit_key
    detected_url = explicit_url
    detected_model = explicit_model
    if not detected_key:
        for env_name, preset_url, preset_model in provider_presets:
            candidate = os.getenv(env_name, "").strip()
            if candidate:
                detected_key = candidate
                detected_url = detected_url or preset_url
                detected_model = detected_model or preset_model
                break

    if explicit_provider in {"openai_compatible", "openai", "groq", "gemini", "openrouter", "cloud"}:
        provider = "openai_compatible"
    elif explicit_provider == "ollama":
        provider = "ollama"
    else:
        provider = "openai_compatible" if detected_key else "ollama"

    return (
        provider,
        detected_key,
        detected_url or "https://api.openai.com/v1",
        detected_model,
    )


_DEFAULT_LLM_PROVIDER, _DEFAULT_LLM_API_KEY, _DEFAULT_LLM_BASE_URL, _DEFAULT_LLM_MODEL = (
    resolve_cloud_llm_settings()
)


@dataclass(frozen=True)
class AIConfig:
    """Configuration values for Ollama/cloud LLM inference, image generation, and persistence."""

    ollama_host: str = os.getenv("CLARIVIO_OLLAMA_HOST", "http://127.0.0.1:11434")
    ollama_api_key: str = os.getenv(
        "CLARIVIO_OLLAMA_API_KEY", os.getenv("OLLAMA_API_KEY", "")
    )
    model_name: str = os.getenv("CLARIVIO_OLLAMA_MODEL", "qwen3.5:4b")
    llm_provider: str = _DEFAULT_LLM_PROVIDER
    llm_api_key: str = _DEFAULT_LLM_API_KEY
    llm_base_url: str = _DEFAULT_LLM_BASE_URL
    llm_model: str = _DEFAULT_LLM_MODEL
    request_timeout_seconds: float = float(os.getenv("CLARIVIO_OLLAMA_TIMEOUT", "300"))

    @property
    def effective_model_name(self) -> str:
        """Return the active model identifier for cloud OpenAI-compatible or Ollama mode."""
        if self.llm_provider == "openai_compatible" and self.llm_model.strip():
            return self.llm_model.strip()
        return self.model_name

    # Temperature controls randomness:
    # - 0.0 keeps factual extraction strict so the model does not invent details.
    # - 0.3 allows natural phrasing for questions and freelancer advice.
    # - 0.6 gives creative variety for visual design concepts.
    factual_temperature: float = 0.0
    advisor_temperature: float = 0.3
    creative_temperature: float = 0.6

    # qwen3.5:4b has thinking enabled by default in Ollama.
    # Turning it off by default keeps structured JSON extraction fast and reliable;
    # specific deep-reasoning steps can explicitly pass think=True.
    default_think: bool = False

    # Number of extra attempts if Ollama returns malformed JSON or a transient error.
    max_retries: int = 2

    # Compact context window keeps local CPU inference fast while remaining configurable.
    num_ctx: int = int(os.getenv("CLARIVIO_NUM_CTX", "2048"))
    keep_alive: str = os.getenv("CLARIVIO_KEEP_ALIVE", "60m")

    # Persistent local storage paths (used automatically across restarts).
    storage_path: Path = Path(
        os.getenv("CLARIVIO_STORAGE_PATH", str(_DEFAULT_DATA_DIR / "projects.json"))
    )
    generated_images_dir: Path = Path(
        os.getenv(
            "CLARIVIO_GENERATED_IMAGES_DIR",
            str(_DEFAULT_DATA_DIR / "generated_images"),
        )
    )

    # Separate image-generation configuration (isolated from Qwen text inference).
    # Providers: "auto", "cloudflare", "nvidia"
    image_provider: str = os.getenv("CLARIVIO_IMAGE_PROVIDER", "auto")
    image_fallbacks: str = os.getenv(
        "CLARIVIO_IMAGE_FALLBACKS", "cloudflare,nvidia"
    )
    image_max_per_day: int = int(os.getenv("CLARIVIO_IMAGE_MAX_PER_DAY", "30"))
    image_width: int = int(os.getenv("CLARIVIO_IMAGE_WIDTH", "768"))
    image_height: int = int(os.getenv("CLARIVIO_IMAGE_HEIGHT", "512"))
    image_timeout_seconds: float = float(os.getenv("CLARIVIO_IMAGE_TIMEOUT", "22"))
    image_rate_limit_wait_seconds: float = float(
        os.getenv("CLARIVIO_IMAGE_RATE_LIMIT_WAIT", "8")
    )
    cloudflare_api_token: str = os.getenv("CLOUDFLARE_API_TOKEN", "")
    cloudflare_account_id: str = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    cloudflare_image_model: str = os.getenv(
        "CLARIVIO_CLOUDFLARE_IMAGE_MODEL",
        "@cf/black-forest-labs/flux-1-schnell",
    )
    nvidia_api_key: str = (
        os.getenv("NVIDIA_API_KEY")
        or os.getenv("CLARIVIO_NVIDIA_API_KEY", "")
    )
    nvidia_image_url: str = os.getenv(
        "CLARIVIO_NVIDIA_IMAGE_URL",
        "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b",
    )


DEFAULT_CONFIG = AIConfig()
