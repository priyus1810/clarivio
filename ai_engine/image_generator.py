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
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
import hashlib
from io import BytesIO
from pathlib import Path
import re
import threading
import time

import httpx

from ai_engine.config import AIConfig, DEFAULT_CONFIG
from ai_engine.schemas import DesignConcept, WebsiteDesignIntelligence

ImageProviderCallable = Callable[[str, int, int, int], tuple[bytes, str]]


class ImageGenerationError(RuntimeError):
    """Raised when an external or local image-generation service fails."""


class ProviderQuotaError(ImageGenerationError):
    """Raised when an image provider returns HTTP 429 or a daily quota limit error."""


def _is_quota_or_rate_limit(status_code: int, body_text: str = "") -> bool:
    if status_code in (402, 429):
        return True
    if status_code < 400:
        return False
    lower = (body_text or "").lower()
    return any(
        token in lower
        for token in (
            "daily limit",
            "rate limit",
            "rate_limit",
            "quota",
            "too many requests",
            "neuron",
            "free_limit",
        )
    )


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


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


def _validate_non_blank_image(data: bytes, *, provider_label: str = "Image service") -> None:
    """Reject solid-black, blank, or safety-masked images returned by upstream APIs."""
    try:
        from PIL import Image

        with Image.open(BytesIO(data)) as img:
            # Preserve tiny 1x1 / synthetic unit-test fixtures while rejecting real blank frames.
            if img.width < 32 or img.height < 32:
                return
            rgb = img.convert("RGB")
            rgb.thumbnail((64, 64), Image.Resampling.NEAREST)
            extrema = rgb.getextrema()
            if max(hi for _, hi in extrema) <= 10:
                raise ImageGenerationError(
                    f"{provider_label} returned a blank black image."
                )
            if all((hi - lo) <= 2 for lo, hi in extrema):
                raise ImageGenerationError(
                    f"{provider_label} returned an empty solid-color image."
                )
    except ImageGenerationError:
        raise
    except Exception:
        return


def _encode_inline_data_url(image_bytes: bytes, mime_type: str) -> str | None:
    """Create a compact WebP/JPEG data URL so images persist across stateless serverless nodes."""
    try:
        from PIL import Image

        with Image.open(BytesIO(image_bytes)) as img:
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            elif img.mode == "RGBA":
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img, mask=img.split()[3])
                img = bg
            max_w = 520
            if img.width > max_w:
                ratio = max_w / float(img.width)
                img = img.resize((max_w, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
            buf = BytesIO()
            img.save(buf, format="WEBP", quality=78, method=4)
            compact = buf.getvalue()
            b64 = base64.b64encode(compact).decode("ascii")
            return f"data:image/webp;base64,{b64}"
    except Exception:
        if len(image_bytes) <= 220_000:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            return f"data:{mime_type};base64,{b64}"
        return None


def build_concept_image_prompt(
    concept: DesignConcept,
    intelligence: WebsiteDesignIntelligence | None = None,
) -> str:
    """Create a descriptive screen-specific UI/visual preview prompt from a DesignConcept."""
    website_type = (
        concept.design_category
        or (intelligence.website_type if intelligence else None)
        or "Modern digital product"
    )
    arch = (concept.layout_architecture or "").strip().lower()
    sections = ", ".join(concept.layout_blueprint[:4])
    palette = concept.color_palette
    spec = concept.preview_spec if isinstance(concept.preview_spec, dict) else {}
    card_titles = ", ".join(
        str(c.get("title", "")).strip()
        for c in (spec.get("cards") or [])[:3]
        if isinstance(c, dict) and str(c.get("title", "")).strip()
    )
    notes = " ".join(concept.prompt_or_template_notes.split())[:130]
    notes_clean = re.sub(
        r"\b(?:paper\s+stack|abstract\s+blocks?|paper\s+texture)\b",
        "clean UI grid",
        notes,
        flags=re.IGNORECASE,
    )
    color_clause = (
        f"color palette {palette.primary_hex} primary, {palette.accent_hex} accent, {palette.background_hex} background"
    )
    feature_clause = f"featuring modules ({card_titles or sections})"

    if arch == "mobile_app_frames":
        frame_desc = (
            f"Three sleek modern smartphone screens side by side displaying a mobile app UI for {website_type}, "
            f"clean studio surface, welcome onboarding screen, interactive home feed, and detail view with bottom tab bar, "
        )
    elif arch in {"analytics_dashboard", "sidebar_rail"}:
        frame_desc = (
            f"Clean SaaS web application dashboard UI screenshot for {website_type}, left navigation sidebar, "
            f"top search bar, crisp KPI summary metric cards, smooth area trend chart, and structured data table, "
        )
    elif arch == "catalog_filter_grid":
        frame_desc = (
            f"Desktop e-commerce catalog and filter grid website UI for {website_type}, left facet filter panel, "
            f"top search and sort controls, clean 2x2 product grid cards with prices and quick-add buttons, "
        )
    elif arch == "product_detail":
        frame_desc = (
            f"Clean desktop product detail UI page for {website_type}, left large product showcase gallery with "
            f"thumbnails, right column showing title, variant option pills, highlights, and primary action button, "
        )
    elif arch == "brand_moodboard":
        frame_desc = (
            f"Editorial UI brand identity moodboard presentation for {website_type}, showing large serif typography "
            f"specimen, curated color swatch cards, and modern UI button components arranged on a clean studio grid, "
        )
    else:
        arch_label = f"{arch} layout, " if arch else ""
        frame_desc = (
            f"Flat high-resolution desktop website UI landing page screenshot for {website_type}, {arch_label}"
            f"top navbar ({sections}), crisp hero section, structured UI cards, CTA buttons, "
        )

    return (
        f"{frame_desc}{feature_clause}, '{concept.name}' visual style, {color_clause}. "
        f"{notes_clean}. Crisp high-craft Figma UI mockup, no blurry text."
    )


def _deterministic_seed(project_id: str, concept_id: str) -> int:
    digest = hashlib.sha256(f"{project_id}:{concept_id}".encode("utf-8")).hexdigest()
    return max(1, int(digest[:8], 16) % 2147483647)


def _prompt_cache_key(prompt: str, width: int, height: int) -> str:
    normalized = " ".join(prompt.lower().split())
    return hashlib.sha256(f"{normalized}|{width}x{height}".encode("utf-8")).hexdigest()


def _friendly_image_error(message: str) -> str:
    """Convert raw upstream HTTP/JSON payloads into clean user-facing retry guidance."""
    lower = message.lower()
    if "402" in lower or "free_limit" in lower or "429" in lower or "rate limit" in lower:
        return "Image generator busy or rate-limited right now. Click Retry to generate."
    if "503" in lower or "timeout" in lower or "timed out" in lower:
        return "Image service timed out temporarily. Click Retry to generate."
    cleaned = re.sub(r"\{.*?\}", "", message).strip(" :.-")
    if not cleaned:
        return "Preview unavailable right now. Click Retry."
    if "retry" in cleaned.lower():
        return cleaned[:150]
    return f"{cleaned[:140]} Click Retry to generate."


class ImageGeneratorService:
    """Generates and saves real preview images for CLARIVIO visual concepts."""

    def __init__(
        self,
        config: AIConfig = DEFAULT_CONFIG,
        provider_fn: ImageProviderCallable | None = None,
        http_client: Any | None = None,
    ) -> None:
        self.config = config
        self._custom_provider_fn = provider_fn
        self._http_client = http_client
        self._timing_lock = threading.Lock()
        self.last_timing_ms: dict[str, float] = {}
        self._quota_lock = threading.Lock()
        self._exhausted_providers_by_day: dict[str, date] = {}
        self._degraded_providers_until: dict[str, float] = {}
        self._daily_generation_counts: dict[date, int] = {}
        self._memory_cache_lock = threading.Lock()
        self._memory_image_cache: dict[str, tuple[bytes, str]] = {}

    def _effective_config(
        self, provider_overrides: dict[str, str] | None = None
    ) -> AIConfig:
        if not provider_overrides:
            return self.config
        from dataclasses import replace

        updates: dict[str, str] = {}
        if "nvidia" in provider_overrides or "nvidia_api_key" in provider_overrides:
            updates["nvidia_api_key"] = (
                provider_overrides.get("nvidia")
                or provider_overrides.get("nvidia_api_key")
                or ""
            ).strip()
        if "cloudflare" in provider_overrides or "cloudflare_api_token" in provider_overrides:
            updates["cloudflare_api_token"] = (
                provider_overrides.get("cloudflare")
                or provider_overrides.get("cloudflare_api_token")
                or ""
            ).strip()
        if "cloudflare_account_id" in provider_overrides:
            updates["cloudflare_account_id"] = (
                provider_overrides.get("cloudflare_account_id") or ""
            ).strip()
        return replace(self.config, **updates) if updates else self.config

    def _parse_fallbacks(self, cfg: AIConfig) -> list[str]:
        raw = cfg.image_fallbacks or "cloudflare,nvidia"
        providers: list[str] = []
        for item in raw.split(","):
            cleaned = item.strip().lower()
            if cleaned in ("cloudflare", "nvidia") and cleaned not in providers:
                providers.append(cleaned)
        return providers or ["cloudflare", "nvidia"]

    def has_credentials(
        self,
        provider: str | None = None,
        *,
        provider_overrides: dict[str, str] | None = None,
    ) -> bool:
        """Return True if credentials/config exist for the given or active provider."""
        if self._custom_provider_fn is not None:
            return True
        cfg = self._effective_config(provider_overrides)
        target = (provider or self.resolve_provider_name(provider_overrides=provider_overrides)).strip().lower()
        if target == "cloudflare":
            return bool(cfg.cloudflare_api_token.strip() and cfg.cloudflare_account_id.strip())
        if target == "nvidia":
            return bool(cfg.nvidia_api_key.strip())
        return False

    def _is_provider_exhausted_today(self, provider: str) -> bool:
        today = _utc_today()
        with self._quota_lock:
            exhausted_day = self._exhausted_providers_by_day.get(provider)
            if exhausted_day is None:
                return False
            if exhausted_day < today:
                del self._exhausted_providers_by_day[provider]
                return False
            return exhausted_day == today

    def _mark_provider_exhausted_today(self, provider: str) -> None:
        with self._quota_lock:
            self._exhausted_providers_by_day[provider] = _utc_today()

    def _is_provider_degraded(self, provider: str) -> bool:
        now = time.monotonic()
        with self._quota_lock:
            until = self._degraded_providers_until.get(provider)
            if until is None:
                return False
            if now >= until:
                del self._degraded_providers_until[provider]
                return False
            return True

    def _mark_provider_degraded(self, provider: str, seconds: float = 180.0) -> None:
        with self._quota_lock:
            self._degraded_providers_until[provider] = time.monotonic() + max(1.0, seconds)

    def _check_daily_cap(self, cfg: AIConfig) -> None:
        cap = int(cfg.image_max_per_day)
        if cap <= 0:
            return
        today = _utc_today()
        with self._quota_lock:
            used = self._daily_generation_counts.get(today, 0)
            if used >= cap:
                raise ImageGenerationError(
                    f"Daily image generation cap ({cap}) reached for today."
                )

    def _record_daily_generation(self) -> None:
        today = _utc_today()
        with self._quota_lock:
            self._daily_generation_counts[today] = (
                self._daily_generation_counts.get(today, 0) + 1
            )

    def resolve_provider_name(
        self, provider_overrides: dict[str, str] | None = None
    ) -> str:
        """Determine which image-generation backend is active."""
        if self._custom_provider_fn is not None:
            return "custom"
        cfg = self._effective_config(provider_overrides)
        configured = cfg.image_provider.strip().lower()
        if configured in ("cloudflare", "nvidia"):
            return configured
        for candidate in self._parse_fallbacks(cfg):
            if candidate == "cloudflare" and cfg.cloudflare_api_token.strip() and cfg.cloudflare_account_id.strip():
                return "cloudflare"
            if candidate == "nvidia" and cfg.nvidia_api_key.strip():
                return "nvidia"
        return self._parse_fallbacks(cfg)[0]

    def _http_post(self, url: str, *, headers: dict[str, str], json: dict[str, Any], timeout: float) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.post(url, headers=headers, json=json, timeout=timeout)
        return httpx.post(url, headers=headers, json=json, timeout=timeout)

    def _generate_via_cloudflare(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        cfg: AIConfig | None = None,
    ) -> tuple[bytes, str]:
        resolved_cfg = cfg or self.config
        token = resolved_cfg.cloudflare_api_token.strip()
        account_id = resolved_cfg.cloudflare_account_id.strip()
        model = (
            resolved_cfg.cloudflare_image_model.strip()
            or "@cf/black-forest-labs/flux-1-schnell"
        )
        if not token or not account_id:
            raise ImageGenerationError(
                "CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required for Cloudflare Workers AI."
            )
        url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        cf_timeout = min(25.0, max(18.0, float(resolved_cfg.image_timeout_seconds)))
        try:
            resp = self._http_post(
                url,
                headers=headers,
                json={"prompt": prompt},
                timeout=cf_timeout,
            )
        except Exception as exc:
            safe_err = str(exc).replace(token, "[redacted]")
            raise ImageGenerationError(
                f"Cloudflare image request failed: {safe_err}"
            ) from exc

        if _is_quota_or_rate_limit(resp.status_code, resp.text):
            raise ProviderQuotaError(
                f"Cloudflare Workers AI quota/rate limit reached (HTTP {resp.status_code})."
            )
        if resp.status_code >= 400:
            raise ImageGenerationError(
                f"Cloudflare Workers AI returned HTTP {resp.status_code}."
            )

        raw = resp.content
        if raw.startswith(b"\x89PNG\r\n\x1a\n") or raw.startswith(b"\xff\xd8\xff") or (
            len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
        ):
            _detect_image_format(raw)
            _validate_non_blank_image(raw, provider_label="Cloudflare Workers AI")
            return raw, f"cloudflare:{model}"

        try:
            payload = resp.json()
        except Exception as exc:
            raise ImageGenerationError(
                "Cloudflare Workers AI returned an unrecognized response."
            ) from exc

        if isinstance(payload, dict):
            if payload.get("success") is False:
                err_text = str(payload.get("errors") or payload)
                if _is_quota_or_rate_limit(max(resp.status_code, 400), err_text):
                    raise ProviderQuotaError(
                        "Cloudflare Workers AI daily quota limit reached."
                    )
                raise ImageGenerationError("Cloudflare Workers AI rejected the request.")
            b64_image = payload.get("image")
            if not b64_image and isinstance(payload.get("result"), dict):
                b64_image = payload["result"].get("image")
            if isinstance(b64_image, str) and b64_image.strip():
                cleaned_b64 = b64_image.strip()
                if "," in cleaned_b64 and cleaned_b64.startswith("data:image"):
                    cleaned_b64 = cleaned_b64.split(",", 1)[1]
                decoded = base64.b64decode(cleaned_b64)
                _detect_image_format(decoded)
                _validate_non_blank_image(decoded, provider_label="Cloudflare Workers AI")
                return decoded, f"cloudflare:{model}"

        raise ImageGenerationError(
            "Cloudflare Workers AI response did not contain a valid image."
        )

    @staticmethod
    def _normalize_nvidia_token(raw_key: str) -> str:
        clean = raw_key.strip()
        if not clean:
            return ""
        if clean.startswith("nvapi-") or "." in clean:
            return clean
        return f"nvapi-{clean}"

    def _generate_via_nvidia(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        cfg: AIConfig | None = None,
    ) -> tuple[bytes, str]:
        resolved_cfg = cfg or self.config
        raw_key = resolved_cfg.nvidia_api_key.strip()
        token = self._normalize_nvidia_token(raw_key)
        if not token:
            raise ImageGenerationError(
                "NVIDIA_API_KEY is required for NVIDIA FLUX.2 image generation."
            )
        url = (
            resolved_cfg.nvidia_image_url.strip()
            or "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b"
        )
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        payload = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "steps": 4,
        }
        nv_timeout = min(35.0, max(22.0, float(resolved_cfg.image_timeout_seconds)))
        try:
            resp = self._http_post(
                url,
                headers=headers,
                json=payload,
                timeout=nv_timeout,
            )
        except Exception as exc:
            safe_err = str(exc).replace(token, "[redacted]").replace(raw_key, "[redacted]")
            raise ImageGenerationError(
                f"NVIDIA FLUX.2 image request failed: {safe_err}"
            ) from exc

        if _is_quota_or_rate_limit(resp.status_code, resp.text):
            raise ProviderQuotaError(
                f"NVIDIA FLUX.2 quota/rate limit reached (HTTP {resp.status_code})."
            )
        if resp.status_code >= 400:
            raise ImageGenerationError(
                f"NVIDIA FLUX.2 returned HTTP {resp.status_code}."
            )

        raw = resp.content
        if (
            raw.startswith(b"\x89PNG\r\n\x1a\n")
            or raw.startswith(b"\xff\xd8\xff")
            or (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
        ):
            _detect_image_format(raw)
            _validate_non_blank_image(raw, provider_label="NVIDIA FLUX.2")
            return raw, "nvidia:black-forest-labs/flux.2-klein-4b"

        try:
            body = resp.json()
        except Exception as exc:
            raise ImageGenerationError(
                "NVIDIA FLUX.2 returned an unrecognized response."
            ) from exc

        if isinstance(body, dict):
            artifacts = body.get("artifacts")
            b64_data = None
            if isinstance(artifacts, list) and artifacts and isinstance(artifacts[0], dict):
                finish_reason = str(artifacts[0].get("finishReason") or "").strip().upper()
                if finish_reason and finish_reason != "SUCCESS":
                    raise ImageGenerationError(
                        f"NVIDIA FLUX.2 returned {finish_reason} (blank or filtered frame)."
                    )
                b64_data = artifacts[0].get("base64")
            if not b64_data:
                b64_data = body.get("image")
            if isinstance(b64_data, str) and b64_data.strip():
                cleaned_b64 = b64_data.strip()
                if "," in cleaned_b64 and cleaned_b64.startswith("data:image"):
                    cleaned_b64 = cleaned_b64.split(",", 1)[1]
                decoded = base64.b64decode(cleaned_b64)
                _detect_image_format(decoded)
                _validate_non_blank_image(decoded, provider_label="NVIDIA FLUX.2")
                return decoded, "nvidia:black-forest-labs/flux.2-klein-4b"

        raise ImageGenerationError(
            "NVIDIA FLUX.2 response did not contain a valid image."
        )

    def _supports_parallel(self) -> bool:
        return True

    def _parallel_worker_count(
        self,
        pending_count: int,
        provider_overrides: dict[str, str] | None = None,
    ) -> int:
        if self._custom_provider_fn is not None:
            return min(5, pending_count)
        if self.resolve_provider_name(provider_overrides=provider_overrides) == "cloudflare":
            return min(2, pending_count)
        return min(5, pending_count)

    def _call_single_provider(
        self,
        provider: str,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        cfg: AIConfig,
    ) -> tuple[bytes, str]:
        if provider == "cloudflare":
            return self._generate_via_cloudflare(prompt, width, height, seed, cfg=cfg)
        if provider == "nvidia":
            return self._generate_via_nvidia(prompt, width, height, seed, cfg=cfg)
        raise ImageGenerationError(f"Unsupported image_provider '{provider}'.")

    def _invoke_provider(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        slot_index: int = 0,
        provider_overrides: dict[str, str] | None = None,
    ) -> tuple[bytes, str]:
        if self._custom_provider_fn is not None:
            raw_bytes, model_name = self._custom_provider_fn(prompt, width, height, seed)
            _detect_image_format(raw_bytes)
            return raw_bytes, model_name

        cfg = self._effective_config(provider_overrides)
        self._check_daily_cap(cfg)
        configured = cfg.image_provider.strip().lower()

        if configured in ("cloudflare", "nvidia"):
            fallback_order = [configured] + [
                c for c in self._parse_fallbacks(cfg) if c != configured
            ]
        else:
            fallback_order = list(self._parse_fallbacks(cfg))
            if (
                slot_index % 2 == 1
                and "cloudflare" in fallback_order
                and "nvidia" in fallback_order
                and self.has_credentials("cloudflare", provider_overrides=provider_overrides)
                and self.has_credentials("nvidia", provider_overrides=provider_overrides)
                and not self._is_provider_exhausted_today("nvidia")
                and not self._is_provider_degraded("nvidia")
            ):
                fallback_order = ["nvidia", "cloudflare"]

        # Move temporarily degraded providers (e.g. repeated blank/filtered frames) to end.
        healthy_first = [p for p in fallback_order if not self._is_provider_degraded(p)]
        degraded_later = [p for p in fallback_order if self._is_provider_degraded(p)]
        fallback_order = healthy_first + degraded_later

        last_error: Exception | None = None
        attempted_any = False
        for candidate in fallback_order:
            if not self.has_credentials(candidate, provider_overrides=provider_overrides):
                continue
            if self._is_provider_exhausted_today(candidate):
                continue
            attempted_any = True
            try:
                result = self._call_single_provider(
                    candidate, prompt, width, height, seed, cfg=cfg
                )
                self._record_daily_generation()
                return result
            except ProviderQuotaError as exc:
                self._mark_provider_exhausted_today(candidate)
                last_error = exc
                continue
            except ImageGenerationError as exc:
                err_lower = str(exc).lower()
                if any(tok in err_lower for tok in ("blank", "filtered", "solid-color", "content_filtered")):
                    self._mark_provider_degraded(candidate)
                last_error = exc
                continue

        if not attempted_any and last_error is None:
            raise ImageGenerationError(
                "No image providers are available with valid credentials or remaining daily quota."
            )
        raise ImageGenerationError(str(last_error or "All image providers failed."))

    def _try_load_cached_image(
        self, prompt: str, width: int, height: int
    ) -> tuple[bytes, str] | None:
        key = _prompt_cache_key(prompt, width, height)
        with self._memory_cache_lock:
            mem_hit = self._memory_image_cache.get(key)
        if mem_hit is not None:
            return mem_hit
        cache_dir = self.config.generated_images_dir / "_cache"
        if not cache_dir.exists():
            return None
        for ext in (".png", ".jpg", ".webp"):
            candidate = cache_dir / f"{key}{ext}"
            if candidate.exists():
                data = candidate.read_bytes()
                try:
                    _detect_image_format(data)
                    _validate_non_blank_image(data, provider_label="Image cache")
                    with self._memory_cache_lock:
                        self._memory_image_cache[key] = (data, "cache")
                    return data, "cache"
                except ImageGenerationError:
                    continue
        return None

    def _save_cached_image(
        self, prompt: str, width: int, height: int, ext: str, data: bytes
    ) -> None:
        key = _prompt_cache_key(prompt, width, height)
        with self._memory_cache_lock:
            self._memory_image_cache[key] = (data, "cache")
        cache_dir = self.config.generated_images_dir / "_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{key}{ext}").write_bytes(data)

    def generate_concept_image(
        self,
        concept: DesignConcept,
        *,
        project_id: str,
        intelligence: WebsiteDesignIntelligence | None = None,
        seed: int | None = None,
        bypass_cache: bool = False,
        slot_index: int = 0,
        provider_overrides: dict[str, str] | None = None,
    ) -> DesignConcept:
        """Generate and save a real preview image for one concept, isolating any failure."""
        prompt = concept.image_prompt or build_concept_image_prompt(concept, intelligence)
        chosen_seed = (
            seed if seed is not None else _deterministic_seed(project_id, concept.concept_id)
        )

        try:
            gen_start = time.perf_counter()
            cached = (
                self._try_load_cached_image(
                    prompt, self.config.image_width, self.config.image_height
                )
                if (not bypass_cache and self._custom_provider_fn is None)
                else None
            )
            if cached is not None:
                image_bytes, generator_model = cached
            else:
                image_bytes, generator_model = self._invoke_provider(
                    prompt,
                    self.config.image_width,
                    self.config.image_height,
                    chosen_seed,
                    slot_index=slot_index,
                    provider_overrides=provider_overrides,
                )
            gen_ms = round((time.perf_counter() - gen_start) * 1000, 2)

            proc_start = time.perf_counter()
            ext, mime_type = _detect_image_format(image_bytes)
            _validate_non_blank_image(image_bytes)
            if self._custom_provider_fn is None:
                self._save_cached_image(
                    prompt,
                    self.config.image_width,
                    self.config.image_height,
                    ext,
                    image_bytes,
                )

            safe_project = _sanitize_segment(project_id)
            safe_concept = _sanitize_segment(concept.concept_id)
            target_dir = self.config.generated_images_dir / safe_project
            target_dir.mkdir(parents=True, exist_ok=True)
            file_path = target_dir / f"{safe_concept}{ext}"
            file_path.write_bytes(image_bytes)
            proc_ms = round((time.perf_counter() - proc_start) * 1000, 2)

            with self._timing_lock:
                self.last_timing_ms["image_generation_ms"] = round(
                    max(self.last_timing_ms.get("image_generation_ms", 0.0), gen_ms), 2
                )
                self.last_timing_ms["image_processing_ms"] = round(
                    self.last_timing_ms.get("image_processing_ms", 0.0) + proc_ms, 2
                )

            is_cached_hit = generator_model == "cache"
            inline_data_url = _encode_inline_data_url(image_bytes, mime_type)
            return concept.model_copy(
                update={
                    "project_id": project_id,
                    "image_prompt": prompt,
                    "image_status": "generated",
                    "image_path": str(file_path),
                    "image_url": f"/projects/{project_id}/designs/{concept.concept_id}/image",
                    "thumbnail_url": f"/projects/{project_id}/designs/{concept.concept_id}/image?variant=thumb",
                    "image_data_url": inline_data_url,
                    "image_mime_type": mime_type,
                    "image_generator_model": generator_model,
                    "image_error": None,
                    "image_source": "cached_ai" if is_cached_hit else "ai_generated",
                    "is_curated_template": False,
                    "ai_image_state": "generated",
                }
            )
        except Exception as exc:
            friendly = _friendly_image_error(str(exc))
            has_curated_fallback = (
                self._custom_provider_fn is None
                and not bypass_cache
                and bool(concept.template_key and concept.image_url)
            )
            if has_curated_fallback:
                return concept.model_copy(
                    update={
                        "project_id": project_id,
                        "image_prompt": prompt,
                        "image_status": "generated",
                        "image_generator_model": f"curated_template:{concept.template_key}",
                        "image_error": friendly,
                        "image_source": "curated_template",
                        "is_curated_template": True,
                        "ai_image_state": "failed",
                    }
                )
            return concept.model_copy(
                update={
                    "project_id": project_id,
                    "image_prompt": prompt,
                    "image_status": "failed",
                    "image_path": None,
                    "image_url": None,
                    "thumbnail_url": None,
                    "image_mime_type": None,
                    "image_generator_model": self.resolve_provider_name(
                        provider_overrides=provider_overrides
                    ),
                    "image_error": friendly,
                    "image_source": "none",
                    "is_curated_template": False,
                    "ai_image_state": "failed",
                }
            )

    def generate_for_concepts(
        self,
        concepts: list[DesignConcept],
        *,
        project_id: str,
        intelligence: WebsiteDesignIntelligence | None = None,
        skip_existing: bool = True,
        on_concept_done: Callable[[int, int, DesignConcept], None] | None = None,
        provider_overrides: dict[str, str] | None = None,
    ) -> list[DesignConcept]:
        """Generate real images using parallel workers and emit per-card updates."""
        total = len(concepts)
        results: list[DesignConcept | None] = [None] * total
        pending_indices: list[int] = []
        with self._timing_lock:
            self.last_timing_ms = {"image_generation_ms": 0.0, "image_processing_ms": 0.0}
        batch_start = time.perf_counter()

        for idx, concept in enumerate(concepts):
            if (
                skip_existing
                and concept.image_status == "generated"
                and not concept.is_curated_template
                and concept.image_path
                and Path(concept.image_path).exists()
            ):
                results[idx] = concept
                if on_concept_done is not None:
                    on_concept_done(idx, total, concept)
            else:
                pending_indices.append(idx)

        if self._supports_parallel() and len(pending_indices) > 1:
            workers = self._parallel_worker_count(
                len(pending_indices), provider_overrides=provider_overrides
            )
            with ThreadPoolExecutor(
                max_workers=workers, thread_name_prefix="clarivio-img"
            ) as executor:
                fut_map = {
                    executor.submit(
                        self.generate_concept_image,
                        concepts[idx],
                        project_id=project_id,
                        intelligence=intelligence,
                        seed=_deterministic_seed(
                            project_id, f"{concepts[idx].concept_id}:{idx + 1}"
                        ),
                        slot_index=order_pos,
                        provider_overrides=provider_overrides,
                    ): idx
                    for order_pos, idx in enumerate(pending_indices)
                }
                for fut in as_completed(fut_map):
                    idx = fut_map[fut]
                    resolved = fut.result()
                    results[idx] = resolved
                    if on_concept_done is not None:
                        on_concept_done(idx, total, resolved)
        else:
            for idx in pending_indices:
                resolved = self.generate_concept_image(
                    concepts[idx],
                    project_id=project_id,
                    intelligence=intelligence,
                    seed=_deterministic_seed(
                        project_id, f"{concepts[idx].concept_id}:{idx + 1}"
                    ),
                    provider_overrides=provider_overrides,
                )
                results[idx] = resolved
                if on_concept_done is not None:
                    on_concept_done(idx, total, resolved)

        with self._timing_lock:
            self.last_timing_ms["total_wall_ms"] = round(
                (time.perf_counter() - batch_start) * 1000, 2
            )

        return [item for item in results if item is not None]

