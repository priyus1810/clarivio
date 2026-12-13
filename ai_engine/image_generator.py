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
import hashlib
from pathlib import Path
import re
import threading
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


_POLLINATIONS_LOCK = threading.Lock()
_NEXT_POLLINATIONS_READY_AT = 0.0
_HF_SPACE_LOCK = threading.Lock()
_HF_SPACE_COOLDOWN_UNTIL = 0.0
_HF_PUBLIC_SPACES = (
    ("black-forest-labs-flux-1-schnell", "infer"),
    ("tongyi-mai-z-image-turbo", "generate"),
)
_HORDE_POST_LOCK = threading.Lock()
_NEXT_HORDE_POST_AT = 0.0
_HORDE_MODELS_LOCK = threading.Lock()
_CACHED_HORDE_MODELS: list[str] = []
_CACHED_HORDE_MODELS_UNTIL = 0.0

_EXCLUDED_HORDE_TOKENS = (
    "inpaint",
    "furry",
    "hentai",
    "pony",
    "waifu",
    "yiff",
    "pixel",
    "babes",
    "orangemix",
    "noobai",
    "illustrious",
    "animagine",
    "counterfeit",
)
_PREFERRED_HORDE_TOKENS = (
    "icbinp",
    "dreamshaper",
    "absolutereality",
    "realistic",
    "deliberate",
    "epicrealism",
    "juggernaut",
    "albedobase",
    "stable_diffusion",
    "unstable",
    "aam",
    "blank canvas",
    "anygen",
    "realvis",
    "flux",
)


def _select_fast_ai_horde_models() -> list[str]:
    """Query live AI Horde model queue and pick fast non-anime general models."""
    global _CACHED_HORDE_MODELS, _CACHED_HORDE_MODELS_UNTIL
    now = time.monotonic()
    with _HORDE_MODELS_LOCK:
        if _CACHED_HORDE_MODELS and now < _CACHED_HORDE_MODELS_UNTIL:
            return list(_CACHED_HORDE_MODELS)

    fallback = ["ICBINP - I Can't Believe It's Not Photography", "Dreamshaper", "AbsoluteReality", "stable_diffusion"]
    try:
        resp = httpx.get(
            "https://aihorde.net/api/v2/status/models?type=image",
            timeout=httpx.Timeout(6.0, connect=3.0),
        )
        if resp.status_code >= 400:
            return fallback
        rows = resp.json()
        if not isinstance(rows, list):
            return fallback

        eligible = [
            m
            for m in rows
            if isinstance(m, dict)
            and int(m.get("count") or 0) >= 1
            and not any(bad in str(m.get("name", "")).lower() for bad in _EXCLUDED_HORDE_TOKENS)
        ]
        # Prefer fast SD1.5 general models first (zero-kudos fast path with k_euler), then XL models under <=45s ETA
        fast_sd15 = [
            m
            for m in eligible
            if "xl" not in str(m.get("name", "")).lower()
            and any(good in str(m.get("name", "")).lower() for good in _PREFERRED_HORDE_TOKENS)
            and float(m.get("eta") or 9999) <= 45.0
        ]
        fast_sd15.sort(key=lambda m: (float(m.get("eta") or 9999), -int(m.get("count") or 0)))

        photoreal = [
            m
            for m in eligible
            if any(good in str(m.get("name", "")).lower() for good in _PREFERRED_HORDE_TOKENS)
            and float(m.get("eta") or 9999) <= 45.0
        ]
        photoreal.sort(key=lambda m: (float(m.get("eta") or 9999), -int(m.get("count") or 0)))

        fast_any = [
            m
            for m in eligible
            if float(m.get("eta") or 9999) <= 25.0
        ]
        fast_any.sort(key=lambda m: (float(m.get("eta") or 9999), -int(m.get("count") or 0)))

        chosen: list[str] = []
        for item in [*fast_sd15, *photoreal, *fast_any]:
            name = str(item.get("name") or "").strip()
            if name and name not in chosen:
                chosen.append(name)
            if len(chosen) >= 5:
                break

        result = chosen or fallback
        with _HORDE_MODELS_LOCK:
            _CACHED_HORDE_MODELS = list(result)
            _CACHED_HORDE_MODELS_UNTIL = time.monotonic() + 45.0
        return result
    except Exception:
        return fallback


class ImageGeneratorService:
    """Generates and saves real preview images for CLARIVIO visual concepts."""

    def __init__(
        self,
        config: AIConfig = DEFAULT_CONFIG,
        provider_fn: ImageProviderCallable | None = None,
    ) -> None:
        self.config = config
        self._custom_provider_fn = provider_fn
        self._timing_lock = threading.Lock()
        self.last_timing_ms: dict[str, float] = {}

    def _effective_config(
        self, provider_overrides: dict[str, str] | None = None
    ) -> AIConfig:
        if not provider_overrides:
            return self.config
        from dataclasses import replace

        updates: dict[str, str] = {}
        if "huggingface" in provider_overrides or "hf_token" in provider_overrides:
            updates["hf_token"] = (
                provider_overrides.get("huggingface")
                or provider_overrides.get("hf_token")
                or ""
            ).strip()
        if (
            "pollinations" in provider_overrides
            or "pollinations_api_key" in provider_overrides
        ):
            updates["pollinations_api_key"] = (
                provider_overrides.get("pollinations")
                or provider_overrides.get("pollinations_api_key")
                or ""
            ).strip()
        if "local_sd" in provider_overrides or "local_sd_url" in provider_overrides:
            updates["local_sd_url"] = (
                provider_overrides.get("local_sd")
                or provider_overrides.get("local_sd_url")
                or ""
            ).strip()
        return replace(self.config, **updates) if updates else self.config

    def resolve_provider_name(
        self, provider_overrides: dict[str, str] | None = None
    ) -> str:
        """Determine which image-generation backend is active."""
        if self._custom_provider_fn is not None:
            return "custom"
        cfg = self._effective_config(provider_overrides)
        configured = cfg.image_provider.strip().lower()
        if configured != "auto":
            return configured
        if cfg.local_sd_url.strip():
            return "local_sd"
        if cfg.hf_token.strip():
            return "huggingface"
        return "pollinations"

    def _generate_via_local_sd(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        cfg: AIConfig | None = None,
    ) -> tuple[bytes, str]:
        resolved_cfg = cfg or self.config
        base = resolved_cfg.local_sd_url.strip().rstrip("/")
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
                url, json=payload, timeout=resolved_cfg.image_timeout_seconds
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
        self,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        cfg: AIConfig | None = None,
    ) -> tuple[bytes, str]:
        resolved_cfg = cfg or self.config
        token = resolved_cfg.hf_token.strip()
        if not token:
            raise ImageGenerationError("HF_TOKEN is required for Hugging Face images.")
        model = resolved_cfg.hf_image_model.strip()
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
                timeout=resolved_cfg.image_timeout_seconds,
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

    def _generate_via_hf_space(
        self, prompt: str, width: int, height: int, seed: int
    ) -> tuple[bytes, str]:
        """Try public zero-key HF Gradio Spaces using a cookie session when unthrottled."""
        global _HF_SPACE_COOLDOWN_UNTIL
        now = time.monotonic()
        with _HF_SPACE_LOCK:
            if now < _HF_SPACE_COOLDOWN_UNTIL:
                raise ImageGenerationError("Public Hugging Face Space temporarily in cooldown.")

        safe_seed = max(1, int(seed) % 2147483647)
        last_exc: Exception | None = None
        chosen_space, endpoint_name = _HF_PUBLIC_SPACES[safe_seed % len(_HF_PUBLIC_SPACES)]
        base = f"https://{chosen_space}.hf.space/gradio_api"
        try:
            with httpx.Client(
                timeout=httpx.Timeout(min(12.0, self.config.image_timeout_seconds), connect=4.5),
                follow_redirects=True,
            ) as client:
                if endpoint_name == "infer":
                    payload = {"data": [prompt, safe_seed, False, width, height, 4]}
                else:
                    payload = {"data": [prompt, f"{width}x{height} ( 3:2 )", safe_seed, 4, 1.0, False]}
                post_res = client.post(f"{base}/call/{endpoint_name}", json=payload)
                if post_res.status_code >= 400:
                    raise ImageGenerationError(f"HF Space HTTP {post_res.status_code}")
                event_id = post_res.json().get("event_id")
                if not event_id:
                    raise ImageGenerationError("HF Space returned no event_id.")
                sse_res = client.get(f"{base}/call/{endpoint_name}/{event_id}")
                if sse_res.status_code >= 400 or "event: error" in sse_res.text:
                    raise ImageGenerationError("HF Space quota limit reached.")
                match = re.search(r'"url":\s*"([^"]+)"', sse_res.text)
                if not match:
                    raise ImageGenerationError("HF Space returned no image URL.")
                img_res = client.get(match.group(1))
                if img_res.status_code >= 400:
                    raise ImageGenerationError(f"HF Space file HTTP {img_res.status_code}")
                _detect_image_format(img_res.content)
                return img_res.content, f"hf_space:{chosen_space}"
        except Exception as exc:
            last_exc = exc

        with _HF_SPACE_LOCK:
            _HF_SPACE_COOLDOWN_UNTIL = time.monotonic() + 300.0
        raise ImageGenerationError(str(last_exc or "Public Hugging Face Space failed."))

    def _generate_via_pollinations(
        self,
        prompt: str,
        width: int,
        height: int,
        seed: int,
        *,
        cfg: AIConfig | None = None,
    ) -> tuple[bytes, str]:
        global _NEXT_POLLINATIONS_READY_AT
        resolved_cfg = cfg or self.config
        api_key = resolved_cfg.pollinations_api_key.strip()
        # Strip characters like #/?% that can break URL-path query validation.
        url_safe_prompt = re.sub(r"[#/?%]+", " ", prompt)
        url_safe_prompt = " ".join(url_safe_prompt.split())[:320]
        encoded_prompt = quote(url_safe_prompt, safe="")
        safe_seed = max(1, int(seed) % 2147483647)

        headers: dict[str, str] = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
            configured_base = resolved_cfg.pollinations_base_url.strip().rstrip("/")
            base = (
                "https://gen.pollinations.ai/image"
                if "image.pollinations.ai" in configured_base
                else configured_base
            )
            url = (
                f"{base}/{encoded_prompt}"
                f"?model=flux&width={width}&height={height}&nologo=true&seed={safe_seed}"
            )
        else:
            base = resolved_cfg.pollinations_base_url.strip().rstrip("/")
            url = (
                f"{base}/{encoded_prompt}"
                f"?width={width}&height={height}&nologo=true&seed={safe_seed}"
            )

        max_wait = max(0.0, resolved_cfg.image_rate_limit_wait_seconds)
        attempts = 2 if api_key else 1

        for attempt in range(attempts):
            if not api_key:
                wait_needed = 0.0
                with _POLLINATIONS_LOCK:
                    now = time.monotonic()
                    if _NEXT_POLLINATIONS_READY_AT > now:
                        wait_needed = _NEXT_POLLINATIONS_READY_AT - now
                if wait_needed > min(1.5, max_wait):
                    raise ImageGenerationError(
                        "Public image service rate limit window active; keeping fast curated preview."
                    )
                if wait_needed > 0:
                    time.sleep(wait_needed)

            try:
                resp = httpx.get(
                    url,
                    headers=headers,
                    timeout=min(22.0, self.config.image_timeout_seconds) if not api_key else self.config.image_timeout_seconds,
                    follow_redirects=True,
                )
            except Exception as exc:
                if attempt < attempts - 1 and max_wait > 0:
                    time.sleep(1.5)
                    continue
                raise ImageGenerationError(
                    f"Image request failed: {exc}"
                ) from exc

            if resp.status_code in (402, 429, 503):
                delay = self._extract_retry_delay(resp)
                wait_seconds = (delay + 2.0) if delay is not None else min(46.0, max_wait or 46.0)
                with _POLLINATIONS_LOCK:
                    _NEXT_POLLINATIONS_READY_AT = max(
                        _NEXT_POLLINATIONS_READY_AT,
                        time.monotonic() + wait_seconds,
                    )
                if attempt < attempts - 1 and wait_seconds <= max_wait:
                    time.sleep(wait_seconds)
                    continue
                raise ImageGenerationError(
                    f"Image service rate limited (HTTP {resp.status_code})."
                )

            if resp.status_code >= 400:
                raise ImageGenerationError(
                    f"Image service returned HTTP {resp.status_code}: {resp.text[:160]}"
                )

            _detect_image_format(resp.content)
            if not api_key:
                with _POLLINATIONS_LOCK:
                    _NEXT_POLLINATIONS_READY_AT = max(
                        _NEXT_POLLINATIONS_READY_AT,
                        time.monotonic() + 46.0,
                    )
            return resp.content, "pollinations:flux"

        raise ImageGenerationError("Image generation rate limited right now.")

    def _generate_via_ai_horde(
        self, prompt: str, width: int, height: int, seed: int
    ) -> tuple[bytes, str]:
        """Generate real diffusion images via public zero-key AI Horde with staggered POST pacing."""
        global _NEXT_HORDE_POST_AT
        # AI Horde anonymous zero-kudos fast budget accepts 512x384 / 512x512 with k_euler & steps<=12 cleanly.
        horde_w = 512
        horde_h = 384 if width >= height else 512
        headers = {
            "apikey": "0000000000",
            "Client-Agent": "clarivio:2.0:design-preview",
        }
        horde_models = _select_fast_ai_horde_models()
        payload = {
            "prompt": prompt[:500],
            "params": {
                "width": horde_w,
                "height": horde_h,
                "steps": 12,
                "sampler_name": "k_euler",
                "n": 1,
                "seed": str(max(1, int(seed) % 2147483647)),
            },
            "models": horde_models,
            "nsfw": False,
            "r2": True,
        }

        gen_id: str | None = None
        for post_attempt in range(3):
            with _HORDE_POST_LOCK:
                now = time.monotonic()
                if _NEXT_HORDE_POST_AT > now:
                    time.sleep(_NEXT_HORDE_POST_AT - now)
                _NEXT_HORDE_POST_AT = time.monotonic() + 0.68
            try:
                post_resp = httpx.post(
                    "https://aihorde.net/api/v2/generate/async",
                    headers=headers,
                    json=payload,
                    timeout=httpx.Timeout(10.0, connect=4.5),
                )
            except Exception as exc:
                if post_attempt == 2:
                    raise ImageGenerationError(f"AI Horde submit failed: {exc}") from exc
                time.sleep(0.8)
                continue

            if post_resp.status_code == 429:
                time.sleep(1.1)
                continue
            if post_resp.status_code >= 400:
                raise ImageGenerationError(
                    f"AI Horde returned HTTP {post_resp.status_code}: {post_resp.text[:140]}"
                )
            gen_id = post_resp.json().get("id")
            if gen_id:
                break

        if not gen_id:
            raise ImageGenerationError("AI Horde did not return a generation job id.")

        deadline = time.monotonic() + min(52.0, max(35.0, float(self.config.image_timeout_seconds) * 2.3))
        poll_idx = 0
        while time.monotonic() < deadline:
            time.sleep(1.8)
            poll_idx += 1
            try:
                chk_resp = httpx.get(
                    f"https://aihorde.net/api/v2/generate/check/{gen_id}",
                    headers=headers,
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if chk_resp.status_code >= 400:
                    continue
                chk_data = chk_resp.json()
            except Exception:
                continue

            if chk_data.get("faulted"):
                raise ImageGenerationError("AI Horde worker faulted during generation.")
            if chk_data.get("is_possible") is False:
                raise ImageGenerationError("AI Horde reported no eligible workers currently online.")
            wait_est = float(chk_data.get("wait_time") or 0)
            if (
                poll_idx >= 5
                and not chk_data.get("processing")
                and not chk_data.get("finished")
                and wait_est > 180.0
            ):
                raise ImageGenerationError(
                    f"Public AI Horde queue busy (~{int(wait_est)}s wait). Click Retry or add an API key in Settings."
                )
            if chk_data.get("done") or chk_data.get("finished"):
                status_resp = httpx.get(
                    f"https://aihorde.net/api/v2/generate/status/{gen_id}",
                    headers=headers,
                    timeout=httpx.Timeout(10.0, connect=4.0),
                )
                status_resp.raise_for_status()
                gens = status_resp.json().get("generations") or []
                if not gens or not gens[0].get("img"):
                    raise ImageGenerationError("AI Horde finished without an image payload.")
                raw_img = gens[0]["img"]
                model_used = str(gens[0].get("model") or "stable_diffusion")
                if str(raw_img).startswith("http"):
                    img_resp = httpx.get(
                        str(raw_img),
                        timeout=httpx.Timeout(12.0, connect=4.5),
                        follow_redirects=True,
                    )
                    img_resp.raise_for_status()
                    img_bytes = img_resp.content
                else:
                    img_bytes = base64.b64decode(str(raw_img))
                _detect_image_format(img_bytes)
                return img_bytes, f"aihorde:{model_used}"

        raise ImageGenerationError("AI Horde generation exceeded 45s limit.")

    def _supports_parallel(self) -> bool:
        return True

    def _parallel_worker_count(self, pending_count: int) -> int:
        if self._custom_provider_fn is not None:
            return min(5, pending_count)
        return min(5, pending_count)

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
        provider = self.resolve_provider_name(provider_overrides=provider_overrides)
        if provider == "local_sd":
            return self._generate_via_local_sd(prompt, width, height, seed, cfg=cfg)
        if provider == "huggingface":
            return self._generate_via_huggingface(prompt, width, height, seed, cfg=cfg)
        if provider == "hf_space":
            return self._generate_via_hf_space(prompt, width, height, seed)
        if provider == "ai_horde":
            return self._generate_via_ai_horde(prompt, width, height, seed)
        if provider == "pollinations":
            configured = cfg.image_provider.strip().lower()
            has_pol_key = bool(cfg.pollinations_api_key.strip())
            if has_pol_key or configured == "pollinations":
                return self._generate_via_pollinations(prompt, width, height, seed, cfg=cfg)
            # Zero-key auto fan-out (<60s target):
            # Slot 0 takes fast Pollinations (~6s) while slots 1..4 run staggered on AI Horde (~18-35s).
            if slot_index == 0:
                try:
                    return self._generate_via_pollinations(prompt, width, height, seed, cfg=cfg)
                except ImageGenerationError:
                    return self._generate_via_ai_horde(prompt, width, height, seed)
            try:
                return self._generate_via_ai_horde(prompt, width, height, seed)
            except ImageGenerationError:
                with _POLLINATIONS_LOCK:
                    pol_ready = time.monotonic() >= _NEXT_POLLINATIONS_READY_AT
                if pol_ready:
                    return self._generate_via_pollinations(prompt, width, height, seed, cfg=cfg)
                raise
        raise ImageGenerationError(f"Unsupported image_provider '{provider}'.")

    def _try_load_cached_image(
        self, prompt: str, width: int, height: int
    ) -> tuple[bytes, str] | None:
        cache_dir = self.config.generated_images_dir / "_cache"
        if not cache_dir.exists():
            return None
        key = _prompt_cache_key(prompt, width, height)
        for ext in (".png", ".jpg", ".webp"):
            candidate = cache_dir / f"{key}{ext}"
            if candidate.exists():
                data = candidate.read_bytes()
                try:
                    _detect_image_format(data)
                    return data, "cache"
                except ImageGenerationError:
                    continue
        return None

    def _save_cached_image(
        self, prompt: str, width: int, height: int, ext: str, data: bytes
    ) -> None:
        cache_dir = self.config.generated_images_dir / "_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        key = _prompt_cache_key(prompt, width, height)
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
            return concept.model_copy(
                update={
                    "project_id": project_id,
                    "image_prompt": prompt,
                    "image_status": "generated",
                    "image_path": str(file_path),
                    "image_url": f"/projects/{project_id}/designs/{concept.concept_id}/image",
                    "thumbnail_url": f"/projects/{project_id}/designs/{concept.concept_id}/image?variant=thumb",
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
            workers = self._parallel_worker_count(len(pending_indices))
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

