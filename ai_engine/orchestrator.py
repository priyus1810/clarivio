"""Agent orchestrator coordinating all CLARIVIO AI capabilities and image previews.

Coordinates:
1. Conversation memory merging across messages.
2. Requirement extraction & 6-area clarity analysis (Pages 1 & 2).
3. Vague word & contradiction auditing (Page 2).
4. Clarification questions & project-specific freelancer advice (Page 4).
5. Deliverables checklist preserving manual completion flags (Page 4).
6. Design intelligence, 5+ initial concepts, Show More (+5), and separate
   image generation with failure isolation (Page 3).
7. Consolidated Project Brief synthesis (Page 5).
8. Scope-change detection & versioned report archive (Page 6).
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import threading
import time
from typing import Any

from ai_engine.agents.advisor_agent import AdvisorAgent, AdvisorResult
from ai_engine.agents.ambiguity_detector import (
    AmbiguityDetectionResult,
    AmbiguityDetector,
)
from ai_engine.agents.brief_agent import BriefAgent
from ai_engine.agents.deliverables_agent import DeliverablesAgent
from ai_engine.agents.design_agent import (
    DesignAgent,
    apply_concept_action_to_suite,
    build_concept_preview,
    export_design_concept,
)
from ai_engine.agents.instant_intake import (
    _detect_vague_terms,
    build_fast_questions_and_deliverables,
    build_instant_intake_snapshot,
)
from ai_engine.agents.requirement_extractor import (
    RequirementExtractionResult,
    RequirementExtractor,
)
from ai_engine.agents.scope_tracker import ScopeTracker, merge_conversation_history
from ai_engine.curated_designs import (
    attach_curated_templates,
    build_curated_design_suite,
    parse_template_key,
    render_concept_svg,
    render_template_svg,
)
from ai_engine.image_generator import ImageGeneratorService
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient, use_ai_preferences
from ai_engine.schemas import (
    AnalyzeProjectRequest,
    ClientMessage,
    DeliverableItem,
    DeliverableStatusUpdateRequest,
    DesignConcept,
    DesignConceptActionRequest,
    DesignConceptActionResponse,
    DesignConceptExportResponse,
    DesignConceptPreviewResponse,
    DesignSuite,
    ProjectAnalysisOutput,
    ProjectBriefReport,
    ProjectHistoryResponse,
    ReanalyzeProjectRequest,
    RefreshSectionRequest,
    ShowMoreDesignsRequest,
    ShowMoreDesignsResponse,
)


_SECTION_TIMESTAMP_KEYS: tuple[str, ...] = (
    "summary",
    "classification",
    "evidence",
    "vague_terms",
    "clarity",
    "questions",
    "checklist",
    "visual_resources",
    "project_brief",
)


def _all_section_timestamps(iso_ts: str | None = None) -> dict[str, str]:
    """Return an ISO-8601 timestamp map covering all independently refreshable sections."""
    ts = iso_ts or datetime.now(timezone.utc).isoformat()
    return {key: ts for key in _SECTION_TIMESTAMP_KEYS}


def _emit_progress(
    on_progress: Callable[[dict[str, Any]], None] | None,
    *,
    stage: str,
    message: str,
    ready_stages: list[str],
    pending_pages: list[str],
    partial_analysis: dict[str, Any] | None = None,
    design_suite: dict[str, Any] | None = None,
    image_progress: dict[str, int] | None = None,
) -> None:
    """Emit a structured progressive stage update when a progress callback is provided."""
    if on_progress is None:
        return
    payload: dict[str, Any] = {
        "stage": stage,
        "message": message,
        "ready_stages": list(ready_stages),
        "pending_pages": list(pending_pages),
    }
    if image_progress is not None:
        payload["image_progress"] = dict(image_progress)
    if partial_analysis is not None:
        payload["partial_analysis"] = partial_analysis
    if design_suite is not None:
        payload["design_suite"] = design_suite
    on_progress(payload)


def _build_partial_analysis_snapshot(
    *,
    project_id: str,
    analysis_version: int,
    model_used: str,
    full_history: list[ClientMessage],
    summary: str,
    requirements: list[Any],
    clarity: Any,
    vague_words: list[Any] | None = None,
    contradictions: list[Any] | None = None,
    deliverables: list[DeliverableItem] | None = None,
    clarification_questions: list[Any] | None = None,
    freelancer_suggestions: list[Any] | None = None,
    design: DesignSuite | None = None,
    project_brief: ProjectBriefReport | None = None,
    comparison: Any = None,
    section_timestamps: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Assemble a JSON-serializable progressive snapshot before all stages complete."""
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "project_id": project_id,
        "analysis_version": analysis_version,
        "analyzed_at": now_iso,
        "model_used": model_used,
        "message_history": [m.model_dump(mode="json") for m in full_history],
        "summary": summary,
        "requirements": [r.model_dump(mode="json") for r in requirements],
        "clarity": clarity.model_dump(mode="json"),
        "vague_words": [v.model_dump(mode="json") for v in (vague_words or [])],
        "contradictions": [c.model_dump(mode="json") for c in (contradictions or [])],
        "deliverables": [d.model_dump(mode="json") for d in (deliverables or [])],
        "clarification_questions": [
            q.model_dump(mode="json") for q in (clarification_questions or [])
        ],
        "freelancer_suggestions": [
            s.model_dump(mode="json") for s in (freelancer_suggestions or [])
        ],
        "design": design.model_dump(mode="json") if design is not None else None,
        "project_brief": (
            project_brief.model_dump(mode="json")
            if project_brief is not None
            else None
        ),
        "comparison": (
            comparison.model_dump(mode="json") if comparison is not None else None
        ),
        "section_timestamps": section_timestamps or _all_section_timestamps(now_iso),
    }


def _preserve_custom_concepts(
    regenerated: DesignSuite,
    previous_suite: DesignSuite,
) -> DesignSuite:
    """Keep any user-saved, copied, or edited concepts when regenerating designs."""
    custom_concepts = [
        concept.model_copy(deep=True)
        for concept in previous_suite.concepts
        if concept.is_saved or concept.is_user_edited or concept.copied_from_concept_id
    ]
    if not custom_concepts:
        return regenerated

    existing_ids = {c.concept_id for c in regenerated.concepts}
    merged = list(regenerated.concepts)
    for custom in custom_concepts:
        if custom.concept_id in existing_ids:
            merged = [
                custom if item.concept_id == custom.concept_id else item
                for item in merged
            ]
        else:
            merged.append(custom)
    return regenerated.model_copy(update={"concepts": merged})


class ClarivioOrchestrator:
    """Central coordinator executing the end-to-end CLARIVIO workflow."""

    def __init__(
        self,
        model_client: OllamaModelClient | None = None,
        memory_store: ProjectMemoryStore | None = None,
        image_generator: ImageGeneratorService | None = None,
    ) -> None:
        self.model_client = model_client or OllamaModelClient()
        self.memory_store = memory_store or ProjectMemoryStore(
            storage_path=self.model_client.config.storage_path
        )
        self.image_generator = image_generator or ImageGeneratorService(
            config=self.model_client.config
        )

        self.requirement_extractor = RequirementExtractor(self.model_client)
        self.ambiguity_detector = AmbiguityDetector(self.model_client)
        self.advisor_agent = AdvisorAgent(self.model_client)
        self.design_agent = DesignAgent(self.model_client)
        self.deliverables_agent = DeliverablesAgent(self.model_client)
        self.scope_tracker = ScopeTracker(self.model_client)
        self.brief_agent = BriefAgent(self.model_client)
        self._cache_lock = threading.Lock()
        self._analysis_cache: dict[str, dict[str, Any]] = {}

    def health_check(self, *, require_model: bool = False) -> dict[str, Any]:
        """Check local Ollama connectivity, model readiness, and image provider."""
        details = self.model_client.check_health(require_model=require_model)
        active_provider = self.image_generator.resolve_provider_name()
        details["image_provider"] = active_provider
        details["image_credentials_configured"] = self.image_generator.has_credentials(
            active_provider
        )
        return details

    def get_project_analysis(self, project_id: str) -> ProjectAnalysisOutput | None:
        """Retrieve the latest stored analysis snapshot for a project."""
        return self.memory_store.get_analysis(project_id)

    def get_project_report_version(
        self, project_id: str, version: int
    ) -> ProjectAnalysisOutput | None:
        """Retrieve a specific historical report version for a project."""
        return self.memory_store.get_report_version(project_id, version)

    def get_project_history(self, project_id: str) -> ProjectHistoryResponse | None:
        """Retrieve conversation history and all archived report summaries."""
        return self.memory_store.get_history(project_id)

    def get_project_brief(
        self, project_id: str, *, version: int | None = None
    ) -> ProjectBriefReport | None:
        """Retrieve consolidated Project Brief for latest or specific report version."""
        report = (
            self.memory_store.get_report_version(project_id, version)
            if version is not None
            else self.memory_store.get_analysis(project_id)
        )
        return report.project_brief if report else None

    @staticmethod
    def _history_cache_key(
        model_name: str,
        full_history: list[ClientMessage],
        ai_preferences: dict[str, Any] | None = None,
    ) -> str:
        canonical = "|".join(
            f"{m.sender}:{' '.join(m.text.split()).lower()}" for m in full_history
        )
        pref_suffix = ""
        if isinstance(ai_preferences, dict) and ai_preferences:
            style = str(ai_preferences.get("responseStyle") or "Professional").strip()
            creativity = round(float(ai_preferences.get("creativityLevel", 0.3)), 2)
            strict = bool(ai_preferences.get("evidenceStrictMode", True))
            behavior = " ".join(str(ai_preferences.get("defaultBehavior") or "").split())
            pref_suffix = f"|pref:{style}:{creativity}:{strict}:{behavior}"
        return hashlib.sha256(f"{model_name}:{canonical}{pref_suffix}".encode("utf-8")).hexdigest()

    def build_cache_key(self, request: AnalyzeProjectRequest) -> str:
        """Compute canonical SHA-256 analysis cache key for the incoming request."""
        prior_analysis = request.previous_analysis or self.memory_store.get_analysis(
            request.project_id
        )
        prior_history: list[ClientMessage] = list(request.message_history)
        if not prior_history:
            if prior_analysis is not None:
                prior_history = list(prior_analysis.message_history)
            else:
                prior_history = self.memory_store.get_messages(request.project_id)
        full_history = merge_conversation_history(
            request.new_message,
            message_id=request.message_id,
            existing_history=prior_history,
            previous_analysis=prior_analysis,
        )
        return self._history_cache_key(
            self.model_client.config.effective_model_name,
            full_history,
            request.ai_preferences,
        )

    def build_instant_intake(self, request: AnalyzeProjectRequest) -> dict[str, Any]:
        """Generate a <20ms strictly verbatim-grounded intake snapshot before Qwen runs."""
        prior_analysis = request.previous_analysis or self.memory_store.get_analysis(
            request.project_id
        )
        prior_history: list[ClientMessage] = list(request.message_history)
        if not prior_history:
            if prior_analysis is not None:
                prior_history = list(prior_analysis.message_history)
            else:
                prior_history = self.memory_store.get_messages(request.project_id)
        full_history = merge_conversation_history(
            request.new_message,
            message_id=request.message_id,
            existing_history=prior_history,
            previous_analysis=prior_analysis,
        )
        analysis_version = (
            prior_analysis.analysis_version + 1 if prior_analysis is not None else 1
        )
        return build_instant_intake_snapshot(
            project_id=request.project_id,
            full_history=full_history,
            model_used=self.model_client.config.effective_model_name,
            analysis_version=analysis_version,
        )

    def rehydrate_cached_output(
        self,
        request: AnalyzeProjectRequest,
        cached_dict: dict[str, Any],
        *,
        persist: bool = True,
    ) -> ProjectAnalysisOutput:
        """Bind a persistent DB-cached ProjectAnalysisOutput to a new project_id cleanly."""
        cached_model = ProjectAnalysisOutput.model_validate(cached_dict)
        rebound_concepts = [
            c.model_copy(
                deep=True,
                update={
                    "project_id": request.project_id,
                    "report_version": 1,
                    "image_status": "pending",
                    "image_path": None,
                    "image_url": None,
                    "image_error": None,
                },
            )
            for c in cached_model.design.concepts
        ]
        rebound_design = cached_model.design.model_copy(
            update={"concepts": rebound_concepts}
        )
        if request.generate_images:
            concepts_with_images = self.image_generator.generate_for_concepts(
                rebound_design.concepts,
                project_id=request.project_id,
                intelligence=rebound_design.intelligence,
                skip_existing=False,
                provider_overrides=request.provider_overrides,
            )
            rebound_design = rebound_design.model_copy(
                update={"concepts": concepts_with_images}
            )
        rebound_brief = (
            cached_model.project_brief.model_copy(
                update={"project_id": request.project_id, "report_version": 1}
            )
            if cached_model.project_brief is not None
            else None
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        rebound = cached_model.model_copy(
            deep=True,
            update={
                "project_id": request.project_id,
                "analysis_version": 1,
                "analyzed_at": datetime.now(timezone.utc),
                "design": rebound_design,
                "project_brief": rebound_brief,
                "section_timestamps": (
                    dict(cached_model.section_timestamps)
                    if cached_model.section_timestamps
                    else _all_section_timestamps(now_iso)
                ),
            },
        )
        if persist:
            self.memory_store.save_analysis(rebound)
        return rebound

    def analyze_project(
        self,
        request: AnalyzeProjectRequest,
        *,
        persist: bool = True,
        think: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
        preserve_user_edits: bool = True,
    ) -> ProjectAnalysisOutput:
        """Run the fast page-ordered workflow: New Request -> Clarity -> Questions -> Visuals -> Brief -> Images."""
        with use_ai_preferences(request.ai_preferences):
            return self._analyze_project_impl(
                request,
                persist=persist,
                think=think,
                on_progress=on_progress,
                preserve_user_edits=preserve_user_edits,
            )

    def _analyze_project_impl(
        self,
        request: AnalyzeProjectRequest,
        *,
        persist: bool = True,
        think: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
        preserve_user_edits: bool = True,
    ) -> ProjectAnalysisOutput:
        prior_analysis = request.previous_analysis or self.memory_store.get_analysis(
            request.project_id
        )
        prior_history: list[ClientMessage] = list(request.message_history)
        if not prior_history:
            if prior_analysis is not None:
                prior_history = list(prior_analysis.message_history)
            else:
                prior_history = self.memory_store.get_messages(request.project_id)

        full_history = merge_conversation_history(
            request.new_message,
            message_id=request.message_id,
            existing_history=prior_history,
            previous_analysis=prior_analysis,
        )
        analysis_version = (
            prior_analysis.analysis_version + 1 if prior_analysis is not None else 1
        )
        model_used = self.model_client.config.effective_model_name
        prior_deliverables = (
            prior_analysis.deliverables
            if (prior_analysis is not None and preserve_user_edits)
            else None
        )
        stored_design = self.memory_store.get_design_suite(request.project_id)
        existing_design = stored_design or (prior_analysis.design if prior_analysis else None)
        preserved_existing_design = (
            existing_design
            if (existing_design is not None and not request.regenerate_design)
            else None
        )

        cache_key = self._history_cache_key(
            model_used, full_history, request.ai_preferences
        )
        bypass_cache = request.force_refresh or request.regenerate_design
        if request.force_refresh:
            with self._cache_lock:
                self._analysis_cache.pop(cache_key, None)

        cached_bundle: dict[str, Any] | None = None
        if prior_analysis is None and existing_design is None and not bypass_cache:
            with self._cache_lock:
                cached_bundle = self._analysis_cache.get(cache_key)

        if cached_bundle is not None:
            extraction = cached_bundle["extraction"]
            ambiguity = cached_bundle["ambiguity"]
            advisor = cached_bundle["advisor"]
            deliverables = [
                d.model_copy(deep=True) for d in cached_bundle["deliverables"]
            ]
            comparison = self.scope_tracker.compare(
                previous_analysis=None,
                full_history=full_history,
                new_extraction=extraction,
                new_deliverables=deliverables,
                new_contradictions=ambiguity.contradictions,
                think=think,
            )
            template_design: DesignSuite = cached_bundle["design"]
            rebound_concepts = [
                c.model_copy(
                    deep=True,
                    update={
                        "project_id": request.project_id,
                        "report_version": analysis_version,
                        "image_status": "pending",
                        "image_path": None,
                        "image_url": None,
                        "image_error": None,
                    },
                )
                for c in template_design.concepts
            ]
            design = template_design.model_copy(update={"concepts": rebound_concepts})
            needs_images = request.generate_images
        else:
            client_msgs = [m for m in full_history if m.sender == "client"]
            combined_client_text = " ".join(m.text for m in client_msgs)

            # Wave 1 (parallel): Run Requirement Extractor + Ambiguity Detector concurrently
            with ThreadPoolExecutor(max_workers=2) as wave1_pool:
                extraction_future = wave1_pool.submit(
                    copy_context().run,
                    self.requirement_extractor.extract,
                    full_history,
                    think=think,
                )
                ambiguity_future = wave1_pool.submit(
                    copy_context().run,
                    self.ambiguity_detector.detect,
                    full_history,
                    think=think,
                )
                extraction = extraction_future.result()

                seeded_vague = _detect_vague_terms(client_msgs)
                seeded_questions, seeded_deliverables = build_fast_questions_and_deliverables(
                    client_messages=client_msgs,
                    requirements=extraction.requirements,
                    vague_words=seeded_vague,
                    previous_deliverables=prior_deliverables,
                )
                seeded_design = preserved_existing_design or build_curated_design_suite(
                    combined_client_text,
                    project_id=request.project_id,
                    report_version=analysis_version,
                    extraction=extraction,
                )

                _emit_progress(
                    on_progress,
                    stage="new_request",
                    message="Requirement summary and classification ready. Reviewing clarity details...",
                    ready_stages=["new_request"],
                    pending_pages=[
                        "clarity_hub",
                        "questions_checklist",
                        "visual_resources",
                        "project_brief",
                    ],
                    partial_analysis=_build_partial_analysis_snapshot(
                        project_id=request.project_id,
                        analysis_version=analysis_version,
                        model_used=model_used,
                        full_history=full_history,
                        summary=extraction.summary,
                        requirements=extraction.requirements,
                        clarity=extraction.clarity,
                        vague_words=seeded_vague,
                        deliverables=seeded_deliverables,
                        clarification_questions=seeded_questions,
                        design=seeded_design,
                    ),
                )

                ambiguity = ambiguity_future.result()

            _emit_progress(
                on_progress,
                stage="clarity_hub",
                message="Clarity Hub ready. Refining clarification questions and deliverables...",
                ready_stages=["new_request", "clarity_hub"],
                pending_pages=[
                    "questions_checklist",
                    "visual_resources",
                    "project_brief",
                ],
                partial_analysis=_build_partial_analysis_snapshot(
                    project_id=request.project_id,
                    analysis_version=analysis_version,
                    model_used=model_used,
                    full_history=full_history,
                    summary=extraction.summary,
                    requirements=extraction.requirements,
                    clarity=extraction.clarity,
                    vague_words=ambiguity.vague_words or seeded_vague,
                    contradictions=ambiguity.contradictions,
                    deliverables=seeded_deliverables,
                    clarification_questions=seeded_questions,
                    design=seeded_design,
                ),
            )

            # Wave 2 (parallel): Advisor + Deliverables + Visual Design concepts concurrently
            should_generate_design = existing_design is None or request.regenerate_design
            with ThreadPoolExecutor(max_workers=3) as wave2_pool:
                advisor_future = wave2_pool.submit(
                    copy_context().run,
                    self.advisor_agent.advise,
                    full_history,
                    extraction=extraction,
                    ambiguity=ambiguity,
                    think=think,
                )
                deliverables_future = wave2_pool.submit(
                    copy_context().run,
                    self.deliverables_agent.generate,
                    full_history,
                    extraction=extraction,
                    previous_deliverables=prior_deliverables,
                    think=think,
                )
                design_future = (
                    wave2_pool.submit(
                        copy_context().run,
                        self.design_agent.generate,
                        full_history,
                        extraction=extraction,
                        project_id=request.project_id,
                        report_version=analysis_version,
                        think=think,
                        use_cache=not bypass_cache,
                    )
                    if should_generate_design
                    else None
                )
                advisor = advisor_future.result()
                deliverables = deliverables_future.result()
                comparison = self.scope_tracker.compare(
                    previous_analysis=prior_analysis,
                    full_history=full_history,
                    new_extraction=extraction,
                    new_deliverables=deliverables,
                    new_contradictions=ambiguity.contradictions,
                    think=think,
                )
                _emit_progress(
                    on_progress,
                    stage="questions_checklist",
                    message="Questions and checklist ready. Refining visual design concepts...",
                    ready_stages=["new_request", "clarity_hub", "questions_checklist"],
                    pending_pages=["visual_resources", "project_brief"],
                    partial_analysis=_build_partial_analysis_snapshot(
                        project_id=request.project_id,
                        analysis_version=analysis_version,
                        model_used=model_used,
                        full_history=full_history,
                        summary=extraction.summary,
                        requirements=extraction.requirements,
                        clarity=extraction.clarity,
                        vague_words=ambiguity.vague_words,
                        contradictions=ambiguity.contradictions,
                        deliverables=deliverables,
                        clarification_questions=advisor.clarification_questions,
                        freelancer_suggestions=advisor.freelancer_suggestions,
                        design=seeded_design,
                        comparison=comparison,
                    ),
                )

                # Stage 4: Page 3 (Visual Resource) strategy + 5 concise concept specs
                if existing_design is None:
                    design = design_future.result()
                    if self.image_generator._custom_provider_fn is None:
                        design = attach_curated_templates(
                            design, client_text=combined_client_text, extraction=extraction
                        )
                    needs_images = request.generate_images
                elif request.regenerate_design:
                    regenerated = design_future.result()
                    if self.image_generator._custom_provider_fn is None:
                        regenerated = attach_curated_templates(
                            regenerated, client_text=combined_client_text, extraction=extraction
                        )
                    design = (
                        _preserve_custom_concepts(regenerated, existing_design)
                        if preserve_user_edits
                        else regenerated
                    )
                    needs_images = request.generate_images
                else:
                    design = existing_design
                    needs_images = request.generate_images and any(
                        c.image_status == "pending" for c in design.concepts
                    )

            _emit_progress(
                on_progress,
                stage="visual_specs",
                message="Visual design direction ready. Compiling Project Brief...",
                ready_stages=[
                    "new_request",
                    "clarity_hub",
                    "questions_checklist",
                    "visual_resources",
                ],
                pending_pages=["project_brief"],
                image_progress=(
                    {
                        "completed": sum(
                            1 for c in design.concepts if c.ai_image_state == "generated"
                        ),
                        "total": len(design.concepts),
                    }
                    if needs_images
                    else None
                ),
                partial_analysis=_build_partial_analysis_snapshot(
                    project_id=request.project_id,
                    analysis_version=analysis_version,
                    model_used=model_used,
                    full_history=full_history,
                    summary=extraction.summary,
                    requirements=extraction.requirements,
                    clarity=extraction.clarity,
                    vague_words=ambiguity.vague_words,
                    contradictions=ambiguity.contradictions,
                    deliverables=deliverables,
                    clarification_questions=advisor.clarification_questions,
                    freelancer_suggestions=advisor.freelancer_suggestions,
                    design=design,
                    comparison=comparison,
                ),
            )

            if prior_analysis is None and existing_design is None and not request.regenerate_design:
                with self._cache_lock:
                    if len(self._analysis_cache) > 32:
                        self._analysis_cache.clear()
                    self._analysis_cache[cache_key] = {
                        "extraction": extraction,
                        "ambiguity": ambiguity,
                        "advisor": advisor,
                        "deliverables": [d.model_copy(deep=True) for d in deliverables],
                        "design": design.model_copy(deep=True),
                    }

        # Stage 5: Page 5 (Project Brief) synthesized deterministically (~2ms) before images
        project_brief = self.brief_agent.build(
            project_id=request.project_id,
            report_version=analysis_version,
            extraction=extraction,
            ambiguity=ambiguity,
            advisor=advisor,
            deliverables=deliverables,
            design=design,
            comparison=comparison,
            think=think,
            use_llm=False,
        )

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        output = ProjectAnalysisOutput(
            project_id=request.project_id,
            analysis_version=analysis_version,
            analyzed_at=now_dt,
            model_used=model_used,
            message_history=full_history,
            summary=extraction.summary,
            requirements=extraction.requirements,
            clarity=extraction.clarity,
            vague_words=ambiguity.vague_words,
            contradictions=ambiguity.contradictions,
            deliverables=deliverables,
            clarification_questions=advisor.clarification_questions,
            freelancer_suggestions=advisor.freelancer_suggestions,
            design=design,
            project_brief=project_brief,
            comparison=comparison,
            section_timestamps=_all_section_timestamps(now_iso),
        )

        if persist:
            self.memory_store.save_analysis(output)

        _emit_progress(
            on_progress,
            stage="project_brief",
            message=(
                "Project Brief ready. Generating visual previews..."
                if needs_images
                else "Analysis completed."
            ),
            ready_stages=[
                "new_request",
                "clarity_hub",
                "questions_checklist",
                "visual_resources",
                "project_brief",
            ],
            pending_pages=["design_images"] if needs_images else [],
            image_progress=(
                {
                    "completed": sum(
                        1 for c in design.concepts if c.image_status == "generated"
                    ),
                    "total": len(design.concepts),
                }
                if needs_images
                else None
            ),
            partial_analysis=output.model_dump(mode="json"),
        )

        # Stage 6: Progressive/parallel preview image generation updating Page 3 incrementally
        if needs_images:
            progressive_concepts = list(design.concepts)
            progress_lock = threading.Lock()
            done_counter = 0

            def _handle_concept_image(
                idx: int, total: int, resolved: DesignConcept
            ) -> None:
                nonlocal design, output, done_counter
                with progress_lock:
                    progressive_concepts[idx] = resolved
                    done_counter += 1
                    design = design.model_copy(
                        update={
                            "concepts": list(progressive_concepts),
                            "telemetry_ms": {
                                **design.telemetry_ms,
                                **self.image_generator.last_timing_ms,
                            },
                        }
                    )
                    output = output.model_copy(update={"design": design})
                    if persist:
                        self.memory_store.save_design_suite(request.project_id, design)
                    snapshot = output.model_dump(mode="json")
                    current_done = done_counter
                _emit_progress(
                    on_progress,
                    stage="design_images",
                    message=f"Generated preview {current_done} of {total}: {resolved.name}",
                    ready_stages=[
                        "new_request",
                        "clarity_hub",
                        "questions_checklist",
                        "visual_resources",
                        "project_brief",
                    ],
                    pending_pages=["design_images"] if current_done < total else [],
                    image_progress={"completed": current_done, "total": total},
                    partial_analysis=snapshot,
                )

            concepts_with_images = self.image_generator.generate_for_concepts(
                design.concepts,
                project_id=request.project_id,
                intelligence=design.intelligence,
                skip_existing=True,
                on_concept_done=_handle_concept_image,
                provider_overrides=request.provider_overrides,
            )
            design = design.model_copy(
                update={
                    "concepts": concepts_with_images,
                    "telemetry_ms": {
                        **design.telemetry_ms,
                        **self.image_generator.last_timing_ms,
                    },
                }
            )
            output = output.model_copy(update={"design": design})
            if persist:
                self.memory_store.save_analysis(output)

        return output

    def show_more_designs(
        self,
        request: ShowMoreDesignsRequest,
        *,
        persist: bool = True,
        think: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> ShowMoreDesignsResponse:
        """Generate additional non-repeating visual concepts and real preview images."""
        prior_analysis = self.memory_store.get_analysis(request.project_id)
        design_suite = (
            request.design_suite
            or self.memory_store.get_design_suite(request.project_id)
            or (prior_analysis.design if prior_analysis else None)
        )
        if design_suite is None:
            raise KeyError(
                f"No existing design suite found for project '{request.project_id}'. "
                "Run /analyze first."
            )

        messages = (
            list(request.message_history)
            or self.memory_store.get_messages(request.project_id)
            or (list(prior_analysis.message_history) if prior_analysis else [])
        )
        if not messages:
            raise ValueError(
                f"No conversation messages found for project '{request.project_id}'."
            )

        report_version = request.report_version or (
            prior_analysis.analysis_version if prior_analysis else 1
        )
        should_persist = persist and (
            request.design_suite is None
            or self.memory_store.get_analysis(request.project_id) is not None
        )

        more_t0 = time.perf_counter()
        with use_ai_preferences(request.ai_preferences):
            new_concepts = self.design_agent.generate_more(
                messages,
                design_suite,
                project_id=request.project_id,
                report_version=report_version,
                count=request.count,
                think=think,
            )
        more_analysis_ms = round((time.perf_counter() - more_t0) * 1000, 2)
        tpl_t0 = time.perf_counter()
        if self.image_generator._custom_provider_fn is None:
            combined_msg_text = " ".join(m.text for m in messages if m.sender == "client")
            wrapped_new = attach_curated_templates(
                design_suite.model_copy(update={"concepts": new_concepts}),
                client_text=combined_msg_text,
                offset=len(design_suite.concepts),
            )
            new_concepts = list(wrapped_new.concepts)
        more_tpl_ms = round((time.perf_counter() - tpl_t0) * 1000, 2)

        tentative_suite = design_suite.model_copy(
            update={"concepts": [*design_suite.concepts, *new_concepts]}
        )
        if should_persist:
            self.memory_store.save_design_suite(request.project_id, tentative_suite)

        _emit_progress(
            on_progress,
            stage="visual_specs",
            message=(
                f"Added {len(new_concepts)} new design concepts. Generating preview images..."
                if request.generate_images
                else f"Added {len(new_concepts)} new design concepts."
            ),
            ready_stages=["visual_resources"],
            pending_pages=["design_images"] if request.generate_images else [],
            image_progress=(
                {"completed": 0, "total": len(new_concepts)}
                if request.generate_images
                else None
            ),
            design_suite=tentative_suite.model_dump(mode="json"),
        )

        if request.generate_images:
            progressive_new = list(new_concepts)
            more_lock = threading.Lock()
            more_done = 0

            def _handle_more_image(
                idx: int, total: int, resolved: DesignConcept
            ) -> None:
                nonlocal more_done
                with more_lock:
                    progressive_new[idx] = resolved
                    more_done += 1
                    step_suite = design_suite.model_copy(
                        update={"concepts": [*design_suite.concepts, *progressive_new]}
                    )
                    if should_persist:
                        self.memory_store.save_design_suite(request.project_id, step_suite)
                    suite_snapshot = step_suite.model_dump(mode="json")
                    current_done = more_done
                _emit_progress(
                    on_progress,
                    stage="design_images",
                    message=f"Generated preview {current_done} of {total}: {resolved.name}",
                    ready_stages=["visual_resources"],
                    pending_pages=["design_images"] if current_done < total else [],
                    image_progress={"completed": current_done, "total": total},
                    design_suite=suite_snapshot,
                )

            new_concepts = self.image_generator.generate_for_concepts(
                new_concepts,
                project_id=request.project_id,
                intelligence=design_suite.intelligence,
                skip_existing=False,
                on_concept_done=_handle_more_image,
                provider_overrides=request.provider_overrides,
            )

        more_telemetry = {
            **design_suite.telemetry_ms,
            "show_more_analysis_ms": more_analysis_ms,
            "show_more_template_ms": more_tpl_ms,
            **self.image_generator.last_timing_ms,
        }
        updated_suite = design_suite.model_copy(
            update={
                "concepts": [*design_suite.concepts, *new_concepts],
                "telemetry_ms": more_telemetry,
            }
        )

        if should_persist:
            self.memory_store.save_design_suite(request.project_id, updated_suite)

        generated_count = sum(
            1 for c in new_concepts if c.image_status == "generated"
        )
        failed_count = sum(1 for c in new_concepts if c.image_status == "failed")
        batch_num = new_concepts[0].batch_number if new_concepts else 1

        return ShowMoreDesignsResponse(
            project_id=request.project_id,
            report_version=report_version,
            batch_number=batch_num,
            newly_generated_concepts=new_concepts,
            design_suite=updated_suite,
            total_concepts=len(updated_suite.concepts),
            images_generated_count=generated_count,
            images_failed_count=failed_count,
        )

    def _find_stored_concept(
        self, project_id: str, concept_id: str
    ) -> DesignConcept:
        suite = self.memory_store.get_design_suite(project_id)
        if suite is None:
            raise KeyError(f"No design suite found for project '{project_id}'.")
        for concept in suite.concepts:
            if concept.concept_id == concept_id:
                return concept
        raise KeyError(
            f"Design concept '{concept_id}' was not found in project '{project_id}'."
        )

    def handle_design_concept_action(
        self, request: DesignConceptActionRequest
    ) -> DesignConceptActionResponse:
        """Save, unsave, copy, edit, or reset edits on a design concept."""
        if request.design_suite is not None:
            updated_suite, concept = apply_concept_action_to_suite(
                request.design_suite, request
            )
            if self.memory_store.get_analysis(request.project_id) is not None:
                self.memory_store.save_design_suite(request.project_id, updated_suite)
            return DesignConceptActionResponse(
                concept=concept,
                design_suite=updated_suite,
                total_concepts=len(updated_suite.concepts),
            )

        concept = self.memory_store.apply_design_concept_action(request)
        suite = self.memory_store.get_design_suite(request.project_id)
        if suite is None:
            raise KeyError(f"No design suite found for project '{request.project_id}'.")
        return DesignConceptActionResponse(
            concept=concept,
            design_suite=suite,
            total_concepts=len(suite.concepts),
        )

    def get_design_preview(
        self, project_id: str, concept_id: str
    ) -> DesignConceptPreviewResponse:
        """Return preview specs (AI original + separate user edits + image state)."""
        concept = self._find_stored_concept(project_id, concept_id)
        return build_concept_preview(project_id, concept)

    def get_design_image_file(
        self, project_id: str, concept_id: str
    ) -> tuple[Path, str]:
        """Return the generated image file path and MIME type for serving."""
        concept = self._find_stored_concept(project_id, concept_id)
        if concept.image_status != "generated" or not concept.image_path:
            raise FileNotFoundError(
                f"No generated preview image available for concept '{concept_id}' "
                f"(status='{concept.image_status}')."
            )
        image_file = Path(concept.image_path)
        if not image_file.exists():
            raise FileNotFoundError(
                f"Generated image file not found on disk for concept '{concept_id}'."
            )
        return image_file, concept.image_mime_type or "image/png"

    def get_design_image_bytes(
        self, project_id: str, concept_id: str
    ) -> tuple[bytes, str]:
        """Return image bytes and MIME type (generated disk file or concept-aware studio SVG)."""
        suite = self.memory_store.get_design_suite(project_id)
        concept = self._find_stored_concept(project_id, concept_id)
        if concept.image_path:
            image_file = Path(concept.image_path)
            if image_file.exists() and concept.image_status == "generated":
                return image_file.read_bytes(), concept.image_mime_type or "image/png"
        if concept.image_status == "generated" and concept.template_key:
            cat, slug = parse_template_key(concept.template_key)
            return (
                render_concept_svg(
                    concept,
                    intelligence=suite.intelligence if suite else None,
                    category_key=cat,
                    variant_slug=slug,
                ),
                "image/svg+xml",
            )
        raise FileNotFoundError(
            f"No preview image available for concept '{concept_id}' "
            f"(status='{concept.image_status}')."
        )

    def export_design_concept(
        self, project_id: str, concept_id: str
    ) -> DesignConceptExportResponse:
        """Export CSS variables, JSON tokens, Markdown brief, and image details."""
        concept = self._find_stored_concept(project_id, concept_id)
        return export_design_concept(project_id, concept)

    def retry_design_concept_image(
        self,
        project_id: str,
        concept_id: str,
        *,
        provider_overrides: dict[str, str] | None = None,
        design_suite: DesignSuite | None = None,
    ) -> DesignConceptActionResponse:
        """Retry real preview image generation for a single failed or pending concept."""
        suite = self.memory_store.get_design_suite(project_id) or design_suite
        if suite is None:
            raise KeyError(f"No design suite found for project '{project_id}'.")

        concepts = [c.model_copy(deep=True) for c in suite.concepts]
        target_idx = next(
            (i for i, item in enumerate(concepts) if item.concept_id == concept_id),
            None,
        )
        if target_idx is None:
            raise KeyError(
                f"Design concept '{concept_id}' was not found in project '{project_id}'."
            )

        resolved = self.image_generator.generate_concept_image(
            concepts[target_idx],
            project_id=project_id,
            intelligence=suite.intelligence,
            bypass_cache=True,
            slot_index=target_idx,
            provider_overrides=provider_overrides,
        )
        concepts[target_idx] = resolved
        updated_suite = suite.model_copy(update={"concepts": concepts})
        if self.memory_store.get_analysis(project_id) is not None:
            self.memory_store.save_design_suite(project_id, updated_suite)
        return DesignConceptActionResponse(
            concept=resolved,
            design_suite=updated_suite,
            total_concepts=len(updated_suite.concepts),
        )

    def update_deliverable_status(
        self, request: DeliverableStatusUpdateRequest
    ) -> DeliverableItem:
        """Update client_confirmed and/or freelancer_completed independently."""
        return self.memory_store.update_deliverable_status(request)

    def reanalyze_project(
        self,
        request: ReanalyzeProjectRequest,
        *,
        persist: bool = True,
        think: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> ProjectAnalysisOutput:
        """Re-run full analysis from stored project messages into a new archived version."""
        prior = self.memory_store.get_analysis(request.project_id) or request.previous_analysis
        messages = (
            list(prior.message_history)
            if prior is not None
            else (
                list(request.message_history)
                or self.memory_store.get_messages(request.project_id)
            )
        )
        if not messages:
            raise KeyError(f"No existing analysis found for project '{request.project_id}'.")

        last_client = next(
            (m for m in reversed(messages) if m.sender == "client"),
            messages[-1],
        )
        prior_msgs_before_last = [m for m in messages if m.message_id != last_client.message_id]
        cache_key = self._history_cache_key(
            self.model_client.config.effective_model_name,
            messages,
            request.ai_preferences,
        )
        with self._cache_lock:
            self._analysis_cache.pop(cache_key, None)

        return self.analyze_project(
            AnalyzeProjectRequest(
                project_id=request.project_id,
                new_message=last_client.text,
                message_id=last_client.message_id,
                message_history=prior_msgs_before_last if prior is None else messages,
                previous_analysis=prior,
                regenerate_design=True,
                generate_images=request.generate_images,
                force_refresh=True,
                provider_overrides=request.provider_overrides,
                ai_preferences=request.ai_preferences,
            ),
            persist=persist,
            think=think,
            on_progress=on_progress,
            preserve_user_edits=request.preserve_user_edits,
        )

    def refresh_section(
        self,
        request: RefreshSectionRequest,
        *,
        persist: bool = True,
        think: bool = False,
    ) -> ProjectAnalysisOutput:
        """Regenerate only the requested section and its direct dependent brief."""
        with use_ai_preferences(request.ai_preferences):
            return self._refresh_section_impl(request, persist=persist, think=think)

    def _refresh_section_impl(
        self,
        request: RefreshSectionRequest,
        *,
        persist: bool = True,
        think: bool = False,
    ) -> ProjectAnalysisOutput:
        prior = self.memory_store.get_analysis(request.project_id) or request.previous_analysis
        if prior is None:
            fallback_msgs = list(request.message_history) or self.memory_store.get_messages(
                request.project_id
            )
            if not fallback_msgs:
                raise KeyError(f"No existing analysis found for project '{request.project_id}'.")
            last_client = next(
                (m for m in reversed(fallback_msgs) if m.sender == "client"),
                fallback_msgs[-1],
            )
            prior_msgs = [m for m in fallback_msgs if m.message_id != last_client.message_id]
            return self.analyze_project(
                AnalyzeProjectRequest(
                    project_id=request.project_id,
                    new_message=last_client.text,
                    message_id=last_client.message_id,
                    message_history=prior_msgs,
                    regenerate_design=(request.section == "visual_resources"),
                    generate_images=request.generate_images,
                    force_refresh=True,
                    provider_overrides=request.provider_overrides,
                    ai_preferences=request.ai_preferences,
                ),
                persist=persist,
                think=think,
                preserve_user_edits=request.preserve_user_edits,
            )

        messages = (
            list(prior.message_history)
            or list(request.message_history)
            or self.memory_store.get_messages(request.project_id)
        )
        if not messages:
            raise ValueError(
                f"No conversation messages found for project '{request.project_id}'."
            )

        cache_key = self._history_cache_key(
            self.model_client.config.effective_model_name,
            messages,
            request.ai_preferences,
        )
        with self._cache_lock:
            self._analysis_cache.pop(cache_key, None)

        combined_client_text = " ".join(
            m.text.strip() for m in messages if m.sender == "client" and m.text.strip()
        )
        section = request.section
        now_iso = datetime.now(timezone.utc).isoformat()
        timestamps = (
            dict(prior.section_timestamps)
            if prior.section_timestamps
            else _all_section_timestamps(prior.analyzed_at.isoformat())
        )

        summary = prior.summary
        requirements = list(prior.requirements)
        clarity = prior.clarity
        vague_words = list(prior.vague_words)
        contradictions = list(prior.contradictions)
        clarification_questions = list(prior.clarification_questions)
        freelancer_suggestions = list(prior.freelancer_suggestions)
        deliverables = [d.model_copy(deep=True) for d in prior.deliverables]
        design = prior.design.model_copy(deep=True)

        if section in ("summary", "classification", "evidence", "clarity"):
            extraction = self.requirement_extractor.extract(messages, think=think)
            if section == "summary":
                summary = extraction.summary
            elif section in ("classification", "evidence"):
                requirements = extraction.requirements
                clarity = extraction.clarity
            else:
                clarity = extraction.clarity
        elif section == "vague_terms":
            ambiguity = self.ambiguity_detector.detect(messages, think=think)
            vague_words = ambiguity.vague_words
            contradictions = ambiguity.contradictions
        elif section == "questions":
            extraction_ctx = RequirementExtractionResult(
                summary=summary,
                requirements=requirements,
                clarity=clarity,
            )
            ambiguity_ctx = AmbiguityDetectionResult(
                vague_words=vague_words,
                contradictions=contradictions,
            )
            advisor = self.advisor_agent.advise(
                messages,
                extraction=extraction_ctx,
                ambiguity=ambiguity_ctx,
                think=think,
            )
            clarification_questions = advisor.clarification_questions
            freelancer_suggestions = advisor.freelancer_suggestions
        elif section == "checklist":
            extraction_ctx = RequirementExtractionResult(
                summary=summary,
                requirements=requirements,
                clarity=clarity,
            )
            deliverables = self.deliverables_agent.generate(
                messages,
                extraction=extraction_ctx,
                previous_deliverables=deliverables if request.preserve_user_edits else None,
                think=think,
            )
        elif section == "visual_resources":
            extraction_ctx = RequirementExtractionResult(
                summary=summary,
                requirements=requirements,
                clarity=clarity,
            )
            regenerated = self.design_agent.generate(
                messages,
                extraction=extraction_ctx,
                project_id=request.project_id,
                report_version=prior.analysis_version,
                think=think,
                use_cache=False,
            )
            if self.image_generator._custom_provider_fn is None:
                regenerated = attach_curated_templates(
                    regenerated, client_text=combined_client_text, extraction=extraction_ctx
                )
            design = (
                _preserve_custom_concepts(regenerated, prior.design)
                if request.preserve_user_edits
                else regenerated
            )
            if request.generate_images:
                concepts_with_images = self.image_generator.generate_for_concepts(
                    design.concepts,
                    project_id=request.project_id,
                    intelligence=design.intelligence,
                    skip_existing=True,
                    provider_overrides=request.provider_overrides,
                )
                design = design.model_copy(
                    update={
                        "concepts": concepts_with_images,
                        "telemetry_ms": {
                            **design.telemetry_ms,
                            **self.image_generator.last_timing_ms,
                        },
                    }
                )

        # Keep consolidated Project Brief synchronized with any updated section deterministically
        extraction_final = RequirementExtractionResult(
            summary=summary,
            requirements=requirements,
            clarity=clarity,
        )
        ambiguity_final = AmbiguityDetectionResult(
            vague_words=vague_words,
            contradictions=contradictions,
        )
        advisor_final = AdvisorResult(
            clarification_questions=clarification_questions,
            freelancer_suggestions=freelancer_suggestions,
        )
        project_brief = self.brief_agent.build(
            project_id=request.project_id,
            report_version=prior.analysis_version,
            extraction=extraction_final,
            ambiguity=ambiguity_final,
            advisor=advisor_final,
            deliverables=deliverables,
            design=design,
            comparison=prior.comparison,
            think=think,
            use_llm=False,
        )

        timestamps[section] = now_iso
        timestamps["project_brief"] = now_iso

        updated = prior.model_copy(
            deep=True,
            update={
                "summary": summary,
                "requirements": requirements,
                "clarity": clarity,
                "vague_words": vague_words,
                "contradictions": contradictions,
                "clarification_questions": clarification_questions,
                "freelancer_suggestions": freelancer_suggestions,
                "deliverables": deliverables,
                "design": design,
                "project_brief": project_brief,
                "section_timestamps": timestamps,
            },
        )
        if persist:
            self.memory_store.save_analysis(updated)
        return updated
