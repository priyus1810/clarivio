"""AI design intelligence, recommendations, Show More concepts, and actions.

Supports:
- Initial 5+ distinct, niche-matched visual design concepts.
- `generate_more(...)` for Show More Designs (+5 non-repeating concepts per click).
- Save, unsave, copy, edit, reset_edits, preview, and export while strictly
  separating immutable `ai_generated_snapshot` from `user_edits`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any

from pydantic import BaseModel, Field

from ai_engine.agents._common import format_messages_block, normalize_client_messages
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    ClientMessage,
    ColorPaletteRecommendation,
    DesignConcept,
    DesignConceptActionRequest,
    DesignConceptExportResponse,
    DesignConceptPreviewResponse,
    DesignConceptSpec,
    DesignConceptUserEdits,
    DesignRecommendations,
    DesignSuite,
    TypographyRecommendation,
    WebsiteDesignIntelligence,
)

_STRATEGY_SYSTEM_PROMPT = """You are a senior UI/UX strategist creating a tailored web design direction.
Base your strategy strictly on the client's industry, audience, and requested features.
Every field is an AI design recommendation (never claim the client chose colors/fonts unless stated).

Rules:
1. intelligence: Identify the specific website_type, primary_purpose, target_audience,
   and 3-5 key_user_actions tailored to this business.
2. recommendations: Recommend:
   - layout_structure: 4-6 ordered page sections suited to the user's goal.
   - color_palette: Valid 6-digit hex codes (#RRGGBB) with strong contrast and mood_explanation.
   - typography: Google-font-style heading_font + body_font pairing and pairing_rationale.
   - visual_style_direction: Concise 1-sentence visual direction.
   - ui_components_to_prioritize: 3-5 domain-specific UI components.
Return valid JSON matching the schema. Keep explanations concise."""

_CONCEPTS_SYSTEM_PROMPT = """You are a senior brand and UI designer.
Create genuinely distinct, project-specific visual design concepts tailored
to this exact client project (never generic names like 'Concept 1' or 'Modern Template').

Rules for EACH concept:
1. name: Evocative 2-4 word theme name specific to this business niche.
2. fit_reason: 1 concise sentence explaining why this concept fits THIS project's audience/goals.
3. layout_blueprint: 4-5 ordered page section names tailored to this concept.
4. color_palette: Distinct valid 6-digit hex codes (#RRGGBB) with readable background/text contrast.
5. typography: Distinct heading_font and body_font pairing with brief pairing_rationale.
6. style_tags: 3-4 descriptive tags.
7. prompt_or_template_notes: 1-2 sentences a designer or image generator can immediately use.

Make every concept clearly different in mood, palette, typography, and layout flow.
Never repeat any previously generated concept names listed in the prompt.
Return valid JSON matching the schema."""

_SHORT_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{3})$")
_FULL_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{6})$")


class _LLMPaletteDraft(BaseModel):
    primary_hex: str = Field(..., description="6-digit hex code like #1F4E79")
    secondary_hex: str = Field(..., description="6-digit hex code like #F4F6F8")
    accent_hex: str = Field(..., description="6-digit hex code like #E67E22")
    background_hex: str = Field(..., description="6-digit hex code like #FFFFFF")
    text_hex: str = Field(..., description="6-digit hex code like #1A1A1A")
    mood_explanation: str = Field(..., description="Short 1-sentence color mood explanation")


class _LLMTypographyDraft(BaseModel):
    heading_font: str = Field(..., description="Heading font name")
    body_font: str = Field(..., description="Body font name")
    pairing_rationale: str = Field(..., description="Short 1-sentence reason why pairing works")


class _LLMDesignStrategyDraft(BaseModel):
    website_type: str = Field(..., description="Specific website category for this project")
    primary_purpose: str = Field(..., description="Main conversion or user goal")
    target_audience: str = Field(..., description="Primary visitors/customers")
    key_user_actions: list[str] = Field(..., min_length=2)
    layout_structure: list[str] = Field(..., min_length=3)
    color_palette: _LLMPaletteDraft
    typography: _LLMTypographyDraft
    visual_style_direction: str = Field(..., description="1-sentence style direction")
    ui_components_to_prioritize: list[str] = Field(..., min_length=2)


class _LLMConceptDraft(BaseModel):
    name: str = Field(..., description="Distinct 2-4 word theme name tailored to this niche")
    fit_reason: str = Field(..., description="1 sentence explaining why it fits this client")
    layout_blueprint: list[str] = Field(..., min_length=3)
    color_palette: _LLMPaletteDraft
    typography: _LLMTypographyDraft
    style_tags: list[str] = Field(..., min_length=2)
    prompt_or_template_notes: str = Field(
        ..., description="Editable design brief notes for this concept"
    )


class _LLMConceptsBatchDraft(BaseModel):
    concepts: list[_LLMConceptDraft] = Field(..., min_length=5)


class _LLMMoreConceptsBatchDraft(BaseModel):
    concepts: list[_LLMConceptDraft] = Field(..., min_length=1)


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def _coerce_hex(value: str, fallback: str) -> str:
    """Normalize valid 3/6-digit hex strings or fall back safely to #RRGGBB."""
    cleaned = value.strip()
    full_match = _FULL_HEX_RE.match(cleaned)
    if full_match:
        return f"#{full_match.group(1).upper()}"
    short_match = _SHORT_HEX_RE.match(cleaned)
    if short_match:
        r, g, b = short_match.group(1).upper()
        return f"#{r}{r}{g}{g}{b}{b}"
    return fallback


def _to_palette(draft: _LLMPaletteDraft) -> ColorPaletteRecommendation:
    return ColorPaletteRecommendation(
        primary_hex=_coerce_hex(draft.primary_hex, "#1F4E79"),
        secondary_hex=_coerce_hex(draft.secondary_hex, "#F4F6F8"),
        accent_hex=_coerce_hex(draft.accent_hex, "#D97706"),
        background_hex=_coerce_hex(draft.background_hex, "#FFFFFF"),
        text_hex=_coerce_hex(draft.text_hex, "#1A1A1A"),
        mood_explanation=draft.mood_explanation.strip()
        or "Balanced contrast tailored to the client's brand tone.",
    )


def _to_typography(draft: _LLMTypographyDraft) -> TypographyRecommendation:
    return TypographyRecommendation(
        heading_font=draft.heading_font.strip() or "Plus Jakarta Sans",
        body_font=draft.body_font.strip() or "Inter",
        pairing_rationale=draft.pairing_rationale.strip()
        or "Readable pairing balancing personality in headings with clarity in body text.",
    )


def _clean_string_list(items: list[str], fallback: list[str]) -> list[str]:
    cleaned = [entry.strip() for entry in items if entry.strip()]
    return cleaned or fallback


def _next_concept_id(existing_ids: set[str]) -> str:
    """Return the next non-colliding concept_N identifier."""
    idx = 1
    while f"concept_{idx}" in existing_ids:
        idx += 1
    candidate = f"concept_{idx}"
    existing_ids.add(candidate)
    return candidate


def _build_strategy_prompt(
    messages: list[ClientMessage],
    extraction: RequirementExtractionResult | None,
) -> str:
    parts = [format_messages_block(messages)]
    if extraction is not None:
        parts.append(f"Project summary: {extraction.summary}")
        confirmed = [r.title for r in extraction.requirements if r.status == "confirmed"]
        if confirmed:
            parts.append("Confirmed features: " + ", ".join(confirmed))
    parts.append(
        "Identify the website_type, primary_purpose, target_audience, key_user_actions, "
        "and recommend a tailored layout_structure, hex color_palette, typography, and UI components."
    )
    return "\n\n".join(parts)


def _build_concepts_prompt(
    messages: list[ClientMessage],
    intelligence: WebsiteDesignIntelligence,
    recommendations: DesignRecommendations,
    *,
    count: int = 5,
    existing_concepts: list[DesignConcept] | None = None,
) -> str:
    lines = [
        format_messages_block(messages),
        f"Website type: {intelligence.website_type}",
        f"Primary purpose: {intelligence.primary_purpose}",
        f"Target audience: {intelligence.target_audience}",
        f"Key user actions: {', '.join(intelligence.key_user_actions)}",
        f"Overall direction: {recommendations.visual_style_direction}",
    ]
    if existing_concepts:
        existing_summary = "\n".join(
            f"- {c.name} (palette {c.color_palette.primary_hex}/{c.color_palette.accent_hex}, tags: {', '.join(c.style_tags)})"
            for c in existing_concepts
        )
        lines.append(
            "Already generated concepts (DO NOT repeat these names, palettes, or themes):\n"
            + existing_summary
        )
    lines.append(
        f"Generate exactly {count} brand-new, genuinely distinct, non-generic visual design "
        "concepts tailored to this project."
    )
    return "\n\n".join(lines)


def _finalize_concepts(
    draft_concepts: list[_LLMConceptDraft],
    *,
    existing_ids: set[str] | None = None,
    existing_names: set[str] | None = None,
    project_id: str | None = None,
    report_version: int = 1,
    batch_number: int = 1,
    allow_name_dedupe_suffix: bool = True,
) -> list[DesignConcept]:
    """Convert draft concepts into DesignConcept models with unique IDs and AI snapshots."""
    concepts: list[DesignConcept] = []
    used_ids = set(existing_ids or set())
    used_names = set(existing_names or set())

    for idx, item in enumerate(draft_concepts, start=1):
        base_name = item.name.strip() or f"Tailored Direction {batch_number}.{idx}"
        name_key = _norm(base_name)
        if name_key in used_names:
            if not allow_name_dedupe_suffix:
                continue
            name = f"{base_name} ({len(used_names) + 1})"
        else:
            name = base_name
        used_names.add(_norm(name))

        palette = _to_palette(item.color_palette)
        typography = _to_typography(item.typography)
        layout = _clean_string_list(
            item.layout_blueprint, ["Hero", "Core Showcase", "Social Proof", "Contact CTA"]
        )
        tags = _clean_string_list(item.style_tags, ["tailored", "modern"])
        fit_reason = (
            item.fit_reason.strip()
            or "Matched to the project's audience and primary user actions."
        )
        notes = (
            item.prompt_or_template_notes.strip()
            or f"{name} visual concept focused on clear user conversion."
        )

        snapshot = DesignConceptSpec(
            name=name,
            fit_reason=fit_reason,
            layout_blueprint=list(layout),
            color_palette=palette.model_copy(deep=True),
            typography=typography.model_copy(deep=True),
            style_tags=list(tags),
            prompt_or_template_notes=notes,
        )

        concepts.append(
            DesignConcept(
                concept_id=_next_concept_id(used_ids),
                project_id=project_id,
                report_version=report_version,
                batch_number=batch_number,
                name=name,
                fit_reason=fit_reason,
                layout_blueprint=layout,
                color_palette=palette,
                typography=typography,
                style_tags=tags,
                prompt_or_template_notes=notes,
                ai_generated_snapshot=snapshot,
                origin="ai_suggestion",
            )
        )

    return concepts


def _merge_user_edits(
    base_snapshot: DesignConceptSpec,
    existing_edits: DesignConceptUserEdits | None,
    request: DesignConceptActionRequest,
    now: datetime,
) -> tuple[DesignConceptUserEdits, dict[str, Any]]:
    """Keep user edits separate from AI snapshot and compute effective display fields."""
    prev_data = (
        existing_edits.model_dump(exclude={"edited_at"})
        if existing_edits is not None
        else {}
    )
    new_fields: dict[str, Any] = {}

    if request.name is not None and request.name.strip():
        new_fields["name"] = request.name.strip()
    if request.fit_reason is not None and request.fit_reason.strip():
        new_fields["fit_reason"] = request.fit_reason.strip()
    if request.layout_blueprint is not None:
        cleaned_layout = [s.strip() for s in request.layout_blueprint if s.strip()]
        if cleaned_layout:
            new_fields["layout_blueprint"] = cleaned_layout
    if request.color_palette is not None:
        new_fields["color_palette"] = request.color_palette
    if request.typography is not None:
        new_fields["typography"] = request.typography
    if request.style_tags is not None:
        cleaned_tags = [t.strip() for t in request.style_tags if t.strip()]
        if cleaned_tags:
            new_fields["style_tags"] = cleaned_tags
    if request.prompt_or_template_notes is not None and request.prompt_or_template_notes.strip():
        new_fields["prompt_or_template_notes"] = request.prompt_or_template_notes.strip()

    if not new_fields:
        raise ValueError("Edit action requires at least one non-empty field update.")

    merged_dict = {**prev_data, **new_fields, "edited_at": now}
    edits_obj = DesignConceptUserEdits.model_validate(merged_dict)

    effective_updates: dict[str, Any] = {
        "name": edits_obj.name if edits_obj.name is not None else base_snapshot.name,
        "fit_reason": (
            edits_obj.fit_reason
            if edits_obj.fit_reason is not None
            else base_snapshot.fit_reason
        ),
        "layout_blueprint": (
            list(edits_obj.layout_blueprint)
            if edits_obj.layout_blueprint is not None
            else list(base_snapshot.layout_blueprint)
        ),
        "color_palette": (
            edits_obj.color_palette.model_copy(deep=True)
            if edits_obj.color_palette is not None
            else base_snapshot.color_palette.model_copy(deep=True)
        ),
        "typography": (
            edits_obj.typography.model_copy(deep=True)
            if edits_obj.typography is not None
            else base_snapshot.typography.model_copy(deep=True)
        ),
        "style_tags": (
            list(edits_obj.style_tags)
            if edits_obj.style_tags is not None
            else list(base_snapshot.style_tags)
        ),
        "prompt_or_template_notes": (
            edits_obj.prompt_or_template_notes
            if edits_obj.prompt_or_template_notes is not None
            else base_snapshot.prompt_or_template_notes
        ),
    }
    return edits_obj, effective_updates


def apply_concept_action_to_suite(
    suite: DesignSuite,
    request: DesignConceptActionRequest,
) -> tuple[DesignSuite, DesignConcept]:
    """Save, unsave, copy, edit, or reset edits on a concept inside a DesignSuite."""
    concepts = [concept.model_copy(deep=True) for concept in suite.concepts]
    target_idx = next(
        (i for i, item in enumerate(concepts) if item.concept_id == request.concept_id),
        None,
    )
    if target_idx is None:
        raise KeyError(
            f"Design concept '{request.concept_id}' was not found in project '{request.project_id}'."
        )

    now = datetime.now(timezone.utc)
    target = concepts[target_idx]
    base_snapshot = target.ai_generated_snapshot
    assert base_snapshot is not None

    if request.action == "save":
        updated = target.model_copy(update={"is_saved": True, "updated_at": now})
        concepts[target_idx] = updated
        return suite.model_copy(update={"concepts": concepts}), updated

    if request.action == "unsave":
        updated = target.model_copy(update={"is_saved": False, "updated_at": now})
        concepts[target_idx] = updated
        return suite.model_copy(update={"concepts": concepts}), updated

    if request.action == "copy":
        existing_ids = {item.concept_id for item in concepts}
        copy_num = 1
        new_id = f"{target.concept_id}_copy_{copy_num}"
        while new_id in existing_ids:
            copy_num += 1
            new_id = f"{target.concept_id}_copy_{copy_num}"

        copied_name = (
            request.name.strip()
            if request.name and request.name.strip()
            else f"{target.name} (Copy)"
        )
        copied = target.model_copy(
            deep=True,
            update={
                "concept_id": new_id,
                "name": copied_name,
                "copied_from_concept_id": target.concept_id,
                "is_saved": False,
                "is_user_edited": False,
                "user_edits": None,
                "version": 1,
                "updated_at": now,
            },
        )
        concepts.append(copied)
        return suite.model_copy(update={"concepts": concepts}), copied

    if request.action == "reset_edits":
        restored = target.model_copy(
            update={
                "name": base_snapshot.name,
                "fit_reason": base_snapshot.fit_reason,
                "layout_blueprint": list(base_snapshot.layout_blueprint),
                "color_palette": base_snapshot.color_palette.model_copy(deep=True),
                "typography": base_snapshot.typography.model_copy(deep=True),
                "style_tags": list(base_snapshot.style_tags),
                "prompt_or_template_notes": base_snapshot.prompt_or_template_notes,
                "user_edits": None,
                "is_user_edited": False,
                "version": target.version + 1,
                "updated_at": now,
            }
        )
        concepts[target_idx] = restored
        return suite.model_copy(update={"concepts": concepts}), restored

    # Edit action: keep AI snapshot untouched and store overrides in user_edits.
    edits_obj, effective_updates = _merge_user_edits(
        base_snapshot, target.user_edits, request, now
    )
    edited = target.model_copy(
        update={
            **effective_updates,
            "user_edits": edits_obj,
            "is_user_edited": True,
            "version": target.version + 1,
            "updated_at": now,
        }
    )
    concepts[target_idx] = edited
    return suite.model_copy(update={"concepts": concepts}), edited


def build_concept_preview(
    project_id: str,
    concept: DesignConcept,
) -> DesignConceptPreviewResponse:
    """Build preview response exposing effective specs, AI original, user edits, and image status."""
    snapshot = concept.ai_generated_snapshot
    assert snapshot is not None
    has_image = bool(
        concept.image_status == "generated"
        and concept.image_path
        and Path(concept.image_path).exists()
    )
    return DesignConceptPreviewResponse(
        project_id=project_id,
        concept=concept,
        ai_original=snapshot,
        user_edits=concept.user_edits,
        has_generated_image=has_image,
    )


def export_design_concept(
    project_id: str,
    concept: DesignConcept,
) -> DesignConceptExportResponse:
    """Export a design concept as CSS variables, JSON tokens, Markdown, and image reference."""
    palette = concept.color_palette
    typo = concept.typography
    css_variables = {
        "--color-primary": palette.primary_hex,
        "--color-secondary": palette.secondary_hex,
        "--color-accent": palette.accent_hex,
        "--color-background": palette.background_hex,
        "--color-text": palette.text_hex,
        "--font-heading": typo.heading_font,
        "--font-body": typo.body_font,
    }
    design_tokens_json = {
        "concept_id": concept.concept_id,
        "name": concept.name,
        "report_version": concept.report_version,
        "colors": palette.model_dump(mode="json"),
        "typography": typo.model_dump(mode="json"),
        "layout_blueprint": list(concept.layout_blueprint),
        "style_tags": list(concept.style_tags),
        "is_user_edited": concept.is_user_edited,
    }
    sections_md = "\n".join(f"- {section}" for section in concept.layout_blueprint)
    markdown_spec = (
        f"# {concept.name} ({concept.concept_id})\n\n"
        f"**Why it fits:** {concept.fit_reason}\n\n"
        f"**Style tags:** {', '.join(concept.style_tags)}\n\n"
        f"## Color Palette\n"
        f"- Primary: `{palette.primary_hex}`\n"
        f"- Secondary: `{palette.secondary_hex}`\n"
        f"- Accent: `{palette.accent_hex}`\n"
        f"- Background: `{palette.background_hex}`\n"
        f"- Text: `{palette.text_hex}`\n\n"
        f"## Typography\n"
        f"- Heading: `{typo.heading_font}`\n"
        f"- Body: `{typo.body_font}`\n\n"
        f"## Layout Blueprint\n{sections_md}\n\n"
        f"## Design Notes\n{concept.prompt_or_template_notes}\n"
    )
    image_available = bool(
        concept.image_status == "generated"
        and concept.image_path
        and Path(concept.image_path).exists()
    )
    return DesignConceptExportResponse(
        project_id=project_id,
        concept_id=concept.concept_id,
        report_version=concept.report_version,
        concept=concept,
        css_variables=css_variables,
        design_tokens_json=design_tokens_json,
        markdown_spec=markdown_spec,
        image_available=image_available,
        image_url=concept.image_url if image_available else None,
        image_path=concept.image_path if image_available else None,
    )


class DesignAgent:
    """Generates website design intelligence, recommendations, initial 5+ concepts, and Show More."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def generate(
        self,
        messages: list[ClientMessage] | str,
        *,
        extraction: RequirementExtractionResult | None = None,
        project_id: str | None = None,
        report_version: int = 1,
        think: bool = False,
    ) -> DesignSuite:
        """Analyze project goals and generate tailored recommendations plus initial 5+ concepts."""
        normalized_messages = normalize_client_messages(
            messages, context_label="design generation"
        )

        strategy_draft = self.model_client.generate_structured(
            system_prompt=_STRATEGY_SYSTEM_PROMPT,
            user_prompt=_build_strategy_prompt(normalized_messages, extraction),
            response_model=_LLMDesignStrategyDraft,
            temperature=self.model_client.config.creative_temperature,
            think=think,
        )

        intelligence = WebsiteDesignIntelligence(
            website_type=strategy_draft.website_type.strip() or "Custom Business Website",
            primary_purpose=strategy_draft.primary_purpose.strip()
            or "Present offerings clearly and convert visitors.",
            target_audience=strategy_draft.target_audience.strip() or "Prospective customers",
            key_user_actions=_clean_string_list(
                strategy_draft.key_user_actions, ["Explore offerings", "Submit inquiry"]
            ),
            origin="ai_suggestion",
        )

        recommendations = DesignRecommendations(
            layout_structure=_clean_string_list(
                strategy_draft.layout_structure,
                ["Hero Section", "Core Offerings", "Trust & Proof", "Primary CTA"],
            ),
            color_palette=_to_palette(strategy_draft.color_palette),
            typography=_to_typography(strategy_draft.typography),
            visual_style_direction=strategy_draft.visual_style_direction.strip()
            or "Clean, focused layout aligned with the client's brand.",
            ui_components_to_prioritize=_clean_string_list(
                strategy_draft.ui_components_to_prioritize,
                ["Clear Hero CTA", "Feature Cards", "Contact / Booking Form"],
            ),
            origin="ai_suggestion",
        )

        concepts_draft = self.model_client.generate_structured(
            system_prompt=_CONCEPTS_SYSTEM_PROMPT,
            user_prompt=_build_concepts_prompt(
                normalized_messages, intelligence, recommendations, count=5
            ),
            response_model=_LLMConceptsBatchDraft,
            temperature=self.model_client.config.creative_temperature,
            think=think,
        )

        concepts = _finalize_concepts(
            concepts_draft.concepts,
            project_id=project_id,
            report_version=report_version,
            batch_number=1,
        )
        return DesignSuite(
            intelligence=intelligence,
            recommendations=recommendations,
            concepts=concepts,
        )

    def generate_more(
        self,
        messages: list[ClientMessage] | str,
        existing_suite: DesignSuite,
        *,
        project_id: str | None = None,
        report_version: int = 1,
        count: int = 5,
        think: bool = False,
    ) -> list[DesignConcept]:
        """Generate `count` additional non-repeating visual concepts consistent with project context."""
        normalized_messages = normalize_client_messages(
            messages, context_label="additional design generation"
        )
        existing_ids = {c.concept_id for c in existing_suite.concepts}
        existing_names = {_norm(c.name) for c in existing_suite.concepts}
        next_batch = max((c.batch_number for c in existing_suite.concepts), default=1) + 1

        collected: list[DesignConcept] = []
        working_existing = list(existing_suite.concepts)

        # Up to 2 passes if Qwen repeats an earlier name so Show More reliably hits `count`.
        for attempt in range(2):
            remaining = count - len(collected)
            if remaining <= 0:
                break

            draft = self.model_client.generate_structured(
                system_prompt=_CONCEPTS_SYSTEM_PROMPT,
                user_prompt=_build_concepts_prompt(
                    normalized_messages,
                    existing_suite.intelligence,
                    existing_suite.recommendations,
                    count=remaining,
                    existing_concepts=working_existing,
                ),
                response_model=_LLMMoreConceptsBatchDraft,
                temperature=self.model_client.config.creative_temperature,
                think=think,
            )

            fresh = _finalize_concepts(
                draft.concepts[:remaining],
                existing_ids=existing_ids,
                existing_names=existing_names,
                project_id=project_id,
                report_version=report_version,
                batch_number=next_batch,
                allow_name_dedupe_suffix=(attempt == 1),
            )
            for item in fresh:
                existing_ids.add(item.concept_id)
                existing_names.add(_norm(item.name))
                collected.append(item)
                working_existing.append(item)

        return collected
