"""Separate image-generation service for CLARIVIO visual design concepts.

Strictly isolated from Qwen 3.5 4B text inference:
- Generates real preview images via a configured image-generation model/service.
- Saves actual PNG/JPEG/WebP files to disk under generated_images_dir.
- Never creates placeholder images or text substitutes if generation fails;
  records `image_status="failed"` and `image_error` so text analysis survives.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
import hashlib
from pathlib import Path
import re
import time
from urllib.parse import quote

import httpx

from ai_engine.config import AIConfig, DEFAULT_CONFIG
from ai_engine.schemas import DesignConcept, WebsiteDesignIntelligence

ImageProviderCallable = Callable[[str, int, int, int], tuple[bytes, str]]


class ImageGenerationError(RuntimeError):
    """Raised when an external or local image-generation service fails."""


def _sanitize_segment(value: str) -> str:
    """Sanitize project or concept IDs before creating local image paths."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return cleaned.strip("_") or "item"


def _detect_image_format(data: bytes) -> tuple[str, str]:
    """Validate real image magic bytes and return (file_extension, mime_type)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    raise ImageGenerationError(
        "Image service returned non-image bytes instead of a valid PNG, JPEG, or WebP file."
    )


def build_concept_image_prompt(
    concept: DesignConcept,
    intelligence: WebsiteDesignIntelligence | None = None,
) -> str:
    """Create a descriptive UI/website visual preview prompt from a DesignConcept."""
    website_type = (
        intelligence.website_type if intelligence else "Modern business website"
    )
    sections = ", ".join(concept.layout_blueprint[:4])
    tags = ", ".join(concept.style_tags[:4])
    palette = concept.color_palette
    return (
        f"High quality desktop website UI landing page design mockup for {website_type}, "
        f"theme '{concept.name}', style {tags}, color scheme primary {palette.primary_hex} "
        f"accent {palette.accent_hex} background {palette.background_hex}, "
        f"featuring sections {sections}. {concept.prompt_or_template_notes} "
        "Clean editorial Dribbble web design showcase, crisp layout, no watermarks."
    )


def _deterministic_seed(project_id: str, concept_id: str) -> int:
    digest = hashlib.sha256(f"{project_id}:{concept_id}".encode("utf-8")).hexdigest()
    return max(1, int(digest[:8], 16) % 2147483647)


class ImageGeneratorService:
    """Generates and saves real preview images for CLARIVIO visual concepts."""

    def __init__(
        self,
        config: AIConfig = DEFAULT_CONFIG,
        provider_fn: ImageProviderCallable | None = None,
    ) -> None:
        self.config = config
        self._custom_provider_fn = provider_fn

    def resolve_provider_name(self) -> str:
        """Determine which image-generation backend is active."""
        if self._custom_provider_fn is not None:
            return "custom"
        configured = self.config.image_provider.strip().lower()
        if configured != "auto":
            return configured
        if self.config.local_sd_url.strip():
            return "local_sd"
        if self.config.hf_token.strip():
            return "huggingface"
        return "pollinations"

    def _generate_via_local_sd(
        self, prompt: str, width: int, height: int, seed: int
    ) -> tuple[bytes, str]:
        base = self.config.local_sd_url.strip().rstrip("/")
        if not base:
            raise ImageGenerationError("CLARIVIO_LOCAL_SD_URL is not configured.")
        url = f"{base}/sdapi/v1/txt2img"
        payload = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "seed": seed,
            "steps": 20,
        }
        try:
            resp = httpx.post(
                url, json=payload, timeout=self.config.image_timeout_seconds
            )
            resp.raise_for_status()
            images = resp.json().get("images") or []
            if not images:
                raise ImageGenerationError("Local SD endpoint returned no images.")
            raw = base64.b64decode(images[0])
            _detect_image_format(raw)
            return raw, f"local_sd:{base}"
        except ImageGenerationError:
            raise
        except Exception as exc:
            raise ImageGenerationError(f"Local SD image generation failed: {exc}") from exc

    def _generate_via_huggingface(
        self, prompt: str, width: int, height: int, seed: int
    ) -> tuple[bytes, str]:
        token = self.config.hf_token.strip()
        if not token:
            raise ImageGenerationError("HF_TOKEN is required for Hugging Face images.")
        model = self.config.hf_image_model.strip()
        url = f"https://router.huggingface.co/hf-inference/models/{model}"
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "inputs": prompt,
            "parameters": {"width": width, "height": height, "seed": seed},
        }
        try:
            resp = httpx.post(
                url,
                headers=headers,
                json=payload,
                timeout=self.config.image_timeout_seconds,
            )
            resp.raise_for_status()
            _detect_image_format(resp.content)
            return resp.content, f"huggingface:{model}"
        except ImageGenerationError:
            raise
        except Exception as exc:
            raise ImageGenerationError(f"Hugging Face image request failed: {exc}") from exc

    def _extract_retry_delay(self, resp: httpx.Response) -> float | None:
        header_val = resp.headers.get("retry-after")
        if header_val and header_val.isdigit():
            return float(header_val)
        match = re.search(r"retry after\s+(\d+)\s*s", resp.text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        return None

    def _generate_via_pollinations(
        self, prompt: str, width: int, height: int, seed: int
    ) -> tuple[bytes, str]:
        base = self.config.pollinations_base_url.strip().rstrip("/")
        # Strip characters like #/?% that can break URL-path query validation.
        url_safe_prompt = re.sub(r"[#/?%]+", " ", prompt)
        url_safe_prompt = " ".join(url_safe_prompt.split())[:350]
        encoded_prompt = quote(url_safe_prompt, safe="")
        safe_seed = max(1, int(seed) % 2147483647)
        url = (
            f"{base}/{encoded_prompt}"
            f"?width={width}&height={height}&nologo=true&seed={safe_seed}"
        )
        headers: dict[str, str] = {}
        if self.config.pollinations_api_key.strip():
            headers["Authorization"] = f"Bearer {self.config.pollinations_api_key.strip()}"

        max_wait = max(0.0, self.config.image_rate_limit_wait_seconds)
        attempts = 3 if max_wait > 0 else 1

        for attempt in range(attempts):
            try:
                resp = httpx.get(
                    url,
                    headers=headers,
                    timeout=self.config.image_timeout_seconds,
                    follow_redirects=True,
                )
            except Exception as exc:
                raise ImageGenerationError(
                    f"Pollinations image request failed: {exc}"
                ) from exc

            if resp.status_code in (402, 429, 503) and attempt < attempts - 1:
                delay = self._extract_retry_delay(resp)
                wait_seconds = (delay + 2.0) if delay is not None else min(45.0, max_wait)
                if wait_seconds <= max_wait:
                    time.sleep(wait_seconds)
                    continue
                raise ImageGenerationError(
                    f"Image service rate limited (HTTP {resp.status_code}); "
                    f"retry wait {wait_seconds:.0f}s exceeds configured limit {max_wait:.0f}s."
                )

            if resp.status_code >= 400:
                raise ImageGenerationError(
                    f"Image service returned HTTP {resp.status_code}: {resp.text[:200]}"
                )

            _detect_image_format(resp.content)
            return resp.content, "pollinations:flux"

        raise ImageGenerationError("Image generation failed after rate-limit retry.")

    def _invoke_provider(
        self, prompt: str, width: int, height: int, seed: int
    ) -> tuple[bytes, str]:
        if self._custom_provider_fn is not None:
            raw_bytes, model_name = self._custom_provider_fn(prompt, width, height, seed)
            _detect_image_format(raw_bytes)
            return raw_bytes, model_name

        provider = self.resolve_provider_name()
        if provider == "local_sd":
            return self._generate_via_local_sd(prompt, width, height, seed)
        if provider == "huggingface":
            return self._generate_via_huggingface(prompt, width, height, seed)
        if provider == "pollinations":
            return self._generate_via_pollinations(prompt, width, height, seed)
        raise ImageGenerationError(f"Unsupported image_provider '{provider}'.")

    def generate_concept_image(
        self,
        concept: DesignConcept,
        *,
        project_id: str,
        intelligence: WebsiteDesignIntelligence | None = None,
        seed: int | None = None,
    ) -> DesignConcept:
        """Generate and save a real preview image for one concept, isolating any failure."""
        prompt = concept.image_prompt or build_concept_image_prompt(concept, intelligence)
        chosen_seed = (
            seed if seed is not None else _deterministic_seed(project_id, concept.concept_id)
        )

        try:
            image_bytes, generator_model = self._invoke_provider(
                prompt,
                self.config.image_width,
                self.config.image_height,
                chosen_seed,
            )
            ext, mime_type = _detect_image_format(image_bytes)

            safe_project = _sanitize_segment(project_id)
            safe_concept = _sanitize_segment(concept.concept_id)
            target_dir = self.config.generated_images_dir / safe_project
            target_dir.mkdir(parents=True, exist_ok=True)
            file_path = target_dir / f"{safe_concept}{ext}"
            file_path.write_bytes(image_bytes)

            return concept.model_copy(
                update={
                    "project_id": project_id,
                    "image_prompt": prompt,
                    "image_status": "generated",
                    "image_path": str(file_path),
                    "image_url": f"/projects/{project_id}/designs/{concept.concept_id}/image",
                    "image_mime_type": mime_type,
                    "image_generator_model": generator_model,
                    "image_error": None,
                }
            )
        except Exception as exc:
            return concept.model_copy(
                update={
                    "project_id": project_id,
                    "image_prompt": prompt,
                    "image_status": "failed",
                    "image_path": None,
                    "image_url": None,
                    "image_mime_type": None,
                    "image_generator_model": self.resolve_provider_name(),
                    "image_error": str(exc),
                }
            )

    def generate_for_concepts(
        self,
        concepts: list[DesignConcept],
        *,
        project_id: str,
        intelligence: WebsiteDesignIntelligence | None = None,
        skip_existing: bool = True,
    ) -> list[DesignConcept]:
        """Generate real images for each concept without aborting if individual calls fail."""
        updated: list[DesignConcept] = []
        for idx, concept in enumerate(concepts, start=1):
            if (
                skip_existing
                and concept.image_status == "generated"
                and concept.image_path
                and Path(concept.image_path).exists()
            ):
                updated.append(concept)
                continue

            updated.append(
                self.generate_concept_image(
                    concept,
                    project_id=project_id,
                    intelligence=intelligence,
                    seed=_deterministic_seed(project_id, f"{concept.concept_id}:{idx}"),
                )
            )
        return updated

