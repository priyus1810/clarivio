"""Deliverables checklist agent with separate client & freelancer statuses (Feature 13).

Generates an actionable project deliverables checklist where:
- `client_confirmed` reflects ONLY deliverables explicitly requested/confirmed by
  the client, backed by verified client evidence quotes.
- `freelancer_completed` tracks freelancer execution progress independently (always
  False on newly generated items, and preserved when updating an existing checklist).
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ai_engine.agents._common import (
    LLMQuoteDraft,
    format_messages_block,
    normalize_client_messages,
    to_grounded_quotes,
)
from ai_engine.agents.instant_intake import _VAGUE_LEXICON
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    ClientMessage,
    DeliverableItem,
    EvidenceQuote,
    find_quote_message_id,
)

_SYSTEM_PROMPT = """You are a client-requirement analyst creating a Client Requirement Verification Checklist.

Rules:
1. Generate 5-7 client-requirement verification checklist items based on what must be confirmed and checked for THIS client's project:
   - Concrete features, pages, workflows, or integrations explicitly requested by the client (client_confirmed: true with 1 exact short verbatim quote in client_evidence).
   - Unconfirmed or missing client-side approvals/prerequisites directly relevant to THIS client's project such as exact brand assets, copy readiness, third-party accounts, budget/timeline confirmation, or sign-off criteria (client_confirmed: false, client_evidence: []).
2. Write every item as a client requirement to verify/confirm (NOT generic freelancer coding chores or dev-only QA tasks).
3. NEVER mark vague cosmetic phrasing like "modern website", "professional design", or "attractive site" as client_confirmed: true.
4. Keep title concise (3-6 words), description clear and client-focused (<12 words, verifying what the client needs), and category in: pages, features, design, integrations, content, constraints, timeline, budget, launch.
Return valid JSON matching the schema."""


class _LLMDeliverableDraft(BaseModel):
    title: str
    description: str
    category: str
    client_confirmed: bool
    client_evidence: list[LLMQuoteDraft]


class _LLMDeliverablesBatchDraft(BaseModel):
    deliverables: list[_LLMDeliverableDraft] = Field(..., min_length=1)


class _LLMLiveDeliverableDraft(BaseModel):
    title: str
    description: str = ""
    category: str
    quote: str


class _LLMLiveDeliverablesDraft(BaseModel):
    items: list[_LLMLiveDeliverableDraft] = Field(..., min_length=1)


def _is_vague_generic_deliverable(title: str, evidence: list[EvidenceQuote]) -> bool:
    """Prevent vague style or unquantified budget/urgency asks from claiming confirmation."""
    vague_phrase_markers = (
        "tiny budget",
        "small budget",
        "low budget",
        "limited budget",
        "minimal budget",
        "cheap budget",
        "affordable budget",
        "asap",
        "right away",
        "as soon as possible",
        "very soon",
        "quick launch",
        "fast launch",
        "rush launch",
    )
    concrete_metric_re = re.compile(
        r"(?:\$|\u20ac|\u00a3|\u20b9|\d+\s*(?:k|usd|eur|gbp|inr|week|weeks|day|days|month|months)\b)",
        re.IGNORECASE,
    )
    title_lower = title.strip().lower()
    ev_lower = " ".join(ev.quote.lower() for ev in evidence)
    combined_lower = f"{title_lower} {ev_lower}".strip()
    if any(marker in combined_lower for marker in vague_phrase_markers):
        if not concrete_metric_re.search(combined_lower):
            return True

    generic_words = {
        "website",
        "site",
        "web",
        "design",
        "style",
        "layout",
        "experience",
        "project",
        "overview",
        "development",
        "build",
        "launch",
        "budget",
        "timeline",
        "fast",
        "quick",
        "tiny",
        "small",
        "low",
        "need",
        "want",
        "looking",
        "for",
        "a",
        "an",
        "the",
        "i",
        "we",
        "my",
        "our",
        "with",
        "and",
        "business",
    }
    vague_keys = set(_VAGUE_LEXICON.keys())
    title_tokens = [w.lower() for w in re.findall(r"[a-zA-Z0-9-]+", title)]
    concrete_title_tokens = [
        w for w in title_tokens if w not in vague_keys and w not in generic_words
    ]
    if concrete_title_tokens:
        return False
    if evidence:
        ev_tokens = [w.lower() for w in re.findall(r"[a-zA-Z0-9-]+", evidence[0].quote)]
        concrete_ev = [
            w for w in ev_tokens if w not in vague_keys and w not in generic_words
        ]
        return not bool(concrete_ev)
    return True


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
        "Create a clear client-requirement deliverables checklist separating client_confirmed "
        "requirements (with verbatim quotes) from unconfirmed client prerequisites to check."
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

        client_confirmed = bool(
            draft.client_confirmed
            and grounded_evidence
            and not _is_vague_generic_deliverable(title, grounded_evidence)
        )
        if prev_match and prev_match.client_confirmed and grounded_evidence:
            if not _is_vague_generic_deliverable(title, grounded_evidence):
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

        if self.model_client.is_live_ollama_client():
            live_system = (
                "Generate 5-7 client-requirement verification checklist items tailored strictly to THIS client's message. "
                "Write every item as a requirement check for the client (e.g., verifying requested pages, features, payment/booking flows, client-supplied content/logo, approval criteria, budget/timeline sign-off) — NOT freelancer developer chores. "
                "Do NOT mark vague style/budget/urgency words (e.g. 'tiny budget', 'modern look') as client_confirmed. "
                "For each item return concise title (3-6 words), description (short <12-word client requirement verification check), category, and exact verbatim client quote if explicitly stated (or '' if an unconfirmed client prerequisite to check). Compact JSON only."
            )
            confirmed_titles = (
                [
                    f"- {req.title}: {req.evidence[0].quote[:80] if req.evidence else req.description[:80]}"
                    for req in extraction.requirements
                    if req.status == "confirmed"
                ][:8]
                if extraction is not None
                else []
            )
            unclear_titles = (
                [
                    f"- {req.title} ({req.status}): {req.description[:80]}"
                    for req in extraction.requirements
                    if req.status in {"unclear", "missing"}
                ][:6]
                if extraction is not None
                else []
            )
            msg_snippet = normalized_messages[-1].text.strip()[:700]
            live_prompt = (
                f"[{normalized_messages[-1].message_id}] {msg_snippet}\n"
                + (
                    "Confirmed client requirements:\n" + "\n".join(confirmed_titles) + "\n"
                    if confirmed_titles
                    else ""
                )
                + (
                    "Unclear or missing client details to verify:\n" + "\n".join(unclear_titles) + "\n"
                    if unclear_titles
                    else ""
                )
                + "Return client requirement checklist items JSON."
            )
            live_draft = self.model_client.generate_structured(
                system_prompt=live_system,
                user_prompt=live_prompt,
                response_model=_LLMLiveDeliverablesDraft,
                temperature=self.model_client.config.factual_temperature,
                think=think,
                num_predict=750,
            )
            fallback_mid = normalized_messages[-1].message_id
            confirmed_req_quotes: list[tuple[set[str], EvidenceQuote]] = []
            if extraction is not None:
                stop_words = {"the", "and", "for", "with", "website", "site", "page", "setup", "build"}
                for req in extraction.requirements:
                    if req.status == "confirmed" and req.evidence and req.category in {"features", "design", "constraints", "content"}:
                        words = {
                            w.lower()
                            for w in re.findall(r"[a-zA-Z0-9-]+", req.title)
                            if len(w) >= 3 and w.lower() not in stop_words
                        }
                        if words:
                            confirmed_req_quotes.append((words, req.evidence[0]))

            draft_list: list[_LLMDeliverableDraft] = []
            for item in live_draft.items:
                if not item.title.strip():
                    continue
                chosen_quote = item.quote.strip()
                matched_ev: list[LLMQuoteDraft] = []
                if chosen_quote:
                    matched_ev = [
                        LLMQuoteDraft(
                            message_id=find_quote_message_id(chosen_quote, normalized_messages)
                            or fallback_mid,
                            quote=chosen_quote,
                        )
                    ]
                elif confirmed_req_quotes:
                    title_words = {
                        w.lower()
                        for w in re.findall(r"[a-zA-Z0-9-]+", item.title)
                        if len(w) >= 3
                    }
                    best_overlap = 0
                    best_ev: EvidenceQuote | None = None
                    for req_words, ev in confirmed_req_quotes:
                        overlap = len(title_words & req_words)
                        if overlap > best_overlap:
                            best_overlap = overlap
                            best_ev = ev
                    if best_ev is not None and (best_overlap >= 2 or (best_overlap == 1 and len(title_words) <= 2)):
                        matched_ev = [
                            LLMQuoteDraft(message_id=best_ev.message_id, quote=best_ev.quote)
                        ]

                item_desc = (getattr(item, "description", "") or "").strip()
                if not item_desc:
                    item_desc = f"Verify client requirement and acceptance criteria for {item.title.strip().lower()}."
                draft_list.append(
                    _LLMDeliverableDraft(
                        title=item.title,
                        description=item_desc,
                        category=item.category,
                        client_confirmed=bool(matched_ev),
                        client_evidence=matched_ev,
                    )
                )

            draft = _LLMDeliverablesBatchDraft(deliverables=draft_list)
        else:
            draft = self.model_client.generate_structured(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=_LLMDeliverablesBatchDraft,
                temperature=self.model_client.config.factual_temperature,
                think=think,
                num_predict=700,
            )

        return _finalize_deliverables(
            draft.deliverables,
            normalized_messages,
            previous_deliverables=previous_deliverables,
        )

