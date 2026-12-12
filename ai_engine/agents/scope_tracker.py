"""Conversation memory and scope-change tracking agent (Features 14-16).

Handles:
14. Merging and organizing conversation memory across client messages.
15. Detecting scope changes when follow-up messages arrive (`added`, `modified`,
    `removed`, `clarified`, `contradiction_introduced`).
16. Producing an Old-vs-New comparison with clarity deltas and requirement changes.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ai_engine.agents._common import LLMQuoteDraft, format_messages_block, to_grounded_quotes
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    ClientMessage,
    ContradictionItem,
    DeliverableItem,
    OldVsNewComparison,
    ProjectAnalysisOutput,
    ScopeChangeItem,
    ScopeChangeType,
)

_SYSTEM_PROMPT = """You are a precise scope-change analyst comparing an earlier project
analysis against newly arrived client message(s).

Rules:
1. Focus strictly on what CHANGED because of the NEW message(s). Never invent changes.
2. For each real scope change, provide:
   - change_type: one of "added", "modified", "removed", "clarified", or "contradiction_introduced".
   - area: one of features, budget, timeline, constraints, content, responsibilities, design.
   - summary: concise 1-sentence description of what changed.
   - previous_statement: brief quote or summary of the previous stance, or "" if newly added.
   - new_statement: exact verbatim quote from a NEW client message proving the change.
   - impact_note: concise 1-sentence note on effort, timeline, or risk impact.
3. updated_requirements: list existing requirement areas whose scope or specifics changed.
4. resolved_unclear_items: list previously unclear/missing items that the new message clarified.
Return valid JSON matching the schema."""


class _LLMScopeChangeDraft(BaseModel):
    change_type: ScopeChangeType
    area: str = Field(
        ...,
        description="One of: features, budget, timeline, constraints, content, responsibilities, design",
    )
    summary: str = Field(..., description="1 concise sentence explaining the scope change")
    previous_statement: str = Field(
        ...,
        description="Previous stance/statement or empty string '' if brand new",
    )
    new_statement: LLMQuoteDraft = Field(
        ..., description="Exact verbatim quote from the new client message"
    )
    impact_note: str = Field(
        ..., description="1 concise sentence on scope, timeline, budget, or risk impact"
    )


class _LLMScopeDiffDraft(BaseModel):
    scope_changes: list[_LLMScopeChangeDraft] = Field(
        ..., description="Concrete scope changes introduced by the new message(s); [] if none"
    )
    updated_requirements: list[str] = Field(
        ..., description="Short descriptions of existing requirements that changed"
    )
    resolved_unclear_items: list[str] = Field(
        ..., description="Previously unclear or missing items resolved by new messages"
    )


def merge_conversation_history(
    new_message: str,
    *,
    message_id: str | None = None,
    existing_history: list[ClientMessage] | None = None,
    previous_analysis: ProjectAnalysisOutput | None = None,
) -> list[ClientMessage]:
    """Build ordered conversation memory combining prior messages and the new message."""
    merged: list[ClientMessage] = []
    seen_ids: set[str] = set()

    source_history = list(existing_history or [])
    if not source_history and previous_analysis is not None:
        source_history = list(previous_analysis.message_history)

    for msg in source_history:
        if msg.message_id not in seen_ids:
            seen_ids.add(msg.message_id)
            merged.append(msg)

    assigned_id = (message_id or "").strip()
    if not assigned_id:
        idx = len(merged) + 1
        while f"msg_{idx}" in seen_ids:
            idx += 1
        assigned_id = f"msg_{idx}"

    if assigned_id not in seen_ids:
        merged.append(
            ClientMessage(
                message_id=assigned_id,
                sender="client",
                text=new_message.strip(),
            )
        )

    return merged


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def _dedupe_strings(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = _norm(cleaned)
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _find_new_messages(
    previous_analysis: ProjectAnalysisOutput,
    full_history: list[ClientMessage],
) -> list[ClientMessage]:
    """Identify messages added after previous_analysis."""
    prev_ids = {msg.message_id for msg in previous_analysis.message_history}
    new_ones = [msg for msg in full_history if msg.message_id not in prev_ids]
    if new_ones:
        return new_ones
    # Fallback: if caller passed updated list with identical IDs, inspect the last client msg.
    client_msgs = [msg for msg in full_history if msg.sender == "client"]
    return client_msgs[-1:] if client_msgs else []


def _format_scope_prompt(
    previous_analysis: ProjectAnalysisOutput,
    new_messages: list[ClientMessage],
    new_extraction: RequirementExtractionResult,
    new_contradictions: list[ContradictionItem],
) -> str:
    """Format compact old-vs-new context for semantic scope-change detection."""
    prev_reqs = [
        f"- [{r.status}] ({r.category}) {r.title}: {r.description}"
        for r in previous_analysis.requirements
    ]
    new_reqs = [
        f"- [{r.status}] ({r.category}) {r.title}: {r.description}"
        for r in new_extraction.requirements
    ]
    sections = [
        f"Previous summary: {previous_analysis.summary}",
        "Previous requirements:\n" + ("\n".join(prev_reqs) or "- None"),
        "Newly arrived message(s):\n" + format_messages_block(new_messages),
        f"Updated summary: {new_extraction.summary}",
        "Updated requirements:\n" + ("\n".join(new_reqs) or "- None"),
    ]
    if new_contradictions:
        contr_lines = [
            f"- [{c.severity}] {c.topic}: {c.description}" for c in new_contradictions
        ]
        sections.append("Detected contradictions:\n" + "\n".join(contr_lines))

    sections.append(
        "Identify exact scope_changes (with verbatim new_statement quotes from the newly arrived "
        "client message), updated_requirements, and resolved_unclear_items."
    )
    return "\n\n".join(sections)


def _compute_deterministic_diffs(
    previous_analysis: ProjectAnalysisOutput,
    new_extraction: RequirementExtractionResult,
    new_deliverables: list[DeliverableItem],
) -> tuple[list[str], list[str], list[str]]:
    """Compute exact requirement & deliverable additions and resolutions deterministically."""
    prev_by_title = {_norm(r.title): r for r in previous_analysis.requirements}

    added_requirements: list[str] = []
    resolved_unclear_items: list[str] = []

    for req in new_extraction.requirements:
        key = _norm(req.title)
        prev = prev_by_title.get(key)
        if prev is None and req.status != "missing":
            added_requirements.append(req.title)
        elif prev is not None and prev.status in ("unclear", "missing") and req.status == "confirmed":
            resolved_unclear_items.append(req.title)

    prev_confirmed_delivs = {
        _norm(d.title) for d in previous_analysis.deliverables if d.client_confirmed
    }
    newly_confirmed_deliverables = [
        d.title
        for d in new_deliverables
        if d.client_confirmed and _norm(d.title) not in prev_confirmed_delivs
    ]

    return added_requirements, resolved_unclear_items, newly_confirmed_deliverables


def _finalize_scope_changes(
    draft_changes: list[_LLMScopeChangeDraft],
    new_messages: list[ClientMessage],
    all_messages: list[ClientMessage],
) -> list[ScopeChangeItem]:
    """Ground every scope-change quote against client messages (preferring new messages)."""
    changes: list[ScopeChangeItem] = []

    for item in draft_changes:
        summary = item.summary.strip()
        impact = item.impact_note.strip()
        area = item.area.strip() or "features"
        if not summary or not impact:
            continue

        grounded = to_grounded_quotes([item.new_statement], new_messages)
        if not grounded:
            grounded = to_grounded_quotes([item.new_statement], all_messages)
        if not grounded:
            continue

        prev_stmt = item.previous_statement.strip() or None
        changes.append(
            ScopeChangeItem(
                change_id=f"chg_{len(changes) + 1}",
                change_type=item.change_type,
                area=area,
                summary=summary,
                previous_statement=prev_stmt,
                new_statement=grounded[0],
                impact_note=impact,
            )
        )

    return changes


class ScopeTracker:
    """Tracks conversation evolution and builds old-versus-new scope comparisons."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def compare(
        self,
        *,
        previous_analysis: ProjectAnalysisOutput | None,
        full_history: list[ClientMessage],
        new_extraction: RequirementExtractionResult,
        new_deliverables: list[DeliverableItem],
        new_contradictions: list[ContradictionItem] | None = None,
        think: bool = False,
    ) -> OldVsNewComparison:
        """Compare previous project state with updated extraction and messages."""
        if previous_analysis is None:
            return OldVsNewComparison(
                has_previous_analysis=False,
                new_summary=new_extraction.summary,
                clarity_score_after=new_extraction.clarity.overall_score,
            )

        new_messages = _find_new_messages(previous_analysis, full_history)
        client_new_messages = [m for m in new_messages if m.sender == "client"]
        contradictions = new_contradictions or []

        added_reqs, det_resolved, newly_confirmed_delivs = _compute_deterministic_diffs(
            previous_analysis, new_extraction, new_deliverables
        )

        score_before = previous_analysis.clarity.overall_score
        score_after = new_extraction.clarity.overall_score
        score_delta = score_after - score_before

        if not client_new_messages:
            return OldVsNewComparison(
                has_previous_analysis=True,
                previous_summary=previous_analysis.summary,
                new_summary=new_extraction.summary,
                clarity_score_before=score_before,
                clarity_score_after=score_after,
                clarity_score_delta=score_delta,
                added_requirements=_dedupe_strings(added_reqs),
                resolved_unclear_items=_dedupe_strings(det_resolved),
                newly_confirmed_deliverables=_dedupe_strings(newly_confirmed_delivs),
            )

        prompt = _format_scope_prompt(
            previous_analysis,
            client_new_messages,
            new_extraction,
            contradictions,
        )
        draft = self.model_client.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_model=_LLMScopeDiffDraft,
            temperature=self.model_client.config.factual_temperature,
            think=think,
        )

        scope_changes = _finalize_scope_changes(
            draft.scope_changes, client_new_messages, full_history
        )
        for chg in scope_changes:
            if chg.change_type == "added":
                added_reqs.append(chg.summary)
            elif chg.change_type == "clarified":
                det_resolved.append(chg.summary)

        return OldVsNewComparison(
            has_previous_analysis=True,
            previous_summary=previous_analysis.summary,
            new_summary=new_extraction.summary,
            clarity_score_before=score_before,
            clarity_score_after=score_after,
            clarity_score_delta=score_delta,
            added_requirements=_dedupe_strings(added_reqs),
            updated_requirements=_dedupe_strings(draft.updated_requirements),
            resolved_unclear_items=_dedupe_strings(
                [*det_resolved, *draft.resolved_unclear_items]
            ),
            newly_confirmed_deliverables=_dedupe_strings(newly_confirmed_delivs),
            scope_changes=scope_changes,
        )

