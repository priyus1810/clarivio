"""Requirement extraction and project clarity agent (Features 1-4).

Produces:
1. Short plain-English client-message summary.
2. Confirmed, Unclear, and Missing requirement classification.
3. Exact verbatim client evidence quotes verified against the real messages.
4. Six-dimension clarity analysis (features, constraints, budget, timeline,
   content, and responsibilities).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from ai_engine.agents._common import (
    LLMQuoteDraft,
    format_messages_block,
    normalize_client_messages,
    to_grounded_quotes,
)
from ai_engine.agents.instant_intake import (
    _BUDGET_RE,
    _BUDGET_VAGUE_RE,
    _CONSTRAINTS_RE,
    _CONTENT_RE,
    _DESIGN_REF_RE,
    _FEATURE_UNIT_RE,
    _RESPONSIBILITIES_RE,
    _TIMELINE_RE,
    _TIMELINE_VAGUE_RE,
    _VAGUE_LEXICON,
)
from ai_engine.model import OllamaModelClient
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClarityDimension,
    ClarityDimensionName,
    ClarityLevel,
    ClientMessage,
    EvidenceQuote,
    ProjectClarityAnalysis,
    RequirementItem,
    RequirementStatus,
    find_quote_message_id,
)

RequirementCategoryLiteral = Literal[
    "features",
    "design",
    "budget",
    "timeline",
    "constraints",
    "content",
    "responsibilities",
]

_SYSTEM_PROMPT = """You are a precise software project analyst for freelancers.
Analyze ONLY what the client actually wrote. Never invent requirements, prices, budgets, deadlines, tech stacks, or responsibilities.

Rules:
1. summary: 2-3 concise factual sentences covering purpose, key requested features, and whether budget/timeline are stated or unspecified.
2. requirements: Extract ALL explicit items and missing pillars using category ONLY from: features, design, budget, timeline, constraints, content, responsibilities (NEVER put confirmed/unclear/missing in category).
   - "confirmed": Explicitly stated feature, page, integration, constraint, security/responsive requirement, design reference, negation ("avoid neon"), budget, timeline, content ownership, or responsibility + 1 exact 3-10 word client quote.
   - "unclear": Vague/subjective phrasing (e.g. "modern", "attractive", "professional") + 1 exact client quote.
   - "missing": Important unmentioned areas (budget, timeline, constraints, content, responsibilities) with evidence: [] and description "Not specified in client message.".
3. evidence: Copy ONLY verbatim substrings from a (client) message with exact message_id. Set note="".
4. dimensions: All 6 dimensions ("features", "constraints", "budget", "timeline", "content", "responsibilities"). Score 0 (missing), 30-65 (partial), 70-100 (clear). Set confirmed_facts=[] if missing.
Return ONLY valid compact JSON matching the schema."""


class RequirementExtractionResult(BaseModel):
    """Validated output of the RequirementExtractor agent."""

    summary: str = Field(..., min_length=1)
    requirements: list[RequirementItem]
    clarity: ProjectClarityAnalysis


class _LLMRequirementDraft(BaseModel):
    category: RequirementCategoryLiteral
    title: str
    description: str
    status: RequirementStatus
    evidence: list[LLMQuoteDraft]


class _LLMClarityDimensionDraft(BaseModel):
    dimension: ClarityDimensionName
    score: int = Field(..., ge=0, le=100)
    confirmed_facts: list[str]
    gaps: list[str]
    evidence: list[LLMQuoteDraft]


class _LLMExtractionDraft(BaseModel):
    summary: str
    requirements: list[_LLMRequirementDraft] = Field(..., min_length=1)
    dimensions: list[_LLMClarityDimensionDraft] = Field(..., min_length=6, max_length=6)


class _LLMLiveRequirementDraft(BaseModel):
    category: RequirementCategoryLiteral
    title: str
    status: RequirementStatus
    quotes: list[str]


class _LLMLiveExtractionDraft(BaseModel):
    summary: str
    requirements: list[_LLMLiveRequirementDraft] = Field(..., min_length=1)


def _format_messages_prompt(messages: list[ClientMessage]) -> str:
    """Format conversation history with extraction instructions."""
    return (
        f"{format_messages_block(messages)}\n\n"
        "Return summary, requirements (with titles, descriptions, statuses, short verbatim quotes), "
        "and all 6 clarity dimensions scored 0-100."
    )


def _score_to_level(score: int) -> ClarityLevel:
    """Map numeric 0-100 clarity score to a consistent clarity level."""
    if score >= 70:
        return "clear"
    if score >= 30:
        return "partial"
    return "missing"


def _normalize_requirement_category(
    raw_category: str,
    title: str,
    description: str,
) -> str:
    """Repair hallucinated status words leaked into category (e.g. 'unclear'/'missing')."""
    cat = raw_category.strip().lower()
    valid_cats = {
        "features",
        "design",
        "budget",
        "timeline",
        "constraints",
        "content",
        "responsibilities",
    }
    if cat in valid_cats:
        return cat

    combined = f"{title} {description}".lower()
    if any(k in combined for k in ("budget", "cost", "pricing", "price", "payment range")):
        return "budget"
    if any(k in combined for k in ("timeline", "deadline", "launch", "schedule", "duration")):
        return "timeline"
    if any(
        k in combined
        for k in (
            "security",
            "ssl",
            "responsive",
            "constraint",
            "tech",
            "stack",
            "hosting",
            "gdpr",
            "hipaa",
            "compliance",
            "seo",
            "avoid",
        )
    ):
        return "constraints"
    if any(k in combined for k in ("content", "copy", "photo", "image", "logo", "brand asset")):
        return "content"
    if any(k in combined for k in ("responsib", "maintenance", "ownership", "support", "approval")):
        return "responsibilities"
    if any(k in combined for k in ("style", "design", "look", "aesthetic", "visual", "reference", "font", "color", "colour")):
        return "design"
    return "features"


def _recover_unclear_quote(
    title: str,
    description: str,
    messages: list[ClientMessage],
) -> list[EvidenceQuote]:
    """Attach a verbatim client snippet when an unclear item lacks quotes."""
    hint_words = [
        w.lower()
        for w in re.findall(r"[a-zA-Z0-9-]+", f"{title} {description}")
        if len(w) >= 4
    ]
    client_msgs = [m for m in messages if m.sender == "client"]
    for msg in client_msgs:
        for kw in [*_VAGUE_LEXICON.keys(), *hint_words]:
            match = re.search(rf"\b{re.escape(kw)}\b", msg.text, re.IGNORECASE)
            if not match:
                continue
            left = max(0, msg.text.rfind(".", 0, match.start()) + 1)
            right = msg.text.find(".", match.end())
            sentence = msg.text[left : (right + 1 if right != -1 else len(msg.text))].strip()
            if sentence and len(sentence) <= 180 and find_quote_message_id(sentence, [msg]):
                return [EvidenceQuote(message_id=msg.message_id, quote=sentence)]
            excerpt = msg.text[max(0, match.start() - 25) : min(len(msg.text), match.end() + 25)].strip(" ,.;:")
            if excerpt and find_quote_message_id(excerpt, [msg]):
                return [EvidenceQuote(message_id=msg.message_id, quote=excerpt)]
    return []


def _is_purely_cosmetic_vague_req(title: str, quotes: list[EvidenceQuote]) -> bool:
    """Prevent subjective adjectives or unquantified budget/timing labels from being marked confirmed."""
    title_lower = title.strip().lower()
    if any(
        phrase in title_lower
        for phrase in ("tiny budget", "small budget", "low budget", "asap", "as soon as possible")
    ):
        return True
    vague_keys = set(_VAGUE_LEXICON.keys()) | {"tiny", "small", "low", "asap", "soon", "cheap", "budget"}
    title_words = {
        w.lower()
        for w in re.findall(r"[a-zA-Z0-9-]+", title)
        if w.lower() not in {"website", "site", "web", "design", "style", "look", "overall", "a", "the", "launch", "target"}
    }
    if not title_words:
        return False
    if title_words.issubset(vague_keys):
        return True
    if quotes:
        combined_q = " ".join(q.quote for q in quotes).strip()
        if (_TIMELINE_VAGUE_RE.search(combined_q) and not _TIMELINE_RE.search(combined_q)) or (
            (_BUDGET_VAGUE_RE.search(combined_q) or "tiny budget" in combined_q.lower() or "small budget" in combined_q.lower())
            and not _BUDGET_RE.search(combined_q)
        ):
            return True
    if len(quotes) == 1:
        q_words = {
            w.lower()
            for w in re.findall(r"[a-zA-Z0-9-]+", quotes[0].quote)
            if w.lower() not in {"i", "we", "need", "want", "looking", "for", "a", "an", "the", "website", "site", "my", "our", "business"}
        }
        if q_words and q_words.issubset(vague_keys):
            return True
    return False


def _finalize_requirements(
    draft_reqs: list[_LLMRequirementDraft],
    messages: list[ClientMessage],
) -> list[RequirementItem]:
    """Enforce evidence grounding, category normalization, and deterministic backstops."""
    finalized: list[RequirementItem] = []
    seen_titles: set[str] = set()

    for req in draft_reqs:
        grounded_evidence = to_grounded_quotes(req.evidence, messages)
        title = req.title.strip()
        description = req.description.strip()
        category = _normalize_requirement_category(req.category, title, description)

        if not title and grounded_evidence:
            title = grounded_evidence[0].quote[:60]
        if not title and not description:
            continue

        title = title or description[:60]
        description = description or title
        norm_title = " ".join(title.lower().split())
        if norm_title in seen_titles:
            continue
        seen_titles.add(norm_title)

        client_msgs_raw = [m for m in messages if m.sender == "client"]
        status: RequirementStatus = req.status
        downgraded_ungrounded = False
        if status == "missing":
            if (
                category == "features"
                and len(title.split()) >= 2
                and not _is_purely_cosmetic_vague_req(title, [])
            ):
                verbatim_mid = find_quote_message_id(title, client_msgs_raw)
                if verbatim_mid:
                    status = "confirmed"
                    grounded_evidence = [EvidenceQuote(message_id=verbatim_mid, quote=title)]
            if status == "missing":
                grounded_evidence = []
        elif status == "confirmed":
            if not grounded_evidence:
                status = "unclear"
                downgraded_ungrounded = True
            elif _is_purely_cosmetic_vague_req(title, grounded_evidence):
                status = "unclear"

        if status == "unclear" and not grounded_evidence and not downgraded_ungrounded:
            grounded_evidence = _recover_unclear_quote(title, description, messages)

        finalized.append(
            RequirementItem(
                id=f"req_{len(finalized) + 1}",
                category=category,
                title=title,
                description=description,
                status=status,
                evidence=grounded_evidence,
            )
        )

    # Reconcile clear verbatim facts if Qwen omitted explicit budget/timeline/constraints/design ref
    client_msgs = [m for m in messages if m.sender == "client"]
    combined_text = " ".join(m.text for m in client_msgs)
    det_checks = [
        ("budget", "Project Budget", _BUDGET_RE),
        ("timeline", "Target Timeline", _TIMELINE_RE),
        ("constraints", "Technical & Platform Constraints", _CONSTRAINTS_RE),
        ("design", "Explicit Design Reference", _DESIGN_REF_RE),
        ("content", "Content & Brand Assets", _CONTENT_RE),
        ("responsibilities", "Deployment & Maintenance Roles", _RESPONSIBILITIES_RE),
    ]
    for cat, fallback_title, regex in det_checks:
        match = regex.search(combined_text)
        if not match:
            continue
        has_confirmed_or_unclear = any(
            r.category == cat and r.status == "confirmed" for r in finalized
        )
        if has_confirmed_or_unclear:
            continue
        q_text = match.group(0).strip()
        mid = find_quote_message_id(q_text, client_msgs)
        if not mid:
            continue
        ev = EvidenceQuote(message_id=mid, quote=q_text)
        upgraded = False
        for idx, existing in enumerate(finalized):
            if existing.category == cat and existing.status == "missing":
                finalized[idx] = existing.model_copy(
                    update={
                        "status": "confirmed",
                        "description": f"Explicitly stated in client message: {q_text}.",
                        "evidence": [ev],
                    }
                )
                upgraded = True
                break
        if not upgraded and " ".join(fallback_title.lower().split()) not in seen_titles:
            seen_titles.add(" ".join(fallback_title.lower().split()))
            finalized.append(
                RequirementItem(
                    id=f"req_{len(finalized) + 1}",
                    category=cat,
                    title=fallback_title,
                    description=f"Explicitly stated in client message: {q_text}.",
                    status="confirmed",
                    evidence=[ev],
                )
            )

    for fmatch in _FEATURE_UNIT_RE.finditer(combined_text):
        q_feat = fmatch.group(0).strip()
        mid = find_quote_message_id(q_feat, client_msgs)
        if not mid:
            continue
        feat_words = {
            w.lower()
            for w in re.findall(r"[a-zA-Z0-9-]+", q_feat)
            if len(w) >= 3 and w.lower() not in {"their", "and", "the", "for", "with"}
        }
        already_captured = any(
            r.status == "confirmed"
            and feat_words
            and feat_words.issubset(
                set(
                    re.findall(
                        r"[a-zA-Z0-9-]+",
                        f"{r.title} {' '.join(ev.quote for ev in r.evidence)}".lower(),
                    )
                )
            )
            for r in finalized
        )
        if already_captured:
            continue
        feat_title = q_feat[:1].upper() + q_feat[1:]
        key = " ".join(feat_title.lower().split())
        if key in seen_titles:
            continue
        seen_titles.add(key)
        finalized.append(
            RequirementItem(
                id=f"req_{len(finalized) + 1}",
                category="features",
                title=feat_title,
                description=f"Explicitly requested in client message: {q_feat}.",
                status="confirmed",
                evidence=[EvidenceQuote(message_id=mid, quote=q_feat)],
            )
        )

    # Guarantee all 5 standard project pillars appear as missing when unmentioned
    missing_pillar_defaults = [
        ("budget", "Project Budget", "Not specified in client message."),
        ("timeline", "Target Timeline", "Not specified in client message."),
        ("constraints", "Technical Constraints", "Not specified in client message."),
        ("content", "Content & Brand Assets", "Not specified in client message."),
        ("responsibilities", "Client & Freelancer Roles", "Not specified in client message."),
    ]
    for pillar_cat, pillar_title, pillar_desc in missing_pillar_defaults:
        has_pillar = any(
            r.category == pillar_cat and r.status in {"confirmed", "unclear", "missing"}
            for r in finalized
        )
        if not has_pillar:
            seen_titles.add(pillar_title.lower())
            finalized.append(
                RequirementItem(
                    id=f"req_{len(finalized) + 1}",
                    category=pillar_cat,
                    title=pillar_title,
                    description=pillar_desc,
                    status="missing",
                    evidence=[],
                )
            )

    return finalized


_DIM_CATEGORY_ALIASES: dict[str, set[str]] = {
    "features": {
        "features",
        "feature",
        "pages",
        "page",
        "design",
        "ui",
        "ux",
        "functionality",
        "integrations",
        "integration",
        "general",
    },
    "constraints": {
        "constraints",
        "constraint",
        "tech",
        "technology",
        "platform",
        "hosting",
        "security",
        "compliance",
        "seo",
        "performance",
        "responsive",
        "accessibility",
    },
    "budget": {"budget", "pricing", "cost", "payment"},
    "timeline": {"timeline", "deadline", "schedule", "launch", "delivery"},
    "content": {"content", "copy", "media", "branding", "assets", "images", "logo"},
    "responsibilities": {
        "responsibilities",
        "responsibility",
        "ownership",
        "maintenance",
        "roles",
        "support",
        "approvals",
    },
}


def _resolve_requirement_dimension(req: RequirementItem) -> str:
    """Resolve any extracted requirement (even freeform LLM categories) to one of the 6 clarity dimensions."""
    cat = req.category.strip().lower()
    for dim_name in ("constraints", "budget", "timeline", "content", "responsibilities"):
        if cat in _DIM_CATEGORY_ALIASES[dim_name]:
            return dim_name

    combined = f"{cat} {req.title} {req.description}".lower()
    if any(
        k in combined
        for k in (
            "responsive",
            "wordpress",
            "shopify",
            "next.js",
            "react",
            "hosting",
            "ssl",
            "security",
            "encryption",
            "oauth",
            "seo",
            "gdpr",
            "hipaa",
            "constraint",
            "platform",
            "stack",
            "avoid",
        )
    ):
        return "constraints"
    if any(k in combined for k in ("budget", "pricing", "cost", "payment ceiling")):
        return "budget"
    if any(k in combined for k in ("timeline", "deadline", "launch date", "delivery schedule", "weeks", "months")):
        return "timeline"
    if any(k in combined for k in ("copywriting", "brand copy", "brand assets", "product photos", "client copy")):
        return "content"
    if any(k in combined for k in ("maintenance", "responsibilities", "ownership", "roles")):
        return "responsibilities"
    return "features"


def _matching_requirements_for_dimension(
    dim_name: str,
    requirements: list[RequirementItem],
) -> list[RequirementItem]:
    return [
        req
        for req in requirements
        if _resolve_requirement_dimension(req) == dim_name
    ]


def _quotes_from_matching_requirements(
    dim_name: str,
    requirements: list[RequirementItem],
    *,
    include_unclear: bool = False,
) -> list[EvidenceQuote]:
    """Reuse grounded quotes from matching requirements when a dimension omitted them."""
    collected: list[EvidenceQuote] = []
    seen: set[tuple[str, str]] = set()
    allowed = {"confirmed", "unclear"} if include_unclear else {"confirmed"}
    for req in _matching_requirements_for_dimension(dim_name, requirements):
        if req.status not in allowed:
            continue
        for quote in req.evidence:
            key = (quote.message_id, quote.quote.lower())
            if key not in seen:
                seen.add(key)
                collected.append(quote)
    return collected


def _finalize_clarity(
    draft_dimensions: list[_LLMClarityDimensionDraft],
    messages: list[ClientMessage],
    requirements: list[RequirementItem] | None = None,
) -> ProjectClarityAnalysis:
    """Guarantee all 6 clarity dimensions exist, stay grounded, and compute overall score."""
    by_name: dict[str, _LLMClarityDimensionDraft] = {}
    for item in draft_dimensions:
        if item.dimension not in by_name:
            by_name[item.dimension] = item

    reqs = requirements or []
    final_dimensions: list[ClarityDimension] = []
    for dim_name in CLARITY_DIMENSIONS:
        raw = by_name.get(dim_name)
        matching_reqs = _matching_requirements_for_dimension(dim_name, reqs)
        confirmed_reqs = [r for r in matching_reqs if r.status == "confirmed"]
        unclear_reqs = [r for r in matching_reqs if r.status == "unclear"]

        if raw is None:
            confirmed_quotes = _quotes_from_matching_requirements(dim_name, reqs)
            unclear_quotes = _quotes_from_matching_requirements(
                dim_name, reqs, include_unclear=True
            )
            if confirmed_quotes:
                if dim_name == "features":
                    score = min(95, 55 + 15 * len(confirmed_reqs))
                    if len(confirmed_reqs) < 2:
                        gaps = ["Confirm complete feature acceptance details."]
                    elif unclear_reqs:
                        gaps = [f"Clarify: {r.title}" for r in unclear_reqs[:2]]
                    else:
                        gaps = []
                else:
                    score = 95 if len(confirmed_reqs) >= 2 else 85
                    if unclear_reqs:
                        score = min(score, 75)
                        gaps = [f"Clarify: {r.title}" for r in unclear_reqs[:2]]
                    else:
                        gaps = []
                facts = [r.title for r in confirmed_reqs[:3]]
                ev_list = confirmed_quotes
            elif unclear_quotes and unclear_reqs:
                score = 35
                facts = []
                gaps = [f"Clarify: {r.title}" for r in unclear_reqs[:3]]
                ev_list = unclear_quotes
            else:
                score = 0
                facts = []
                gaps = ["Not mentioned in the client message."]
                ev_list = []
            final_dimensions.append(
                ClarityDimension(
                    dimension=dim_name,  # type: ignore[arg-type]
                    score=score,
                    level=_score_to_level(score),
                    confirmed_facts=facts,
                    gaps=gaps,
                    evidence=ev_list,
                )
            )
            continue

        grounded_evidence = to_grounded_quotes(raw.evidence, messages)
        if not grounded_evidence and reqs:
            grounded_evidence = _quotes_from_matching_requirements(
                dim_name, reqs, include_unclear=bool(unclear_reqs and not confirmed_reqs)
            )

        clamped_score = max(0, min(100, raw.score))
        confirmed_facts = [fact.strip() for fact in raw.confirmed_facts if fact.strip()]
        gaps = [gap.strip() for gap in raw.gaps if gap.strip()]

        if not grounded_evidence:
            # Zero-evidence invariant: unmentioned areas score 0% missing with zero fabricated facts.
            confirmed_facts = []
            clamped_score = 0
            if not gaps:
                gaps = [f"Client has not specified {dim_name} yet."]
        elif not confirmed_reqs and unclear_reqs:
            # Partially mentioned with ambiguous language only -> calibrated partial ceiling
            confirmed_facts = []
            clamped_score = max(20, min(clamped_score, 45))
            if not gaps:
                gaps = [r.description for r in unclear_reqs[:2]]
        elif confirmed_reqs:
            if dim_name == "features":
                if len(confirmed_reqs) >= 2:
                    floor_score = min(85, 45 + 15 * len(confirmed_reqs))
                    clamped_score = max(clamped_score, floor_score)
                elif clamped_score < 20:
                    clamped_score = 45
            else:
                # Constraints with a single mention (e.g. "responsive" only) vs multiple concrete terms
                is_single_constraint = dim_name == "constraints" and len(confirmed_reqs) == 1
                floor_score = 50 if is_single_constraint else 70
                clamped_score = max(clamped_score, floor_score)
            if not confirmed_facts:
                confirmed_facts = [r.title for r in confirmed_reqs[:3]]

        level = _score_to_level(clamped_score)
        final_dimensions.append(
            ClarityDimension(
                dimension=dim_name,  # type: ignore[arg-type]
                score=clamped_score,
                level=level,
                confirmed_facts=confirmed_facts,
                gaps=gaps,
                evidence=grounded_evidence,
            )
        )

    overall_score = round(
        sum(dim.score for dim in final_dimensions) / len(final_dimensions)
    )
    return ProjectClarityAnalysis(
        overall_score=overall_score,
        overall_level=_score_to_level(overall_score),
        dimensions=final_dimensions,
    )


class RequirementExtractor:
    """Extracts summary, classified requirements, evidence, and clarity scores."""

    def __init__(self, model_client: OllamaModelClient | None = None) -> None:
        self.model_client = model_client or OllamaModelClient()

    def extract(
        self,
        messages: list[ClientMessage] | str,
        *,
        think: bool = False,
    ) -> RequirementExtractionResult:
        """Analyze client message(s) and return grounded extraction & clarity output."""
        normalized_messages = normalize_client_messages(
            messages, context_label="requirement extraction"
        )
        user_prompt = _format_messages_prompt(normalized_messages)

        if self.model_client.is_live_ollama_client():
            live_system = (
                "Extract atomic client requirements as compact JSON.\n"
                "- 'confirmed': Extract ONE separate item for EACH distinct feature, workflow, page, user action, integration, constraint, budget, timeline, or role EXPLICITLY stated (e.g. 'Find Doctors', 'Appointment Booking', 'Manage Schedules' as separate items — never merge distinct workflows). Copy exact verbatim substring(s) in quotes.\n"
                "- 'unclear': Subjective or unquantified phrasing (e.g. 'modern', 'professional', 'asap', 'tiny budget') with verbatim substring in quotes.\n"
                "- 'missing': Include missing entries for EACH unmentioned area among budget, timeline, constraints, content, responsibilities with quotes: [].\n"
                "category MUST be in: features, design, budget, timeline, constraints, content, responsibilities. summary: 2 short plain-English sentences paraphrasing goals and open gaps (never copy input verbatim)."
            )
            live_prompt = (
                f"{format_messages_block(normalized_messages)}\n\n"
                "Return summary and requirements JSON."
            )
            live_draft = self.model_client.generate_structured(
                system_prompt=live_system,
                user_prompt=live_prompt,
                response_model=_LLMLiveExtractionDraft,
                temperature=self.model_client.config.factual_temperature,
                think=think,
                num_predict=850,
            )
            fallback_mid = normalized_messages[-1].message_id
            req_drafts = [
                _LLMRequirementDraft(
                    category=r.category,
                    title=r.title,
                    description=(
                        "Not specified in client message."
                        if r.status == "missing"
                        else f"{r.title.strip()} ({r.category})."
                    ),
                    status=r.status,
                    evidence=[
                        LLMQuoteDraft(
                            message_id=find_quote_message_id(q, normalized_messages)
                            or fallback_mid,
                            quote=q,
                        )
                        for q in r.quotes
                        if q and q.strip()
                    ],
                )
                for r in live_draft.requirements
            ]
            summary = live_draft.summary.strip() or (
                "Client shared an initial project request; key details require review."
            )
            requirements = _finalize_requirements(req_drafts, normalized_messages)
            clarity = _finalize_clarity([], normalized_messages, requirements=requirements)
            return RequirementExtractionResult(
                summary=summary,
                requirements=requirements,
                clarity=clarity,
            )
        else:
            draft = self.model_client.generate_structured(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=_LLMExtractionDraft,
                temperature=self.model_client.config.factual_temperature,
                think=think,
                num_predict=900,
            )

        summary = draft.summary.strip() or (
            "Client shared an initial project request; key details require review."
        )
        requirements = _finalize_requirements(draft.requirements, normalized_messages)
        clarity = _finalize_clarity(
            draft.dimensions, normalized_messages, requirements=requirements
        )

        return RequirementExtractionResult(
            summary=summary,
            requirements=requirements,
            clarity=clarity,
        )
