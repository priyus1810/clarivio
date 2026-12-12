"""Tests for separate ImageGeneratorService, BriefAgent, and persistent versioned history."""

import json
from pathlib import Path
from types import SimpleNamespace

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

