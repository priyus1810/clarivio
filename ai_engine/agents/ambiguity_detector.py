"""Ambiguity and contradiction detection agent (Features 5-6).

Detects:
5. Vague or subjective words/phrases in client messages (with why they create
   scope risk and what concrete detail is needed).
6. Direct contradictions across client statements, backed by at least two
   verbatim client quotes.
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
from ai_engine.agents.instant_intake import _detect_vague_terms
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
1. vague_words: Identify subjective, unmeasurable words or phrases actually present in the client text
   (such as "modern", "professional", "attractive", "clean", "nice", "fast", "user-friendly",
   "affordable", "soon", "flexible", "scalable", "unique", "interactive").
   - term: Copy the exact vague word/phrase from the client text.
   - source_quote: Copy the exact original sentence or clause (4-24 words) from the (client)
     message containing that term, with its exact message_id.
   - why_vague: 1 short sentence explaining why freelancers and clients interpret it differently.
   - clarification_needed: 1 short question/instruction saying what measurable detail is needed.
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
    term: str
    message_id: str
    source_quote: str
    why_vague: str
    clarification_needed: str


class _LLMContradictionDraft(BaseModel):
    topic: str
    description: str
    severity: SeverityLevel
    supporting_statements: list[LLMQuoteDraft] = Field(..., min_length=2)


class _LLMAmbiguityDraft(BaseModel):
    vague_words: list[_LLMVagueTermDraft]
    contradictions: list[_LLMContradictionDraft]


class _LLMLiveVagueDraft(BaseModel):
    term: str
    quote: str
    clarify: str


class _LLMLiveConflictDraft(BaseModel):
    topic: str
    description: str
    severity: SeverityLevel
    quotes: list[str] = Field(..., min_length=2)


class _LLMLiveAmbiguityDraft(BaseModel):
    vague_words: list[_LLMLiveVagueDraft]
    contradictions: list[_LLMLiveConflictDraft]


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


_NO_LOGIN_RE = re.compile(
    r"\b(?:no\s+(?:user\s+)?(?:login|log[- ]?in|accounts?|sign[- ]?in|auth(?:entication)?)|without\s+(?:user\s+)?(?:login|accounts?)|completely\s+static\b[^.!?]{0,45}\bno\s+(?:user\s+)?(?:login|accounts?))",
    re.IGNORECASE,
)
_REQUIRE_LOGIN_RE = re.compile(
    r"\b(?:members?|users?|customers?|clients?)\s+(?:can|must|will|should)\s+(?:sign[- ]?in|log[- ]?in|register|create\s+accounts?|access\s+(?:their\s+)?personal\s+account[^,.!?]{0,25})|\bpersonal\s+account\s+dashboards?\b",
    re.IGNORECASE,
)
_OFFLINE_ONLY_RE = re.compile(
    r"\b(?:offline[- ]only|completely\s+offline|works?\s+(?:purely\s+)?offline|no\s+internet(?:\s+connection)?)\b",
    re.IGNORECASE,
)
_CLOUD_SYNC_RE = re.compile(
    r"\b(?:real[- ]?time\s+cloud(?:\s+(?:team\s+)?sync)?|live\s+cloud\s+sync|multi[- ]user\s+(?:real[- ]?time\s+)?sync|always[- ]online)\b",
    re.IGNORECASE,
)


def _detect_direct_contradictions(
    messages: list[ClientMessage],
    existing: list[ContradictionItem],
) -> list[ContradictionItem]:
    """Catch unambiguous direct logical conflicts backed strictly by 2+ verbatim quotes."""
    results = list(existing)
    seen_topics = {" ".join(c.topic.split()).lower() for c in results}
    client_msgs = [m for m in messages if m.sender == "client"]
    combined = " ".join(m.text for m in client_msgs)

    no_login_match = _NO_LOGIN_RE.search(combined)
    req_login_match = _REQUIRE_LOGIN_RE.search(combined)
    if (
        no_login_match
        and req_login_match
        and not any("login" in t or "account" in t or "static" in t or "auth" in t for t in seen_topics)
    ):
        q1 = no_login_match.group(0).strip()
        q2 = req_login_match.group(0).strip()
        m1 = find_quote_message_id(q1, client_msgs)
        m2 = find_quote_message_id(q2, client_msgs)
        if m1 and m2 and q1.lower() != q2.lower():
            results.append(
                ContradictionItem(
                    id=f"contr_{len(results) + 1}",
                    topic="Static Site vs. Member Accounts",
                    description="Client asks for a static site with no user login while also requesting member sign-in to personal account dashboards.",
                    severity="high",
                    supporting_statements=[
                        EvidenceQuote(message_id=m1, quote=q1),
                        EvidenceQuote(message_id=m2, quote=q2),
                    ],
                )
            )
            seen_topics.add("static site vs. member accounts")

    offline_match = _OFFLINE_ONLY_RE.search(combined)
    cloud_match = _CLOUD_SYNC_RE.search(combined)
    if (
        offline_match
        and cloud_match
        and not any("offline" in t or "sync" in t or "cloud" in t for t in seen_topics)
    ):
        q1 = offline_match.group(0).strip()
        q2 = cloud_match.group(0).strip()
        m1 = find_quote_message_id(q1, client_msgs)
        m2 = find_quote_message_id(q2, client_msgs)
        if m1 and m2 and q1.lower() != q2.lower():
            results.append(
                ContradictionItem(
                    id=f"contr_{len(results) + 1}",
                    topic="Offline-Only vs. Live Cloud Sync",
                    description="Client requests an offline-only application while also requiring real-time cloud synchronization.",
                    severity="high",
                    supporting_statements=[
                        EvidenceQuote(message_id=m1, quote=q1),
                        EvidenceQuote(message_id=m2, quote=q2),
                    ],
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
        if self.model_client.is_live_ollama_client():
            live_system = (
                "Audit client statements for vague words and genuine direct contradictions.\n"
                "- vague_words: only subjective terms actually in text (e.g. modern, clean, asap, tiny budget), short verbatim quote, 1 short clarify question.\n"
                "- contradictions: ONLY true direct conflicts (e.g. 'no user login' vs 'members sign in to personal account dashboards', or conflicting budgets/deadlines) with 2+ exact verbatim quotes ([] if none)."
            )
            user_prompt = f"{format_messages_block(normalized_messages)}\n\nReturn compact JSON with vague_words and contradictions."
            live_draft = self.model_client.generate_structured(
                system_prompt=live_system,
                user_prompt=user_prompt,
                response_model=_LLMLiveAmbiguityDraft,
                temperature=self.model_client.config.factual_temperature,
                think=think,
                num_predict=650,
            )
            fallback_mid = normalized_messages[-1].message_id
            draft = _LLMAmbiguityDraft(
                vague_words=[
                    _LLMVagueTermDraft(
                        term=v.term,
                        message_id=find_quote_message_id(v.quote or v.term, normalized_messages)
                        or fallback_mid,
                        source_quote=v.quote or v.term,
                        why_vague=f"'{v.term.strip()}' can be interpreted differently without concrete criteria.",
                        clarification_needed=v.clarify.strip() or f"Specify measurable expectations for '{v.term.strip()}'.",
                    )
                    for v in live_draft.vague_words
                    if v.term.strip()
                ],
                contradictions=[
                    _LLMContradictionDraft(
                        topic=c.topic,
                        description=c.description,
                        severity=c.severity,
                        supporting_statements=[
                            LLMQuoteDraft(
                                message_id=find_quote_message_id(q, normalized_messages)
                                or fallback_mid,
                                quote=q,
                            )
                            for q in c.quotes
                            if q.strip()
                        ],
                    )
                    for c in live_draft.contradictions
                    if len([q for q in c.quotes if q.strip()]) >= 2
                ],
            )
        else:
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
                num_predict=700,
            )

        llm_vague = _finalize_vague_words(draft.vague_words, normalized_messages)
        if self.model_client.is_live_ollama_client():
            # Supplement any lexical vague terms present verbatim in client text without dropping LLM insights
            existing_keys = {" ".join(v.term.split()).lower() for v in llm_vague}
            for lex_item in _detect_vague_terms(normalized_messages):
                if " ".join(lex_item.term.split()).lower() not in existing_keys:
                    existing_keys.add(" ".join(lex_item.term.split()).lower())
                    llm_vague.append(lex_item)

        final_contradictions = _finalize_contradictions(
            draft.contradictions, normalized_messages
        )
        if self.model_client.is_live_ollama_client():
            final_contradictions = _detect_direct_contradictions(
                normalized_messages, final_contradictions
            )

        return AmbiguityDetectionResult(
            vague_words=llm_vague,
            contradictions=final_contradictions,
        )

