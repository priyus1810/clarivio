"""Phase 3 tests for RequirementExtractor (offline grounding guards + live Qwen 3.5 4B)."""

import json
from types import SimpleNamespace

import pytest

from ai_engine.agents.requirement_extractor import (
    RequirementExtractionResult,
    RequirementExtractor,
)
from ai_engine.config import AIConfig
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClientMessage,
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


def test_extractor_requires_at_least_one_client_message():
    """Reject conversations containing only freelancer messages."""
    extractor = RequirementExtractor(
        model_client=OllamaModelClient(client=_StubOllamaClient({}))
    )
    with pytest.raises(ValueError):
        extractor.extract(
            [ClientMessage(message_id="msg_1", sender="freelancer", text="Hello!")]
        )


def test_extractor_downgrades_ungrounded_confirmed_and_clears_fake_facts():
    """Fake quotes/facts must never survive as confirmed requirements or clarity facts."""
    stub_payload = {
        "summary": "Client wants a bakery website with an online menu.",
        "requirements": [
            {
                "id": "req_1",
                "category": "features",
                "title": "Online menu",
                "description": "Display cakes online.",
                "status": "confirmed",
                "evidence": [{"message_id": "msg_1", "quote": "an online menu"}],
            },
            {
                "id": "req_2",
                "category": "budget",
                "title": "Budget $5000",
                "description": "Invented $5000 budget.",
                "status": "confirmed",
                "evidence": [{"message_id": "msg_1", "quote": "Our budget is $5000"}],
            },
            {
                "id": "req_3",
                "category": "timeline",
                "title": "Launch timeline",
                "description": "No timeline provided.",
                "status": "missing",
                "evidence": [{"message_id": "msg_1", "quote": "fake quote"}],
            },
        ],
        "dimensions": [
            {
                "dimension": "features",
                "score": 80,
                "level": "clear",
                "confirmed_facts": ["Online menu"],
                "gaps": [],
                "evidence": [{"message_id": "msg_99", "quote": "an online menu"}],
            },
            {
                "dimension": "budget",
                "score": 90,
                "confirmed_facts": ["Budget is $5000"],
                "gaps": [],
                "evidence": [{"message_id": "msg_1", "quote": "Our budget is $5000"}],
            },
            {
                "dimension": "constraints",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["No constraints specified."],
                "evidence": [],
            },
            {
                "dimension": "timeline",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["No timeline specified."],
                "evidence": [],
            },
            {
                "dimension": "content",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["No content ownership specified."],
                "evidence": [],
            },
            {
                "dimension": "responsibilities",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["No responsibilities specified."],
                "evidence": [],
            },
        ],
    }

    messages = [
        ClientMessage(
            message_id="msg_1",
            sender="client",
            text="We need a bakery website with an online menu.",
        )
    ]
    extractor = RequirementExtractor(
        model_client=OllamaModelClient(config=AIConfig(), client=_StubOllamaClient(stub_payload))
    )
    result = extractor.extract(messages)

    assert isinstance(result, RequirementExtractionResult)

    by_id = {req.id: req for req in result.requirements}
    # req_1 had a genuine quote so it stays confirmed
    assert by_id["req_1"].status == "confirmed"
    assert by_id["req_1"].evidence[0].message_id == "msg_1"

    # req_2 had a fabricated quote so it must be downgraded (never confirmed!)
    assert by_id["req_2"].status == "unclear"
    assert by_id["req_2"].evidence == []

    # req_3 is missing so evidence is wiped
    assert by_id["req_3"].status == "missing"
    assert by_id["req_3"].evidence == []

    # All 6 clarity dimensions must be present
    dim_map = {d.dimension: d for d in result.clarity.dimensions}
    assert set(dim_map.keys()) == set(CLARITY_DIMENSIONS)

    # Wrong message_id on genuine quote gets repaired automatically
    assert dim_map["features"].evidence[0].message_id == "msg_1"
    assert dim_map["features"].confirmed_facts == ["Online menu"]

    # Budget had no real quote -> confirmed_facts wiped, capped to missing
    assert dim_map["budget"].evidence == []
    assert dim_map["budget"].confirmed_facts == []
    assert dim_map["budget"].level == "missing"
    assert dim_map["budget"].score <= 25


def test_extractor_reuses_grounded_requirement_evidence_for_dimension():
    """If a clarity dimension omits evidence, reuse matching confirmed requirement quotes."""
    stub_payload = {
        "summary": "Client wants an online menu.",
        "requirements": [
            {
                "category": "features",
                "title": "Online menu",
                "description": "Display items online.",
                "status": "confirmed",
                "evidence": [{"message_id": "msg_1", "quote": "an online menu"}],
            }
        ],
        "dimensions": [
            {
                "dimension": "features",
                "score": 60,
                "confirmed_facts": ["Online menu"],
                "gaps": [],
                "evidence": [],
            },
            {
                "dimension": "constraints",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["None specified."],
                "evidence": [],
            },
            {
                "dimension": "budget",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["None specified."],
                "evidence": [],
            },
            {
                "dimension": "timeline",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["None specified."],
                "evidence": [],
            },
            {
                "dimension": "content",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["None specified."],
                "evidence": [],
            },
            {
                "dimension": "responsibilities",
                "score": 0,
                "confirmed_facts": [],
                "gaps": ["None specified."],
                "evidence": [],
            },
        ],
    }

    extractor = RequirementExtractor(
        model_client=OllamaModelClient(client=_StubOllamaClient(stub_payload))
    )
    result = extractor.extract("We need a bakery website with an online menu.")
    dim_map = {d.dimension: d for d in result.clarity.dimensions}
    assert dim_map["features"].score == 60
    assert dim_map["features"].level == "partial"
    assert dim_map["features"].confirmed_facts == ["Online menu"]
    assert dim_map["features"].evidence[0].quote == "an online menu"


@pytest.mark.live
def test_live_extractor_with_partial_client_brief():
    """Live Qwen 3.5 4B test: extracts real evidence and does not invent budget/deadline."""
    client_text = (
        "Hi, we run a dental clinic and need a website with online appointment booking "
        "and a doctor profiles page. It should look modern and clean."
    )
    extractor = RequirementExtractor()
    result = extractor.extract(client_text)

    assert len(result.summary) > 15
    assert len(result.requirements) >= 2

    # Every quote attached to any requirement must actually exist in the client message
    messages = [ClientMessage(message_id="msg_1", sender="client", text=client_text)]
    for req in result.requirements:
        for quote in req.evidence:
            assert quote_exists_in_messages(quote.quote, messages, message_id=quote.message_id)

    # Must include at least one confirmed requirement from the explicit features
    confirmed = [r for r in result.requirements if r.status == "confirmed"]
    assert len(confirmed) >= 1

    # Budget and timeline were NOT mentioned, so clarity must not mark them clear
    dim_map = {d.dimension: d for d in result.clarity.dimensions}
    assert set(dim_map.keys()) == set(CLARITY_DIMENSIONS)
    assert dim_map["budget"].level == "missing"
    assert dim_map["budget"].confirmed_facts == []
    assert dim_map["timeline"].level == "missing"
    assert dim_map["timeline"].confirmed_facts == []


@pytest.mark.live
def test_live_extractor_multi_message_grounding():
    """Live Qwen 3.5 4B test: tracks evidence across multiple client messages."""
    messages = [
        ClientMessage(
            message_id="msg_1",
            sender="client",
            text="We need a SaaS landing page with a pricing table and demo request form.",
        ),
        ClientMessage(
            message_id="msg_2",
            sender="client",
            text="Our budget is $2,500 and we need it launched within 3 weeks. We will supply all copy and screenshots.",
        ),
    ]
    extractor = RequirementExtractor()
    result = extractor.extract(messages)

    dim_map = {d.dimension: d for d in result.clarity.dimensions}
    assert set(dim_map.keys()) == set(CLARITY_DIMENSIONS)
    assert dim_map["features"].score >= 30
    assert dim_map["budget"].score >= 30
    assert dim_map["timeline"].score >= 30
    assert any(q.message_id == "msg_2" for q in dim_map["budget"].evidence)
    assert any(q.message_id == "msg_2" for q in dim_map["timeline"].evidence)

