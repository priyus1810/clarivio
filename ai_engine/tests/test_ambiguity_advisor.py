"""Phase 4 tests for AmbiguityDetector and AdvisorAgent (offline guards + live Qwen 3.5 4B)."""

import json
from types import SimpleNamespace

import pytest

from ai_engine.agents.advisor_agent import AdvisorAgent, AdvisorResult
from ai_engine.agents.ambiguity_detector import AmbiguityDetectionResult, AmbiguityDetector
from ai_engine.agents.requirement_extractor import RequirementExtractionResult
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClarityDimension,
    ClientMessage,
    EvidenceQuote,
    ProjectClarityAnalysis,
    RequirementItem,
    quote_exists_in_messages,
)


class _StubOllamaClient:
    """Fake Ollama client returning controlled JSON for offline deterministic tests."""

    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

    def chat(self, **kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(self._payload))
        )


def test_ambiguity_detector_drops_ungrounded_vague_and_fake_contradictions():
    """Verify fabricated quotes and single-quote contradictions are rejected."""
    messages = [
        ClientMessage(
            message_id="msg_1",
            sender="client",
            text="We want a modern website with no user login required.",
        ),
        ClientMessage(
            message_id="msg_2",
            sender="client",
            text="Actually, members must log in to access their dashboard.",
        ),
    ]
    stub_payload = {
        "vague_words": [
            {
                "term": "modern",
                "message_id": "msg_1",
                "source_quote": "a modern website",
                "why_vague": "Modern can mean minimalist, bold, or glassmorphic.",
                "clarification_needed": "Share 2-3 visual reference websites.",
            },
            {
                "term": "modern",
                "message_id": "msg_1",
                "source_quote": "a modern website",
                "why_vague": "Duplicate entry should be filtered.",
                "clarification_needed": "Duplicate.",
            },
            {
                "term": "cheap",
                "message_id": "msg_1",
                "source_quote": "a cheap website",
                "why_vague": "Hallucinated term and quote.",
                "clarification_needed": "Should be dropped.",
            },
        ],
        "contradictions": [
            {
                "topic": "authentication",
                "description": "Client first said no login, then asked for member login.",
                "severity": "high",
                "supporting_statements": [
                    {"message_id": "msg_1", "quote": "no user login required"},
                    {"message_id": "msg_2", "quote": "members must log in"},
                ],
            },
            {
                "topic": "fake_budget",
                "description": "Fake contradiction with only one real quote.",
                "severity": "medium",
                "supporting_statements": [
                    {"message_id": "msg_1", "quote": "a modern website"},
                    {"message_id": "msg_2", "quote": "budget is $100"},
                ],
            },
        ],
    }

    detector = AmbiguityDetector(
        model_client=OllamaModelClient(client=_StubOllamaClient(stub_payload))
    )
    result = detector.detect(messages)

    assert isinstance(result, AmbiguityDetectionResult)
    assert len(result.vague_words) == 1
    assert result.vague_words[0].term == "modern"
    assert result.vague_words[0].source_quote.message_id == "msg_1"

    assert len(result.contradictions) == 1
    assert result.contradictions[0].topic == "authentication"
    assert len(result.contradictions[0].supporting_statements) == 2


def test_advisor_filters_invalid_requirement_links_and_enforces_ai_origin():
    """Verify invalid linked_requirement_ids are stripped and origin is ai_suggestion."""
    extraction = RequirementExtractionResult(
        summary="Client wants a booking website.",
        requirements=[
            RequirementItem(
                id="req_1",
                category="features",
                title="Booking form",
                description="Online booking form.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id="msg_1", quote="booking form")],
            ),
            RequirementItem(
                id="req_2",
                category="budget",
                title="Missing budget",
                description="No budget stated.",
                status="missing",
            ),
        ],
        clarity=ProjectClarityAnalysis(
            overall_score=30,
            overall_level="partial",
            dimensions=[
                ClarityDimension(dimension=dim, score=30, level="partial")
                for dim in CLARITY_DIMENSIONS
            ],
        ),
    )

    stub_payload = {
        "clarification_questions": [
            {
                "target_area": "budget",
                "question": "What is your target budget range for the booking website?",
                "why_it_matters": "Helps scope custom vs. off-the-shelf booking tools.",
                "priority": "high",
                "linked_requirement_ids": ["req_2", "req_999"],
            },
            {
                "target_area": "budget",
                "question": "What is your target budget range for the booking website?",
                "why_it_matters": "Duplicate question should be ignored.",
                "priority": "low",
                "linked_requirement_ids": [],
            },
        ],
        "freelancer_suggestions": [
            {
                "category": "scope_protection",
                "title": "Confirm calendar sync rules",
                "recommendation": "Clarify whether bookings sync with Google Calendar or clinic software.",
                "rationale": "External EHR/calendar sync adds integration effort.",
            }
        ],
    }

    advisor = AdvisorAgent(
        model_client=OllamaModelClient(client=_StubOllamaClient(stub_payload))
    )
    result = advisor.advise(
        "We need a booking form on our clinic site.",
        extraction=extraction,
    )

    assert isinstance(result, AdvisorResult)
    assert len(result.clarification_questions) == 1
    assert result.clarification_questions[0].linked_requirement_ids == ["req_2"]
    assert result.clarification_questions[0].origin == "ai_suggestion"
    assert len(result.freelancer_suggestions) == 1
    assert result.freelancer_suggestions[0].origin == "ai_suggestion"


@pytest.mark.live
def test_live_ambiguity_detector_vague_and_contradiction():
    """Live Qwen 3.5 4B test: finds real vague words and genuine contradictions."""
    messages = [
        ClientMessage(
            message_id="msg_1",
            sender="client",
            text=(
                "We want a modern, user-friendly clinic site delivered soon. "
                "No user login or accounts are needed, just informational pages."
            ),
        ),
        ClientMessage(
            message_id="msg_2",
            sender="client",
            text=(
                "Also, patients must sign in with personal login accounts to view "
                "their test results."
            ),
        ),
    ]

    detector = AmbiguityDetector()
    result = detector.detect(messages)

    assert len(result.vague_words) >= 1
    for item in result.vague_words:
        assert quote_exists_in_messages(
            item.source_quote.quote, messages, message_id=item.source_quote.message_id
        )

    assert len(result.contradictions) >= 1
    for contr in result.contradictions:
        assert len(contr.supporting_statements) >= 2
        for stmt in contr.supporting_statements:
            assert quote_exists_in_messages(
                stmt.quote, messages, message_id=stmt.message_id
            )


@pytest.mark.live
def test_live_advisor_generates_targeted_questions_and_suggestions():
    """Live Qwen 3.5 4B test: produces tailored questions and freelancer advice."""
    client_text = (
        "We run a specialty coffee roastery and need an online store with subscription "
        "boxes and wholesale inquiry forms. Make it feel premium and fast."
    )
    advisor = AdvisorAgent()
    result = advisor.advise(client_text)

    assert len(result.clarification_questions) >= 2
    assert len(result.freelancer_suggestions) >= 2
    assert all(q.origin == "ai_suggestion" for q in result.clarification_questions)
    assert all(s.origin == "ai_suggestion" for s in result.freelancer_suggestions)

