"""Tests for separate ImageGeneratorService, BriefAgent, and persistent versioned history."""

import base64
from datetime import date, timedelta
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from ai_engine.agents.advisor_agent import AdvisorResult
from ai_engine.agents.ambiguity_detector import AmbiguityDetectionResult
from ai_engine.agents.brief_agent import BriefAgent
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.config import AIConfig
from ai_engine.image_generator import ImageGeneratorService
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClarityDimension,
    ClarificationQuestion,
    ClientMessage,
    ColorPaletteRecommendation,
    DeliverableItem,
    DesignConcept,
    DesignRecommendations,
    DesignSuite,
    EvidenceQuote,
    FreelancerSuggestion,
    OldVsNewComparison,
    ProjectAnalysisOutput,
    ProjectClarityAnalysis,
    RequirementItem,
    TypographyRecommendation,
    WebsiteDesignIntelligence,
)

# Valid minimal 1x1 PNG binary header + IHDR + IDAT + IEND bytes
_MINIMAL_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _sample_concept(concept_id: str = "concept_1", name: str = "Clean Dental UI") -> DesignConcept:
    return DesignConcept(
        concept_id=concept_id,
        name=name,
        fit_reason="Clear booking conversion flow.",
        layout_blueprint=["Hero + Book CTA", "Doctors", "Reviews", "Contact"],
        color_palette=ColorPaletteRecommendation(
            primary_hex="#0F4C81",
            secondary_hex="#F1F5F9",
            accent_hex="#14B8A6",
            background_hex="#FFFFFF",
            text_hex="#0F172A",
            mood_explanation="Calm clinical palette.",
        ),
        typography=TypographyRecommendation(
            heading_font="Plus Jakarta Sans",
            body_font="Inter",
            pairing_rationale="Readable sans-serif pairing.",
        ),
        style_tags=["clinical", "clean"],
        prompt_or_template_notes="Bright clean dental clinic homepage.",
    )


def test_image_generator_saves_real_image_and_isolates_failures(tmp_path):
    """Valid images persist to disk; invalid/failed responses never substitute placeholders."""
    config = AIConfig(generated_images_dir=tmp_path / "images")

    def ok_provider(prompt: str, w: int, h: int, seed: int) -> tuple[bytes, str]:
        return _MINIMAL_PNG_BYTES, "test-image-model"

    service_ok = ImageGeneratorService(config=config, provider_fn=ok_provider)
    concepts = service_ok.generate_for_concepts(
        [_sample_concept("concept_1")], project_id="proj_img"
    )
    assert concepts[0].image_status == "generated"
    assert concepts[0].image_path is not None
    assert Path(concepts[0].image_path).exists()
    assert Path(concepts[0].image_path).read_bytes().startswith(b"\x89PNG")
    assert concepts[0].image_url == "/projects/proj_img/designs/concept_1/image"

    # Non-image JSON/HTML payload must be rejected and marked failed (no placeholder!)
    def bad_provider(prompt: str, w: int, h: int, seed: int) -> tuple[bytes, str]:
        return b'{"error": "not an image"}', "bad-model"

    service_fail = ImageGeneratorService(config=config, provider_fn=bad_provider)
    failed = service_fail.generate_for_concepts(
        [_sample_concept("concept_2")], project_id="proj_img"
    )
    assert failed[0].image_status == "failed"
    assert failed[0].image_path is None
    assert failed[0].image_url is None
    assert failed[0].image_error is not None


def test_persistent_versioned_history_across_restarts(tmp_path):
    """All report versions (v1, v2) persist to disk and remain individually accessible."""
    storage_file = tmp_path / "projects.json"
    store = ProjectMemoryStore(storage_path=storage_file)

    msg1 = ClientMessage(message_id="msg_1", sender="client", text="Need dental booking site.")
    msg2 = ClientMessage(message_id="msg_2", sender="client", text="Budget is $3,000.")

    palette = _sample_concept().color_palette
    typo = _sample_concept().typography
    suite = DesignSuite(
        intelligence=WebsiteDesignIntelligence(
            website_type="Dental Clinic",
            primary_purpose="Book appointments",
            target_audience="Patients",
            key_user_actions=["Book appointment"],
        ),
        recommendations=DesignRecommendations(
            layout_structure=["Hero", "Booking"],
            color_palette=palette,
            typography=typo,
            visual_style_direction="Clean clinical UI.",
            ui_components_to_prioritize=["Booking Form"],
        ),
        concepts=[_sample_concept(f"concept_{i}", f"Theme {i}") for i in range(1, 6)],
    )
    clarity = ProjectClarityAnalysis(
        overall_score=40,
        overall_level="partial",
        dimensions=[
            ClarityDimension(dimension=d, score=40, level="partial")
            for d in CLARITY_DIMENSIONS
        ],
    )

    v1 = ProjectAnalysisOutput(
        project_id="proj_hist",
        analysis_version=1,
        model_used="qwen3.5:4b",
        message_history=[msg1],
        summary="Initial dental clinic request.",
        requirements=[
            RequirementItem(
                id="req_1",
                category="features",
                title="Online booking",
                description="Book appointments.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_1", quote="dental booking site")],
            )
        ],
        clarity=clarity,
        design=suite,
    )
    v2 = v1.model_copy(
        update={
            "analysis_version": 2,
            "message_history": [msg1, msg2],
            "summary": "Dental clinic site with $3,000 budget.",
        }
    )

    store.save_analysis(v1)
    store.save_analysis(v2)

    # Simulate process restart by loading a fresh ProjectMemoryStore from disk
    reloaded = ProjectMemoryStore(storage_path=storage_file)
    history = reloaded.get_history("proj_hist")
    assert history is not None
    assert history.total_reports == 2
    assert [r.report_version for r in history.reports] == [1, 2]
    assert [m.message_id for m in history.message_history] == ["msg_1", "msg_2"]
    assert reloaded.get_report_version("proj_hist", 1).summary == "Initial dental clinic request."
    assert reloaded.get_report_version("proj_hist", 2).summary == "Dental clinic site with $3,000 budget."


def test_brief_agent_builds_consolidated_report_from_existing_outputs():
    """BriefAgent synthesizes Page 5 Project Brief without inventing budgets/deadlines."""

    class _BriefStub:
        def list(self):
            return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

        def chat(self, **kwargs):
            return SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "executive_overview": "Client requests a dental booking website; budget and deadline remain open.",
                            "recommended_next_steps": [
                                "Confirm target budget range",
                                "Clarify launch timeline",
                            ],
                        }
                    )
                )
            )

    extraction = RequirementExtractionResult(
        summary="Dental clinic booking website.",
        requirements=[
            RequirementItem(
                id="req_1",
                category="features",
                title="Appointment booking",
                description="Patients book slots online.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_1", quote="appointment booking")],
            ),
            RequirementItem(
                id="req_2",
                category="budget",
                title="Project budget",
                description="Not stated yet.",
                status="missing",
            ),
        ],
        clarity=ProjectClarityAnalysis(
            overall_score=30,
            overall_level="partial",
            dimensions=[
                ClarityDimension(dimension=d, score=30 if d == "features" else 0, level="partial" if d == "features" else "missing")
                for d in CLARITY_DIMENSIONS
            ],
        ),
    )
    palette = _sample_concept().color_palette
    typo = _sample_concept().typography
    design = DesignSuite(
        intelligence=WebsiteDesignIntelligence(
            website_type="Dental Clinic Website",
            primary_purpose="Book patient appointments online",
            target_audience="Local patients",
            key_user_actions=["Book appointment"],
        ),
        recommendations=DesignRecommendations(
            layout_structure=["Hero", "Booking"],
            color_palette=palette,
            typography=typo,
            visual_style_direction="Calm clinical design.",
            ui_components_to_prioritize=["Booking Form"],
        ),
        concepts=[_sample_concept(f"concept_{i}", f"Theme {i}") for i in range(1, 6)],
    )

    brief = BriefAgent(model_client=OllamaModelClient(client=_BriefStub())).build(
        project_id="proj_brief",
        report_version=1,
        extraction=extraction,
        ambiguity=AmbiguityDetectionResult(),
        advisor=AdvisorResult(
            clarification_questions=[
                ClarificationQuestion(
                    id="q_1",
                    target_area="budget",
                    question="What is your target budget?",
                    why_it_matters="Scopes features.",
                    priority="high",
                )
            ],
            freelancer_suggestions=[
                FreelancerSuggestion(
                    id="sug_1",
                    category="scope_protection",
                    title="Confirm booking tool",
                    recommendation="Check calendar sync needs.",
                    rationale="Avoids custom EHR surprises.",
                )
            ],
        ),
        deliverables=[
            DeliverableItem(
                id="deliv_1",
                title="Booking Form",
                description="Patient booking flow.",
                category="features",
                client_confirmed=True,
                freelancer_completed=False,
                origin="client_confirmed",
                client_evidence=[EvidenceQuote(message_id="msg_1", quote="appointment booking")],
            )
        ],
        design=design,
        comparison=OldVsNewComparison(has_previous_analysis=False),
    )

    assert brief.project_id == "proj_brief"
    assert brief.report_version == 1
    assert "Not confirmed yet." in brief.budget_and_timeline_status
    assert "Appointment booking" in brief.confirmed_scope_highlights[0]
    assert "# Project Brief — proj_brief (v1)" in brief.markdown_report


@pytest.mark.live
def test_live_image_generator_creates_real_image_file(tmp_path):
    """Live test: separate image-generation service produces a real image file on disk."""
    config = AIConfig(
        generated_images_dir=tmp_path / "live_images",
        image_width=512,
        image_height=384,
        image_rate_limit_wait_seconds=60.0,
    )
    service = ImageGeneratorService(config=config)
    concept = _sample_concept("concept_live_img", "Calm Clinical Sky")
    updated = service.generate_concept_image(concept, project_id="proj_live_img")

    assert updated.image_status == "generated", f"Image failed: {updated.image_error}"
    assert updated.image_path is not None
    saved = Path(updated.image_path)
    assert saved.exists()
    raw = saved.read_bytes()
    assert len(raw) > 2000
    assert raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG")


def test_cloudflare_base64_json_success(tmp_path):
    """Cloudflare Workers AI returns base64 JSON ('image' or 'result.image') and saves PNG."""
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"url": str(request.url), "auth": request.headers.get("authorization")})
        b64 = base64.b64encode(_MINIMAL_PNG_BYTES).decode("ascii")
        return httpx.Response(200, json={"result": {"image": b64}, "success": True})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "cf_b64",
        image_provider="cloudflare",
        cloudflare_api_token="cf-test-token-secret",
        cloudflare_account_id="acct-123",
        cloudflare_image_model="@cf/black-forest-labs/flux-1-schnell",
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)
    updated = service.generate_concept_image(
        _sample_concept("c_cf_b64", "Editorial Bakery"),
        project_id="proj_cf_1",
        bypass_cache=True,
    )
    assert updated.image_status == "generated"
    assert updated.image_generator_model == "cloudflare:@cf/black-forest-labs/flux-1-schnell"
    assert Path(updated.image_path).read_bytes() == _MINIMAL_PNG_BYTES
    assert len(calls) == 1
    assert "/accounts/acct-123/ai/run/@cf/black-forest-labs/flux-1-schnell" in calls[0]["url"]
    assert calls[0]["auth"] == "Bearer cf-test-token-secret"


def test_cloudflare_binary_png_success(tmp_path):
    """Cloudflare Workers AI Stable Diffusion models return raw binary PNG bytes."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=_MINIMAL_PNG_BYTES,
            headers={"Content-Type": "image/png"},
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "cf_bin",
        image_provider="cloudflare",
        cloudflare_api_token="cf-test-token",
        cloudflare_account_id="acct-456",
        cloudflare_image_model="@cf/stabilityai/stable-diffusion-xl-base-1.0",
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)
    updated = service.generate_concept_image(
        _sample_concept("c_cf_bin", "Clean Studio"),
        project_id="proj_cf_2",
        bypass_cache=True,
    )
    assert updated.image_status == "generated"
    assert updated.image_mime_type == "image/png"
    assert Path(updated.image_path).read_bytes() == _MINIMAL_PNG_BYTES


def test_fallback_chain_429_remembers_quota_and_skips_until_utc_midnight(tmp_path):
    """HTTP 429 on Cloudflare falls back to NVIDIA FLUX.2 and skips Cloudflare for the rest of UTC day."""
    called_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        called_hosts.append(host)
        if host == "api.cloudflare.com":
            return httpx.Response(429, json={"errors": [{"message": "Daily limit reached"}]})
        if host == "ai.api.nvidia.com":
            return httpx.Response(
                200,
                json={"artifacts": [{"base64": base64.b64encode(_MINIMAL_PNG_BYTES).decode("ascii"), "finishReason": "SUCCESS"}]},
            )
        return httpx.Response(500, text="unexpected")

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "cf_429",
        image_provider="auto",
        image_fallbacks="cloudflare,nvidia",
        cloudflare_api_token="cf-token",
        cloudflare_account_id="acct-789",
        nvidia_api_key="nvapi-test-token",
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)

    first = service.generate_concept_image(
        _sample_concept("c_1", "Concept One"),
        project_id="proj_429",
        bypass_cache=True,
    )
    assert first.image_status == "generated"
    assert first.image_generator_model.startswith("nvidia:")
    assert called_hosts == ["api.cloudflare.com", "ai.api.nvidia.com"]

    # Second distinct concept on the same UTC day must skip Cloudflare completely
    called_hosts.clear()
    second = service.generate_concept_image(
        _sample_concept("c_2", "Concept Two"),
        project_id="proj_429",
        bypass_cache=True,
    )
    assert second.image_status == "generated"
    assert called_hosts == ["ai.api.nvidia.com"]


def test_missing_credentials_skips_unconfigured_providers(tmp_path):
    """Providers without credentials are skipped cleanly; raises clean failure if none remain."""
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "missing_creds",
        image_provider="auto",
        image_fallbacks="cloudflare,nvidia",
        cloudflare_api_token="",
        cloudflare_account_id="",
        nvidia_api_key="",
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)
    assert service.has_credentials("cloudflare") is False
    assert service.has_credentials("nvidia") is False

    res = service.generate_concept_image(
        _sample_concept("c_missing", "Missing Creds UI"),
        project_id="proj_missing",
        bypass_cache=True,
    )
    assert called is False
    assert res.image_status == "failed"
    assert res.image_url is None


def test_all_providers_fail_marks_failed_without_leaking_token(tmp_path):
    """If every provider fails, image_status='failed' and secret tokens never appear in errors."""
    secret_tok = "cf-super-secret-token-never-leak"
    nv_secret = "nvapi-super-secret-never-leak"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.cloudflare.com":
            return httpx.Response(502, text="bad gateway")
        if request.url.host == "ai.api.nvidia.com":
            return httpx.Response(503, text="nvidia unavailable")
        return httpx.Response(503, text="unavailable")

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "all_fail",
        image_provider="auto",
        image_fallbacks="cloudflare,nvidia",
        cloudflare_api_token=secret_tok,
        cloudflare_account_id="acct-fail",
        nvidia_api_key=nv_secret,
        image_rate_limit_wait_seconds=0.0,
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)
    res = service.generate_concept_image(
        _sample_concept("c_fail", "All Fail UI"),
        project_id="proj_all_fail",
        bypass_cache=True,
    )
    assert res.image_status == "failed"
    assert res.image_path is None
    assert secret_tok not in (res.image_error or "")
    assert nv_secret not in (res.image_error or "")


def test_prompt_cache_and_daily_max_cap_and_health(tmp_path):
    """Prompt hash cache avoids duplicate API calls and CLARIVIO_IMAGE_MAX_PER_DAY caps spend."""
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        api_calls += 1
        return httpx.Response(200, content=_MINIMAL_PNG_BYTES, headers={"Content-Type": "image/png"})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "cap_cache",
        image_provider="auto",
        image_fallbacks="cloudflare",
        image_max_per_day=1,
        cloudflare_api_token="cf-secret",
        cloudflare_account_id="acct-cap",
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)
    assert service.resolve_provider_name() == "cloudflare"
    assert service.has_credentials("cloudflare") is True

    # First call uses 1 of 1 daily quota
    c1 = service.generate_concept_image(_sample_concept("c1", "Same Style"), project_id="proj_cap")
    assert c1.image_status == "generated"
    assert api_calls == 1

    # Same concept prompt hits cache -> 0 new API calls
    c1_repeat = service.generate_concept_image(_sample_concept("c1_dup", "Same Style"), project_id="proj_cap")
    assert c1_repeat.image_status == "generated"
    assert api_calls == 1

    # New prompt exceeds CLARIVIO_IMAGE_MAX_PER_DAY=1 -> fails cleanly without calling API
    c2 = service.generate_concept_image(_sample_concept("c2", "Different Style"), project_id="proj_cap")
    assert c2.image_status == "failed"
    assert api_calls == 1


def test_uses_both_cloudflare_and_nvidia_with_fallback_and_caps_concurrency(tmp_path):
    """Batch generation distributes slots across Cloudflare + NVIDIA FLUX.2 and falls back cleanly."""
    called_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        called_hosts.append(host)
        if host == "ai.api.nvidia.com":
            assert request.headers["authorization"].startswith("Bearer nvapi-")
            return httpx.Response(
                200,
                json={"artifacts": [{"base64": base64.b64encode(_MINIMAL_PNG_BYTES).decode("ascii"), "finishReason": "SUCCESS"}]},
            )
        if host == "api.cloudflare.com":
            return httpx.Response(200, content=_MINIMAL_PNG_BYTES, headers={"Content-Type": "image/png"})
        return httpx.Response(500, text="unexpected")

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = AIConfig(
        generated_images_dir=tmp_path / "both_providers",
        image_provider="auto",
        image_fallbacks="cloudflare,nvidia",
        cloudflare_api_token="cf-token",
        cloudflare_account_id="acct-fb",
        nvidia_api_key="RAW_NVIDIA_SUFFIX_WITHOUT_PREFIX",
        image_rate_limit_wait_seconds=0.0,
    )
    service = ImageGeneratorService(config=cfg, http_client=mock_client)
    concepts = [
        _sample_concept("c_1", "Concept 1"),
        _sample_concept("c_2", "Concept 2"),
    ]
    resolved = service.generate_for_concepts(concepts, project_id="proj_both")
    assert all(c.image_status == "generated" for c in resolved)
    models = {c.image_generator_model for c in resolved}
    assert any(m.startswith("cloudflare:") for m in models)
    assert any(m.startswith("nvidia:") for m in models)

    # Explicit cloudflare mode falls back cleanly to nvidia when cloudflare errors
    cfg_cf = AIConfig(
        generated_images_dir=tmp_path / "cf_fallback_chain",
        image_provider="cloudflare",
        image_fallbacks="cloudflare,nvidia",
        cloudflare_api_token="cf-token",
        cloudflare_account_id="acct-fb",
        nvidia_api_key="nvapi-token",
    )
    def cf_fail_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.cloudflare.com":
            return httpx.Response(500, text="cloudflare failing")
        return httpx.Response(
            200,
            json={"artifacts": [{"base64": base64.b64encode(_MINIMAL_PNG_BYTES).decode("ascii")}]},
        )

    cf_service = ImageGeneratorService(
        config=cfg_cf,
        http_client=httpx.Client(transport=httpx.MockTransport(cf_fail_handler)),
    )
    assert cf_service._parallel_worker_count(5) == 2
    fb_res = cf_service.generate_concept_image(
        _sample_concept("c_fb", "Cloudflare Chain Test"),
        project_id="proj_cf_chain",
        bypass_cache=True,
    )
    assert fb_res.image_status == "generated"
    assert fb_res.image_generator_model == "nvidia:black-forest-labs/flux.2-klein-4b"

    # Unsupported legacy provider names are filtered out / rejected cleanly
    assert cf_service.has_credentials("huggingface") is False
    assert cf_service.has_credentials("pollinations") is False
    assert cf_service.has_credentials("local_sd") is False
    assert cf_service.has_credentials("ai_horde") is False
    assert cf_service._parse_fallbacks(
        AIConfig(image_fallbacks="huggingface,pollinations,ai_horde,local_sd")
    ) == ["cloudflare", "nvidia"]


def test_nvidia_black_or_filtered_image_rejected_and_falls_back_to_cloudflare(tmp_path):
    """NVIDIA CONTENT_FILTERED or solid-black 64x64 images are rejected and fall back to Cloudflare."""
    from io import BytesIO
    from PIL import Image, ImageDraw
    from ai_engine.image_generator import ImageGenerationError, _validate_non_blank_image

    black_buf = BytesIO()
    Image.new("RGB", (64, 64), (0, 0, 0)).save(black_buf, format="PNG")
    black_png = black_buf.getvalue()

    color_buf = BytesIO()
    color_img = Image.new("RGB", (64, 64), (245, 240, 235))
    draw = ImageDraw.Draw(color_img)
    draw.rectangle([8, 8, 56, 32], fill=(109, 31, 53))
    color_img.save(color_buf, format="PNG")
    real_png = color_buf.getvalue()

    with pytest.raises(ImageGenerationError):
        _validate_non_blank_image(black_png, provider_label="NVIDIA FLUX.2")
    _validate_non_blank_image(real_png, provider_label="Cloudflare Workers AI")

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if request.url.host == "ai.api.nvidia.com":
            return httpx.Response(
                200,
                json={
                    "artifacts": [
                        {
                            "base64": base64.b64encode(black_png).decode("ascii"),
                            "finishReason": "CONTENT_FILTERED",
                        }
                    ]
                },
            )
        if request.url.host == "api.cloudflare.com":
            return httpx.Response(
                200,
                content=real_png,
                headers={"Content-Type": "image/png"},
            )
        return httpx.Response(500)

    cfg = AIConfig(
        generated_images_dir=tmp_path / "black_guard",
        image_provider="nvidia",
        image_fallbacks="nvidia,cloudflare",
        cloudflare_api_token="cf-token",
        cloudflare_account_id="acct-id",
        nvidia_api_key="nvapi-token",
    )
    service = ImageGeneratorService(
        config=cfg, http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    res = service.generate_concept_image(
        _sample_concept("c_black_fallback", "Restaurant Menu"),
        project_id="proj_black",
        bypass_cache=True,
    )
    assert res.image_status == "generated"
    assert res.image_generator_model.startswith("cloudflare:")
    assert calls == ["ai.api.nvidia.com", "api.cloudflare.com"]



