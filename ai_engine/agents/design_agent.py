"""AI design intelligence, recommendations, Show More concepts, and actions.

Supports:
- Initial 5+ distinct, niche-matched visual design concepts.
- `generate_more(...)` for Show More Designs (+5 non-repeating concepts per click).
- Save, unsave, copy, edit, reset_edits, preview, and export while strictly
  separating immutable `ai_generated_snapshot` from `user_edits`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import threading
import time
from typing import Any

from pydantic import BaseModel, Field

from ai_engine.agents._common import format_messages_block, normalize_client_messages
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.curated_designs import (
    _build_preview_spec,
    _LAYOUT_PRESETS,
    _rank_presets_for_message,
    attach_curated_templates,
    build_more_curated_concepts,
    detect_client_color_hints,
    detect_website_category,
    extract_requested_sections,
    preset_for_role,
    resolve_template_key,
)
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
Never claim the client chose colors or fonts unless explicitly stated.

Rules:
1. intelligence: Identify specific website_type (2-5 words), concise primary_purpose (<10 words),
   target_audience (<8 words), and 3-4 short key_user_actions.
2. recommendations: Keep every description crisp:
   - layout_structure: 4-5 short section names.
   - color_palette: Valid #RRGGBB hex codes with short mood_explanation (<8 words).
   - typography: Clean heading_font + body_font pairing and brief pairing_rationale (<8 words).
   - visual_style_direction: 1 short sentence (<14 words).
   - ui_components_to_prioritize: 3-4 short UI component labels.
Return valid JSON matching the schema."""

_CONCEPTS_SYSTEM_PROMPT = """You are a senior brand and web UI designer.
Create 5 distinct, project-specific website design concepts tailored to this client
(never generic names like 'Concept 1' or literal props like 'Paper Stack' or 'Mono Block').

Keep every string ultra-short (2-5 words max to stay fast):
1. name: 2-3 word website UI theme name (e.g. 'Editorial Flagship', 'Bento Catalog').
2. fit_reason: Under 7 words explaining fit.
3. layout_blueprint: 3 real UI section names (e.g. 'Hero', 'Services Grid', 'CTA').
4. color_palette: Valid #RRGGBB hex codes + 2-3 word mood_explanation.
5. typography: Real web font pair + 2-3 word pairing_rationale.
6. style_tags: 2 short UI style words.
7. prompt_or_template_notes: 6-10 word website homepage UI scene with nav, hero, and cards.

Make all 5 concepts distinct website layouts. Never repeat listed names. Return valid JSON."""

_SHORT_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{3})$")
_FULL_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{6})$")


class _LLMPaletteDraft(BaseModel):
    primary_hex: str
    secondary_hex: str
    accent_hex: str
    background_hex: str
    text_hex: str
    mood_explanation: str


class _LLMTypographyDraft(BaseModel):
    heading_font: str
    body_font: str
    pairing_rationale: str


class _LLMDesignStrategyDraft(BaseModel):
    website_type: str
    primary_purpose: str
    target_audience: str
    key_user_actions: list[str] = Field(..., min_length=2)
    layout_structure: list[str] = Field(..., min_length=3)
    color_palette: _LLMPaletteDraft
    typography: _LLMTypographyDraft
    visual_style_direction: str
    ui_components_to_prioritize: list[str] = Field(..., min_length=2)


class _LLMConceptDraft(BaseModel):
    name: str
    fit_reason: str
    layout_blueprint: list[str] = Field(..., min_length=3)
    color_palette: _LLMPaletteDraft
    typography: _LLMTypographyDraft
    style_tags: list[str] = Field(..., min_length=2)
    prompt_or_template_notes: str


class _LLMLiveConceptSpec(BaseModel):
    name: str
    screen_role: str
    tagline: str


class _LLMFastDesignDraft(BaseModel):
    website_type: str
    primary_purpose: str
    target_audience: str
    visual_style_direction: str
    concepts: list[_LLMLiveConceptSpec] = Field(..., min_length=5, max_length=5)


class _LLMLiveMoreConceptsDraft(BaseModel):
    concepts: list[_LLMLiveConceptSpec] = Field(..., min_length=1)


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
    client_text = " ".join(m.text.strip() for m in messages if m.sender == "client" and m.text.strip())
    parts: list[str] = []
    if extraction is not None:
        parts.append(f"Project summary: {extraction.summary}")
        confirmed = [r.title for r in extraction.requirements if r.status == "confirmed"]
        if confirmed:
            parts.append("Confirmed features: " + ", ".join(confirmed[:10]))
        if client_text:
            parts.append(f"Client brief excerpt: {client_text[:420]}")
    else:
        parts.append(format_messages_block(messages))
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
    client_text = " ".join(m.text.strip() for m in messages if m.sender == "client" and m.text.strip())
    lines = [
        f"Client focus: {client_text[:280]}" if client_text else format_messages_block(messages),
        f"Website type: {intelligence.website_type}",
        f"Primary purpose: {intelligence.primary_purpose}",
        f"Target audience: {intelligence.target_audience}",
        f"Key user actions: {', '.join(intelligence.key_user_actions[:4])}",
        f"Overall direction: {recommendations.visual_style_direction}",
    ]
    if existing_concepts:
        existing_summary = "\n".join(
            f"- {c.name} [{c.layout_architecture or 'standard'}] "
            f"({c.color_palette.primary_hex}/{c.color_palette.accent_hex}, "
            f"tags: {', '.join(c.style_tags[:3])})"
            for c in existing_concepts
        )
        lines.append(
            "Already generated concepts (DO NOT repeat these names, layouts, palettes, or themes):\n"
            + existing_summary
        )
    lines.append(
        f"Generate exactly {count} brand-new, genuinely distinct visual design "
        "concepts tailored to this project with non-overlapping layout architectures."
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


_DESIGN_CACHE_LOCK = threading.Lock()
_DESIGN_SUITE_CACHE: dict[str, DesignSuite] = {}
_DESIGN_CACHE_MAX_ENTRIES = 64


def _design_cache_key(
    model_client: OllamaModelClient,
    messages: list[ClientMessage],
    extraction: RequirementExtractionResult | None,
) -> str:
    raw_client = getattr(model_client, "_client", None)
    client_type = type(raw_client).__name__ if raw_client is not None else "none"
    client_identity = (
        f"ollama:{model_client.config.model_name}"
        if client_type == "Client"
        else f"client:{id(raw_client)}:{model_client.config.model_name}"
    )
    raw_msg = "|".join(f"{m.sender}:{m.text.strip()}" for m in messages)
    ext_sig = (
        "|".join(r.title for r in extraction.requirements if r.status == "confirmed")
        if extraction is not None
        else ""
    )
    digest = hashlib.sha256(f"{client_identity}||{raw_msg}||{ext_sig}".encode("utf-8")).hexdigest()
    return digest


def _enforce_concept_diversity(
    concepts: list[DesignConcept],
    *,
    client_text: str,
    intelligence: WebsiteDesignIntelligence,
    seed_concepts: list[DesignConcept] | None = None,
) -> list[DesignConcept]:
    """Ensure concepts within a batch never collapse onto duplicate palettes/layouts."""
    category = detect_website_category(client_text, intelligence)
    ranked_pool = [
        p for p, _s in _rank_presets_for_message(list(_LAYOUT_PRESETS), client_text, category)
    ]

    seen_palettes: set[tuple[str, str]] = {
        (c.color_palette.primary_hex.upper(), c.color_palette.accent_hex.upper())
        for c in (seed_concepts or [])
    }
    seen_fonts: set[tuple[str, str]] = {
        (c.typography.heading_font.lower(), c.typography.body_font.lower())
        for c in (seed_concepts or [])
    }
    seen_layouts: set[str] = {
        tuple_sig
        for c in (seed_concepts or [])
        if (tuple_sig := " -> ".join(c.layout_blueprint).lower())
    }

    diversified: list[DesignConcept] = []
    for idx, concept in enumerate(concepts):
        pal_sig = (
            concept.color_palette.primary_hex.upper(),
            concept.color_palette.accent_hex.upper(),
        )
        font_sig = (
            concept.typography.heading_font.lower(),
            concept.typography.body_font.lower(),
        )
        layout_sig = " -> ".join(concept.layout_blueprint).lower()

        preset = ranked_pool[(len(seed_concepts or []) + idx) % len(ranked_pool)]
        updates: dict[str, Any] = {}

        if pal_sig in seen_palettes:
            alt = next(
                (
                    p
                    for p in ranked_pool
                    if (p.primary_hex.upper(), p.accent_hex.upper()) not in seen_palettes
                ),
                preset,
            )
            updates["color_palette"] = ColorPaletteRecommendation(
                primary_hex=alt.primary_hex,
                secondary_hex=alt.secondary_hex,
                accent_hex=alt.accent_hex,
                background_hex=alt.background_hex,
                text_hex=alt.text_hex,
                mood_explanation=alt.mood_explanation,
            )
            pal_sig = (alt.primary_hex.upper(), alt.accent_hex.upper())

        if font_sig in seen_fonts:
            alt_f = next(
                (
                    p
                    for p in ranked_pool
                    if (p.heading_font.lower(), p.body_font.lower()) not in seen_fonts
                ),
                preset,
            )
            updates["typography"] = TypographyRecommendation(
                heading_font=alt_f.heading_font,
                body_font=alt_f.body_font,
                pairing_rationale=alt_f.pairing_rationale,
            )
            font_sig = (alt_f.heading_font.lower(), alt_f.body_font.lower())

        if layout_sig in seen_layouts:
            alt_l = next(
                (
                    p
                    for p in ranked_pool
                    if " -> ".join(p.layout_blueprint).lower() not in seen_layouts
                ),
                preset,
            )
            updates["layout_blueprint"] = list(alt_l.layout_blueprint)
            layout_sig = " -> ".join(alt_l.layout_blueprint).lower()

        seen_palettes.add(pal_sig)
        seen_fonts.add(font_sig)
        seen_layouts.add(layout_sig)

        if updates:
            updated_concept = concept.model_copy(update=updates)
            snapshot = DesignConceptSpec(
                name=updated_concept.name,
                fit_reason=updated_concept.fit_reason,
                layout_blueprint=list(updated_concept.layout_blueprint),
                color_palette=updated_concept.color_palette.model_copy(deep=True),
                typography=updated_concept.typography.model_copy(deep=True),
                style_tags=list(updated_concept.style_tags),
                prompt_or_template_notes=updated_concept.prompt_or_template_notes,
            )
            diversified.append(updated_concept.model_copy(update={"ai_generated_snapshot": snapshot}))
        else:
            diversified.append(concept)
    return diversified


class DesignAgent:
    """Generates website design intelligence, recommendations, initial 5+ concepts, and Show More."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def _build_live_concepts(
        self,
        *,
        specs: list[_LLMLiveConceptSpec],
        ranked_pool: list[Any],
        category: Any,
        client_text: str,
        intelligence: WebsiteDesignIntelligence,
        extraction: RequirementExtractionResult | None,
        project_id: str | None,
        report_version: int,
        batch_number: int,
        rank_offset: int,
        seed_concepts: list[DesignConcept] | None,
        color_hint: tuple[str, str, str, str, str] | None,
    ) -> list[DesignConcept]:
        """Materialize distinct project-specific DesignConcept objects from live Qwen specs."""
        used_ids = {c.concept_id for c in (seed_concepts or [])}
        used_names = {_norm(c.name) for c in (seed_concepts or [])}
        used_archs = {
            c.layout_architecture
            for c in (seed_concepts or [])
            if c.layout_architecture
        }
        default_nav = extract_requested_sections(client_text, category)

        built: list[DesignConcept] = []
        for idx, spec in enumerate(specs):
            candidate_preset = preset_for_role(spec.screen_role, rank_offset + idx)
            if candidate_preset.layout_architecture in used_archs:
                candidate_preset = next(
                    (p for p in ranked_pool if p.layout_architecture not in used_archs),
                    ranked_pool[(rank_offset + idx) % len(ranked_pool)],
                )
            used_archs.add(candidate_preset.layout_architecture)

            raw_name = (spec.name or "").strip().replace("_", " ")
            conflicting_preset_labels = {
                _norm(p.name)
                for p in _LAYOUT_PRESETS
                if p.layout_architecture != candidate_preset.layout_architecture
            } | {
                _norm(p.layout_architecture.replace("_", " "))
                for p in _LAYOUT_PRESETS
            } | {
                _norm(p.slug.replace("_", " "))
                for p in _LAYOUT_PRESETS
                if p.layout_architecture != candidate_preset.layout_architecture
            }
            if not raw_name or _norm(raw_name) in conflicting_preset_labels:
                raw_name = candidate_preset.name
            elif raw_name == raw_name.lower():
                raw_name = raw_name.title()
            name = raw_name
            if _norm(name) in used_names:
                name = f"{raw_name} Edition"
            used_names.add(_norm(name))

            p_hex, s_hex, a_hex, b_hex, t_hex = (
                color_hint
                if idx == 0 and color_hint is not None
                else (
                    candidate_preset.primary_hex,
                    candidate_preset.secondary_hex,
                    candidate_preset.accent_hex,
                    candidate_preset.background_hex,
                    candidate_preset.text_hex,
                )
            )
            palette = ColorPaletteRecommendation(
                primary_hex=p_hex,
                secondary_hex=s_hex,
                accent_hex=a_hex,
                background_hex=b_hex,
                text_hex=t_hex,
                mood_explanation=candidate_preset.mood_explanation,
            )
            typography = TypographyRecommendation(
                heading_font=candidate_preset.heading_font,
                body_font=candidate_preset.body_font,
                pairing_rationale=candidate_preset.pairing_rationale,
            )
            sec_names = default_nav[:4]
            tagline = (spec.tagline or "").strip()
            preview = _build_preview_spec(
                category,
                candidate_preset,
                sec_names,
                client_text=client_text,
                extraction=extraction,
                intelligence=intelligence,
                headline_override=tagline or None,
            )
            fit_reason = tagline or (
                f"{candidate_preset.visual_style} direction tailored for {intelligence.website_type}."
            )
            notes = (
                f"{name} ({candidate_preset.layout_architecture}) for {intelligence.website_type} — "
                f"sections: {', '.join(preview['navLinks'])}; headline: {preview['heroHeadline']}."
            )
            snapshot = DesignConceptSpec(
                name=name,
                fit_reason=fit_reason,
                layout_blueprint=list(sec_names) or list(candidate_preset.layout_blueprint),
                color_palette=palette.model_copy(deep=True),
                typography=typography.model_copy(deep=True),
                style_tags=list(candidate_preset.style_tags),
                prompt_or_template_notes=notes,
            )
            cid = _next_concept_id(used_ids)
            t_key = resolve_template_key(category.key, candidate_preset.slug)
            built.append(
                DesignConcept(
                    concept_id=cid,
                    project_id=project_id,
                    report_version=report_version,
                    batch_number=batch_number,
                    name=name,
                    fit_reason=fit_reason,
                    layout_blueprint=list(snapshot.layout_blueprint),
                    color_palette=palette,
                    typography=typography,
                    style_tags=list(candidate_preset.style_tags),
                    prompt_or_template_notes=notes,
                    ai_generated_snapshot=snapshot,
                    template_key=t_key,
                    design_category=intelligence.website_type,
                    layout_architecture=candidate_preset.layout_architecture,
                    visual_style_summary=candidate_preset.visual_style,
                    why_it_suits=fit_reason,
                    relevance_rank=rank_offset + idx + 1,
                    relevance_score=max(65, 96 - (rank_offset + idx) * 4),
                    preview_spec=preview,
                    origin="ai_suggestion",
                )
            )
        return _enforce_concept_diversity(
            built,
            client_text=client_text,
            intelligence=intelligence,
            seed_concepts=seed_concepts,
        )

    def generate(
        self,
        messages: list[ClientMessage] | str,
        *,
        extraction: RequirementExtractionResult | None = None,
        project_id: str | None = None,
        report_version: int = 1,
        think: bool = False,
        use_cache: bool = True,
    ) -> DesignSuite:
        """Analyze project goals and generate tailored recommendations plus initial 5+ concepts."""
        normalized_messages = normalize_client_messages(
            messages, context_label="design generation"
        )
        client_text = " ".join(
            m.text.strip() for m in normalized_messages if m.sender == "client" and m.text.strip()
        )
        cache_key = _design_cache_key(self.model_client, normalized_messages, extraction)
        if use_cache:
            with _DESIGN_CACHE_LOCK:
                cached_suite = _DESIGN_SUITE_CACHE.get(cache_key)
            if cached_suite is not None:
                t_start = time.perf_counter()
                rebound_concepts = [
                    c.model_copy(update={"project_id": project_id, "report_version": report_version})
                    for c in cached_suite.concepts
                ]
                rebound = cached_suite.model_copy(update={"concepts": rebound_concepts})
                tpl_start = time.perf_counter()
                rebound = attach_curated_templates(
                    rebound, client_text=client_text, offset=0, extraction=extraction
                )
                tpl_ms = round((time.perf_counter() - tpl_start) * 1000, 2)
                return rebound.model_copy(
                    update={
                        "telemetry_ms": {
                            "analysis_ms": round((time.perf_counter() - t_start) * 1000, 2),
                            "template_retrieval_ms": tpl_ms,
                            "cache_hit": 1.0,
                        }
                    }
                )

        analysis_start = time.perf_counter()
        if self.model_client.is_live_ollama_client():
            fast_system = (
                "Senior UI/UX director: return compact JSON for this specific client project.\n"
                "Choose 5 DISTINCT `screen_role` values from: "
                "split_editorial, catalog_filter_grid, product_detail, analytics_dashboard, mobile_app_frames, "
                "brand_moodboard, minimal_clean, bento_mosaic, asymmetric_bold, immersive_dark, sidebar_rail, "
                "action_widget, panorama_gallery, monogram_tiers, magazine_masthead.\n"
                "Guidance: e-commerce -> storefront + catalog_filter_grid + product_detail + mobile_app_frames + brand_moodboard; "
                "dashboard/SaaS -> analytics_dashboard + sidebar_rail + minimal_clean + immersive_dark + monogram_tiers; "
                "mobile app -> mobile_app_frames + minimal_clean + immersive_dark + action_widget + brand_moodboard.\n"
                "Use crisp domain-specific Title Case for website_type and each 2-3 word concept name "
                "(never copy screen_role tokens or unrelated layout preset names), plus a crisp 5-8 word project tagline."
            )
            fast_draft = self.model_client.generate_structured(
                system_prompt=fast_system,
                user_prompt=_build_strategy_prompt(normalized_messages, extraction),
                response_model=_LLMFastDesignDraft,
                temperature=self.model_client.config.creative_temperature,
                think=think,
                num_predict=460,
            )
            raw_type = fast_draft.website_type.strip()
            clean_type = (
                raw_type.replace("_", " ").title()
                if "_" in raw_type or raw_type == raw_type.lower()
                else raw_type
            ) or "Custom Digital Product"
            intelligence = WebsiteDesignIntelligence(
                website_type=clean_type,
                primary_purpose=fast_draft.primary_purpose.strip()
                or "Present offerings clearly and convert visitors.",
                target_audience=fast_draft.target_audience.strip() or "Prospective customers",
                key_user_actions=(
                    [
                        r.title
                        for r in (extraction.requirements if extraction else [])
                        if r.status == "confirmed" and r.category == "features"
                    ][:4]
                    or ["Explore offerings", "Submit inquiry"]
                ),
                origin="ai_suggestion",
            )
            category = detect_website_category(client_text, intelligence)
            preferred_slugs = set(category.preferred_presets)
            ranked_pool = [
                p
                for p, _s in (
                    _rank_presets_for_message(
                        [p for p in _LAYOUT_PRESETS if p.slug in preferred_slugs], client_text, category
                    )
                    + _rank_presets_for_message(
                        [p for p in _LAYOUT_PRESETS if p.slug not in preferred_slugs], client_text, category
                    )
                )
            ]
            top_preset = ranked_pool[0]
            color_hint = detect_client_color_hints(client_text)
            rec_p, rec_s, rec_a, rec_bg, rec_txt = color_hint or (
                top_preset.primary_hex,
                top_preset.secondary_hex,
                top_preset.accent_hex,
                top_preset.background_hex,
                top_preset.text_hex,
            )
            recommendations = DesignRecommendations(
                layout_structure=list(top_preset.layout_blueprint),
                color_palette=ColorPaletteRecommendation(
                    primary_hex=rec_p,
                    secondary_hex=rec_s,
                    accent_hex=rec_a,
                    background_hex=rec_bg,
                    text_hex=rec_txt,
                    mood_explanation=top_preset.mood_explanation,
                ),
                typography=TypographyRecommendation(
                    heading_font=top_preset.heading_font,
                    body_font=top_preset.body_font,
                    pairing_rationale=top_preset.pairing_rationale,
                ),
                visual_style_direction=fast_draft.visual_style_direction.strip()
                or top_preset.visual_style,
                ui_components_to_prioritize=list(top_preset.layout_blueprint[:4]),
                origin="ai_suggestion",
            )
            diverse_concepts = self._build_live_concepts(
                specs=fast_draft.concepts[:5],
                ranked_pool=ranked_pool,
                category=category,
                client_text=client_text,
                intelligence=intelligence,
                extraction=extraction,
                project_id=project_id,
                report_version=report_version,
                batch_number=1,
                rank_offset=0,
                seed_concepts=None,
                color_hint=color_hint,
            )
        else:
            strategy_draft = self.model_client.generate_structured(
                system_prompt=_STRATEGY_SYSTEM_PROMPT,
                user_prompt=_build_strategy_prompt(normalized_messages, extraction),
                response_model=_LLMDesignStrategyDraft,
                temperature=self.model_client.config.creative_temperature,
                think=think,
                num_predict=260,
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
                num_predict=450,
            )

            raw_concepts = _finalize_concepts(
                concepts_draft.concepts,
                project_id=project_id,
                report_version=report_version,
                batch_number=1,
            )
            diverse_concepts = _enforce_concept_diversity(
                raw_concepts,
                client_text=client_text,
                intelligence=intelligence,
            )
        analysis_ms = round((time.perf_counter() - analysis_start) * 1000, 2)

        tpl_start = time.perf_counter()
        suite = attach_curated_templates(
            DesignSuite(
                intelligence=intelligence,
                recommendations=recommendations,
                concepts=diverse_concepts,
            ),
            client_text=client_text,
            offset=0,
            extraction=extraction,
        )
        tpl_ms = round((time.perf_counter() - tpl_start) * 1000, 2)
        suite = suite.model_copy(
            update={
                "telemetry_ms": {
                    "analysis_ms": analysis_ms,
                    "template_retrieval_ms": tpl_ms,
                }
            }
        )
        if use_cache:
            with _DESIGN_CACHE_LOCK:
                if len(_DESIGN_SUITE_CACHE) >= _DESIGN_CACHE_MAX_ENTRIES:
                    _DESIGN_SUITE_CACHE.pop(next(iter(_DESIGN_SUITE_CACHE)))
                _DESIGN_SUITE_CACHE[cache_key] = suite.model_copy(deep=True)
        return suite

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
        client_text = " ".join(
            m.text.strip() for m in normalized_messages if m.sender == "client" and m.text.strip()
        )
        existing_ids = {c.concept_id for c in existing_suite.concepts}
        existing_names = {_norm(c.name) for c in existing_suite.concepts}
        next_batch = max((c.batch_number for c in existing_suite.concepts), default=1) + 1

        collected: list[DesignConcept] = []
        working_existing = list(existing_suite.concepts)

        # Run 1 focused pass on real Ollama CPU (2 passes on stub/offline test)
        max_passes = 1 if self.model_client.is_live_ollama_client() else 2
        for attempt in range(max_passes):
            remaining = count - len(collected)
            if remaining <= 0:
                break

            if self.model_client.is_live_ollama_client():
                category = detect_website_category(client_text, existing_suite.intelligence)
                preferred_slugs = set(category.preferred_presets)
                ranked_pool = [
                    p
                    for p, _s in (
                        _rank_presets_for_message(
                            [p for p in _LAYOUT_PRESETS if p.slug in preferred_slugs], client_text, category
                        )
                        + _rank_presets_for_message(
                            [p for p in _LAYOUT_PRESETS if p.slug not in preferred_slugs], client_text, category
                        )
                    )
                ]
                offset = len(working_existing)
                live_more = self.model_client.generate_structured(
                    system_prompt=(
                        "Return JSON with new distinct `concepts` (2-3 word Title Case name, unseen screen_role, short 5-8 word tagline). "
                        "Never repeat already listed names or screen roles."
                    ),
                    user_prompt=_build_concepts_prompt(
                        normalized_messages,
                        existing_suite.intelligence,
                        existing_suite.recommendations,
                        count=remaining,
                        existing_concepts=working_existing,
                    ),
                    response_model=_LLMLiveMoreConceptsDraft,
                    temperature=self.model_client.config.creative_temperature,
                    think=think,
                    num_predict=400,
                )
                fresh = self._build_live_concepts(
                    specs=live_more.concepts[:remaining],
                    ranked_pool=ranked_pool,
                    category=category,
                    client_text=client_text,
                    intelligence=existing_suite.intelligence,
                    extraction=None,
                    project_id=project_id,
                    report_version=report_version,
                    batch_number=next_batch,
                    rank_offset=offset,
                    seed_concepts=working_existing,
                    color_hint=None,
                )
                for item in fresh:
                    existing_ids.add(item.concept_id)
                    existing_names.add(_norm(item.name))
                    collected.append(item)
                    working_existing.append(item)
                continue
            else:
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
                    num_predict=600,
                )
                draft_concepts = draft.concepts[:remaining]

            fresh = _finalize_concepts(
                draft_concepts,
                existing_ids=existing_ids,
                existing_names=existing_names,
                project_id=project_id,
                report_version=report_version,
                batch_number=next_batch,
                allow_name_dedupe_suffix=(attempt == 1),
            )
            fresh = _enforce_concept_diversity(
                fresh,
                client_text=client_text,
                intelligence=existing_suite.intelligence,
                seed_concepts=working_existing,
            )
            for item in fresh:
                existing_ids.add(item.concept_id)
                existing_names.add(_norm(item.name))
                collected.append(item)
                working_existing.append(item)

        if len(collected) < count:
            temp_suite = existing_suite.model_copy(update={"concepts": working_existing})
            curated_fill = build_more_curated_concepts(
                temp_suite,
                client_text=client_text,
                project_id=project_id,
                report_version=report_version,
                count=count - len(collected),
                batch_number=next_batch,
            )
            collected.extend(curated_fill)

        # Ensure every returned Show More concept carries an unseen layout architecture & SVG preview
        padded_suite = existing_suite.model_copy(update={"concepts": collected[:count]})
        enriched_suite = attach_curated_templates(
            padded_suite,
            client_text=client_text,
            offset=len(existing_suite.concepts),
        )
        return list(enriched_suite.concepts)
