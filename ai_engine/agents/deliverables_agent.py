"""Deliverables checklist agent with separate client & freelancer statuses (Feature 13).

Generates an actionable project deliverables checklist where:
- `client_confirmed` reflects ONLY deliverables explicitly requested/confirmed by
  the client, backed by verified client evidence quotes.
- `freelancer_completed` tracks freelancer execution progress independently (always
  False on newly generated items, and preserved when updating an existing checklist).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ai_engine.agents._common import (
    LLMQuoteDraft,
    format_messages_block,
    normalize_client_messages,
    to_grounded_quotes,
)
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import ClientMessage, DeliverableItem

_SYSTEM_PROMPT = """You are a senior freelance delivery manager creating a project deliverables checklist.

Rules:
1. Include BOTH:
   - Deliverables explicitly requested by the client (client_confirmed: true, with exact verbatim client quote(s) in client_evidence).
   - Essential supporting deliverables the freelancer should prepare for quality delivery, such as responsive testing, SEO basics, or launch handoff (client_confirmed: false, client_evidence: []).
2. NEVER mark a deliverable client_confirmed: true unless the client explicitly asked for it in a (client) message and you copy the exact quote in client_evidence.
3. Keep each title concise (3-7 words), description clear (under 15 words), and category specific (e.g. pages, features, design, integrations, content, qa, launch).
Return valid JSON matching the schema."""


class _LLMDeliverableDraft(BaseModel):
    title: str = Field(..., description="Short 3-7 word deliverable title")
    description: str = Field(..., description="Concise 1-sentence deliverable scope")
    category: str = Field(
        ...,
        description="One of: pages, features, design, integrations, content, qa, launch",
    )
    client_confirmed: bool = Field(
        ...,
        description="True ONLY if explicitly requested by the client with verbatim proof",
    )
    client_evidence: list[LLMQuoteDraft] = Field(
        ...,
        description="Exact verbatim client quotes when client_confirmed is true; [] otherwise",
    )


class _LLMDeliverablesBatchDraft(BaseModel):
    deliverables: list[_LLMDeliverableDraft] = Field(..., min_length=1)


def _norm_key(text: str) -> str:
    """Normalize title text for stable matching across follow-up updates."""
    return " ".join(text.split()).lower()


def _format_deliverables_prompt(
    messages: list[ClientMessage],
    extraction: RequirementExtractionResult | None,
) -> str:
    """Build compact prompt combining client messages and extracted confirmed items."""
    parts = [format_messages_block(messages)]
    if extraction is not None:
        confirmed = [
            f"- {req.title}: {req.description}"
            for req in extraction.requirements
            if req.status == "confirmed"
        ]
        if confirmed:
            parts.append("Confirmed client requirements:\n" + "\n".join(confirmed))
    parts.append(
        "Create a clear deliverables checklist separating client_confirmed deliverables "
        "(with verbatim quotes) from AI-suggested supporting deliverables."
    )
    return "\n\n".join(parts)


def _finalize_deliverables(
    draft_items: list[_LLMDeliverableDraft],
    messages: list[ClientMessage],
    previous_deliverables: list[DeliverableItem] | None = None,
) -> list[DeliverableItem]:
    """Validate client evidence grounding and preserve prior freelancer/client statuses."""
    prev_by_title: dict[str, DeliverableItem] = {}
    used_ids: set[str] = set()
    for prev in previous_deliverables or []:
        prev_by_title[_norm_key(prev.title)] = prev
        used_ids.add(prev.id)

    deliverables: list[DeliverableItem] = []
    seen_titles: set[str] = set()
    next_index = 1

    def _next_id() -> str:
        nonlocal next_index
        while f"deliv_{next_index}" in used_ids:
            next_index += 1
        candidate = f"deliv_{next_index}"
        used_ids.add(candidate)
        return candidate

    for draft in draft_items:
        title = draft.title.strip()
        description = draft.description.strip()
        category = draft.category.strip() or "features"
        if not title or not description:
            continue

        key = _norm_key(title)
        if key in seen_titles:
            continue
        seen_titles.add(key)

        prev_match = prev_by_title.get(key)
        grounded_evidence = to_grounded_quotes(draft.client_evidence, messages)

        # Preserve any prior verified evidence if the client already confirmed this item.
        if prev_match and prev_match.client_confirmed and not grounded_evidence:
            grounded_evidence = list(prev_match.client_evidence)

        client_confirmed = bool(draft.client_confirmed and grounded_evidence)
        if prev_match and prev_match.client_confirmed and grounded_evidence:
            client_confirmed = True

        origin = "client_confirmed" if client_confirmed else "ai_suggested"
        if not client_confirmed:
            grounded_evidence = []

        freelancer_completed = prev_match.freelancer_completed if prev_match else False
        item_id = prev_match.id if prev_match else _next_id()

        deliverables.append(
            DeliverableItem(
                id=item_id,
                title=title,
                description=description,
                category=category,
                client_confirmed=client_confirmed,
                freelancer_completed=freelancer_completed,
                origin=origin,
                client_evidence=grounded_evidence,
            )
        )

    # Preserve manually completed deliverables from prior runs if still relevant.
    for prev in previous_deliverables or []:
        key = _norm_key(prev.title)
        if key not in seen_titles and prev.freelancer_completed:
            seen_titles.add(key)
            deliverables.append(prev.model_copy(deep=True))

    return deliverables


class DeliverablesAgent:
    """Builds and updates deliverables checklists with independent status flags."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def generate(
        self,
        messages: list[ClientMessage] | str,
        *,
        extraction: RequirementExtractionResult | None = None,
        previous_deliverables: list[DeliverableItem] | None = None,
        think: bool = False,
    ) -> list[DeliverableItem]:
        """Generate grounded deliverables while preserving prior completion/confirmation state."""
        normalized_messages = normalize_client_messages(
            messages, context_label="deliverables generation"
        )
        user_prompt = _format_deliverables_prompt(normalized_messages, extraction)

        draft = self.model_client.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMDeliverablesBatchDraft,
            temperature=self.model_client.config.factual_temperature,
            think=think,
        )

        return _finalize_deliverables(
            draft.deliverables,
            normalized_messages,
            previous_deliverables=previous_deliverables,
        )

