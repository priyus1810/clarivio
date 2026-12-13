"""Central configuration for the CLARIVIO AI engine.

Every setting can be overridden with environment variables so the AI engine
stays easy to configure across local development and future backend integration.
"""

from dataclasses import dataclass
import os
from pathlib import Path

_AI_ENGINE_DIR = Path(__file__).resolve().parent
_DEFAULT_DATA_DIR = _AI_ENGINE_DIR / ".local_data"


@dataclass(frozen=True)
class AIConfig:
    """Configuration values for local Ollama inference, image generation, and persistence."""

    ollama_host: str = os.getenv("CLARIVIO_OLLAMA_HOST", "http://127.0.0.1:11434")
    model_name: str = os.getenv("CLARIVIO_OLLAMA_MODEL", "qwen3.5:4b")
    request_timeout_seconds: float = float(os.getenv("CLARIVIO_OLLAMA_TIMEOUT", "300"))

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
    # Providers: "auto", "local_sd", "huggingface", "pollinations"
    image_provider: str = os.getenv("CLARIVIO_IMAGE_PROVIDER", "auto")
    image_width: int = int(os.getenv("CLARIVIO_IMAGE_WIDTH", "768"))
    image_height: int = int(os.getenv("CLARIVIO_IMAGE_HEIGHT", "512"))
    image_timeout_seconds: float = float(os.getenv("CLARIVIO_IMAGE_TIMEOUT", "22"))
    image_rate_limit_wait_seconds: float = float(
        os.getenv("CLARIVIO_IMAGE_RATE_LIMIT_WAIT", "8")
    )
    local_sd_url: str = os.getenv("CLARIVIO_LOCAL_SD_URL", "")
    hf_token: str = os.getenv("HF_TOKEN", os.getenv("HUGGINGFACEHUB_API_TOKEN", ""))
    hf_image_model: str = os.getenv(
        "CLARIVIO_HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell"
    )
    pollinations_base_url: str = os.getenv(
        "CLARIVIO_POLLINATIONS_URL", "https://image.pollinations.ai/prompt"
    )
    pollinations_api_key: str = os.getenv("CLARIVIO_POLLINATIONS_API_KEY", "")


DEFAULT_CONFIG = AIConfig()
