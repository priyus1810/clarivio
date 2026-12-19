"""Ultra-fast deterministic, strictly verbatim-grounded instant intake analyzer.

Produces an immediate (<20ms) grounded snapshot for Stage 1 (New Request) and
baseline Clarity/Gaps before Qwen 3.5 4B finishes deep multi-agent refinement.

Safety invariants:
- Never invents budgets, deadlines, deliverables, or client confirmations.
- Every confirmed item carries an exact substring quote verified against client text.
- Unmentioned dimensions are marked missing (score=0, evidence=[]).
"""

from __future__ import annotations

import re
from typing import Any

from ai_engine.agents._common import normalize_client_messages
from ai_engine.curated_designs import build_curated_design_suite
from ai_engine.schemas import (
    CLARITY_DIMENSIONS,
    ClarificationQuestion,
    ClarityDimension,
    ClientMessage,
    DeliverableItem,
    EvidenceQuote,
    ProjectClarityAnalysis,
    RequirementItem,
    VagueTermItem,
    find_quote_message_id,
)

_GREETING_PREFIX_RE = re.compile(
    r"^\s*(?:hi|hello|hey|dear\s+\w+|greetings|good\s+(?:morning|afternoon|evening))(?:\s+\w{1,20})?[,!.\s:-]+",
    re.IGNORECASE,
)

_INDUSTRY_TITLES: tuple[tuple[str, str], ...] = (
    (r"\b(?:cafe|bakery|cake|pastry|coffee|restaurant|bistro|food|dining)\b", "Cafe & Bakery Website"),
    (r"\b(?:dental|dentist|clinic|medical|healthcare|hospital|doctor|doctors|patient|patients|appointment|appointments)\b", "Healthcare Appointment Platform"),
    (r"\b(?:automobile|automotive|vehicle|car|auto|dealership)\b", "Vehicle Exploration Platform"),
    (r"\b(?:real\s*estate|property|properties|houses?|homes?|rental|renting|buying)\b", "Real Estate Listing Portal"),
    (r"\b(?:ecommerce|e-commerce|shop|store|clothing|boutique|catalog|checkout|apparel)\b", "E-Commerce Storefront"),
    (r"\b(?:portfolio|photography|photographer|architect|artist|personal\s+site|showcase)\b", "Portfolio Showcase Website"),
    (r"\b(?:agency|creative\s+studio|branding|marketing\s+studio)\b", "Creative Agency Website"),
    (r"\b(?:education|course|learning|lms|school|academy|bootcamp|tutor)\b", "Learning & Course Platform"),
    (r"\b(?:booking|appointment|reservation|salon|spa|fitness|gym)\b", "Service & Booking Website"),
    (r"\b(?:saas|software|platform|dashboard|app|analytics|cloud)\b", "SaaS Platform & Dashboard"),
    (r"\b(?:business|company|corporate|consulting|firm|advisory)\b", "Business Website"),
)

_BUDGET_RE = re.compile(
    r"(?:(?:budget(?:\s+is|\s+of|\s*:|\s+around|\s+up\s+to)?\s*)|(?:\$|₹|€|£|USD|INR|EUR|GBP)\s*)\d[\d,]*(?:\s*(?:k|K|USD|INR|EUR|GBP))?|\b\d[\d,]*\s*(?:dollars|euros|rupees|pounds)\b",
    re.IGNORECASE,
)

_BUDGET_VAGUE_RE = re.compile(
    r"\b(?:budget\s+is\s+(?:flexible|open|negotiable|tbd)|affordable|low[- ]cost|cheap|cost[- ]effective)\b",
    re.IGNORECASE,
)

_TIMELINE_RE = re.compile(
    r"(?:\b(?:target\s+launch|launch(?:ed)?|deadline|timeline|delivery|due|ready|complete(?:d)?)\s*(?:is|in|within|by|:)?\s*(?:\d+\s+(?:days?|weeks?|months?)|[A-Z][a-z]+\s+\d{1,4}))|\b(?:within|in)\s+\d+\s+(?:days?|weeks?|months?)\b",
    re.IGNORECASE,
)

_TIMELINE_VAGUE_RE = re.compile(
    r"\b(?:asap|as soon as possible|soon|quickly|right away|urgent(?:ly)?|flexible\s+timeline)\b",
    re.IGNORECASE,
)

_CONSTRAINTS_RE = re.compile(
    r"\b(?:wordpress|shopify|react|next\.?js|webflow|wix|squarespace|stripe|razorpay|paypal|hipaa|gdpr|ssl|encryption|oauth|2fa|authentication|seo|accessibility|wcag|mobile[- ]first|responsive|pos\s+integration|existing\s+system|hosting|cms|avoid\s+[^,.!?\n]{3,40}|no\s+(?:bright\s+)?(?:neon|popups|flash|ads))\b",
    re.IGNORECASE,
)

_DESIGN_REF_RE = re.compile(
    r"(?:\b(?:inspired\s+by|similar\s+to|reference\s+(?:site|website|design)s?|style\s+like|look\s+like)\s+[A-Za-z0-9.\- ]{2,40})|(?:#[0-9a-fA-F]{6}\b)",
    re.IGNORECASE,
)

_CONTENT_RE = re.compile(
    r"(?:\b(?:we|i|client|you|team)\s+(?:will|can|should|already\s+have)?\s*(?:provide|supply|prepare|write|handle|have|share)\b.{0,45}\b(?:copy|text|content|images|photos|photography|logo|branding|videos|assets)\b)|(?:\b(?:brand\s+guidelines|logo\s+and\s+copy|all\s+content\s+ready|copywriting\s+needed)\b)",
    re.IGNORECASE,
)

_RESPONSIBILITIES_RE = re.compile(
    r"(?:\b(?:you|freelancer|developer|agency|we|client)\s+(?:will|can|should)?\s*(?:handle|manage|set\s*up|deploy|maintain|own|approve|host)\b.{0,45}\b(?:hosting|deployment|maintenance|testing|approvals|updates|domain|support|launch)\b)|(?:\b(?:ongoing\s+maintenance|deployment\s+and\s+hosting|client\s+approval|domain\s+setup|manage\s+hosting)\b)",
    re.IGNORECASE,
)

_FEATURE_UNIT_RE = re.compile(
    r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:pages?|sections?|screens?)\b|\b(?:contact\s+form|booking\s+form|order\s+form|callback\s+request\s+form|appointment\s+booking|book\s+appointments?|find\s+doctors?|search\s+doctors?|manage\s+(?:their\s+)?schedules?|schedule\s+management|online\s+(?:ordering|booking|menu|store|shop)|shopping\s+cart|checkout|product\s+listings?|browse\s+categories|search\s+and\s+filtering(?:\s+options)?|user\s+accounts?|personal\s+account\s+dashboards?|role[- ]based\s+access|patient\s+portal|doctor\s+profiles?|doctor\s+bio\s+cards?|insurance\s+faq\s+page|faq\s+page|case\s+studies|pricing\s+tiers|gallery|photo\s+gallery|portfolio\s+grid|blog|admin\s+(?:dashboard|panel)|user\s+login|payment\s+integration|track\s+workouts?|set\s+goals|monitor\s+(?:their\s+)?progress|crm\s+sync|inventory\s+alerts?|email\s+notifications?|webhooks?|api\s+integration|pricing\s+table|testimonials?|newsletter|google\s+maps?\s+(?:contact\s+section|pickup\s+directions|integration)?)\b",
    re.IGNORECASE,
)

_VAGUE_LEXICON: dict[str, tuple[str, str]] = {
    "modern": (
        "Subjective visual style; freelancers and clients interpret layout, color, and typography differently.",
        "What visual style do you prefer, and can you share 2-3 reference websites?",
    ),
    "professional": (
        "Broad tone adjective ranging from formal corporate to warm boutique or minimalist studio.",
        "What design characteristics or brand tone define 'professional' for your business?",
    ),
    "attractive": (
        "Visual appeal is subjective without agreed layout references, color tones, or typography preferences.",
        "What visual references, color palettes, or aesthetic directions feel attractive to your audience?",
    ),
    "clean": (
        "Visual minimalism and whitespace density vary widely across industries.",
        "Confirm whether 'clean' means minimal whitespace, structured cards, or compact typography.",
    ),
    "nice": (
        "Too subjective to guide layout, color contrast, or visual hierarchy decisions.",
        "Specify concrete reference sites and preferred mood (editorial, bold, calm, corporate).",
    ),
    "good": (
        "Broad quality adjective without measurable UX, accessibility, or visual targets.",
        "Clarify priority visitor goals and benchmark websites you admire.",
    ),
    "simple": (
        "Unclear whether 'simple' means fewer pages, fewer interactive features, or a minimalist layout.",
        "List exact pages and interactions required for version 1.",
    ),
    "fast": (
        "Could refer to an urgent delivery deadline or technical page-load performance targets.",
        "Clarify whether 'fast' refers to target launch speed or site performance goals.",
    ),
    "soon": (
        "No concrete target launch date or milestone schedule is defined.",
        "Provide a specific launch date or number of weeks.",
    ),
    "asap": (
        "Urgency is unquantified and affects scope prioritization, sprint plan, and budget.",
        "Share your earliest realistic launch date and feedback availability.",
    ),
    "flexible": (
        "Leaves scope, budget ceiling, or delivery boundaries undefined.",
        "Confirm an upper limit or preferred target range.",
    ),
    "affordable": (
        "Budget expectations vary dramatically without a numerical range.",
        "Share an approximate budget range so scope can be tailored accurately.",
    ),
    "tiny budget": (
        "Subjective cost limit with no concrete numerical range specified.",
        "Confirm the exact dollar budget ceiling available for MVP launch.",
    ),
    "small budget": (
        "Subjective cost phrase with no specific numerical ceiling defined.",
        "Clarify your target budget range to align scope realistically.",
    ),
    "user-friendly": (
        "Broad usability expectation without defining primary user journeys or accessibility goals.",
        "Describe the key actions first-time visitors must complete easily.",
    ),
    "user friendly": (
        "Broad usability expectation without defining primary user journeys or accessibility goals.",
        "Describe the key actions first-time visitors must complete easily.",
    ),
    "unique": (
        "Unclear which visual or interactive elements must feel custom vs standard patterns.",
        "Specify what differentiates your site or brand from competitor examples.",
    ),
    "creative": (
        "Creative direction can range from playful illustration to minimalist editorial layouts.",
        "Share 2-3 inspirational websites showing the creative level you want.",
    ),
    "sleek": (
        "Subjective polish expectation across animations, dark/light surfaces, and spacing.",
        "Indicate whether you prefer dark contrast, subtle motion, or crisp editorial minimalism.",
    ),
    "interactive": (
        "Could mean hover transitions, custom calculators, filters, or full animations.",
        "List specific interactive widgets or transitions visitors should use.",
    ),
    "intuitive": (
        "Subjective usability descriptor lacking concrete navigation or workflow targets.",
        "Outline the main menu sections and key conversion actions.",
    ),
    "seamless": (
        "Does not specify which integrations, checkout flows, or transitions must connect.",
        "Clarify which external tools or multi-step flows need integration.",
    ),
    "scalable": (
        "Architecture scope is unspecified (traffic volume, future features, or CMS growth).",
        "Describe planned phase-2 features or expected growth requirements.",
    ),
    "high-end": (
        "Premium visual positioning varies across luxury editorial vs bold dark technology.",
        "Provide luxury or industry benchmark references matching your brand tier.",
    ),
    "possibilities": (
        "Feature scope remains open-ended and undecided.",
        "Prioritize the 3-5 core features required for initial launch.",
    ),
}

_FEATURE_CLAUSE_RE = re.compile(
    r"(?:\b(?:need|want|include|with|featuring|support|build|create)\b\s+)([^.!?\n]{4,120})",
    re.IGNORECASE,
)


def derive_instant_project_title(text: str) -> str:
    """Derive a clean, non-greeting title purely from exact project terms."""
    lowered = text.lower()
    for pattern, label in _INDUSTRY_TITLES:
        if re.search(pattern, lowered):
            return label
    return "Project Overview"


def _snippet_around(text: str, start: int, end: int, radius: int = 32) -> str:
    """Extract a readable verbatim substring around a match span."""
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    while left > 0 and not text[left - 1].isspace():
        left -= 1
    while right < len(text) and not text[right].isspace():
        right += 1
    return text[left:right].strip(" ,;:-")


def _extract_feature_phrases(text: str) -> list[str]:
    """Extract concise requested feature phrases directly from client wording."""
    candidates: list[str] = []
    for match in _FEATURE_CLAUSE_RE.finditer(text):
        segment = match.group(1).strip(" ,.")
        # Split list items cleanly without distorting substrings
        parts = re.split(
            r"\s*,\s*(?:and\s+)?|\s+\b(?:and|with|including|featuring)\b\s+",
            segment,
        )
        for part in parts:
            cleaned = re.sub(r"^(?:a|an|the)\s+", "", part.strip(), flags=re.IGNORECASE)
            words = cleaned.split()
            if 2 <= len(words) <= 7 and not any(
                skip in cleaned.lower()
                for skip in ("haven't finalized", "not sure", "let me know", "interested")
            ):
                if find_quote_message_id(part.strip(), [ClientMessage(message_id="msg_1", text=text)]):
                    candidates.append(part.strip(" ,."))
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for phrase in candidates:
        key = " ".join(phrase.lower().split())
        if key not in seen and len(unique) < 5:
            seen.add(key)
            unique.append(phrase)
    return unique


def _concise_summary(text: str, title: str) -> str:
    stripped = _GREETING_PREFIX_RE.sub("", " ".join(text.split())).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", stripped) if s.strip()]
    first = sentences[0] if sentences else stripped
    if len(first) > 190:
        first = first[:187].rsplit(" ", 1)[0] + "..."
    return f"{title}: {first}" if first and not first.lower().startswith(title.lower()) else (first or title)


def _sentence_around(text: str, start: int, end: int) -> str:
    """Extract the full sentence (or crisp clause) containing the match as a verbatim quote."""
    left = 0
    for idx in range(start - 1, -1, -1):
        if text[idx] in ".!?\n":
            left = idx + 1
            break
    right = len(text)
    for idx in range(end, len(text)):
        if text[idx] in ".!?\n":
            right = idx + 1
            break
    sentence = text[left:right].strip(" \t\r\n")
    if len(sentence) > 220:
        return _snippet_around(text, start, end, radius=55)
    return sentence


def _detect_vague_terms(client_messages: list[ClientMessage]) -> list[VagueTermItem]:
    """Detect subjective/vague words actually present in client text with full sentence quotes."""
    vague_words: list[VagueTermItem] = []
    for msg in client_messages:
        for term, (why_vague, clarification) in _VAGUE_LEXICON.items():
            if any(v.term.lower() == term for v in vague_words):
                continue
            m = re.search(rf"\b{re.escape(term)}\b", msg.text, re.IGNORECASE)
            if not m:
                continue
            sentence = _sentence_around(msg.text, m.start(), m.end())
            matched_id = find_quote_message_id(sentence, client_messages)
            if not matched_id:
                sentence = m.group(0)
                matched_id = msg.message_id
            ev = EvidenceQuote(message_id=matched_id, quote=sentence)
            vague_words.append(
                VagueTermItem(
                    term=m.group(0),
                    source_quote=ev,
                    why_vague=why_vague,
                    clarification_needed=clarification,
                )
            )
    return vague_words


def _detect_topic_label(combined_text: str) -> str:
    lower = combined_text.lower()
    for pattern, title in _INDUSTRY_TITLES:
        if re.search(pattern, lower, re.IGNORECASE):
            return title.lower()
    return "project"


def build_fast_questions_and_deliverables(
    *,
    client_messages: list[ClientMessage],
    requirements: list[RequirementItem],
    vague_words: list[VagueTermItem],
    previous_deliverables: list[DeliverableItem] | None = None,
) -> tuple[list[ClarificationQuestion], list[DeliverableItem]]:
    """Build grounded clarification questions and client-requirement checklist immediately after extraction."""
    combined_text = " ".join(m.text for m in client_messages)
    topic_label = _detect_topic_label(combined_text)
    confirmed_features = [
        r for r in requirements if r.status == "confirmed" and r.category in {"features", "pages", "integrations"}
    ]
    missing_categories = {r.category.lower() for r in requirements if r.status == "missing"}
    has_budget = bool(_BUDGET_RE.search(combined_text)) or ("budget" not in missing_categories and any(r.category == "budget" and r.status == "confirmed" for r in requirements))
    has_timeline = bool(_TIMELINE_RE.search(combined_text)) or ("timeline" not in missing_categories and any(r.category == "timeline" and r.status == "confirmed" for r in requirements))
    has_constraints = bool(_CONSTRAINTS_RE.search(combined_text)) or ("constraints" not in missing_categories and any(r.category == "constraints" and r.status == "confirmed" for r in requirements))
    has_content = bool(_CONTENT_RE.search(combined_text)) or ("content" not in missing_categories and any(r.category == "content" and r.status == "confirmed" for r in requirements))
    has_responsibilities = bool(_RESPONSIBILITIES_RE.search(combined_text)) or ("responsibilities" not in missing_categories and any(r.category == "responsibilities" and r.status == "confirmed" for r in requirements))

    questions: list[ClarificationQuestion] = []
    if confirmed_features:
        top_feature = confirmed_features[0].title.strip()
        second_feature = confirmed_features[1].title.strip() if len(confirmed_features) > 1 else ""
        feature_phrase = f"{top_feature} and {second_feature}" if second_feature else top_feature
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="features",
                question=f"For the {topic_label}, what exact user steps or fields are needed inside {feature_phrase}?",
                why_it_matters=f"Confirms exact functional behaviour for {top_feature.lower()}.",
                priority="high",
            )
        )
    else:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="features",
                question=f"Which specific pages and core workflows must be included in the initial {topic_label} launch?",
                why_it_matters="Defines concrete scope and functional requirements.",
                priority="high",
            )
        )

    lower_text = combined_text.lower()
    if re.search(r"\b(payment|checkout|pay|stripe|razorpay|upi|billing)\b", lower_text):
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="integrations",
                question="Which payment providers (e.g., Razorpay, Stripe, UPI, cards) and refund workflows must be supported?",
                why_it_matters="Confirms checkout gateways, compliance, and transaction fees.",
                priority="high",
            )
        )
    if re.search(r"\b(admin|dashboard|manage\s+orders|products|inventory|roles?)\b", lower_text) and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="features",
                question="How many staff roles will use the admin panel, and what bulk upload or reporting exports do you need?",
                why_it_matters="Defines admin permissions and operational workflow scope.",
                priority="medium",
            )
        )
    if re.search(r"\b(book|booking|appointment|reservation|schedule|slot)\b", lower_text) and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="features",
                question="Should appointment bookings sync with Google Calendar or trigger automated SMS/email reminders?",
                why_it_matters="Clarifies scheduling sync and notification integrations.",
                priority="medium",
            )
        )
    if not has_budget and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="budget",
                question=f"What target budget range have you allocated for this {topic_label}?",
                why_it_matters="Aligns feature depth cleanly with approved investment.",
                priority="high",
            )
        )
    if not has_timeline and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="timeline",
                question=f"What is your target launch date or milestone schedule for the {topic_label}?",
                why_it_matters="Sets client review checkpoints and launch pacing.",
                priority="high",
            )
        )
    if vague_words and len(questions) < 5:
        vague_sample = ", ".join(f"'{v.term}'" for v in vague_words[:2])
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="design",
                question=f"You described {vague_sample} — can you share 2 reference websites or brand preferences to match?",
                why_it_matters="Replaces subjective style terms with concrete visual standards.",
                priority="medium",
            )
        )
    if not has_content and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="content",
                question="Will you supply the logo, product photos, and written copy, or should content preparation be scoped?",
                why_it_matters="Clarifies brand asset readiness and copy ownership.",
                priority="medium",
            )
        )
    if not has_constraints and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="constraints",
                question=f"Do you have preferred platforms, hosting accounts, or third-party integrations for this {topic_label}?",
                why_it_matters="Prevents platform compatibility mismatches later.",
                priority="medium",
            )
        )
    if not has_responsibilities and len(questions) < 5:
        questions.append(
            ClarificationQuestion(
                id=f"q_{len(questions) + 1}",
                target_area="responsibilities",
                question="Who will manage domain DNS updates, hosting billing, and final content sign-off before launch?",
                why_it_matters="Separates launch ownership from post-launch support.",
                priority="low",
            )
        )
    if not questions:
        questions.extend(
            [
                ClarificationQuestion(
                    id="q_1",
                    target_area="design",
                    question=f"Do you have brand colour codes, typography guidelines, or 1-2 reference sites for this {topic_label}?",
                    why_it_matters="Locks visual design standards before layout sign-off.",
                    priority="medium",
                ),
                ClarificationQuestion(
                    id="q_2",
                    target_area="launch",
                    question="Who will provide staging feedback and domain sign-off before final launch?",
                    why_it_matters="Avoids approval bottlenecks at launch.",
                    priority="low",
                ),
            ]
        )

    prev_by_title = {
        " ".join(d.title.split()).lower(): d for d in (previous_deliverables or [])
    }
    deliverables: list[DeliverableItem] = []
    seen_titles: set[str] = set()

    def _add_deliv(
        title: str,
        description: str,
        category: str,
        *,
        req_evidence: list[EvidenceQuote] | None = None,
    ) -> None:
        key = " ".join(title.split()).lower()
        if not title or key in seen_titles:
            return
        seen_titles.add(key)
        prev = prev_by_title.get(key)
        has_ev = bool(req_evidence)
        is_confirmed = bool(prev.client_confirmed) if prev else has_ev
        evidence = list(prev.client_evidence) if (prev and prev.client_evidence) else list(req_evidence or [])
        deliverables.append(
            DeliverableItem(
                id=prev.id if prev else f"deliv_{len(deliverables) + 1}",
                title=title,
                description=description,
                category=category,
                client_confirmed=is_confirmed,
                freelancer_completed=bool(prev.freelancer_completed) if prev else False,
                origin="client_confirmed" if is_confirmed else "ai_suggested",
                client_evidence=evidence,
            )
        )

    for req in [r for r in requirements if r.status == "confirmed" and r.evidence and r.category in {"features", "pages", "integrations", "design", "content"}][:5]:
        _add_deliv(
            req.title,
            f"Verify client requirement & acceptance details: {req.description.rstrip('.')}.",
            req.category,
            req_evidence=req.evidence,
        )

    if not has_content:
        _add_deliv(
            "Confirm Client Copy, Logo & Media Assets",
            "Verify whether client-supplied branding, images, and text copy are ready for use.",
            "content",
        )
    if not has_budget:
        _add_deliv(
            "Confirm Budget Range & Payment Schedule",
            "Verify client approval on total budget limits and milestone billing structure.",
            "budget",
        )
    if not has_timeline:
        _add_deliv(
            "Confirm Target Launch Date & Review Windows",
            "Verify client deadline expectations and feedback turnaround times.",
            "timeline",
        )
    if vague_words:
        vague_term = vague_words[0].term
        _add_deliv(
            "Confirm Visual Style & Design References",
            f"Verify concrete reference links with client to clarify '{vague_term}'.",
            "design",
        )
    _add_deliv(
        "Confirm Mobile & Accessibility Acceptance Criteria",
        "Verify client requirements for mobile/desktop responsiveness and final sign-off.",
        "launch",
    )

    for prev in previous_deliverables or []:
        key = " ".join(prev.title.split()).lower()
        if key not in seen_titles and prev.freelancer_completed:
            seen_titles.add(key)
            deliverables.append(prev.model_copy(deep=True))

    return questions[:5], deliverables


def build_instant_intake_snapshot(
    *,
    project_id: str,
    full_history: list[ClientMessage],
    model_used: str = "qwen3.5:4b",
    analysis_version: int = 1,
) -> dict[str, Any]:
    """Build a strictly grounded <25ms initial analysis snapshot before Qwen finishes."""
    messages = normalize_client_messages(full_history, context_label="instant intake")
    client_messages = [m for m in messages if m.sender == "client"]
    combined_text = " ".join(m.text for m in client_messages)
    latest_msg = client_messages[-1]

    clean_title = derive_instant_project_title(combined_text)
    summary = _concise_summary(latest_msg.text, clean_title)

    requirements: list[RequirementItem] = []
    req_idx = 1
    seen_req_titles: set[str] = set()

    # 1. Explicit features & named website sections/units backed verbatim
    feature_phrases = _extract_feature_phrases(combined_text)
    for unit_match in _FEATURE_UNIT_RE.finditer(combined_text):
        phrase = unit_match.group(0).strip()
        if not any(phrase.lower() in existing.lower() or existing.lower() in phrase.lower() for existing in feature_phrases):
            feature_phrases.append(phrase)

    confirmed_feature_quotes: list[EvidenceQuote] = []
    for phrase in feature_phrases:
        # Never classify purely vague cosmetic adjectives or budget/timeline clauses as features
        stripped_words = [
            w for w in re.findall(r"[a-zA-Z0-9-]+", phrase.lower())
            if w not in _VAGUE_LEXICON and w not in {"website", "site", "page", "a", "an", "the", "and", "for", "my", "our", "business"}
        ]
        if not stripped_words and not _FEATURE_UNIT_RE.search(phrase):
            continue
        if _BUDGET_RE.search(phrase) or _TIMELINE_RE.search(phrase):
            continue
        msg_id = find_quote_message_id(phrase, client_messages)
        if not msg_id:
            continue
        title_clean = re.sub(r"^(?:a|an|the|your|our)\s+", "", phrase, flags=re.IGNORECASE).strip()
        title_words = " ".join(w.capitalize() for w in title_clean.split()[:5]) or "Core Feature"
        if title_words.lower() in seen_req_titles:
            continue
        seen_req_titles.add(title_words.lower())
        ev = EvidenceQuote(message_id=msg_id, quote=phrase)
        confirmed_feature_quotes.append(ev)
        requirements.append(
            RequirementItem(
                id=f"req_{req_idx}",
                category="features",
                title=title_words,
                description=f"Requested in client message: {phrase}",
                status="confirmed",
                evidence=[ev],
            )
        )
        req_idx += 1

    design_ref_match = _DESIGN_REF_RE.search(combined_text)
    if design_ref_match:
        ref_q = design_ref_match.group(0).strip()
        ref_mid = find_quote_message_id(ref_q, client_messages)
        if ref_mid:
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="design",
                    title="Explicit Design Reference",
                    description=f"Design inspiration cited: {ref_q}.",
                    status="confirmed",
                    evidence=[EvidenceQuote(message_id=ref_mid, quote=ref_q)],
                )
            )
            req_idx += 1

    # 2. Explicit budget / timeline / constraints / content / responsibilities if actually stated
    budget_match = _BUDGET_RE.search(combined_text)
    budget_vague_match = None if budget_match else _BUDGET_VAGUE_RE.search(combined_text)
    budget_quote: list[EvidenceQuote] = []
    if budget_match:
        q = _sentence_around(combined_text, budget_match.start(), budget_match.end())
        mid = find_quote_message_id(q, client_messages) or find_quote_message_id(budget_match.group(0).strip(), client_messages)
        q_text = q if find_quote_message_id(q, client_messages) else budget_match.group(0).strip()
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q_text)
            budget_quote.append(ev)
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="budget",
                    title="Project Budget",
                    description=f"Budget stated: {budget_match.group(0).strip()}.",
                    status="confirmed",
                    evidence=[ev],
                )
            )
            req_idx += 1
    elif budget_vague_match:
        q = _sentence_around(combined_text, budget_vague_match.start(), budget_vague_match.end())
        mid = find_quote_message_id(q, client_messages)
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q)
            budget_quote.append(ev)
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="budget",
                    title="Project Budget Range",
                    description="Budget flexibility mentioned without a concrete numeric figure.",
                    status="unclear",
                    evidence=[ev],
                )
            )
            req_idx += 1

    timeline_match = _TIMELINE_RE.search(combined_text)
    timeline_vague_match = None if timeline_match else _TIMELINE_VAGUE_RE.search(combined_text)
    timeline_quote: list[EvidenceQuote] = []
    if timeline_match:
        q = timeline_match.group(0).strip()
        mid = find_quote_message_id(q, client_messages)
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q)
            timeline_quote.append(ev)
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="timeline",
                    title="Target Timeline",
                    description=f"Timeline specified: {q}.",
                    status="confirmed",
                    evidence=[ev],
                )
            )
            req_idx += 1
    elif timeline_vague_match:
        q = _sentence_around(combined_text, timeline_vague_match.start(), timeline_vague_match.end())
        mid = find_quote_message_id(q, client_messages)
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q)
            timeline_quote.append(ev)
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="timeline",
                    title="Target Timeline",
                    description="Urgency stated without an exact launch date.",
                    status="unclear",
                    evidence=[ev],
                )
            )
            req_idx += 1

    constraints_matches = list(_CONSTRAINTS_RE.finditer(combined_text))
    constraints_quote: list[EvidenceQuote] = []
    if constraints_matches:
        first_m = constraints_matches[0]
        q = _snippet_around(combined_text, first_m.start(), first_m.end(), radius=22)
        mid = find_quote_message_id(q, client_messages) or find_quote_message_id(first_m.group(0), client_messages)
        q_text = q if find_quote_message_id(q, client_messages) else first_m.group(0)
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q_text)
            constraints_quote.append(ev)
            found_terms = ", ".join(dict.fromkeys(m.group(0) for m in constraints_matches[:3]))
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="constraints",
                    title="Technical & Platform Constraints",
                    description=f"Technical requirements noted: {found_terms}.",
                    status="confirmed",
                    evidence=[ev],
                )
            )
            req_idx += 1

    content_match = _CONTENT_RE.search(combined_text)
    content_quote: list[EvidenceQuote] = []
    if content_match:
        q = _sentence_around(combined_text, content_match.start(), content_match.end())
        mid = find_quote_message_id(q, client_messages)
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q)
            content_quote.append(ev)
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="content",
                    title="Content & Brand Assets",
                    description="Client clarified copy, logo, or visual asset provision.",
                    status="confirmed",
                    evidence=[ev],
                )
            )
            req_idx += 1

    resp_match = _RESPONSIBILITIES_RE.search(combined_text)
    resp_quote: list[EvidenceQuote] = []
    if resp_match:
        q = _sentence_around(combined_text, resp_match.start(), resp_match.end())
        mid = find_quote_message_id(q, client_messages)
        if mid:
            ev = EvidenceQuote(message_id=mid, quote=q)
            resp_quote.append(ev)
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category="responsibilities",
                    title="Deployment & Maintenance Roles",
                    description="Client defined hosting, launch, or maintenance responsibilities.",
                    status="confirmed",
                    evidence=[ev],
                )
            )
            req_idx += 1

    # 3. Grounded vague terms (independent Vague Word Usage items with containing sentences)
    vague_words = _detect_vague_terms(client_messages)
    if vague_words and not confirmed_feature_quotes:
        first_ev = vague_words[0].source_quote
        requirements.append(
            RequirementItem(
                id=f"req_{req_idx}",
                category="design",
                title="Visual Direction & Aesthetics",
                description="Subjective visual style requested; concrete design preferences remain unclear.",
                status="unclear",
                evidence=[first_ev],
            )
        )
        req_idx += 1

    # Fallback unclear entry if client shared a short or broad request with zero explicit features yet
    if not any(r.status == "confirmed" for r in requirements) and not any(
        r.status == "unclear" for r in requirements
    ):
        excerpt = latest_msg.text.strip()[:120]
        requirements.append(
            RequirementItem(
                id=f"req_{req_idx}",
                category="features",
                title="Website Purpose & Scope",
                description="Initial website request received; target pages and features need clarification.",
                status="unclear",
                evidence=[EvidenceQuote(message_id=latest_msg.message_id, quote=excerpt)],
            )
        )
        req_idx += 1

    # 4. Explicitly missing core project areas (never assign evidence)
    missing_specs = [
        ("budget", "Project Budget", "No budget range or payment terms stated.", bool(budget_quote)),
        ("timeline", "Target Timeline", "No launch date or schedule specified.", bool(timeline_quote)),
        ("constraints", "Technical Constraints", "Hosting, tech stack, or integration limits not specified.", bool(constraints_quote)),
        ("content", "Content & Brand Assets", "Copy, logo, images, and branding ownership not clarified.", bool(content_quote)),
        ("responsibilities", "Client & Freelancer Roles", "Maintenance, approvals, and domain ownership unclear.", bool(resp_quote)),
    ]
    for category, title, desc, is_present in missing_specs:
        if not is_present:
            requirements.append(
                RequirementItem(
                    id=f"req_{req_idx}",
                    category=category,
                    title=title,
                    description=desc,
                    status="missing",
                    evidence=[],
                )
            )
            req_idx += 1

    # 5. Dynamic, strictly evidence-calibrated 6-area Clarity calculation
    if len(confirmed_feature_quotes) >= 3:
        features_score = 90
    elif len(confirmed_feature_quotes) == 2:
        features_score = 75
    elif len(confirmed_feature_quotes) == 1:
        features_score = 55
    else:
        features_score = 15 if (vague_words or len(combined_text.strip()) >= 10) else 0

    feature_ev = (
        confirmed_feature_quotes[:2]
        if confirmed_feature_quotes
        else ([requirements[0].evidence[0]] if requirements and requirements[0].evidence else [])
    )
    distinct_constraints = len(dict.fromkeys(m.group(0).lower() for m in constraints_matches))
    constraints_score = 80 if distinct_constraints >= 2 else (50 if constraints_quote else 0)
    budget_score = 85 if budget_match else (35 if budget_vague_match else 0)
    timeline_score = 85 if timeline_match else (35 if timeline_vague_match else 0)
    content_score = 75 if content_quote else 0
    resp_score = 75 if resp_quote else 0

    dim_configs: list[tuple[str, int, list[str], list[str], list[EvidenceQuote]]] = [
        (
            "features",
            features_score,
            [r.title for r in requirements if r.category == "features" and r.status == "confirmed"][:3],
            ["Full page list and interaction details"] if not confirmed_feature_quotes else (["Confirm edge cases and interactive details"] if features_score < 85 else []),
            feature_ev,
        ),
        (
            "constraints",
            constraints_score,
            [constraints_quote[0].quote] if constraints_quote else [],
            ["Confirm hosting platform and integration constraints"] if constraints_score == 50 else ([] if constraints_score >= 70 else ["No hosting, stack, or technical limits mentioned"]),
            constraints_quote,
        ),
        (
            "budget",
            budget_score,
            [budget_quote[0].quote] if budget_match and budget_quote else [],
            ["Exact numeric budget ceiling missing"] if budget_vague_match else ([] if budget_match else ["No budget ceiling provided"]),
            budget_quote,
        ),
        (
            "timeline",
            timeline_score,
            [timeline_quote[0].quote] if timeline_match and timeline_quote else [],
            ["Exact calendar launch date or week target missing"] if timeline_vague_match else ([] if timeline_match else ["No target launch date provided"]),
            timeline_quote,
        ),
        (
            "content",
            content_score,
            [content_quote[0].quote] if content_quote else [],
            [] if content_quote else ["Brand copy and media asset ownership not mentioned"],
            content_quote,
        ),
        (
            "responsibilities",
            resp_score,
            [resp_quote[0].quote] if resp_quote else [],
            [] if resp_score else ["Approval, deployment, and maintenance roles not mentioned"],
            resp_quote,
        ),
    ]
    dimensions: list[ClarityDimension] = []
    for name, score, facts, gaps, ev in dim_configs:
        if not ev:
            score = 0
            facts = []
        level = "clear" if score >= 70 else ("partial" if score >= 30 else "missing")
        dimensions.append(
            ClarityDimension(
                dimension=name,  # type: ignore[arg-type]
                score=score,
                level=level,  # type: ignore[arg-type]
                confirmed_facts=facts,
                gaps=gaps,
                evidence=ev,
            )
        )
    overall_score = round(sum(d.score for d in dimensions) / len(CLARITY_DIMENSIONS))
    overall_level = (
        "clear" if overall_score >= 70 else ("partial" if overall_score >= 30 else "missing")
    )
    clarity = ProjectClarityAnalysis(
        overall_score=overall_score,
        overall_level=overall_level,
        dimensions=dimensions,
    )

    # 6 & 7. Independent grounded clarification questions and deliverables checklist
    questions, deliverables = build_fast_questions_and_deliverables(
        client_messages=client_messages,
        requirements=requirements,
        vague_words=vague_words,
    )

    # 8. Fast-first category-matched curated website design templates (explicitly marked curated)
    curated_design = build_curated_design_suite(
        combined_text,
        project_id=project_id,
        report_version=analysis_version,
    )

    return {
        "project_id": project_id,
        "project_title": clean_title,
        "is_instant_partial": True,
        "analysis_version": analysis_version,
        "model_used": model_used,
        "message_history": [m.model_dump(mode="json") for m in full_history],
        "summary": summary,
        "requirements": [r.model_dump(mode="json") for r in requirements],
        "clarity": clarity.model_dump(mode="json"),
        "vague_words": [v.model_dump(mode="json") for v in vague_words],
        "contradictions": [],
        "deliverables": [d.model_dump(mode="json") for d in deliverables],
        "clarification_questions": [q.model_dump(mode="json") for q in questions],
        "freelancer_suggestions": [],
        "design": curated_design.model_dump(mode="json"),
        "project_brief": None,
        "comparison": None,
    }
