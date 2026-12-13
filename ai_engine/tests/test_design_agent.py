"""Phase 5 tests for DesignAgent and ProjectMemoryStore (Features 9-12)."""

import json
from types import SimpleNamespace

import pytest

from ai_engine.agents.design_agent import (
    DesignAgent,
    build_concept_preview,
    export_design_concept,
)
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    ColorPaletteRecommendation,
    DesignConceptActionRequest,
    DesignSuite,
)


class _SequentialStubOllamaClient:
    """Stub client returning sequential JSON payloads for strategy + 5 concepts."""

    def __init__(self, payloads: list[dict]) -> None:
        self._payloads = list(payloads)
        self._index = 0

    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

    def chat(self, **kwargs):
        payload = self._payloads[self._index]
        self._index = min(self._index + 1, len(self._payloads) - 1)
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(payload))
        )


def _stub_strategy_payload() -> dict:
    return {
        "website_type": "Specialty Coffee Roastery Storefront",
        "primary_purpose": "Sell coffee subscriptions and capture wholesale inquiries",
        "target_audience": "Home espresso enthusiasts and cafe buyers",
        "key_user_actions": ["Subscribe to coffee box", "Request wholesale quote"],
        "layout_structure": ["Hero", "Roast Story", "Subscription Builder", "Wholesale Form"],
        "color_palette": {
            "primary_hex": "3b2f2f",
            "secondary_hex": "#f5efe6",
            "accent_hex": "#c85a17",
            "background_hex": "#fff",
            "text_hex": "#1a1a1a",
            "mood_explanation": "Warm roasted espresso tones with crisp cream contrast.",
        },
        "typography": {
            "heading_font": "Fraunces",
            "body_font": "Inter",
            "pairing_rationale": "Editorial serif headlines paired with clean sans body copy.",
        },
        "visual_style_direction": "Warm tactile craft photography with clear subscription CTAs.",
        "ui_components_to_prioritize": ["Subscription Frequency Selector", "Roast Notes Cards"],
    }


def _stub_concepts_payload() -> dict:
    themes = [
        ("Espresso Craft Editorial", "#3B2F2F", "#C85A17"),
        ("Nordic Morning Minimal", "#264653", "#E76F51"),
        ("Warm Roastery Heritage", "#5C3D2E", "#E09F3E"),
        ("Bold Subscription Club", "#1D3557", "#E63946"),
        ("Botanical Origin Story", "#2D6A4F", "#D4A373"),
    ]
    return {
        "concepts": [
            {
                "name": name,
                "fit_reason": f"{name} highlights specialty coffee origins and subscriptions.",
                "layout_blueprint": ["Hero Showcase", "Origin Story", "Subscription Tiers", "Footer"],
                "color_palette": {
                    "primary_hex": primary,
                    "secondary_hex": "#F4F1EA",
                    "accent_hex": accent,
                    "background_hex": "#FFFFFF",
                    "text_hex": "#181818",
                    "mood_explanation": f"Tailored palette for {name}.",
                },
                "typography": {
                    "heading_font": "Fraunces",
                    "body_font": "Inter",
                    "pairing_rationale": "High readability across desktop and mobile.",
                },
                "style_tags": ["coffee", "craft", "conversion"],
                "prompt_or_template_notes": f"Build a responsive storefront in {name} style.",
            }
            for name, primary, accent in themes
        ]
    }


def test_design_agent_normalizes_hex_and_returns_five_concepts():
    """Verify 2-step generation normalizes hex codes and returns 5+ tailored concepts."""
    stub = _SequentialStubOllamaClient(
        [_stub_strategy_payload(), _stub_concepts_payload()]
    )
    agent = DesignAgent(model_client=OllamaModelClient(client=stub))
    suite = agent.generate(
        "We need a specialty coffee roastery website with subscriptions and wholesale inquiry."
    )

    assert isinstance(suite, DesignSuite)
    assert suite.intelligence.origin == "ai_suggestion"
    assert suite.recommendations.color_palette.primary_hex == "#3B2F2F"
    assert suite.recommendations.color_palette.background_hex == "#FFFFFF"
    assert len(suite.concepts) == 5
    assert len({c.concept_id for c in suite.concepts}) == 5
    assert all(c.origin == "ai_suggestion" for c in suite.concepts)


def test_memory_store_save_copy_edit_and_disk_persistence(tmp_path):
    """Verify saving, unsaving, copying, editing, and reloading design concepts."""
    stub = _SequentialStubOllamaClient(
        [_stub_strategy_payload(), _stub_concepts_payload()]
    )
    suite = DesignAgent(model_client=OllamaModelClient(client=stub)).generate(
        "Specialty coffee roastery storefront."
    )

    storage_file = tmp_path / "projects.json"
    store = ProjectMemoryStore(storage_path=storage_file)
    store.save_design_suite("proj_coffee", suite)

    # Save and unsave concept_1
    saved = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_coffee", concept_id="concept_1", action="save"
        )
    )
    assert saved.is_saved is True

    unsaved = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_coffee", concept_id="concept_1", action="unsave"
        )
    )
    assert unsaved.is_saved is False

    # Copy concept_1 -> creates independent copy
    copied = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_coffee", concept_id="concept_1", action="copy"
        )
    )
    assert copied.concept_id == "concept_1_copy_1"
    assert copied.copied_from_concept_id == "concept_1"
    assert copied.version == 1

    # Edit the copy -> version increments without altering original concept_1
    new_palette = ColorPaletteRecommendation(
        primary_hex="#112233",
        secondary_hex="#EEEEEE",
        accent_hex="#FF6600",
        background_hex="#FFFFFF",
        text_hex="#111111",
        mood_explanation="Custom client-adjusted roast palette.",
    )
    edited = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_coffee",
            concept_id=copied.concept_id,
            action="edit",
            name="Espresso Craft Refined",
            color_palette=new_palette,
            prompt_or_template_notes="Add sticky subscription bar above fold.",
        )
    )
    assert edited.name == "Espresso Craft Refined"
    assert edited.is_user_edited is True
    assert edited.version == 2
    assert edited.color_palette.primary_hex == "#112233"
    # AI-generated snapshot stays intact and separate from user_edits
    assert edited.ai_generated_snapshot is not None
    assert edited.ai_generated_snapshot.name == "Espresso Craft Editorial"
    assert edited.ai_generated_snapshot.color_palette.primary_hex == "#3B2F2F"
    assert edited.user_edits is not None
    assert edited.user_edits.name == "Espresso Craft Refined"

    # Preview and export expose both separate layers and export tokens
    preview = build_concept_preview("proj_coffee", edited)
    assert preview.ai_original.name == "Espresso Craft Editorial"
    assert preview.user_edits is not None
    exported = export_design_concept("proj_coffee", edited)
    assert exported.css_variables["--color-primary"] == "#112233"
    assert "Espresso Craft Refined" in exported.markdown_spec

    # Reset edits restores original AI values cleanly
    reset = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_coffee",
            concept_id=copied.concept_id,
            action="reset_edits",
        )
    )
    assert reset.is_user_edited is False
    assert reset.user_edits is None
    assert reset.name == "Espresso Craft Editorial"
    assert reset.version == 3

    # Reload from disk to verify persistence
    reloaded = ProjectMemoryStore(storage_path=storage_file)
    reloaded_suite = reloaded.get_design_suite("proj_coffee")
    assert reloaded_suite is not None
    assert len(reloaded_suite.concepts) == 6
    by_id = {c.concept_id: c for c in reloaded_suite.concepts}
    assert by_id["concept_1"].version == 1
    assert by_id["concept_1"].is_user_edited is False
    assert by_id["concept_1_copy_1"].version == 3
    assert by_id["concept_1_copy_1"].name == "Espresso Craft Editorial"

    # Error handling for unknown concept or empty edit
    with pytest.raises(KeyError):
        store.apply_design_concept_action(
            DesignConceptActionRequest(
                project_id="proj_coffee", concept_id="missing_id", action="save"
            )
        )
    with pytest.raises(ValueError):
        store.apply_design_concept_action(
            DesignConceptActionRequest(
                project_id="proj_coffee", concept_id="concept_1", action="edit"
            )
        )


def test_design_agent_generate_more_avoids_duplicates_and_assigns_unique_ids():
    """Show More Designs produces 5 additional unique non-repeating concepts."""
    more_batch = {
        "concepts": [
            {
                "name": "Espresso Craft Editorial",
                "fit_reason": "Duplicate name should be skipped on first pass.",
                "layout_blueprint": ["Hero", "Menu", "Footer"],
                "color_palette": {
                    "primary_hex": "#222222",
                    "secondary_hex": "#F4F1EA",
                    "accent_hex": "#C85A17",
                    "background_hex": "#FFFFFF",
                    "text_hex": "#181818",
                    "mood_explanation": "Duplicate test palette.",
                },
                "typography": {
                    "heading_font": "Fraunces",
                    "body_font": "Inter",
                    "pairing_rationale": "Readable.",
                },
                "style_tags": ["coffee", "craft"],
                "prompt_or_template_notes": "Notes.",
            },
            *[
                {
                    "name": f"Fresh Roaster Concept {idx}",
                    "fit_reason": f"Unique angle {idx} for specialty coffee.",
                    "layout_blueprint": ["Hero", "Roast Notes", "Shop", "Footer"],
                    "color_palette": {
                        "primary_hex": "#1B4332",
                        "secondary_hex": "#F4F1EA",
                        "accent_hex": "#D97706",
                        "background_hex": "#FFFFFF",
                        "text_hex": "#181818",
                        "mood_explanation": f"Unique palette {idx}.",
                    },
                    "typography": {
                        "heading_font": "Playfair Display",
                        "body_font": "Inter",
                        "pairing_rationale": "Editorial contrast.",
                    },
                    "style_tags": ["specialty", "fresh"],
                    "prompt_or_template_notes": f"Roastery UI direction {idx}.",
                }
                for idx in range(1, 5)
            ],
        ]
    }
    topup_batch = {
        "concepts": [
            {
                "name": "Velvet Bean Luxury",
                "fit_reason": "Fifth unique coffee concept.",
                "layout_blueprint": ["Hero", "Tasting", "Subscribe", "Footer"],
                "color_palette": {
                    "primary_hex": "#2B2D42",
                    "secondary_hex": "#EDF2F4",
                    "accent_hex": "#EF233C",
                    "background_hex": "#FFFFFF",
                    "text_hex": "#181818",
                    "mood_explanation": "Bold luxury roast.",
                },
                "typography": {
                    "heading_font": "Cormorant Garamond",
                    "body_font": "Inter",
                    "pairing_rationale": "High contrast serif.",
                },
                "style_tags": ["luxury", "roastery"],
                "prompt_or_template_notes": "Dark espresso header layout.",
            }
        ]
    }

    stub = _SequentialStubOllamaClient(
        [_stub_strategy_payload(), _stub_concepts_payload(), more_batch, topup_batch]
    )
    agent = DesignAgent(model_client=OllamaModelClient(client=stub))
    initial = agent.generate(
        "Specialty coffee roastery storefront.", project_id="proj_coffee", report_version=1
    )
    more = agent.generate_more(
        "Specialty coffee roastery storefront.",
        initial,
        project_id="proj_coffee",
        report_version=1,
        count=5,
    )

    assert len(more) == 5
    all_concepts = [*initial.concepts, *more]
    assert len({c.concept_id for c in all_concepts}) == 10
    assert len({c.name.lower() for c in all_concepts}) == 10
    assert all(c.batch_number == 2 for c in more)
    assert all(c.project_id == "proj_coffee" for c in more)


@pytest.mark.live
def test_live_design_agent_generates_five_relevant_concepts_and_actions():
    """Live Qwen 3.5 4B test: generates 5+ tailored bakery concepts, edits, and Show More (+5)."""
    brief = (
        "We run a local organic bakery and custom wedding cake studio. "
        "We want a website showcasing our seasonal cake gallery, pricing guide, "
        "and a tasting consultation booking form."
    )
    agent = DesignAgent()
    suite = agent.generate(brief, project_id="proj_bakery_live", report_version=1)

    assert len(suite.concepts) >= 5
    assert len({c.concept_id for c in suite.concepts}) == len(suite.concepts)
    assert len({c.name.lower() for c in suite.concepts}) == len(suite.concepts)
    assert len({c.color_palette.primary_hex for c in suite.concepts}) >= 2

    combined_strategy = (
        f"{suite.intelligence.website_type} {suite.intelligence.primary_purpose}"
    ).lower()
    assert any(
        word in combined_strategy
        for word in ("bakery", "cake", "wedding", "pastry", "consultation", "booking")
    )

    store = ProjectMemoryStore()
    store.save_design_suite("proj_bakery_live", suite)
    first_id = suite.concepts[0].concept_id

    saved = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_bakery_live", concept_id=first_id, action="save"
        )
    )
    assert saved.is_saved is True

    copied = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_bakery_live", concept_id=first_id, action="copy"
        )
    )
    edited = store.apply_design_concept_action(
        DesignConceptActionRequest(
            project_id="proj_bakery_live",
            concept_id=copied.concept_id,
            action="edit",
            prompt_or_template_notes="Updated with bride & groom tasting gallery.",
        )
    )
    assert edited.is_user_edited is True
    assert edited.version == 2
    assert edited.ai_generated_snapshot is not None
    assert edited.ai_generated_snapshot.prompt_or_template_notes != edited.prompt_or_template_notes

    more = agent.generate_more(
        brief, suite, project_id="proj_bakery_live", report_version=1, count=5
    )
    assert len(more) == 5
    combined = [*suite.concepts, *more]
    assert len({c.concept_id for c in combined}) == len(combined)
    assert len({c.name.lower() for c in combined}) == len(combined)

