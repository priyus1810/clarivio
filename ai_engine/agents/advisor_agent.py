"""Freelancer advisor and client clarification question agent (Features 7-8).

Generates:
7. Polite, high-value clarification questions ready to send to the client.
8. Project-specific tactical suggestions for the freelancer (scope protection,
   architecture, pricing, milestones, risks), explicitly marked as AI advice.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ai_engine.agents._common import format_messages_block, normalize_client_messages
from ai_engine.agents.ambiguity_detector import AmbiguityDetectionResult
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    ClarificationQuestion,
    ClientMessage,
    FreelancerSuggestion,
    PriorityLevel,
)

_SYSTEM_PROMPT = """You are a senior freelance project strategist advising a freelancer.
Using the client's messages and detected gaps, generate:
1. clarification_questions: Clear, polite, specific questions the freelancer can send
   directly to the client to resolve missing details, vague words, or contradictions.
   - Ask about concrete unknowns relevant to THIS project (not generic filler).
   - Link matching requirement IDs when provided (or [] if none match).
2. freelancer_suggestions: Practical, project-specific advice for the freelancer
   (such as scope boundaries, phased milestones, technical/CMS choices, pricing risks).
   - Tailor every suggestion directly to THIS project's domain and gaps.
   - Never pretend the client already confirmed your suggestion.

Return valid JSON matching the schema. Keep every entry concise and actionable."""


class AdvisorResult(BaseModel):
    """Validated output of the AdvisorAgent (strictly AI-suggested items)."""

    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    freelancer_suggestions: list[FreelancerSuggestion] = Field(default_factory=list)


class _LLMQuestionDraft(BaseModel):
    target_area: str = Field(
        ...,
        description="One of: features, budget, timeline, constraints, content, responsibilities, design, contradiction",
    )
    question: str = Field(..., description="Polite direct question ready to send to the client")
    why_it_matters: str = Field(..., description="Short 1-sentence reason why this answer is needed")
    priority: PriorityLevel = Field(..., description="high, medium, or low")
    linked_requirement_ids: list[str] = Field(
        ..., description="Relevant requirement IDs from context, or []"
    )


class _LLMSuggestionDraft(BaseModel):
    category: str = Field(
        ...,
        description="One of: scope_protection, architecture, milestone_plan, pricing_strategy, risk_mitigation",
    )
    title: str = Field(..., description="Short 3-7 word tactical suggestion title")
    recommendation: str = Field(..., description="Specific actionable recommendation for this project")
    rationale: str = Field(..., description="Short 1-sentence explanation tied to this client brief")


class _LLMAdvisorDraft(BaseModel):
    clarification_questions: list[_LLMQuestionDraft] = Field(..., min_length=1)
    freelancer_suggestions: list[_LLMSuggestionDraft] = Field(..., min_length=1)


def _format_advisor_prompt(
    messages: list[ClientMessage],
    extraction: RequirementExtractionResult | None,
    ambiguity: AmbiguityDetectionResult | None,
) -> str:
    """Build compact project context so questions and advice target real gaps."""
    sections = [format_messages_block(messages)]

    if extraction is not None:
        req_lines = [
            f"- {req.id} [{req.status}] ({req.category}): {req.title}"
            for req in extraction.requirements
        ]
        gap_lines = [
            f"- {dim.dimension} ({dim.level}, {dim.score}/100): {', '.join(dim.gaps[:2])}"
            for dim in extraction.clarity.dimensions
            if dim.gaps
        ]
        if req_lines:
            sections.append("Extracted requirements:\n" + "\n".join(req_lines))
        if gap_lines:
            sections.append("Clarity gaps:\n" + "\n".join(gap_lines))

    if ambiguity is not None:
        if ambiguity.vague_words:
            vague_lines = [
                f"- '{v.term}': {v.clarification_needed}"
                for v in ambiguity.vague_words
            ]
            sections.append("Detected vague terms:\n" + "\n".join(vague_lines))
        if ambiguity.contradictions:
            contr_lines = [
                f"- [{c.severity}] {c.topic}: {c.description}"
                for c in ambiguity.contradictions
            ]
            sections.append("Detected contradictions:\n" + "\n".join(contr_lines))

    sections.append(
        "Generate targeted clarification_questions for the client and project-specific "
        "freelancer_suggestions."
    )
    return "\n\n".join(sections)


def _finalize_questions(
    draft_questions: list[_LLMQuestionDraft],
    valid_requirement_ids: set[str],
) -> list[ClarificationQuestion]:
    """Deduplicate questions, validate linked requirement IDs, and tag AI origin."""
    questions: list[ClarificationQuestion] = []
    seen_questions: set[str] = set()

    for item in draft_questions:
        question_text = item.question.strip()
        why_matters = item.why_it_matters.strip()
        target_area = item.target_area.strip() or "general"
        if not question_text or not why_matters:
            continue

        norm_key = " ".join(question_text.split()).lower()
        if norm_key in seen_questions:
            continue
        seen_questions.add(norm_key)

        linked_ids = [
            req_id.strip()
            for req_id in item.linked_requirement_ids
            if req_id.strip() in valid_requirement_ids
        ]

        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area=target_area,
                question=question_text,
                why_it_matters=why_matters,
                priority=item.priority,
                linked_requirement_ids=linked_ids,
                origin="ai_suggestion",
            )
        )

    return questions


def _finalize_suggestions(
    draft_suggestions: list[_LLMSuggestionDraft],
) -> list[FreelancerSuggestion]:
    """Normalize freelancer suggestions and enforce ai_suggestion origin."""
    suggestions: list[FreelancerSuggestion] = []
    seen_titles: set[str] = set()

    for item in draft_suggestions:
        title = item.title.strip()
        recommendation = item.recommendation.strip()
        rationale = item.rationale.strip()
        category = item.category.strip() or "scope_protection"
        if not title or not recommendation or not rationale:
            continue

        title_key = " ".join(title.split()).lower()
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)

        suggestions.append(
            FreelancerSuggestion(
                id=f"sug_{len(suggestions) + 1}",
                category=category,
                title=title,
                recommendation=recommendation,
                rationale=rationale,
                origin="ai_suggestion",
            )
        )

    return suggestions


class AdvisorAgent:
    """Generates client clarification questions and project-specific freelancer advice."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def advise(
        self,
        messages: list[ClientMessage] | str,
        *,
        extraction: RequirementExtractionResult | None = None,
        ambiguity: AmbiguityDetectionResult | None = None,
        think: bool = False,
    ) -> AdvisorResult:
        """Generate clarification questions and tactical freelancer suggestions."""
        normalized_messages = normalize_client_messages(
            messages, context_label="advisor generation"
        )
        user_prompt = _format_advisor_prompt(
            normalized_messages, extraction=extraction, ambiguity=ambiguity
        )

        draft = self.model_client.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMAdvisorDraft,
            temperature=self.model_client.config.advisor_temperature,
            think=think,
        )

        valid_req_ids = (
            {req.id for req in extraction.requirements} if extraction else set()
        )
        return AdvisorResult(
            clarification_questions=_finalize_questions(
                draft.clarification_questions, valid_req_ids
            ),
            freelancer_suggestions=_finalize_suggestions(draft.freelancer_suggestions),
        )

