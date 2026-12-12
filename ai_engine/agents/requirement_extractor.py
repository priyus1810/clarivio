"""Requirement extraction and project clarity agent (Features 1-4).

Produces:
1. Short plain-English client-message summary.
2. Confirmed, Unclear, and Missing requirement classification.
3. Exact verbatim client evidence quotes verified against the real messages.
4. Six-dimension clarity analysis (features, constraints, budget, timeline,
   content, and responsibilities).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ai_engine.agents._common import (
    LLMQuoteDraft,
    format_messages_block,
    normalize_client_messages,
    to_grounded_quotes,
)
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClarityDimension,
    ClarityDimensionName,
    ClarityLevel,
    ClientMessage,
    EvidenceQuote,
    ProjectClarityAnalysis,
    RequirementItem,
    RequirementStatus,
)

_SYSTEM_PROMPT = """You are a precise software project analyst for freelancers.
Analyze ONLY what the client actually wrote. Never invent requirements, prices,
budgets, deadlines, technologies, or responsibilities.

Rules:
1. summary: 1-2 short factual sentences summarizing what the client requested.
2. requirements: Extract concrete requests, vague requests, and missing essential areas:
   - "confirmed": Explicit, concrete feature/fact stated by client (e.g., "online appointment booking", "$2,500").
   - "unclear": Subjective, vague, or incomplete request (e.g., "modern and clean", "flexible budget").
   - "missing": Essential area NOT mentioned by client (budget, timeline, constraints, content, responsibilities). Set evidence to [].
   Always fill category, title, description, status, and evidence for every item.
3. evidence: Copy ONLY the relevant short phrase (3-15 words) WORD-FOR-WORD directly
   from a (client) message, using exact message_id (e.g., "msg_1").
   Never paraphrase quotes, never quote whole paragraphs, and never quote (freelancer) messages.
4. dimensions: Include ALL 6 dimensions exactly once:
   "features", "constraints", "budget", "timeline", "content", "responsibilities".
   Use a 0 to 100 clarity score:
   - 0: Not mentioned at all (confirmed_facts=[], evidence=[]).
   - 30-65: Partially mentioned or vague.
   - 70-100: Clearly defined with concrete specifics (must include 1 short client quote in evidence).
Return valid JSON matching the schema. Keep titles (3-6 words), descriptions (<12 words), facts, and gaps brief."""


class RequirementExtractionResult(BaseModel):
    """Validated output of the RequirementExtractor agent."""

    summary: str = Field(..., min_length=1)
    requirements: list[RequirementItem]
    clarity: ProjectClarityAnalysis


class _LLMRequirementDraft(BaseModel):
    category: str = Field(
        ...,
        description="One of: features, design, budget, timeline, constraints, content, responsibilities",
    )
    title: str = Field(..., description="Short 3-6 word requirement title")
    description: str = Field(..., description="One concise factual sentence under 12 words")
    status: RequirementStatus = Field(..., description="confirmed, unclear, or missing")
    evidence: list[LLMQuoteDraft] = Field(
        ..., description="Exact verbatim client quotes; [] if missing"
    )


class _LLMClarityDimensionDraft(BaseModel):
    dimension: ClarityDimensionName
    score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Clarity score 0-100 (0=missing, 30-65=partial, 70-100=clear)",
    )
    confirmed_facts: list[str] = Field(
        ..., description="Short facts explicitly stated by client; [] if none"
    )
    gaps: list[str] = Field(..., description="Specific missing details")
    evidence: list[LLMQuoteDraft] = Field(
        ..., description="Short exact client quote proving confirmed_facts; [] if none"
    )


class _LLMExtractionDraft(BaseModel):
    summary: str = Field(..., description="1-2 factual sentences summarizing client brief")
    requirements: list[_LLMRequirementDraft] = Field(..., min_length=1)
    dimensions: list[_LLMClarityDimensionDraft] = Field(..., min_length=6, max_length=6)


def _format_messages_prompt(messages: list[ClientMessage]) -> str:
    """Format conversation history with extraction instructions."""
    return (
        f"{format_messages_block(messages)}\n\n"
        "Return summary, requirements (with titles, descriptions, statuses, short verbatim quotes), "
        "and all 6 clarity dimensions scored 0-100."
    )


def _score_to_level(score: int) -> ClarityLevel:
    """Map numeric 0-100 clarity score to a consistent clarity level."""
    if score >= 70:
        return "clear"
    if score >= 30:
        return "partial"
    return "missing"


def _finalize_requirements(
    draft_reqs: list[_LLMRequirementDraft],
    messages: list[ClientMessage],
) -> list[RequirementItem]:
    """Enforce evidence grounding and prevent unbacked confirmed requirements."""
    finalized: list[RequirementItem] = []

    for idx, req in enumerate(draft_reqs, start=1):
        grounded_evidence = to_grounded_quotes(req.evidence, messages)
        category = req.category.strip() or "general"
        title = req.title.strip()
        description = req.description.strip()

        if not title and grounded_evidence:
            title = grounded_evidence[0].quote[:60]
        if not title and not description:
            continue

        title = title or description[:60]
        description = description or title
        status: RequirementStatus = req.status

        if status == "missing":
            grounded_evidence = []
        elif status == "confirmed" and not grounded_evidence:
            # Never keep a requirement marked "confirmed" without real client proof.
            status = "unclear"

        finalized.append(
            RequirementItem(
                id=f"req_{idx}",
                category=category,
                title=title,
                description=description,
                status=status,
                evidence=grounded_evidence,
            )
        )

    return finalized


def _quotes_from_matching_requirements(
    dim_name: str,
    requirements: list[RequirementItem],
) -> list[EvidenceQuote]:
    """Reuse grounded quotes from requirements in the same category if dimension omitted them."""
    collected: list[EvidenceQuote] = []
    seen: set[tuple[str, str]] = set()
    for req in requirements:
        if req.category.strip().lower() != dim_name:
            continue
        if req.status != "confirmed":
            continue
        for quote in req.evidence:
            key = (quote.message_id, quote.quote.lower())
            if key not in seen:
                seen.add(key)
                collected.append(quote)
    return collected


def _finalize_clarity(
    draft_dimensions: list[_LLMClarityDimensionDraft],
    messages: list[ClientMessage],
    requirements: list[RequirementItem] | None = None,
) -> ProjectClarityAnalysis:
    """Guarantee all 6 clarity dimensions exist, stay grounded, and compute overall score."""
    by_name: dict[str, _LLMClarityDimensionDraft] = {}
    for item in draft_dimensions:
        if item.dimension not in by_name:
            by_name[item.dimension] = item

    reqs = requirements or []
    final_dimensions: list[ClarityDimension] = []
    for dim_name in CLARITY_DIMENSIONS:
        raw = by_name.get(dim_name)
        if raw is None:
            final_dimensions.append(
                ClarityDimension(
                    dimension=dim_name,  # type: ignore[arg-type]
                    score=0,
                    level="missing",
                    confirmed_facts=[],
                    gaps=[f"No clear information provided for {dim_name}."],
                    evidence=[],
                )
            )
            continue

        grounded_evidence = to_grounded_quotes(raw.evidence, messages)
        if not grounded_evidence and reqs:
            grounded_evidence = _quotes_from_matching_requirements(dim_name, reqs)

        clamped_score = max(0, min(100, raw.score))
        confirmed_facts = [fact.strip() for fact in raw.confirmed_facts if fact.strip()]
        gaps = [gap.strip() for gap in raw.gaps if gap.strip()]

        if not grounded_evidence:
            # Without a verified client quote, no confirmed facts can be claimed.
            confirmed_facts = []
            clamped_score = min(clamped_score, 25)
            if not gaps:
                gaps = [f"Client has not specified {dim_name} yet."]

        level = _score_to_level(clamped_score)
        final_dimensions.append(
            ClarityDimension(
                dimension=dim_name,  # type: ignore[arg-type]
                score=clamped_score,
                level=level,
                confirmed_facts=confirmed_facts,
                gaps=gaps,
                evidence=grounded_evidence,
            )
        )

    overall_score = round(
        sum(dim.score for dim in final_dimensions) / len(final_dimensions)
    )
    return ProjectClarityAnalysis(
        overall_score=overall_score,
        overall_level=_score_to_level(overall_score),
        dimensions=final_dimensions,
    )


class RequirementExtractor:
    """Extracts summary, classified requirements, evidence, and clarity scores."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def extract(
        self,
        messages: list[ClientMessage] | str,
        *,
        think: bool = False,
    ) -> RequirementExtractionResult:
        """Analyze client message(s) and return grounded extraction & clarity output."""
        normalized_messages = normalize_client_messages(
            messages, context_label="requirement extraction"
        )
        user_prompt = _format_messages_prompt(normalized_messages)

        draft = self.model_client.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMExtractionDraft,
            temperature=self.model_client.config.factual_temperature,
            think=think,
        )

        summary = draft.summary.strip() or (
            "Client shared an initial project request; key details require review."
        )
        requirements = _finalize_requirements(draft.requirements, normalized_messages)
        clarity = _finalize_clarity(
            draft.dimensions, normalized_messages, requirements=requirements
        )

        return RequirementExtractionResult(
            summary=summary,
            requirements=requirements,
            clarity=clarity,
        )
