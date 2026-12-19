"""Consolidated Project Brief report generator (Page 5 — PROJECT BRIEF).

Synthesizes all verified analysis outputs (requirements, clarity, risks,
questions, freelancer advice, deliverables, design direction, and scope changes)
into a clean executive ProjectBriefReport without inventing unstated facts.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ai_engine.agents.advisor_agent import AdvisorResult
from ai_engine.agents.ambiguity_detector import AmbiguityDetectionResult
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    DeliverableItem,
    DesignSuite,
    OldVsNewComparison,
    ProjectBriefReport,
)

_SYSTEM_PROMPT = """You are writing an executive Project Brief for a freelancer.
Summarize strictly from the verified project analysis provided.
Never invent budgets, deadlines, client confirmations, or requirements.

Rules:
1. project_title: A crisp 2-6 word domain-specific project title derived from what the client is building (e.g. "Artisan Bakery Ordering Website", "Clothing Store & Admin Portal"). Never use generic titles like "Client Website" or "Budget Expectation Project".
2. executive_overview: 2-3 clear sentences covering what the client asked for, current
   readiness/clarity level, and main focus before starting work.
3. recommended_next_steps: 3-5 concrete action bullets ordered by priority.
Return valid JSON matching the schema."""


class _LLMBriefDraft(BaseModel):
    project_title: str = ""
    executive_overview: str = Field(..., description="2-3 factual sentences summarizing brief")
    recommended_next_steps: list[str] = Field(..., min_length=1)


def _format_budget_and_timeline(extraction: RequirementExtractionResult) -> str:
    """Summarize confirmed vs. missing budget and timeline strictly from clarity data."""
    dim_map = {d.dimension: d for d in extraction.clarity.dimensions}
    budget = dim_map["budget"]
    timeline = dim_map["timeline"]

    budget_text = (
        f"Budget ({budget.score}% - {budget.level}): "
        + ("; ".join(budget.confirmed_facts) if budget.confirmed_facts else "Not confirmed yet.")
    )
    timeline_text = (
        f"Timeline ({timeline.score}% - {timeline.level}): "
        + ("; ".join(timeline.confirmed_facts) if timeline.confirmed_facts else "Not confirmed yet.")
    )
    return f"{budget_text} | {timeline_text}"


def _build_brief_prompt(
    extraction: RequirementExtractionResult,
    ambiguity: AmbiguityDetectionResult,
    advisor: AdvisorResult,
    deliverables: list[DeliverableItem],
    design: DesignSuite,
    comparison: OldVsNewComparison,
) -> str:
    confirmed = [r.title for r in extraction.requirements if r.status == "confirmed"]
    unclear = [r.title for r in extraction.requirements if r.status == "unclear"]
    missing = [r.title for r in extraction.requirements if r.status == "missing"]
    top_questions = [q.question for q in advisor.clarification_questions[:4]]

    parts = [
        f"Summary: {extraction.summary}",
        f"Overall clarity: {extraction.clarity.overall_score}/100 ({extraction.clarity.overall_level})",
        f"Confirmed requirements: {', '.join(confirmed) or 'None'}",
        f"Unclear requirements: {', '.join(unclear) or 'None'}",
        f"Missing areas: {', '.join(missing) or 'None'}",
        f"Vague terms count: {len(ambiguity.vague_words)}, Contradictions count: {len(ambiguity.contradictions)}",
        f"Website type: {design.intelligence.website_type} ({design.intelligence.primary_purpose})",
        f"Deliverables count: {len(deliverables)}",
        "Top clarification questions:\n- " + ("\n- ".join(top_questions) or "None"),
    ]
    if comparison.has_previous_analysis and comparison.scope_changes:
        parts.append(f"Recent scope changes detected: {len(comparison.scope_changes)}")
    parts.append("Write executive_overview and recommended_next_steps.")
    return "\n".join(parts)


_GENERIC_BRIEF_TITLES = {
    "",
    "untitled project",
    "project brief",
    "project overview",
    "new project",
    "client website",
    "client website project",
    "website project",
    "custom digital product",
    "budget expectation",
    "budget expectation project",
    "timeline requirement",
    "timeline requirement project",
}


def _derive_brief_title(
    draft_title: str,
    extraction: RequirementExtractionResult,
    design: DesignSuite,
) -> str:
    for candidate in (
        draft_title.strip(),
        (design.intelligence.website_type or "").strip(),
    ):
        cleaned = " ".join(candidate.split()).strip()[:70]
        if cleaned and cleaned.lower() not in _GENERIC_BRIEF_TITLES:
            return cleaned

    functional = [
        r.title.strip()
        for r in extraction.requirements
        if r.status == "confirmed"
        and r.category in {"features", "pages", "integrations"}
        and r.title.strip()
        and r.title.strip().lower() not in _GENERIC_BRIEF_TITLES
    ]
    if functional:
        base = functional[0][:45]
        return base if base.lower().endswith(("website", "portal", "platform", "storefront", "app", "project")) else f"{base} Project"

    summary = " ".join((extraction.summary or "").split()).strip()
    if summary:
        words = [w.strip(".,;:!?\"'") for w in summary.split() if len(w.strip(".,;:!?\"'")) > 1]
        if words:
            return " ".join(words[:5]).title()[:70]
    return "Project Brief"


class BriefAgent:
    """Builds the consolidated Project Brief report from all existing agent outputs."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def build(
        self,
        *,
        project_id: str,
        report_version: int,
        extraction: RequirementExtractionResult,
        ambiguity: AmbiguityDetectionResult,
        advisor: AdvisorResult,
        deliverables: list[DeliverableItem],
        design: DesignSuite,
        comparison: OldVsNewComparison,
        think: bool = False,
        use_llm: bool = True,
    ) -> ProjectBriefReport:
        """Synthesize a structured ProjectBriefReport grounded in all analysis sections."""
        if use_llm:
            draft = self.model_client.generate_structured(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=_build_brief_prompt(
                    extraction, ambiguity, advisor, deliverables, design, comparison
                ),
                response_model=_LLMBriefDraft,
                temperature=self.model_client.config.factual_temperature,
                think=think,
            )
        else:
            delta_note = ""
            if comparison.has_previous_analysis and comparison.clarity_score_delta is not None:
                sign = "+" if comparison.clarity_score_delta >= 0 else ""
                delta_note = (
                    f" Clarity changed by {sign}{comparison.clarity_score_delta}% after follow-up."
                )
            draft = _LLMBriefDraft(
                executive_overview=(
                    f"{extraction.summary.strip()} "
                    f"Overall clarity is {extraction.clarity.overall_score}% "
                    f"({extraction.clarity.overall_level}).{delta_note}"
                ).strip(),
                recommended_next_steps=[
                    *[q.question for q in advisor.clarification_questions[:3]],
                    *[s.recommendation for s in advisor.freelancer_suggestions[:2]],
                ]
                or ["Review open scope items and confirm missing details with the client."],
            )

        confirmed_highlights = [
            f"{r.title}: {r.description}"
            for r in extraction.requirements
            if r.status == "confirmed"
        ]
        risks: list[str] = [
            *[f"Unclear: {r.title} - {r.description}" for r in extraction.requirements if r.status == "unclear"],
            *[f"Missing: {r.title}" for r in extraction.requirements if r.status == "missing"],
            *[f"Vague term '{v.term}': {v.why_vague}" for v in ambiguity.vague_words],
            *[f"Contradiction ({c.topic}): {c.description}" for c in ambiguity.contradictions],
        ]

        confirmed_delivs = sum(1 for d in deliverables if d.client_confirmed)
        completed_delivs = sum(1 for d in deliverables if d.freelancer_completed)
        deliverables_summary = (
            f"{len(deliverables)} total deliverables "
            f"({confirmed_delivs} client-confirmed, {completed_delivs} freelancer-completed)."
        )
        visual_summary = (
            f"{design.intelligence.website_type} — {design.recommendations.visual_style_direction} "
            f"({len(design.concepts)} visual concepts available)."
        )
        budget_timeline = _format_budget_and_timeline(extraction)
        next_steps = [s.strip() for s in draft.recommended_next_steps if s.strip()] or [
            q.question for q in advisor.clarification_questions[:3]
        ] or ["Review missing project details with the client."]

        overview = draft.executive_overview.strip() or extraction.summary
        resolved_title = _derive_brief_title(
            getattr(draft, "project_title", "") or "",
            extraction,
            design,
        )
        project_type_goal = (
            f"{design.intelligence.website_type}: {design.intelligence.primary_purpose}"
        )

        confirmed_md = "\n".join(f"- {h}" for h in confirmed_highlights) or "- None confirmed yet"
        risks_md = "\n".join(f"- {r}" for r in risks) or "- No major risks detected"
        steps_md = "\n".join(f"- {s}" for s in next_steps)
        markdown_report = (
            f"# Project Brief — {project_id} (v{report_version})\n\n"
            f"## Executive Overview\n{overview}\n\n"
            f"## Project Type & Goal\n{project_type_goal}\n\n"
            f"## Budget & Timeline Status\n{budget_timeline}\n\n"
            f"## Confirmed Scope Highlights\n{confirmed_md}\n\n"
            f"## Key Unknowns & Risks\n{risks_md}\n\n"
            f"## Deliverables & Design Direction\n"
            f"- **Deliverables:** {deliverables_summary}\n"
            f"- **Visual Direction:** {visual_summary}\n\n"
            f"## Recommended Next Steps\n{steps_md}\n"
        )

        return ProjectBriefReport(
            project_id=project_id,
            report_version=report_version,
            project_title=resolved_title,
            executive_overview=overview,
            project_type_and_goal=project_type_goal,
            confirmed_scope_highlights=confirmed_highlights,
            key_unknowns_and_risks=risks,
            budget_and_timeline_status=budget_timeline,
            recommended_next_steps=next_steps,
            deliverables_summary=deliverables_summary,
            visual_direction_summary=visual_summary,
            markdown_report=markdown_report,
            origin="ai_consolidated_report",
        )

