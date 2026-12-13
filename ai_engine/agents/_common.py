"""Shared helper functions and draft DTOs reused across CLARIVIO AI agents."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ai_engine.schemas import ClientMessage, EvidenceQuote, ground_quotes


class LLMQuoteDraft(BaseModel):
    """Lightweight verbatim quote shape used inside LLM structured prompts."""

    message_id: str = Field(..., description="Exact message ID such as msg_1")
    quote: str = Field(
        ..., description="Exact 3-15 word verbatim substring copied from a client message"
    )


def normalize_client_messages(
    messages: list[ClientMessage] | str,
    *,
    context_label: str = "analysis",
) -> list[ClientMessage]:
    """Accept a raw string or ClientMessage list and ensure client text exists."""
    if isinstance(messages, str):
        normalized = [ClientMessage(message_id="msg_1", sender="client", text=messages)]
    else:
        normalized = list(messages)

    if not any(msg.sender == "client" for msg in normalized):
        raise ValueError(f"At least one client message is required for {context_label}.")
    return normalized


def format_messages_block(messages: list[ClientMessage]) -> str:
    """Format message history clearly with [message_id] (sender) prefixes."""
    lines = ["Client conversation messages:"]
    for msg in messages:
        lines.append(f"[{msg.message_id}] ({msg.sender}): {msg.text}")
    return "\n".join(lines)


def to_grounded_quotes(
    draft_quotes: list[LLMQuoteDraft],
    messages: list[ClientMessage],
) -> list[EvidenceQuote]:
    """Convert draft quotes and keep only quotes verified in client messages."""
    parsed: list[EvidenceQuote] = []
    for item in draft_quotes:
        quote_text = item.quote.strip()
        msg_id = item.message_id.strip() or "msg_1"
        if quote_text:
            parsed.append(EvidenceQuote(message_id=msg_id, quote=quote_text))
    return ground_quotes(parsed, messages)

