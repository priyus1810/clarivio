"""Ambiguity and contradiction detection agent (Features 5-6).

Detects:
5. Vague or subjective words/phrases in client messages (with why they create
   scope risk and what concrete detail is needed).
6. Direct contradictions across client statements, backed by at least two
   verbatim client quotes.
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
    ClientMessage,
    ContradictionItem,
    EvidenceQuote,
    SeverityLevel,
    VagueTermItem,
    find_quote_message_id,
    ground_quotes,
)

_SYSTEM_PROMPT = """You are a meticulous project risk auditor for freelancers.
Inspect ONLY what the client actually wrote in (client) messages. Never invent quotes
or force fake contradictions when statements are compatible.

Rules:
1. vague_words: Identify subjective, unmeasurable words or phrases the client used
   (such as "modern", "clean", "fast", "user-friendly", "affordable", "soon",
   "flexible", "professional", "scalable", "etc.").
   - term: Copy the exact vague word/phrase from the client text.
   - source_quote: Copy the exact 3-15 word verbatim substring from the (client)
     message containing that term, with its exact message_id.
   - why_vague: 1 short sentence explaining why freelancers and clients interpret it differently.
   - clarification_needed: 1 short sentence saying what measurable detail is needed.
2. contradictions: Flag ONLY genuine direct conflicts between two statements made by
   the client (e.g., "no user login needed" vs "users must have personal accounts",
   or conflicting budgets/deadlines/feature decisions).
   - If there are NO real contradictions, return an empty list [].
   - Every contradiction MUST include at least 2 distinct exact verbatim quotes from
     (client) messages in supporting_statements.
Return valid JSON matching the schema. Keep explanations brief and concrete."""


class AmbiguityDetectionResult(BaseModel):
    """Validated output of the AmbiguityDetector agent."""

    vague_words: list[VagueTermItem] = Field(default_factory=list)
    contradictions: list[ContradictionItem] = Field(default_factory=list)


class _LLMVagueTermDraft(BaseModel):
    term: str = Field(..., description="Exact vague word or phrase used by the client")
    message_id: str = Field(..., description="Exact client message ID such as msg_1")
    source_quote: str = Field(
        ..., description="Exact 3-15 word verbatim substring containing the vague term"
    )
    why_vague: str = Field(..., description="Short 1-sentence explanation of the ambiguity risk")
    clarification_needed: str = Field(
        ..., description="Short 1-sentence measurable detail needed from client"
    )


class _LLMContradictionDraft(BaseModel):
    topic: str = Field(..., description="Topic of conflict e.g. auth, budget, timeline, scope")
    description: str = Field(..., description="Short 1-sentence description of the conflict")
    severity: SeverityLevel = Field(..., description="low, medium, or high")
    supporting_statements: list[LLMQuoteDraft] = Field(
        ..., min_length=2, description="Two or more conflicting verbatim client quotes"
    )


class _LLMAmbiguityDraft(BaseModel):
    vague_words: list[_LLMVagueTermDraft] = Field(
        ..., description="Subjective/vague terms found; [] if none"
    )
    contradictions: list[_LLMContradictionDraft] = Field(
        ..., description="Genuine conflicting statements; [] if none"
    )


def _finalize_vague_words(
    draft_items: list[_LLMVagueTermDraft],
    messages: list[ClientMessage],
) -> list[VagueTermItem]:
    """Keep only vague terms verified to exist inside grounded client statements."""
    results: list[VagueTermItem] = []
    seen_terms: set[str] = set()

    for item in draft_items:
        term = item.term.strip()
        why_vague = item.why_vague.strip()
        clarification = item.clarification_needed.strip()
        if not term or not why_vague or not clarification:
            continue

        term_key = " ".join(term.split()).lower()
        if term_key in seen_terms:
            continue

        # Ground the sentence quote first; fall back to grounding the term itself if needed.
        raw_quote = item.source_quote.strip() or term
        grounded = ground_quotes(
            [EvidenceQuote(message_id=item.message_id.strip() or "msg_1", quote=raw_quote)],
            messages,
        )
        if not grounded:
            continue

        matched_quote = grounded[0]
        if term_key not in " ".join(matched_quote.quote.split()).lower():
            # Verify the vague term itself truly appears in a client message.
            if find_quote_message_id(term, messages) is None:
                continue

        seen_terms.add(term_key)
        results.append(
            VagueTermItem(
                term=term,
                source_quote=matched_quote,
                why_vague=why_vague,
                clarification_needed=clarification,
            )
        )

    return results


def _finalize_contradictions(
    draft_items: list[_LLMContradictionDraft],
    messages: list[ClientMessage],
) -> list[ContradictionItem]:
    """Keep only contradictions backed by at least two distinct grounded client quotes."""
    results: list[ContradictionItem] = []

    for idx, item in enumerate(draft_items, start=1):
        topic = item.topic.strip()
        description = item.description.strip()
        if not topic or not description:
            continue

        grounded_quotes = to_grounded_quotes(item.supporting_statements, messages)
        distinct_texts = {" ".join(q.quote.split()).lower() for q in grounded_quotes}
        if len(grounded_quotes) < 2 or len(distinct_texts) < 2:
            # Never keep a contradiction unless both conflicting statements are real client quotes.
            continue

        results.append(
            ContradictionItem(
                id=f"contr_{len(results) + 1}",
                topic=topic,
                description=description,
                severity=item.severity,
                supporting_statements=grounded_quotes,
            )
        )

    return results


class AmbiguityDetector:
    """Detects vague client wording and conflicting client statements."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def detect(
        self,
        messages: list[ClientMessage] | str,
        *,
        think: bool = False,
    ) -> AmbiguityDetectionResult:
        """Audit client message(s) for vague words and genuine contradictions."""
        normalized_messages = normalize_client_messages(
            messages, context_label="ambiguity detection"
        )
        user_prompt = (
            f"{format_messages_block(normalized_messages)}\n\n"
            "Find vague terms (with exact source_quote and explanations) and any genuine "
            "contradictions backed by 2+ exact client quotes."
        )

        draft = self.model_client.generate_structured(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_LLMAmbiguityDraft,
            temperature=self.model_client.config.factual_temperature,
            think=think,
        )

        return AmbiguityDetectionResult(
            vague_words=_finalize_vague_words(draft.vague_words, normalized_messages),
            contradictions=_finalize_contradictions(
                draft.contradictions, normalized_messages
            ),
        )

