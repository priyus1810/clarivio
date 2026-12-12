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

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ai_engine.agents.advisor_agent import AdvisorAgent
from ai_engine.agents.ambiguity_detector import AmbiguityDetector
from ai_engine.agents.brief_agent import BriefAgent
from ai_engine.agents.deliverables_agent import DeliverablesAgent
from ai_engine.agents.design_agent import (
    DesignAgent,
    apply_concept_action_to_suite,
    build_concept_preview,
    export_design_concept,
)
from ai_engine.agents.requirement_extractor import RequirementExtractor
from ai_engine.agents.scope_tracker import ScopeTracker, merge_conversation_history
from ai_engine.image_generator import ImageGeneratorService
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient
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
    ShowMoreDesignsRequest,
    ShowMoreDesignsResponse,
)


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

    def health_check(self, *, require_model: bool = False) -> dict[str, Any]:
        """Check local Ollama connectivity, model readiness, and image provider."""
        details = self.model_client.check_health(require_model=require_model)
        details["image_provider"] = self.image_generator.resolve_provider_name()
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

    def analyze_project(
        self,
        request: AnalyzeProjectRequest,
        *,
        persist: bool = True,
        think: bool = False,
    ) -> ProjectAnalysisOutput:
        """Run the full agentic workflow for a first or follow-up client message."""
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

        # 1. Grounded extraction, classification, evidence, and 6-area clarity analysis
        extraction = self.requirement_extractor.extract(full_history, think=think)

        # 2. Vague word detection and contradiction audit
        ambiguity = self.ambiguity_detector.detect(full_history, think=think)

        # 3. Targeted client questions & project-specific freelancer suggestions
        advisor = self.advisor_agent.advise(
            full_history,
            extraction=extraction,
            ambiguity=ambiguity,
            think=think,
        )

        # 4. Deliverables checklist preserving prior manual statuses
        prior_deliverables = prior_analysis.deliverables if prior_analysis else None
        deliverables = self.deliverables_agent.generate(
            full_history,
            extraction=extraction,
            previous_deliverables=prior_deliverables,
            think=think,
        )

        # 5. Design intelligence + concepts + separate image generation (failure isolated)
        stored_design = self.memory_store.get_design_suite(request.project_id)
        existing_design = stored_design or (prior_analysis.design if prior_analysis else None)

        if existing_design is None:
            design = self.design_agent.generate(
                full_history,
                extraction=extraction,
                project_id=request.project_id,
                report_version=analysis_version,
                think=think,
            )
            if request.generate_images:
                concepts_with_images = self.image_generator.generate_for_concepts(
                    design.concepts,
                    project_id=request.project_id,
                    intelligence=design.intelligence,
                )
                design = design.model_copy(update={"concepts": concepts_with_images})
        elif request.regenerate_design:
            regenerated = self.design_agent.generate(
                full_history,
                extraction=extraction,
                project_id=request.project_id,
                report_version=analysis_version,
                think=think,
            )
            if request.generate_images:
                concepts_with_images = self.image_generator.generate_for_concepts(
                    regenerated.concepts,
                    project_id=request.project_id,
                    intelligence=regenerated.intelligence,
                )
                regenerated = regenerated.model_copy(
                    update={"concepts": concepts_with_images}
                )
            design = _preserve_custom_concepts(regenerated, existing_design)
        else:
            design = existing_design
            if request.generate_images and any(
                c.image_status == "pending" for c in design.concepts
            ):
                concepts_with_images = self.image_generator.generate_for_concepts(
                    design.concepts,
                    project_id=request.project_id,
                    intelligence=design.intelligence,
                    skip_existing=True,
                )
                design = design.model_copy(update={"concepts": concepts_with_images})

        # 6. Old-versus-new comparison & scope-change detection
        comparison = self.scope_tracker.compare(
            previous_analysis=prior_analysis,
            full_history=full_history,
            new_extraction=extraction,
            new_deliverables=deliverables,
            new_contradictions=ambiguity.contradictions,
            think=think,
        )

        # 7. Consolidated Project Brief synthesized from all analysis results (Page 5)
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
        )

        output = ProjectAnalysisOutput(
            project_id=request.project_id,
            analysis_version=analysis_version,
            analyzed_at=datetime.now(timezone.utc),
            model_used=self.model_client.config.model_name,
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
        )

        if persist:
            self.memory_store.save_analysis(output)

        return output

    def show_more_designs(
        self,
        request: ShowMoreDesignsRequest,
        *,
        persist: bool = True,
        think: bool = False,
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

        new_concepts = self.design_agent.generate_more(
            messages,
            design_suite,
            project_id=request.project_id,
            report_version=report_version,
            count=request.count,
            think=think,
        )

        if request.generate_images:
            new_concepts = self.image_generator.generate_for_concepts(
                new_concepts,
                project_id=request.project_id,
                intelligence=design_suite.intelligence,
                skip_existing=False,
            )

        updated_suite = design_suite.model_copy(
            update={"concepts": [*design_suite.concepts, *new_concepts]}
        )

        if persist and (
            request.design_suite is None
            or self.memory_store.get_analysis(request.project_id) is not None
        ):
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

    def export_design_concept(
        self, project_id: str, concept_id: str
    ) -> DesignConceptExportResponse:
        """Export CSS variables, JSON tokens, Markdown brief, and image details."""
        concept = self._find_stored_concept(project_id, concept_id)
        return export_design_concept(project_id, concept)

    def update_deliverable_status(
        self, request: DeliverableStatusUpdateRequest
    ) -> DeliverableItem:
        """Update client_confirmed and/or freelancer_completed independently."""
        return self.memory_store.update_deliverable_status(request)
