"""Phase 7 end-to-end tests for ClarivioOrchestrator and FastAPI HTTP API (Features 17-18)."""

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from ai_engine.api import create_app
from ai_engine.config import AIConfig
from ai_engine.image_generator import ImageGeneratorService
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient
from ai_engine.orchestrator import ClarivioOrchestrator
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ProjectAnalysisOutput,
    quote_exists_in_messages,
)

_MINIMAL_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _RoutingStubOllamaClient:
    """Stub Ollama client returning realistic JSON responses per pipeline stage."""

    def __init__(self, *, healthy: bool = True) -> None:
        self._healthy = healthy
        self._turn = 1

    def list(self):
        if not self._healthy:
            raise ConnectionError("Ollama unavailable")
        return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

    def chat(self, *, messages, **kwargs):
        if not self._healthy:
            raise ConnectionError("Ollama unavailable")

        system_text = messages[0]["content"]
        user_text = messages[-1]["content"]
        is_followup = "msg_2" in user_text

        if "Requirement" in user_text or "all 6 clarity dimensions" in user_text:
            payload = self._extraction_payload(is_followup)
        elif "vague terms" in user_text:
            payload = self._ambiguity_payload(is_followup)
        elif "clarification_questions" in user_text:
            payload = self._advisor_payload(is_followup)
        elif "deliverables checklist" in user_text:
            payload = self._deliverables_payload(is_followup)
        elif "website_type, primary_purpose" in user_text:
            payload = self._strategy_payload()
        elif "Already generated concepts" in user_text:
            payload = self._more_concepts_payload()
        elif "genuinely distinct" in user_text:
            payload = self._concepts_payload()
        elif "scope_changes" in user_text:
            payload = self._scope_payload()
        elif "executive_overview" in user_text:
            payload = self._brief_payload(is_followup)
        else:
            raise AssertionError(f"Unexpected prompt routed to stub: {system_text[:80]}")

        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(payload))
        )

    @staticmethod
    def _extraction_payload(is_followup: bool) -> dict:
        reqs = [
            {
                "category": "features",
                "title": "Online appointment booking",
                "description": "Patients can schedule appointments online.",
                "status": "confirmed",
                "evidence": [{"message_id": "msg_1", "quote": "online appointment booking"}],
            },
            {
                "category": "design",
                "title": "Modern clinic look",
                "description": "Website should feel modern.",
                "status": "unclear",
                "evidence": [{"message_id": "msg_1", "quote": "modern website"}],
            },
        ]
        budget_score = 0
        budget_facts = []
        budget_evidence = []
        budget_gaps = ["No budget specified."]
        if is_followup:
            reqs.append(
                {
                    "category": "budget",
                    "title": "Project budget",
                    "description": "Budget is $3,500.",
                    "status": "confirmed",
                    "evidence": [{"message_id": "msg_2", "quote": "budget is $3,500"}],
                }
            )
            budget_score = 85
            budget_facts = ["$3,500 budget"]
            budget_evidence = [{"message_id": "msg_2", "quote": "budget is $3,500"}]
            budget_gaps = []
        else:
            reqs.append(
                {
                    "category": "budget",
                    "title": "Project budget",
                    "description": "No budget provided.",
                    "status": "missing",
                    "evidence": [],
                }
            )

        return {
            "summary": (
                "Dental clinic website with online appointment booking and $3,500 budget."
                if is_followup
                else "Dental clinic wants a modern website with online appointment booking."
            ),
            "requirements": reqs,
            "dimensions": [
                {
                    "dimension": "features",
                    "score": 70,
                    "confirmed_facts": ["Online appointment booking"],
                    "gaps": ["Calendar sync details"],
                    "evidence": [{"message_id": "msg_1", "quote": "online appointment booking"}],
                },
                {
                    "dimension": "constraints",
                    "score": 0,
                    "confirmed_facts": [],
                    "gaps": ["Hosting/HIPAA details missing"],
                    "evidence": [],
                },
                {
                    "dimension": "budget",
                    "score": budget_score,
                    "confirmed_facts": budget_facts,
                    "gaps": budget_gaps,
                    "evidence": budget_evidence,
                },
                {
                    "dimension": "timeline",
                    "score": 0,
                    "confirmed_facts": [],
                    "gaps": ["No deadline provided"],
                    "evidence": [],
                },
                {
                    "dimension": "content",
                    "score": 0,
                    "confirmed_facts": [],
                    "gaps": ["Who supplies clinic photos/copy"],
                    "evidence": [],
                },
                {
                    "dimension": "responsibilities",
                    "score": 0,
                    "confirmed_facts": [],
                    "gaps": ["Maintenance ownership unclear"],
                    "evidence": [],
                },
            ],
        }

    @staticmethod
    def _ambiguity_payload(is_followup: bool) -> dict:
        return {
            "vague_words": [
                {
                    "term": "modern",
                    "message_id": "msg_1",
                    "source_quote": "modern website",
                    "why_vague": "Modern can mean minimalist, luxury, or clinical.",
                    "clarification_needed": "Share 2-3 dental site examples you like.",
                }
            ],
            "contradictions": [],
        }

    @staticmethod
    def _advisor_payload(is_followup: bool) -> dict:
        return {
            "clarification_questions": [
                {
                    "target_area": "timeline",
                    "question": "When would you ideally like the clinic site to go live?",
                    "why_it_matters": "Determines sprint milestones.",
                    "priority": "high",
                    "linked_requirement_ids": [],
                }
            ],
            "freelancer_suggestions": [
                {
                    "category": "scope_protection",
                    "title": "Confirm booking calendar tool",
                    "recommendation": "Check whether the clinic uses Calendly, Dentrix, or custom slots.",
                    "rationale": "EHR integrations affect price and timeline.",
                }
            ],
        }

    @staticmethod
    def _deliverables_payload(is_followup: bool) -> dict:
        items = [
            {
                "title": "Online Appointment Booking",
                "description": "Booking form and time-slot selection.",
                "category": "features",
                "client_confirmed": True,
                "client_evidence": [
                    {"message_id": "msg_1", "quote": "online appointment booking"}
                ],
            },
            {
                "title": "Responsive Mobile QA",
                "description": "Verify clinic booking usability on mobile devices.",
                "category": "qa",
                "client_confirmed": False,
                "client_evidence": [],
            },
        ]
        if is_followup:
            items.append(
                {
                    "title": "Budget Milestone Breakdown",
                    "description": "Align deliverables within $3,500 budget.",
                    "category": "launch",
                    "client_confirmed": True,
                    "client_evidence": [
                        {"message_id": "msg_2", "quote": "budget is $3,500"}
                    ],
                }
            )
        return {"deliverables": items}

    @staticmethod
    def _strategy_payload() -> dict:
        return {
            "website_type": "Dental Clinic & Appointment Website",
            "primary_purpose": "Convert local patients into booked dental appointments",
            "target_audience": "Local families and dental patients",
            "key_user_actions": ["Book dental appointment", "View clinic services"],
            "layout_structure": ["Hero + Book CTA", "Treatments", "Trust Reviews", "Footer"],
            "color_palette": {
                "primary_hex": "#0F4C81",
                "secondary_hex": "#F1F5F9",
                "accent_hex": "#14B8A6",
                "background_hex": "#FFFFFF",
                "text_hex": "#0F172A",
                "mood_explanation": "Clean clinical blue and calm teal accents.",
            },
            "typography": {
                "heading_font": "Plus Jakarta Sans",
                "body_font": "Inter",
                "pairing_rationale": "Approachable, modern healthcare readability.",
            },
            "visual_style_direction": "Calm trustworthy healthcare UI with prominent booking actions.",
            "ui_components_to_prioritize": ["Sticky Book Appointment Button", "Clinic Hours Card"],
        }

    @staticmethod
    def _concepts_payload() -> dict:
        themes = [
            ("Calm Clinical Sky", "#0F4C81", "#14B8A6"),
            ("Warm Family Dentistry", "#2B6CB0", "#ED8936"),
            ("Minimal Smile Studio", "#1E293B", "#38BDF8"),
            ("Fresh Mint Care", "#065F46", "#10B981"),
            ("Soft Ivory Dental", "#475569", "#0EA5E9"),
        ]
        return {
            "concepts": [
                {
                    "name": name,
                    "fit_reason": f"{name} builds patient trust for online dental booking.",
                    "layout_blueprint": ["Hero", "Services", "Booking Form", "Location Map"],
                    "color_palette": {
                        "primary_hex": primary,
                        "secondary_hex": "#F8FAFC",
                        "accent_hex": accent,
                        "background_hex": "#FFFFFF",
                        "text_hex": "#1E293B",
                        "mood_explanation": f"Reassuring clinical palette for {name}.",
                    },
                    "typography": {
                        "heading_font": "Plus Jakarta Sans",
                        "body_font": "Inter",
                        "pairing_rationale": "Clean geometric contrast.",
                    },
                    "style_tags": ["dental", "trustworthy", "clean"],
                    "prompt_or_template_notes": f"Design dental booking homepage in {name} style.",
                }
                for name, primary, accent in themes
            ]
        }

    @staticmethod
    def _scope_payload() -> dict:
        return {
            "scope_changes": [
                {
                    "change_type": "clarified",
                    "area": "budget",
                    "summary": "Client confirmed a $3,500 project budget.",
                    "previous_statement": "No budget stated",
                    "new_statement": {"message_id": "msg_2", "quote": "budget is $3,500"},
                    "impact_note": "Sets fixed ceiling for booking feature scope.",
                }
            ],
            "updated_requirements": ["Project budget clarified at $3,500"],
            "resolved_unclear_items": ["Project budget"],
        }

    @staticmethod
    def _more_concepts_payload() -> dict:
        themes = [
            ("Azure Smile Portal", "#0369A1", "#38BDF8"),
            ("Organic Sage Wellness", "#3F6212", "#84CC16"),
            ("Modern Pearl Dental", "#334155", "#06B6D4"),
            ("Warm Cedar Clinic", "#7C2D12", "#F59E0B"),
            ("Nordic Pure Care", "#0F172A", "#22C55E"),
        ]
        return {
            "concepts": [
                {
                    "name": name,
                    "fit_reason": f"{name} provides an alternative dental booking layout.",
                    "layout_blueprint": ["Hero", "Services", "Booking", "Footer"],
                    "color_palette": {
                        "primary_hex": primary,
                        "secondary_hex": "#F8FAFC",
                        "accent_hex": accent,
                        "background_hex": "#FFFFFF",
                        "text_hex": "#1E293B",
                        "mood_explanation": f"Tailored palette for {name}.",
                    },
                    "typography": {
                        "heading_font": "DM Sans",
                        "body_font": "Inter",
                        "pairing_rationale": "Crisp patient readability.",
                    },
                    "style_tags": ["dental", "fresh", "distinct"],
                    "prompt_or_template_notes": f"Design dental clinic page in {name} style.",
                }
                for name, primary, accent in themes
            ]
        }

    @staticmethod
    def _brief_payload(is_followup: bool) -> dict:
        return {
            "executive_overview": (
                "Dental clinic website with online appointment booking and confirmed $3,500 budget."
                if is_followup
                else "Dental clinic requests a modern website with online appointment booking."
            ),
            "recommended_next_steps": [
                "Confirm preferred booking calendar system",
                "Clarify target launch date",
            ],
        }


def test_orchestrator_and_api_end_to_end_offline(tmp_path):
    """Verify full 6-page orchestrator + FastAPI workflow offline with real PNG image files."""
    img_service = ImageGeneratorService(
        config=AIConfig(generated_images_dir=tmp_path / "images"),
        provider_fn=lambda prompt, w, h, seed: (_MINIMAL_PNG_BYTES, "stub-image-gen"),
    )
    orchestrator = ClarivioOrchestrator(
        model_client=OllamaModelClient(client=_RoutingStubOllamaClient(healthy=True)),
        memory_store=ProjectMemoryStore(storage_path=tmp_path / "projects.json"),
        image_generator=img_service,
    )
    client = TestClient(create_app(orchestrator))

    # 1. Root redirect, OpenAPI Swagger examples, and Health endpoint
    root_res = client.get("/", follow_redirects=False)
    assert root_res.status_code == 307
    assert root_res.headers["location"] == "/docs"

    openapi_schema = client.get("/openapi.json").json()
    analyze_example = openapi_schema["components"]["schemas"]["AnalyzeProjectRequest"]["example"]
    assert analyze_example["project_id"] == "demo_1"

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"

    # 2. Initial analysis -> produces Project Brief + 5 concepts with generated images
    res1 = client.post(
        "/analyze",
        json={
            "project_id": "proj_dental_1",
            "new_message": "We need a modern website with online appointment booking.",
        },
    )
    assert res1.status_code == 200
    data1 = ProjectAnalysisOutput.model_validate(res1.json())
    assert data1.analysis_version == 1
    assert [m.message_id for m in data1.message_history] == ["msg_1"]
    assert len(data1.clarity.dimensions) == len(CLARITY_DIMENSIONS)
    assert len(data1.design.concepts) == 5
    assert all(c.image_status == "generated" for c in data1.design.concepts)
    assert all(c.project_id == "proj_dental_1" and c.report_version == 1 for c in data1.design.concepts)
    assert data1.project_brief is not None
    assert data1.comparison.has_previous_analysis is False

    # 3. Fetch stored analysis & Page 5 Project Brief
    get_res = client.get("/projects/proj_dental_1")
    assert get_res.status_code == 200
    assert get_res.json()["project_id"] == "proj_dental_1"
    assert client.get("/projects/nonexistent").status_code == 404

    brief_res = client.get("/projects/proj_dental_1/brief")
    assert brief_res.status_code == 200
    assert brief_res.json()["report_version"] == 1

    # 4. Preview, image serving, and export endpoints
    preview_res = client.get("/projects/proj_dental_1/designs/concept_1/preview")
    assert preview_res.status_code == 200
    assert preview_res.json()["has_generated_image"] is True
    assert preview_res.json()["ai_original"]["name"] == "Calm Clinical Sky"

    img_res = client.get("/projects/proj_dental_1/designs/concept_1/image")
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/png"
    assert img_res.content.startswith(b"\x89PNG")

    export_res = client.get("/projects/proj_dental_1/designs/concept_1/export")
    assert export_res.status_code == 200
    assert export_res.json()["image_available"] is True
    assert "--color-primary" in export_res.json()["css_variables"]

    # 5. Show More Designs (+5 non-repeating concepts + 5 new images)
    more_res = client.post(
        "/design-concepts/more",
        json={"project_id": "proj_dental_1", "count": 5, "generate_images": True},
    )
    assert more_res.status_code == 200
    more_data = more_res.json()
    assert more_data["total_concepts"] == 10
    assert more_data["batch_number"] == 2
    assert more_data["images_generated_count"] == 5
    all_names = [c["name"] for c in more_data["design_suite"]["concepts"]]
    assert len(set(all_names)) == 10

    # 6. Save, copy, edit, and reset edits (separate user_edits vs AI snapshot)
    save_res = client.post(
        "/design-concepts/action",
        json={"project_id": "proj_dental_1", "concept_id": "concept_1", "action": "save"},
    )
    assert save_res.status_code == 200
    assert save_res.json()["concept"]["is_saved"] is True

    copy_res = client.post(
        "/design-concepts/action",
        json={"project_id": "proj_dental_1", "concept_id": "concept_1", "action": "copy"},
    )
    assert copy_res.status_code == 200
    copied_id = copy_res.json()["concept"]["concept_id"]
    assert copy_res.json()["total_concepts"] == 11

    edit_res = client.post(
        "/design-concepts/action",
        json={
            "project_id": "proj_dental_1",
            "concept_id": copied_id,
            "action": "edit",
            "name": "Custom Dental Luxury",
        },
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["concept"]["is_user_edited"] is True
    assert edit_res.json()["concept"]["version"] == 2
    assert edit_res.json()["concept"]["ai_generated_snapshot"]["name"] == "Calm Clinical Sky"
    assert edit_res.json()["concept"]["user_edits"]["name"] == "Custom Dental Luxury"

    # Stateless design action passing design_suite directly
    stateless_res = client.post(
        "/design-concepts/action",
        json={
            "project_id": "proj_external",
            "concept_id": "concept_2",
            "action": "save",
            "design_suite": data1.design.model_dump(mode="json"),
        },
    )
    assert stateless_res.status_code == 200
    assert stateless_res.json()["concept"]["is_saved"] is True

    # 7. Toggle freelancer_completed independently
    deliv_id = data1.deliverables[0].id
    deliv_res = client.post(
        "/deliverables/status",
        json={
            "project_id": "proj_dental_1",
            "deliverable_id": deliv_id,
            "freelancer_completed": True,
        },
    )
    assert deliv_res.status_code == 200
    assert deliv_res.json()["freelancer_completed"] is True
    assert deliv_res.json()["client_confirmed"] is True

    # 8. Follow-up message archives v2 while keeping v1 available in Page 6 History
    res2 = client.post(
        "/analyze",
        json={
            "project_id": "proj_dental_1",
            "new_message": "Our budget is $3,500.",
        },
    )
    assert res2.status_code == 200
    data2 = ProjectAnalysisOutput.model_validate(res2.json())
    assert data2.analysis_version == 2
    assert [m.message_id for m in data2.message_history] == ["msg_1", "msg_2"]
    assert data2.comparison.has_previous_analysis is True
    assert data2.comparison.clarity_score_delta > 0
    assert len(data2.comparison.scope_changes) == 1
    assert len(data2.design.concepts) == 11
    assert any(c.name == "Custom Dental Luxury" for c in data2.design.concepts)
    assert data2.deliverables[0].freelancer_completed is True

    history_res = client.get("/projects/proj_dental_1/history")
    assert history_res.status_code == 200
    history_json = history_res.json()
    assert history_json["total_reports"] == 2
    assert [r["report_version"] for r in history_json["reports"]] == [1, 2]

    v1_res = client.get("/projects/proj_dental_1/reports/1")
    assert v1_res.status_code == 200
    assert v1_res.json()["analysis_version"] == 1
    assert len(v1_res.json()["message_history"]) == 1


def test_orchestrator_preserves_text_analysis_when_image_generation_fails(tmp_path):
    """If image service crashes, text analysis still succeeds without fake placeholders."""

    def failing_provider(prompt: str, w: int, h: int, seed: int) -> tuple[bytes, str]:
        raise RuntimeError("External image service unavailable")

    orchestrator = ClarivioOrchestrator(
        model_client=OllamaModelClient(client=_RoutingStubOllamaClient(healthy=True)),
        memory_store=ProjectMemoryStore(storage_path=tmp_path / "projects.json"),
        image_generator=ImageGeneratorService(
            config=AIConfig(generated_images_dir=tmp_path / "images"),
            provider_fn=failing_provider,
        ),
    )
    client = TestClient(create_app(orchestrator))

    res = client.post(
        "/analyze",
        json={
            "project_id": "proj_img_fail",
            "new_message": "We need a modern website with online appointment booking.",
        },
    )
    assert res.status_code == 200
    out = ProjectAnalysisOutput.model_validate(res.json())
    assert len(out.requirements) >= 2
    assert out.project_brief is not None
    assert len(out.design.concepts) == 5
    for concept in out.design.concepts:
        assert concept.image_status == "failed"
        assert concept.image_path is None
        assert concept.image_url is None
        assert "unavailable" in (concept.image_error or "").lower()

    # Serving image returns 404 when no generated image exists
    assert client.get("/projects/proj_img_fail/designs/concept_1/image").status_code == 404


def test_api_returns_503_when_ollama_is_down(tmp_path):
    """Verify /health and /analyze return clean 503 errors if Ollama cannot connect."""
    orchestrator = ClarivioOrchestrator(
        model_client=OllamaModelClient(client=_RoutingStubOllamaClient(healthy=False)),
        memory_store=ProjectMemoryStore(storage_path=tmp_path / "projects.json"),
    )
    client = TestClient(create_app(orchestrator))

    assert client.get("/health").status_code == 503
    res = client.post(
        "/analyze",
        json={"project_id": "proj_down", "new_message": "Need a portfolio website."},
    )
    assert res.status_code == 503


@pytest.mark.live
def test_live_orchestrator_api_end_to_end(tmp_path):
    """Live Qwen 3.5 4B + real image gen + persistent history across all 6 pages."""
    cfg = AIConfig(
        storage_path=tmp_path / "live_projects.json",
        generated_images_dir=tmp_path / "live_images",
        image_width=512,
        image_height=384,
        image_rate_limit_wait_seconds=60.0,
    )
    orchestrator = ClarivioOrchestrator(
        model_client=OllamaModelClient(config=cfg),
        memory_store=ProjectMemoryStore(storage_path=cfg.storage_path),
        image_generator=ImageGeneratorService(config=cfg),
    )
    client = TestClient(create_app(orchestrator))

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["model_available"] is True

    res1 = client.post(
        "/analyze",
        json={
            "project_id": "proj_live_e2e",
            "new_message": (
                "Hi, we run a boutique wedding bakery and want a modern website "
                "with a custom cake gallery and tasting booking form."
            ),
            "generate_images": True,
        },
    )
    assert res1.status_code == 200
    out1 = ProjectAnalysisOutput.model_validate(res1.json())
    assert out1.analysis_version == 1
    assert len(out1.clarity.dimensions) == 6
    assert any(r.status == "confirmed" for r in out1.requirements)
    assert len(out1.clarification_questions) >= 1
    assert len(out1.freelancer_suggestions) >= 1
    assert len(out1.design.concepts) >= 5
    assert out1.project_brief is not None
    assert len(out1.deliverables) >= 2
    assert any(c.image_status == "generated" for c in out1.design.concepts)

    # Check brief, preview, image serving, and export
    assert client.get("/projects/proj_live_e2e/brief").status_code == 200
    first_gen = next(c for c in out1.design.concepts if c.image_status == "generated")
    assert client.get(f"/projects/proj_live_e2e/designs/{first_gen.concept_id}/image").status_code == 200
    assert client.get(f"/projects/proj_live_e2e/designs/{first_gen.concept_id}/preview").status_code == 200
    assert client.get(f"/projects/proj_live_e2e/designs/{first_gen.concept_id}/export").status_code == 200

    # Show More Designs (+5 additional unique concepts + images)
    more_res = client.post(
        "/design-concepts/more",
        json={"project_id": "proj_live_e2e", "count": 5, "generate_images": True},
    )
    assert more_res.status_code == 200
    more_body = more_res.json()
    assert more_body["total_concepts"] >= 10
    names = [c["name"].lower() for c in more_body["design_suite"]["concepts"]]
    assert len(set(names)) == len(names)

    # Save & edit first design concept and mark first deliverable completed
    first_concept_id = out1.design.concepts[0].concept_id
    save_res = client.post(
        "/design-concepts/action",
        json={
            "project_id": "proj_live_e2e",
            "concept_id": first_concept_id,
            "action": "save",
        },
    )
    assert save_res.status_code == 200
    assert save_res.json()["concept"]["is_saved"] is True

    first_deliv_id = out1.deliverables[0].id
    deliv_res = client.post(
        "/deliverables/status",
        json={
            "project_id": "proj_live_e2e",
            "deliverable_id": first_deliv_id,
            "freelancer_completed": True,
        },
    )
    assert deliv_res.status_code == 200

    # Follow-up message adding budget & timeline + FAQ page -> archives v2 while keeping v1
    res2 = client.post(
        "/analyze",
        json={
            "project_id": "proj_live_e2e",
            "new_message": (
                "Follow-up: our budget is $4,000 and launch is in 5 weeks. "
                "Please also include an FAQ page."
            ),
            "generate_images": False,
        },
    )
    assert res2.status_code == 200
    out2 = ProjectAnalysisOutput.model_validate(res2.json())
    assert out2.analysis_version == 2
    assert [m.message_id for m in out2.message_history] == ["msg_1", "msg_2"]
    assert out2.comparison.has_previous_analysis is True
    assert out2.comparison.clarity_score_after > out2.comparison.clarity_score_before
    assert len(out2.comparison.scope_changes) >= 1
    for chg in out2.comparison.scope_changes:
        assert quote_exists_in_messages(
            chg.new_statement.quote,
            out2.message_history,
            message_id=chg.new_statement.message_id,
        )
    assert out2.design.concepts[0].is_saved is True
    assert len(out2.design.concepts) >= 10

    hist_res = client.get("/projects/proj_live_e2e/history")
    assert hist_res.status_code == 200
    assert hist_res.json()["total_reports"] == 2
    assert client.get("/projects/proj_live_e2e/reports/1").status_code == 200

