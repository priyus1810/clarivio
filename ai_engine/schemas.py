"""Strict Pydantic schemas and data rules for the CLARIVIO AI engine.

This file defines the single source-of-truth JSON contract shared across all
AI agents, the orchestrator, tests, and the future Backend HTTP API.

Key safety rules enforced by these schemas:
1. Client-confirmed facts must carry verbatim client evidence quotes.
2. AI recommendations and design ideas are explicitly tagged as AI suggestions,
   never disguised as client-confirmed facts.
3. Deliverables track client confirmation and freelancer completion separately.
4. Contradictions require at least two supporting client statements.
5. Design suites must include at least five project-specific visual concepts.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CLARITY_DIMENSIONS: tuple[str, ...] = (
    "features",
    "constraints",
    "budget",
    "timeline",
    "content",
    "responsibilities",
)

RequirementStatus = Literal["confirmed", "unclear", "missing"]
ClarityDimensionName = Literal[
    "features",
    "constraints",
    "budget",
    "timeline",
    "content",
    "responsibilities",
]
ClarityLevel = Literal["clear", "partial", "missing"]
SeverityLevel = Literal["low", "medium", "high"]
PriorityLevel = Literal["high", "medium", "low"]
ScopeChangeType = Literal[
    "added",
    "modified",
    "removed",
    "clarified",
    "contradiction_introduced",
]

_HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _require_non_empty(value: str, field_name: str) -> str:
    """Trim whitespace and reject empty strings."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


def _validate_hex_color(value: str) -> str:
    """Validate and normalize 6-digit hex color strings like #1A2B3C."""
    cleaned = value.strip().upper()
    if not _HEX_COLOR_PATTERN.match(cleaned):
        raise ValueError(
            f"Invalid hex color '{value}'. Expected 6-digit hex format like #1A2B3C."
        )
    return cleaned


_SMART_PUNCTUATION_TABLE = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
    }
)


def _normalize_whitespace(text: str) -> str:
    """Normalize smart punctuation, whitespace, and casing for quote matching."""
    cleaned = text.translate(_SMART_PUNCTUATION_TABLE)
    return " ".join(cleaned.split()).lower()


class ClientMessage(BaseModel):
    """A single message stored in the project's conversation memory."""

    message_id: str = Field(..., min_length=1)
    sender: Literal["client", "freelancer"] = "client"
    text: str = Field(..., min_length=1)
    timestamp: datetime | None = None

    @field_validator("message_id", "text")
    @classmethod
    def _clean_text(cls, value: str, info) -> str:
        return _require_non_empty(value, info.field_name)


class EvidenceQuote(BaseModel):
    """Exact quote copied from a client message to prove a fact or issue."""

    message_id: str = Field(..., min_length=1)
    quote: str = Field(..., min_length=1)
    note: str | None = None

    @field_validator("message_id", "quote")
    @classmethod
    def _clean_required(cls, value: str, info) -> str:
        return _require_non_empty(value, info.field_name)


def find_quote_message_id(
    quote: str,
    messages: list[ClientMessage],
    *,
    preferred_message_id: str | None = None,
) -> str | None:
    """Return the client message_id containing quote, or None if not found."""
    normalized_quote = _normalize_whitespace(quote)
    if not normalized_quote:
        return None

    client_messages = [msg for msg in messages if msg.sender == "client"]
    if preferred_message_id:
        for msg in client_messages:
            if msg.message_id == preferred_message_id and normalized_quote in _normalize_whitespace(msg.text):
                return msg.message_id
        return None

    for msg in client_messages:
        if normalized_quote in _normalize_whitespace(msg.text):
            return msg.message_id
    return None


def quote_exists_in_messages(
    quote: str,
    messages: list[ClientMessage],
    *,
    message_id: str | None = None,
) -> bool:
    """Check whether a quoted statement appears in the client's messages."""
    return (
        find_quote_message_id(quote, messages, preferred_message_id=message_id)
        is not None
    )


def _find_verbatim_span_in_message(
    quote: str,
    message_text: str,
) -> str | None:
    """Safely extract an exact verbatim client span when minor punctuation differs.

    Only succeeds if >=3 content words appear in exact sequence inside a tight
    window within the real client message, returning the literal substring from
    `message_text` so zero wording is ever fabricated.
    """
    q_words = re.findall(r"[a-z0-9$€£₹%]+", quote.translate(_SMART_PUNCTUATION_TABLE).lower())
    if len(q_words) < 3:
        return None
    stopwords = {"a", "an", "the", "and", "or", "with", "to", "for", "of", "in", "on", "is"}
    sig_words = [w for w in q_words if w not in stopwords]
    if len(sig_words) < 2:
        sig_words = q_words

    norm_msg = message_text.translate(_SMART_PUNCTUATION_TABLE)
    tokens = [
        (m.group(0).lower(), m.start(), m.end())
        for m in re.finditer(r"[a-zA-Z0-9$€£₹%]+", norm_msg)
    ]
    if len(tokens) < len(sig_words):
        return None

    for start_idx in range(len(tokens)):
        if tokens[start_idx][0] != sig_words[0]:
            continue
        pos = start_idx + 1
        matched_indices = [start_idx]
        max_end_idx = min(len(tokens), start_idx + len(q_words) + 4)
        ok = True
        for target_word in sig_words[1:]:
            found_at = None
            while pos < max_end_idx:
                if tokens[pos][0] == target_word:
                    found_at = pos
                    pos += 1
                    break
                pos += 1
            if found_at is None:
                ok = False
                break
            matched_indices.append(found_at)
        if ok and len(matched_indices) == len(sig_words):
            char_start = tokens[matched_indices[0]][1]
            char_end = tokens[matched_indices[-1]][2]
            verbatim = message_text[char_start:char_end].strip()
            if verbatim and len(verbatim) <= 220:
                return verbatim
    return None


def ground_quotes(
    quotes: list[EvidenceQuote],
    messages: list[ClientMessage],
) -> list[EvidenceQuote]:
    """Keep only quotes verified against client messages, fixing message_id if needed."""
    grounded: list[EvidenceQuote] = []
    seen: set[tuple[str, str]] = set()
    client_messages = [msg for msg in messages if msg.sender == "client"]

    for item in quotes:
        quote_text = item.quote
        matched_id = find_quote_message_id(
            quote_text, messages, preferred_message_id=item.message_id
        )
        if matched_id is None:
            matched_id = find_quote_message_id(quote_text, messages)
        if matched_id is None:
            # Safe ordered-token fallback returning verbatim substring directly from client text
            ordered_msgs = sorted(
                client_messages,
                key=lambda m: 0 if m.message_id == item.message_id else 1,
            )
            for msg in ordered_msgs:
                verbatim = _find_verbatim_span_in_message(quote_text, msg.text)
                if verbatim:
                    matched_id = msg.message_id
                    quote_text = verbatim
                    break
        if matched_id is None:
            continue

        dedupe_key = (matched_id, _normalize_whitespace(quote_text))
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        grounded.append(
            EvidenceQuote(message_id=matched_id, quote=quote_text, note=item.note)
        )

    return grounded


class RequirementItem(BaseModel):
    """A single project requirement classified as confirmed, unclear, or missing."""

    id: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    status: RequirementStatus
    evidence: list[EvidenceQuote] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_evidence_rules(self) -> RequirementItem:
        if self.status == "confirmed" and not self.evidence:
            raise ValueError(
                "Confirmed requirements must include at least one client EvidenceQuote."
            )
        if self.status == "missing" and self.evidence:
            raise ValueError(
                "Missing requirements cannot include confirmed client evidence."
            )
        return self


class ClarityDimension(BaseModel):
    """Clarity score and evidence breakdown for one core project dimension."""

    dimension: ClarityDimensionName
    score: int = Field(..., ge=0, le=100)
    level: ClarityLevel
    confirmed_facts: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    evidence: list[EvidenceQuote] = Field(default_factory=list)


class ProjectClarityAnalysis(BaseModel):
    """Clarity evaluation covering all six required project areas."""

    overall_score: int = Field(..., ge=0, le=100)
    overall_level: ClarityLevel
    dimensions: list[ClarityDimension]

    @model_validator(mode="after")
    def _validate_all_six_dimensions(self) -> ProjectClarityAnalysis:
        seen = [item.dimension for item in self.dimensions]
        if len(seen) != len(set(seen)):
            raise ValueError("Clarity dimensions must not contain duplicates.")
        missing = [name for name in CLARITY_DIMENSIONS if name not in seen]
        if missing:
            raise ValueError(
                f"Clarity analysis is missing required dimension(s): {missing}"
            )
        return self


class VagueTermItem(BaseModel):
    """A vague word or phrase used by the client that needs measurable definition."""

    term: str = Field(..., min_length=1)
    source_quote: EvidenceQuote
    why_vague: str = Field(..., min_length=1)
    clarification_needed: str = Field(..., min_length=1)


class ContradictionItem(BaseModel):
    """A conflict between two or more statements made by the client."""

    id: str = Field(..., min_length=1)
    topic: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    severity: SeverityLevel
    supporting_statements: list[EvidenceQuote] = Field(..., min_length=2)


class ClarificationQuestion(BaseModel):
    """A ready-to-send question for the freelancer to ask the client."""

    id: str = Field(..., min_length=1)
    target_area: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)
    why_it_matters: str = Field(..., min_length=1)
    priority: PriorityLevel
    linked_requirement_ids: list[str] = Field(default_factory=list)
    origin: Literal["ai_suggestion"] = "ai_suggestion"


class FreelancerSuggestion(BaseModel):
    """Project-specific advice for the freelancer, separate from client facts."""

    id: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    recommendation: str = Field(..., min_length=1)
    rationale: str = Field(..., min_length=1)
    origin: Literal["ai_suggestion"] = "ai_suggestion"


class ColorPaletteRecommendation(BaseModel):
    """Hex color palette with design rationale."""

    primary_hex: str
    secondary_hex: str
    accent_hex: str
    background_hex: str
    text_hex: str
    mood_explanation: str = Field(..., min_length=1)

    @field_validator(
        "primary_hex",
        "secondary_hex",
        "accent_hex",
        "background_hex",
        "text_hex",
    )
    @classmethod
    def _check_hex(cls, value: str) -> str:
        return _validate_hex_color(value)


class TypographyRecommendation(BaseModel):
    """Font pairing recommendation and why it suits the project."""

    heading_font: str = Field(..., min_length=1)
    body_font: str = Field(..., min_length=1)
    pairing_rationale: str = Field(..., min_length=1)


class WebsiteDesignIntelligence(BaseModel):
    """AI identification of the project's website type, purpose, and audience."""

    website_type: str = Field(..., min_length=1)
    primary_purpose: str = Field(..., min_length=1)
    target_audience: str = Field(..., min_length=1)
    key_user_actions: list[str] = Field(..., min_length=1)
    origin: Literal["ai_suggestion"] = "ai_suggestion"


class DesignRecommendations(BaseModel):
    """Recommended layout, palette, typography, and style system."""

    layout_structure: list[str] = Field(..., min_length=1)
    color_palette: ColorPaletteRecommendation
    typography: TypographyRecommendation
    visual_style_direction: str = Field(..., min_length=1)
    ui_components_to_prioritize: list[str] = Field(..., min_length=1)
    origin: Literal["ai_suggestion"] = "ai_suggestion"


class DesignConceptSpec(BaseModel):
    """Immutable snapshot of the visual specification generated by AI."""

    name: str = Field(..., min_length=1)
    fit_reason: str = Field(..., min_length=1)
    layout_blueprint: list[str] = Field(..., min_length=1)
    color_palette: ColorPaletteRecommendation
    typography: TypographyRecommendation
    style_tags: list[str] = Field(..., min_length=1)
    prompt_or_template_notes: str = Field(..., min_length=1)


class DesignConceptUserEdits(BaseModel):
    """User-authored edits stored separately from the AI-generated concept."""

    name: str | None = None
    fit_reason: str | None = None
    layout_blueprint: list[str] | None = None
    color_palette: ColorPaletteRecommendation | None = None
    typography: TypographyRecommendation | None = None
    style_tags: list[str] | None = None
    prompt_or_template_notes: str | None = None
    edited_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class DesignConcept(BaseModel):
    """A tailored visual design concept with real image preview and separate user edits."""

    concept_id: str = Field(..., min_length=1)
    project_id: str | None = None
    report_version: int = Field(default=1, ge=1)
    batch_number: int = Field(default=1, ge=1)

    # Effective display specs (reflect AI output merged with any user_edits)
    name: str = Field(..., min_length=1)
    fit_reason: str = Field(..., min_length=1)
    layout_blueprint: list[str] = Field(..., min_length=1)
    color_palette: ColorPaletteRecommendation
    typography: TypographyRecommendation
    style_tags: list[str] = Field(..., min_length=1)
    prompt_or_template_notes: str = Field(..., min_length=1)

    # Strict separation between AI-generated values and user modifications
    ai_generated_snapshot: DesignConceptSpec | None = None
    user_edits: DesignConceptUserEdits | None = None

    # Real image preview fields + explicit template/AI provenance separation
    image_prompt: str | None = None
    image_status: Literal["pending", "generated", "failed"] = "pending"
    image_path: str | None = None
    image_url: str | None = None
    thumbnail_url: str | None = None
    image_data_url: str | None = None
    image_mime_type: str | None = None
    image_generator_model: str | None = None
    image_error: str | None = None
    image_source: Literal["curated_template", "cached_ai", "ai_generated", "none"] = "none"
    is_curated_template: bool = False
    template_key: str | None = None
    ai_image_state: Literal["idle", "queued", "generating", "generated", "failed"] = "idle"

    # Design recommendation ranking & structured HTML/CSS website mockup metadata
    design_category: str | None = None
    layout_architecture: str | None = None
    visual_style_summary: str | None = None
    why_it_suits: str | None = None
    relevance_rank: int | None = None
    relevance_score: float | None = None
    preview_spec: dict[str, Any] = Field(default_factory=dict)

    is_saved: bool = False
    copied_from_concept_id: str | None = None
    is_user_edited: bool = False
    version: int = Field(default=1, ge=1)
    updated_at: datetime | None = None
    origin: Literal["ai_suggestion"] = "ai_suggestion"

    @model_validator(mode="after")
    def _validate_snapshot_and_image_state(self) -> DesignConcept:
        if self.ai_generated_snapshot is None:
            self.ai_generated_snapshot = DesignConceptSpec(
                name=self.name,
                fit_reason=self.fit_reason,
                layout_blueprint=list(self.layout_blueprint),
                color_palette=self.color_palette.model_copy(deep=True),
                typography=self.typography.model_copy(deep=True),
                style_tags=list(self.style_tags),
                prompt_or_template_notes=self.prompt_or_template_notes,
            )
        if self.image_status == "generated" and not (self.image_path or self.image_url):
            raise ValueError(
                "A concept with image_status='generated' must include image_path or image_url."
            )
        if self.image_status == "failed":
            if not (self.image_error and self.image_error.strip()):
                raise ValueError(
                    "A concept with image_status='failed' must record image_error."
                )
            if self.image_path is not None or self.image_url is not None:
                raise ValueError(
                    "Failed image generation must not store placeholder image paths or URLs."
                )
        return self


class DesignSuite(BaseModel):
    """Complete design output containing intelligence, system guide, and 5+ concepts."""

    intelligence: WebsiteDesignIntelligence
    recommendations: DesignRecommendations
    concepts: list[DesignConcept] = Field(..., min_length=5)
    telemetry_ms: dict[str, float] = Field(default_factory=dict)


class DeliverableItem(BaseModel):
    """Checklist deliverable tracking client confirmation vs. freelancer progress."""

    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    client_confirmed: bool = False
    freelancer_completed: bool = False
    origin: Literal["client_confirmed", "ai_suggested"]
    client_evidence: list[EvidenceQuote] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_client_confirmation_grounding(self) -> DeliverableItem:
        if self.client_confirmed and self.origin != "client_confirmed":
            raise ValueError(
                "A deliverable with client_confirmed=True must have origin='client_confirmed'."
            )
        if self.client_confirmed and not self.client_evidence:
            raise ValueError(
                "A client_confirmed deliverable must include at least one EvidenceQuote."
            )
        return self


class ScopeChangeItem(BaseModel):
    """A single requirement or constraint change detected in a follow-up message."""

    change_id: str = Field(..., min_length=1)
    change_type: ScopeChangeType
    area: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    previous_statement: str | None = None
    new_statement: EvidenceQuote
    impact_note: str = Field(..., min_length=1)


class OldVsNewComparison(BaseModel):
    """Before-and-after comparison produced when follow-up client messages arrive."""

    has_previous_analysis: bool = False
    previous_summary: str | None = None
    new_summary: str | None = None
    clarity_score_before: int | None = Field(default=None, ge=0, le=100)
    clarity_score_after: int | None = Field(default=None, ge=0, le=100)
    clarity_score_delta: int | None = None
    added_requirements: list[str] = Field(default_factory=list)
    updated_requirements: list[str] = Field(default_factory=list)
    resolved_unclear_items: list[str] = Field(default_factory=list)
    newly_confirmed_deliverables: list[str] = Field(default_factory=list)
    scope_changes: list[ScopeChangeItem] = Field(default_factory=list)


class ProjectBriefReport(BaseModel):
    """Consolidated AI project brief synthesized from all analysis results (Page 5)."""

    project_id: str = Field(..., min_length=1)
    report_version: int = Field(..., ge=1)
    project_title: str | None = None
    generated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    executive_overview: str = Field(..., min_length=1)
    project_type_and_goal: str = Field(..., min_length=1)
    confirmed_scope_highlights: list[str] = Field(default_factory=list)
    key_unknowns_and_risks: list[str] = Field(default_factory=list)
    budget_and_timeline_status: str = Field(..., min_length=1)
    recommended_next_steps: list[str] = Field(default_factory=list)
    deliverables_summary: str = Field(..., min_length=1)
    visual_direction_summary: str = Field(..., min_length=1)
    markdown_report: str = Field(..., min_length=1)
    origin: Literal["ai_consolidated_report"] = "ai_consolidated_report"


class ProjectAnalysisOutput(BaseModel):
    """Top-level structured output returned by the AI orchestrator and API."""

    project_id: str = Field(..., min_length=1)
    analysis_version: int = Field(default=1, ge=1)
    analyzed_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    model_used: str = Field(..., min_length=1)
    message_history: list[ClientMessage] = Field(..., min_length=1)

    # Feature 1: Short client-message understanding summary
    summary: str = Field(..., min_length=1)

    # Features 2, 3, 4, 5, 6, 13: Client-grounded analysis & deliverables
    requirements: list[RequirementItem]
    clarity: ProjectClarityAnalysis
    vague_words: list[VagueTermItem] = Field(default_factory=list)
    contradictions: list[ContradictionItem] = Field(default_factory=list)
    deliverables: list[DeliverableItem] = Field(default_factory=list)

    # Features 7, 8, 9, 10, 11, 12: Clearly separated AI suggestions & design suite
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    freelancer_suggestions: list[FreelancerSuggestion] = Field(default_factory=list)
    design: DesignSuite

    # Page 5: Consolidated Project Brief synthesized from all analysis sections
    project_brief: ProjectBriefReport | None = None

    # Features 14, 15, 16: Conversation memory diff & scope changes
    comparison: OldVsNewComparison = Field(default_factory=OldVsNewComparison)

    # Refresh telemetry: ISO timestamps per section for independent refresh indicators
    section_timestamps: dict[str, str] = Field(default_factory=dict)


class AnalyzeProjectRequest(BaseModel):
    """Input payload used by the orchestrator and Future Backend HTTP API."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "project_id": "demo_1",
                "new_message": (
                    "Hi, we run a dental clinic and need a modern website with "
                    "online appointment booking and a doctor profiles page."
                ),
            }
        }
    )

    project_id: str = Field(..., min_length=1)
    new_message: str = Field(..., min_length=1)
    message_id: str | None = None
    message_history: list[ClientMessage] = Field(default_factory=list)
    previous_analysis: ProjectAnalysisOutput | None = None
    regenerate_design: bool = False
    generate_images: bool = True
    force_refresh: bool = False
    provider_overrides: dict[str, str] | None = None
    ai_preferences: dict[str, Any] | None = None

    @field_validator("project_id", "new_message")
    @classmethod
    def _clean_inputs(cls, value: str, info) -> str:
        return _require_non_empty(value, info.field_name)


class ShowMoreDesignsRequest(BaseModel):
    """Request payload to generate 5 additional unique visual concepts + images."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "project_id": "demo_1",
                "count": 5,
                "generate_images": True,
            }
        }
    )

    project_id: str = Field(..., min_length=1)
    count: int = Field(default=5, ge=1, le=10)
    report_version: int | None = None
    design_suite: DesignSuite | None = None
    message_history: list[ClientMessage] = Field(default_factory=list)
    generate_images: bool = True
    provider_overrides: dict[str, str] | None = None
    ai_preferences: dict[str, Any] | None = None


class ShowMoreDesignsResponse(BaseModel):
    """Response containing the newly generated concepts plus updated DesignSuite."""

    project_id: str = Field(..., min_length=1)
    report_version: int = Field(..., ge=1)
    batch_number: int = Field(..., ge=1)
    newly_generated_concepts: list[DesignConcept] = Field(..., min_length=1)
    design_suite: DesignSuite
    total_concepts: int = Field(..., ge=5)
    images_generated_count: int = Field(default=0, ge=0)
    images_failed_count: int = Field(default=0, ge=0)


class DesignConceptActionRequest(BaseModel):
    """Input payload for saving, copying, editing, or resetting a design concept."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "project_id": "demo_1",
                "concept_id": "concept_1",
                "action": "save",
            }
        }
    )

    project_id: str = Field(..., min_length=1)
    concept_id: str = Field(..., min_length=1)
    action: Literal["save", "unsave", "copy", "edit", "reset_edits"]
    design_suite: DesignSuite | None = None
    name: str | None = None
    fit_reason: str | None = None
    layout_blueprint: list[str] | None = None
    color_palette: ColorPaletteRecommendation | None = None
    typography: TypographyRecommendation | None = None
    style_tags: list[str] | None = None
    prompt_or_template_notes: str | None = None


class DesignConceptActionResponse(BaseModel):
    """Response returned after saving, copying, editing, or resetting a concept."""

    concept: DesignConcept
    design_suite: DesignSuite
    total_concepts: int = Field(..., ge=5)


class DesignConceptPreviewResponse(BaseModel):
    """Preview payload showing effective specs, AI original, user edits, and image info."""

    project_id: str = Field(..., min_length=1)
    concept: DesignConcept
    ai_original: DesignConceptSpec
    user_edits: DesignConceptUserEdits | None = None
    has_generated_image: bool


class DesignConceptExportResponse(BaseModel):
    """Exportable design bundle with CSS variables, JSON tokens, Markdown, and image."""

    project_id: str = Field(..., min_length=1)
    concept_id: str = Field(..., min_length=1)
    report_version: int = Field(..., ge=1)
    concept: DesignConcept
    css_variables: dict[str, str]
    design_tokens_json: dict[str, Any]
    markdown_spec: str = Field(..., min_length=1)
    image_available: bool
    image_url: str | None = None
    image_path: str | None = None


class RetryDesignImageRequest(BaseModel):
    """Optional stateless payload for retrying a single design concept image."""

    provider_overrides: dict[str, str] | None = None
    design_suite: DesignSuite | None = None


class ProjectReportSummary(BaseModel):
    """Summary metadata for one historical analysis report version."""

    report_version: int = Field(..., ge=1)
    analyzed_at: datetime
    summary: str = Field(..., min_length=1)
    clarity_score: int = Field(..., ge=0, le=100)
    total_requirements: int = Field(..., ge=0)
    total_concepts: int = Field(..., ge=5)
    scope_changes_count: int = Field(..., ge=0)
    has_project_brief: bool = False


class ProjectHistoryResponse(BaseModel):
    """Full conversation history and all archived report versions for Page 6."""

    project_id: str = Field(..., min_length=1)
    total_reports: int = Field(..., ge=0)
    message_history: list[ClientMessage] = Field(default_factory=list)
    reports: list[ProjectReportSummary] = Field(default_factory=list)
    latest_analysis: ProjectAnalysisOutput | None = None


class DeliverableStatusUpdateRequest(BaseModel):
    """Input payload to independently update client vs. freelancer status flags."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "project_id": "demo_1",
                "deliverable_id": "deliv_1",
                "freelancer_completed": True,
            }
        }
    )

    project_id: str = Field(..., min_length=1)
    deliverable_id: str = Field(..., min_length=1)
    client_confirmed: bool | None = None
    freelancer_completed: bool | None = None
    client_evidence: EvidenceQuote | None = None


RefreshSectionName = Literal[
    "summary",
    "classification",
    "evidence",
    "vague_terms",
    "clarity",
    "questions",
    "checklist",
    "visual_resources",
    "project_brief",
]


class RefreshSectionRequest(BaseModel):
    """Refresh an individual analysis section without needlessly re-running the whole pipeline."""

    project_id: str = Field(..., min_length=1)
    section: RefreshSectionName
    generate_images: bool = True
    preserve_user_edits: bool = True
    provider_overrides: dict[str, str] | None = None
    previous_analysis: ProjectAnalysisOutput | None = None
    message_history: list[ClientMessage] = Field(default_factory=list)
    ai_preferences: dict[str, Any] | None = None


class ReanalyzeProjectRequest(BaseModel):
    """Re-analyse the entire saved project from its original messages into a new version."""

    project_id: str = Field(..., min_length=1)
    generate_images: bool = True
    preserve_user_edits: bool = True
    provider_overrides: dict[str, str] | None = None
    previous_analysis: ProjectAnalysisOutput | None = None
    message_history: list[ClientMessage] = Field(default_factory=list)
    ai_preferences: dict[str, Any] | None = None

