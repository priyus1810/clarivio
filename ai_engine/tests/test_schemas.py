"""Phase 2 offline unit tests for CLARIVIO Pydantic schemas and safety rules."""

from pydantic import ValidationError
import pytest

from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    AnalyzeProjectRequest,
    ClarityDimension,
    ClarificationQuestion,
    ClientMessage,
    ColorPaletteRecommendation,
    ContradictionItem,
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
    ScopeChangeItem,
    TypographyRecommendation,
    VagueTermItem,
    WebsiteDesignIntelligence,
    ground_quotes,
    quote_exists_in_messages,
)


def _sample_palette() -> ColorPaletteRecommendation:
    return ColorPaletteRecommendation(
        primary_hex="#1f4e79",
        secondary_hex="#f4f6f8",
        accent_hex="#e67e22",
        background_hex="#ffffff",
        text_hex="#1a1a1a",
        mood_explanation="Trustworthy navy paired with warm orange call-to-action highlights.",
    )


def _sample_typography() -> TypographyRecommendation:
    return TypographyRecommendation(
        heading_font="Plus Jakarta Sans",
        body_font="Inter",
        pairing_rationale="Clean geometric headings with highly legible body copy.",
    )


def _sample_concepts(count: int = 5) -> list[DesignConcept]:
    return [
        DesignConcept(
            concept_id=f"concept_{idx}",
            name=f"Concept {idx}",
            fit_reason=f"Tailored concept {idx} for a local bakery storefront.",
            layout_blueprint=["Hero banner", "Menu grid", "Order inquiry form"],
            color_palette=_sample_palette(),
            typography=_sample_typography(),
            style_tags=["warm", "editorial"],
            prompt_or_template_notes="Warm photography-first bakery layout.",
        )
        for idx in range(1, count + 1)
    ]


def _sample_clarity() -> ProjectClarityAnalysis:
    return ProjectClarityAnalysis(
        overall_score=48,
        overall_level="partial",
        dimensions=[
            ClarityDimension(
                dimension=dim,
                score=50 if dim == "features" else 20,
                level="partial" if dim == "features" else "missing",
                confirmed_facts=["Need online cake catalog"] if dim == "features" else [],
                gaps=["Needs specific details"],
            )
            for dim in CLARITY_DIMENSIONS
        ],
    )


def test_full_project_analysis_output_round_trip():
    """Verify full 18-feature output serializes to JSON and parses back cleanly."""
    msg = ClientMessage(
        message_id="msg_1",
        text="I need a modern bakery website with an online menu. Budget is flexible.",
    )
    quote_menu = EvidenceQuote(
        message_id="msg_1",
        quote="I need a modern bakery website with an online menu.",
    )
    quote_budget = EvidenceQuote(
        message_id="msg_1",
        quote="Budget is flexible.",
    )

    output = ProjectAnalysisOutput(
        project_id="proj_bakery_01",
        model_used="qwen3.5:4b",
        message_history=[msg],
        summary="Client wants a bakery website featuring an online menu; budget is not set yet.",
        requirements=[
            RequirementItem(
                id="req_1",
                category="features",
                title="Online menu display",
                description="Display bakery items in an online menu.",
                status="confirmed",
                evidence=[quote_menu],
            ),
            RequirementItem(
                id="req_2",
                category="budget",
                title="Exact project budget",
                description="Client stated budget is flexible with no numeric range.",
                status="unclear",
                evidence=[quote_budget],
            ),
            RequirementItem(
                id="req_3",
                category="timeline",
                title="Launch deadline",
                description="No target launch date was provided.",
                status="missing",
            ),
        ],
        clarity=_sample_clarity(),
        vague_words=[
            VagueTermItem(
                term="modern",
                source_quote=quote_menu,
                why_vague="Different clients picture minimalist, luxury, or playful styles.",
                clarification_needed="Share 2-3 reference bakery sites you like.",
            )
        ],
        contradictions=[],
        deliverables=[
            DeliverableItem(
                id="deliv_1",
                title="Online Menu Page",
                description="Menu listing bakery products and categories.",
                category="pages",
                client_confirmed=True,
                freelancer_completed=False,
                origin="client_confirmed",
                client_evidence=[quote_menu],
            ),
            DeliverableItem(
                id="deliv_2",
                title="Mobile-Responsive Styling QA",
                description="Test menu readability on mobile screens.",
                category="qa",
                client_confirmed=False,
                freelancer_completed=True,
                origin="ai_suggested",
            ),
        ],
        clarification_questions=[
            ClarificationQuestion(
                id="q_1",
                target_area="budget",
                question="What budget range are you comfortable allocating for this website?",
                why_it_matters="Defines scope and custom vs. template approach.",
                priority="high",
                linked_requirement_ids=["req_2"],
            )
        ],
        freelancer_suggestions=[
            FreelancerSuggestion(
                id="sug_1",
                category="scope_protection",
                title="Clarify whether online menu includes checkout",
                recommendation="Confirm if visitors only browse the menu or also pay online.",
                rationale="Adding payment checkout changes effort significantly.",
            )
        ],
        design=DesignSuite(
            intelligence=WebsiteDesignIntelligence(
                website_type="Local Bakery Showcase Website",
                primary_purpose="Present bakery menu and drive store visits or inquiries",
                target_audience="Local pastry and custom-cake customers",
                key_user_actions=["Browse bakery menu", "Check opening hours", "Request custom cake"],
            ),
            recommendations=DesignRecommendations(
                layout_structure=["Hero showcase", "Featured pastries", "Full menu", "Visit & hours"],
                color_palette=_sample_palette(),
                typography=_sample_typography(),
                visual_style_direction="Warm artisanal photography with clean typography",
                ui_components_to_prioritize=["Category menu tabs", "Click-to-call / map card"],
            ),
            concepts=_sample_concepts(5),
        ),
        comparison=OldVsNewComparison(has_previous_analysis=False),
    )

    raw_json = output.model_dump_json()
    restored = ProjectAnalysisOutput.model_validate_json(raw_json)
    assert restored.project_id == "proj_bakery_01"
    assert restored.design.concepts[0].color_palette.primary_hex == "#1F4E79"
    assert restored.deliverables[0].client_confirmed is True
    assert restored.deliverables[0].freelancer_completed is False
    assert restored.deliverables[1].client_confirmed is False
    assert restored.deliverables[1].freelancer_completed is True


def test_confirmed_requirement_without_evidence_is_rejected():
    """Prevent AI from marking requirements confirmed without a client quote."""
    with pytest.raises(ValidationError):
        RequirementItem(
            id="req_1",
            category="budget",
            title="Budget $2000",
            description="Invented budget.",
            status="confirmed",
            evidence=[],
        )


def test_missing_requirement_with_evidence_is_rejected():
    """Missing requirements should not claim confirmed client evidence."""
    with pytest.raises(ValidationError):
        RequirementItem(
            id="req_2",
            category="timeline",
            title="Launch date",
            description="No timeline stated.",
            status="missing",
            evidence=[EvidenceQuote(message_id="msg_1", quote="Some quote")],
        )


def test_clarity_requires_all_six_dimensions():
    """Clarity analysis must fail if any of the 6 required dimensions is missing."""
    incomplete = [
        ClarityDimension(dimension=dim, score=40, level="partial")
        for dim in CLARITY_DIMENSIONS[:-1]
    ]
    with pytest.raises(ValidationError):
        ProjectClarityAnalysis(overall_score=40, overall_level="partial", dimensions=incomplete)


def test_contradiction_requires_at_least_two_quotes():
    """A contradiction must show at least two supporting client statements."""
    with pytest.raises(ValidationError):
        ContradictionItem(
            id="c_1",
            topic="timeline",
            description="Only one statement provided.",
            severity="high",
            supporting_statements=[
                EvidenceQuote(message_id="msg_1", quote="Launch tomorrow.")
            ],
        )


def test_design_suite_requires_at_least_five_concepts():
    """Design suite must reject fewer than 5 visual concepts."""
    with pytest.raises(ValidationError):
        DesignSuite(
            intelligence=WebsiteDesignIntelligence(
                website_type="Portfolio",
                primary_purpose="Showcase photography",
                target_audience="Editorial clients",
                key_user_actions=["View gallery", "Contact"],
            ),
            recommendations=DesignRecommendations(
                layout_structure=["Hero", "Gallery", "Contact"],
                color_palette=_sample_palette(),
                typography=_sample_typography(),
                visual_style_direction="Minimalist gallery",
                ui_components_to_prioritize=["Lightbox grid"],
            ),
            concepts=_sample_concepts(4),
        )


def test_hex_color_validation_rejects_invalid_strings():
    """Color palette must enforce strict #RRGGBB hex codes."""
    with pytest.raises(ValidationError):
        ColorPaletteRecommendation(
            primary_hex="navy-blue",
            secondary_hex="#FFFFFF",
            accent_hex="#E67E22",
            background_hex="#FFFFFF",
            text_hex="#111111",
            mood_explanation="Invalid color test.",
        )


def test_deliverable_client_confirmed_requires_client_origin_and_evidence():
    """Client-confirmed deliverables must come from client origin with evidence."""
    with pytest.raises(ValidationError):
        DeliverableItem(
            id="d_1",
            title="Payment Integration",
            description="Stripe checkout",
            category="backend",
            client_confirmed=True,
            freelancer_completed=False,
            origin="ai_suggested",
        )

    with pytest.raises(ValidationError):
        DeliverableItem(
            id="d_2",
            title="Payment Integration",
            description="Stripe checkout",
            category="backend",
            client_confirmed=True,
            freelancer_completed=False,
            origin="client_confirmed",
            client_evidence=[],
        )


def test_quote_exists_in_messages_grounding_helper():
    """Verify exact quote checking handles whitespace while rejecting inventions."""
    messages = [
        ClientMessage(
            message_id="msg_1",
            sender="client",
            text="We need   a booking form\nand a pricing table.",
        ),
        ClientMessage(
            message_id="msg_2",
            sender="freelancer",
            text="Sounds great, what is your budget of $5000?",
        ),
    ]
    assert quote_exists_in_messages("We need a booking form and a pricing table.", messages)
    assert not quote_exists_in_messages("budget of $5000", messages)
    assert not quote_exists_in_messages("Launch next Friday", messages)


def test_ground_quotes_repairs_message_id_and_drops_fake_quotes():
    """Verify ground_quotes fixes mismatched client IDs and removes invented quotes."""
    messages = [
        ClientMessage(message_id="msg_1", sender="client", text="Need a menu page."),
        ClientMessage(message_id="msg_2", sender="client", text="Budget is $1,200."),
    ]
    grounded = ground_quotes(
        [
            EvidenceQuote(message_id="msg_1", quote="Budget is $1,200."),
            EvidenceQuote(message_id="msg_2", quote="Invented deadline."),
        ],
        messages,
    )
    assert len(grounded) == 1
    assert grounded[0].message_id == "msg_2"
    assert grounded[0].quote == "Budget is $1,200."


def test_scope_change_and_request_models_validate():
    """Verify request and scope-change schemas accept clean values."""
    req = AnalyzeProjectRequest(project_id="proj_1", new_message="Please also add a blog.")
    assert req.project_id == "proj_1"

    change = ScopeChangeItem(
        change_id="chg_1",
        change_type="added",
        area="features",
        summary="Client added a blog section.",
        previous_statement=None,
        new_statement=EvidenceQuote(message_id="msg_2", quote="Please also add a blog."),
        impact_note="Adds CMS/post listing scope.",
    )
    assert change.change_type == "added"


def test_design_concept_image_and_snapshot_invariants():
    """Verify AI snapshot auto-populates and failed images reject placeholder paths."""
    concept = DesignConcept(
        concept_id="concept_1",
        name="Bakery Editorial",
        fit_reason="Fits artisan bakery showcase.",
        layout_blueprint=["Hero", "Menu", "Order"],
        color_palette=_sample_palette(),
        typography=_sample_typography(),
        style_tags=["warm", "bakery"],
        prompt_or_template_notes="Artisan cake showcase layout.",
    )
    assert concept.ai_generated_snapshot is not None
    assert concept.ai_generated_snapshot.name == "Bakery Editorial"

    with pytest.raises(ValidationError):
        DesignConcept(
            concept_id="concept_bad_gen",
            name="Bad Generated",
            fit_reason="Missing image path.",
            layout_blueprint=["Hero"],
            color_palette=_sample_palette(),
            typography=_sample_typography(),
            style_tags=["clean"],
            prompt_or_template_notes="Notes.",
            image_status="generated",
        )

    with pytest.raises(ValidationError):
        DesignConcept(
            concept_id="concept_bad_fail",
            name="Bad Failed",
            fit_reason="Placeholder path not allowed when failed.",
            layout_blueprint=["Hero"],
            color_palette=_sample_palette(),
            typography=_sample_typography(),
            style_tags=["clean"],
            prompt_or_template_notes="Notes.",
            image_status="failed",
            image_error="Timeout",
            image_path="fake_placeholder.png",
        )

