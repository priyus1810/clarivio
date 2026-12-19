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

_SYSTEM_PROMPT = """You are a senior freelance project strategist.
Rules:
1. clarification_questions: 4-6 specific, direct questions (<18 words each) tailored strictly to
   THIS client's project message, unclear terms, and missing requirements.
   - Reference the client's actual stated domain, features, integrations, or vague phrases (never return generic repeated questions across different projects).
   - NEVER ask a question whose answer is already stated in the client's message.
   - Keep why_it_matters concise (<10 words) and specific to why this client needs to answer it. Link matching requirement IDs or [].
2. freelancer_suggestions: 2-3 crisp, project-specific practical recommendations.
   - Keep recommendation (<12 words) and rationale (<6 words) concise; never invent client confirmations.

Return valid JSON matching the schema."""


class AdvisorResult(BaseModel):
    """Validated output of the AdvisorAgent (strictly AI-suggested items)."""

    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    freelancer_suggestions: list[FreelancerSuggestion] = Field(default_factory=list)


class _LLMQuestionDraft(BaseModel):
    target_area: str
    question: str
    why_it_matters: str
    priority: PriorityLevel
    linked_requirement_ids: list[str]


class _LLMSuggestionDraft(BaseModel):
    category: str
    title: str
    recommendation: str
    rationale: str


class _LLMAdvisorDraft(BaseModel):
    clarification_questions: list[_LLMQuestionDraft] = Field(..., min_length=1)
    freelancer_suggestions: list[_LLMSuggestionDraft] = Field(..., min_length=1)


class _LLMLiveQuestionDraft(BaseModel):
    target_area: str
    question: str
    why_it_matters: str = "Clarifies specific project requirements and delivery scope."
    priority: PriorityLevel


class _LLMLiveAdvisorDraft(BaseModel):
    questions: list[_LLMLiveQuestionDraft] = Field(..., min_length=1)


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
    *,
    clear_dimensions: set[str] | None = None,
    contradiction_topics: set[str] | None = None,
) -> list[ClarificationQuestion]:
    """Deduplicate questions, drop questions for already-confirmed areas, and tag origin."""
    questions: list[ClarificationQuestion] = []
    seen_questions: set[str] = set()
    confirmed_areas = clear_dimensions or set()
    conflicts = contradiction_topics or set()

    for item in draft_questions:
        question_text = item.question.strip()
        why_matters = item.why_it_matters.strip()
        target_area = item.target_area.strip().lower() or "general"
        if not question_text or not why_matters:
            continue

        if (
            target_area in confirmed_areas
            and target_area != "contradiction"
            and target_area not in conflicts
        ):
            # Never re-ask questions for dimensions clearly specified by the client.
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

        if self.model_client.is_live_ollama_client():
            live_system = (
                "Write 4-6 specific clarification questions (<18 words each) tailored directly to THIS client's "
                "stated features, vague phrases, and missing project details. "
                "Reference concrete topics from the client message (e.g., exact workflows, booking, catalog, payments, inventory, integrations, content, constraints, or missing budget/timeline) instead of repeating canned generic questions. "
                "Include a brief project-specific why_it_matters (<10 words) for each question. "
                "Never ask questions already answered in the client message. Compact JSON only."
            )
            live_draft = self.model_client.generate_structured(
                system_prompt=live_system,
                user_prompt=user_prompt,
                response_model=_LLMLiveAdvisorDraft,
                temperature=self.model_client.config.advisor_temperature,
                think=think,
                num_predict=850,
            )
            derived_tips = [
                _LLMSuggestionDraft(
                    category="scope_protection",
                    title="Confirm Ambiguous & Missing Scope Before Pricing",
                    recommendation="Review open clarification answers before locking fixed milestones.",
                    rationale="Prevents unpriced scope expansion.",
                )
            ]
            draft = _LLMAdvisorDraft(
                clarification_questions=[
                    _LLMQuestionDraft(
                        target_area=q.target_area,
                        question=q.question,
                        why_it_matters=(q.why_it_matters or "").strip() or "Clarifies project scope and delivery expectations.",
                        priority=q.priority,
                        linked_requirement_ids=[],
                    )
                    for q in live_draft.questions
                ],
                freelancer_suggestions=derived_tips,
            )
        else:
            draft = self.model_client.generate_structured(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=_LLMAdvisorDraft,
                temperature=self.model_client.config.advisor_temperature,
                think=think,
                num_predict=700,
            )

        valid_req_ids = (
            {req.id for req in extraction.requirements} if extraction else set()
        )
        clear_dims = (
            {
                d.dimension
                for d in extraction.clarity.dimensions
                if d.score >= 70 and d.confirmed_facts and d.dimension != "features"
            }
            if extraction
            else set()
        )
        conflict_topics = (
            {c.topic.strip().lower() for c in ambiguity.contradictions}
            if ambiguity
            else set()
        )
        final_questions = _finalize_questions(
            draft.clarification_questions,
            valid_req_ids,
            clear_dimensions=clear_dims,
            contradiction_topics=conflict_topics,
        )
        if not final_questions and draft.clarification_questions:
            final_questions = _finalize_questions(draft.clarification_questions, valid_req_ids)
        return AdvisorResult(
            clarification_questions=final_questions,
            freelancer_suggestions=_finalize_suggestions(draft.freelancer_suggestions),
        )

