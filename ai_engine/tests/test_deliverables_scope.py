"""Phase 6 tests for DeliverablesAgent and ScopeTracker (Features 13-16)."""

import json
from types import SimpleNamespace

import pytest

from ai_engine.agents.deliverables_agent import DeliverablesAgent
from ai_engine.agents.requirement_extractor import (
    RequirementExtractionResult,
    RequirementExtractor,
)
from ai_engine.agents.scope_tracker import ScopeTracker, merge_conversation_history
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClarityDimension,
    ClientMessage,
    ColorPaletteRecommendation,
    DeliverableItem,
    DeliverableStatusUpdateRequest,
    DesignConcept,
    DesignRecommendations,
    DesignSuite,
    EvidenceQuote,
    ProjectAnalysisOutput,
    ProjectClarityAnalysis,
    RequirementItem,
    TypographyRecommendation,
    WebsiteDesignIntelligence,
    quote_exists_in_messages,
)


class _StubOllamaClient:
    """Stub Ollama client returning predefined JSON payload."""

    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

    def chat(self, **kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(self._payload))
        )


def _dummy_design_suite() -> DesignSuite:
    palette = ColorPaletteRecommendation(
        primary_hex="#1F4E79",
        secondary_hex="#F4F6F8",
        accent_hex="#E67E22",
        background_hex="#FFFFFF",
        text_hex="#1A1A1A",
        mood_explanation="Clean healthcare palette.",
    )
    typo = TypographyRecommendation(
        heading_font="Plus Jakarta Sans",
        body_font="Inter",
        pairing_rationale="Readable sans-serif pairing.",
    )
    concepts = [
        DesignConcept(
            concept_id=f"concept_{i}",
            name=f"Concept {i}",
            fit_reason="Clinic website concept.",
            layout_blueprint=["Hero", "Booking", "Doctors", "Contact"],
            color_palette=palette,
            typography=typo,
            style_tags=["clean", "medical"],
            prompt_or_template_notes="Clinic layout concept.",
        )
        for i in range(1, 6)
    ]
    return DesignSuite(
        intelligence=WebsiteDesignIntelligence(
            website_type="Dental Clinic Website",
            primary_purpose="Allow patients to book appointments online",
            target_audience="Local dental patients",
            key_user_actions=["Book appointment", "View doctors"],
        ),
        recommendations=DesignRecommendations(
            layout_structure=["Hero", "Booking", "Doctors", "Contact"],
            color_palette=palette,
            typography=typo,
            visual_style_direction="Calm clinical clarity.",
            ui_components_to_prioritize=["Appointment Form"],
        ),
        concepts=concepts,
    )


def _clarity_with_score(score: int) -> ProjectClarityAnalysis:
    level = "clear" if score >= 70 else ("partial" if score >= 30 else "missing")
    return ProjectClarityAnalysis(
        overall_score=score,
        overall_level=level,
        dimensions=[
            ClarityDimension(dimension=dim, score=score, level=level)
            for dim in CLARITY_DIMENSIONS
        ],
    )


def test_deliverables_grounding_and_status_preservation():
    """Ungrounded client_confirmed items downgrade; prior freelancer_completed stays True."""
    messages = [
        ClientMessage(
            message_id="msg_1",
            sender="client",
            text="We need an online booking page.",
        )
    ]
    previous = [
        DeliverableItem(
            id="deliv_1",
            title="Online Booking Page",
            description="Booking calendar and confirmation form.",
            category="pages",
            client_confirmed=True,
            freelancer_completed=True,
            origin="client_confirmed",
            client_evidence=[EvidenceQuote(message_id="msg_1", quote="an online booking page")],
        )
    ]

    stub_payload = {
        "deliverables": [
            {
                "title": "Online Booking Page",
                "description": "Booking calendar and confirmation form.",
                "category": "pages",
                "client_confirmed": True,
                "client_evidence": [{"message_id": "msg_1", "quote": "an online booking page"}],
            },
            {
                "title": "Payment Gateway Setup",
                "description": "Stripe integration.",
                "category": "integrations",
                "client_confirmed": True,
                "client_evidence": [{"message_id": "msg_1", "quote": "Stripe payment"}],
            },
            {
                "title": "Mobile QA Checklist",
                "description": "Test booking flow on mobile viewports.",
                "category": "qa",
                "client_confirmed": False,
                "client_evidence": [],
            },
        ]
    }

    agent = DeliverablesAgent(
        model_client=OllamaModelClient(client=_StubOllamaClient(stub_payload))
    )
    items = agent.generate(messages, previous_deliverables=previous)
    by_title = {item.title: item for item in items}

    # Preserved prior freelancer_completed=True + verified client confirmation
    assert by_title["Online Booking Page"].client_confirmed is True
    assert by_title["Online Booking Page"].freelancer_completed is True
    assert by_title["Online Booking Page"].origin == "client_confirmed"

    # Fabricated quote -> downgraded to ai_suggested and client_confirmed=False
    assert by_title["Payment Gateway Setup"].client_confirmed is False
    assert by_title["Payment Gateway Setup"].freelancer_completed is False
    assert by_title["Payment Gateway Setup"].origin == "ai_suggested"
    assert by_title["Payment Gateway Setup"].client_evidence == []

    # AI-suggested QA item
    assert by_title["Mobile QA Checklist"].client_confirmed is False
    assert by_title["Mobile QA Checklist"].origin == "ai_suggested"


def test_memory_store_deliverable_status_flags_remain_independent():
    """Toggling freelancer_completed must not alter client_confirmed and vice versa."""
    msg = ClientMessage(message_id="msg_1", sender="client", text="Need a booking page.")
    analysis = ProjectAnalysisOutput(
        project_id="proj_deliv",
        model_used="qwen3.5:4b",
        message_history=[msg],
        summary="Dental clinic booking site.",
        requirements=[
            RequirementItem(
                id="req_1",
                category="features",
                title="Booking page",
                description="Online booking.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_1", quote="a booking page")],
            )
        ],
        clarity=_clarity_with_score(40),
        deliverables=[
            DeliverableItem(
                id="deliv_1",
                title="Booking Page",
                description="Appointment booking UI.",
                category="pages",
                client_confirmed=True,
                freelancer_completed=False,
                origin="client_confirmed",
                client_evidence=[EvidenceQuote(message_id="msg_1", quote="a booking page")],
            ),
            DeliverableItem(
                id="deliv_2",
                title="SEO Meta Setup",
                description="Basic meta tags.",
                category="launch",
                client_confirmed=False,
                freelancer_completed=False,
                origin="ai_suggested",
            ),
        ],
        design=_dummy_design_suite(),
    )

    store = ProjectMemoryStore()
    store.save_analysis(analysis)

    updated_1 = store.update_deliverable_status(
        DeliverableStatusUpdateRequest(
            project_id="proj_deliv",
            deliverable_id="deliv_1",
            freelancer_completed=True,
        )
    )
    assert updated_1.client_confirmed is True
    assert updated_1.freelancer_completed is True

    updated_2 = store.update_deliverable_status(
        DeliverableStatusUpdateRequest(
            project_id="proj_deliv",
            deliverable_id="deliv_2",
            client_confirmed=True,
            client_evidence=EvidenceQuote(message_id="msg_1", quote="Need a booking page."),
        )
    )
    assert updated_2.client_confirmed is True
    assert updated_2.freelancer_completed is False
    assert updated_2.origin == "client_confirmed"


def test_conversation_memory_and_scope_tracker_offline():
    """Verify conversation merge, initial baseline, and grounded follow-up diffing."""
    msg1 = ClientMessage(
        message_id="msg_1",
        sender="client",
        text="We need a clinic website with online appointment booking.",
    )
    previous = ProjectAnalysisOutput(
        project_id="proj_scope",
        model_used="qwen3.5:4b",
        message_history=[msg1],
        summary="Clinic website with online appointment booking.",
        requirements=[
            RequirementItem(
                id="req_1",
                category="features",
                title="Online appointment booking",
                description="Patients can book appointments.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_1", quote="online appointment booking")],
            ),
            RequirementItem(
                id="req_2",
                category="budget",
                title="Project budget",
                description="Budget not stated.",
                status="missing",
            ),
        ],
        clarity=_clarity_with_score(25),
        deliverables=[
            DeliverableItem(
                id="deliv_1",
                title="Appointment Booking Page",
                description="Online scheduling.",
                category="pages",
                client_confirmed=True,
                freelancer_completed=False,
                origin="client_confirmed",
                client_evidence=[EvidenceQuote(message_id="msg_1", quote="online appointment booking")],
            )
        ],
        design=_dummy_design_suite(),
    )

    merged = merge_conversation_history(
        "Please also add a patient portal and our budget is $3,000.",
        previous_analysis=previous,
    )
    assert [m.message_id for m in merged] == ["msg_1", "msg_2"]

    new_extraction = RequirementExtractionResult(
        summary="Clinic website with appointment booking and patient portal on a $3,000 budget.",
        requirements=[
            previous.requirements[0],
            RequirementItem(
                id="req_2",
                category="budget",
                title="Project budget",
                description="Budget is $3,000.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_2", quote="our budget is $3,000")],
            ),
            RequirementItem(
                id="req_3",
                category="features",
                title="Patient portal",
                description="Authenticated patient portal.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_2", quote="add a patient portal")],
            ),
        ],
        clarity=_clarity_with_score(65),
    )
    new_deliverables = [
        previous.deliverables[0],
        DeliverableItem(
            id="deliv_2",
            title="Patient Portal",
            description="Patient account dashboard.",
            category="features",
            client_confirmed=True,
            freelancer_completed=False,
            origin="client_confirmed",
            client_evidence=[EvidenceQuote(message_id="msg_2", quote="add a patient portal")],
        ),
    ]

    # Initial comparison with no previous analysis skips LLM cleanly
    tracker = ScopeTracker(model_client=OllamaModelClient(client=_StubOllamaClient({})))
    first_cmp = tracker.compare(
        previous_analysis=None,
        full_history=[msg1],
        new_extraction=new_extraction,
        new_deliverables=new_deliverables,
    )
    assert first_cmp.has_previous_analysis is False
    assert first_cmp.clarity_score_after == 65

    # Follow-up comparison grounds scope_changes and rejects fake quotes
    stub_diff = {
        "scope_changes": [
            {
                "change_type": "added",
                "area": "features",
                "summary": "Client added a patient portal requirement.",
                "previous_statement": "",
                "new_statement": {"message_id": "msg_2", "quote": "add a patient portal"},
                "impact_note": "Adds user authentication and portal pages.",
            },
            {
                "change_type": "added",
                "area": "timeline",
                "summary": "Hallucinated deadline change.",
                "previous_statement": "",
                "new_statement": {"message_id": "msg_2", "quote": "launch in 2 days"},
                "impact_note": "Fake change should be dropped.",
            },
        ],
        "updated_requirements": ["Budget clarified to $3,000"],
        "resolved_unclear_items": ["Project budget"],
    }
    tracker_live_stub = ScopeTracker(
        model_client=OllamaModelClient(client=_StubOllamaClient(stub_diff))
    )
    cmp_result = tracker_live_stub.compare(
        previous_analysis=previous,
        full_history=merged,
        new_extraction=new_extraction,
        new_deliverables=new_deliverables,
    )

    assert cmp_result.has_previous_analysis is True
    assert cmp_result.clarity_score_before == 25
    assert cmp_result.clarity_score_after == 65
    assert cmp_result.clarity_score_delta == 40
    assert "Patient portal" in cmp_result.added_requirements
    assert "Project budget" in cmp_result.resolved_unclear_items
    assert cmp_result.newly_confirmed_deliverables == ["Patient Portal"]
    assert len(cmp_result.scope_changes) == 1
    assert cmp_result.scope_changes[0].new_statement.message_id == "msg_2"


@pytest.mark.live
def test_live_deliverables_and_scope_evolution():
    """Live Qwen 3.5 4B test: deliverables checklist + multi-turn scope comparison."""
    extractor = RequirementExtractor()
    deliverables_agent = DeliverablesAgent()
    scope_tracker = ScopeTracker()

    msg1 = ClientMessage(
        message_id="msg_1",
        sender="client",
        text="We need a dental clinic website with online appointment booking and a dentist profiles page.",
    )
    ext1 = extractor.extract([msg1])
    delivs1 = deliverables_agent.generate([msg1], extraction=ext1)

    assert len(delivs1) >= 2
    assert any(d.client_confirmed for d in delivs1)
    assert all(not d.freelancer_completed for d in delivs1)
    for item in delivs1:
        if item.client_confirmed:
            assert item.origin == "client_confirmed"
            assert all(
                quote_exists_in_messages(q.quote, [msg1], message_id=q.message_id)
                for q in item.client_evidence
            )

    # Simulate freelancer completing the first confirmed deliverable before follow-up arrives
    first_confirmed_idx = next(i for i, d in enumerate(delivs1) if d.client_confirmed)
    delivs1[first_confirmed_idx] = delivs1[first_confirmed_idx].model_copy(
        update={"freelancer_completed": True}
    )
    completed_title = delivs1[first_confirmed_idx].title

    prev_analysis = ProjectAnalysisOutput(
        project_id="proj_dental_live",
        model_used="qwen3.5:4b",
        message_history=[msg1],
        summary=ext1.summary,
        requirements=ext1.requirements,
        clarity=ext1.clarity,
        deliverables=delivs1,
        design=_dummy_design_suite(),
    )

    history2 = merge_conversation_history(
        "Update: please also add a patient portal with lab report downloads. Our budget is $3,500 and timeline is 4 weeks.",
        previous_analysis=prev_analysis,
    )
    ext2 = extractor.extract(history2)
    delivs2 = deliverables_agent.generate(
        history2, extraction=ext2, previous_deliverables=prev_analysis.deliverables
    )

    # Completed deliverable status must survive follow-up regeneration
    preserved = [d for d in delivs2 if d.title == completed_title]
    assert len(preserved) == 1
    assert preserved[0].freelancer_completed is True

    comparison = scope_tracker.compare(
        previous_analysis=prev_analysis,
        full_history=history2,
        new_extraction=ext2,
        new_deliverables=delivs2,
    )
    assert comparison.has_previous_analysis is True
    assert comparison.clarity_score_after > comparison.clarity_score_before
    assert len(comparison.scope_changes) >= 1
    for chg in comparison.scope_changes:
        assert quote_exists_in_messages(
            chg.new_statement.quote, history2, message_id=chg.new_statement.message_id
        )

