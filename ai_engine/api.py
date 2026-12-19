"""FastAPI HTTP JSON bridge for all six CLARIVIO website pages and AI workflows."""

from __future__ import annotations

from pathlib import Path
import sys
import types

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR.parent))
try:
    import ai_engine as _ai_pkg  # noqa: F401
except ImportError:
    _ai_pkg = types.ModuleType("ai_engine")
    _ai_pkg.__path__ = [str(_THIS_DIR)]
    _ai_pkg.__file__ = str(_THIS_DIR / "__init__.py")
    sys.modules["ai_engine"] = _ai_pkg

from fastapi import Body, FastAPI, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, ValidationError

from ai_engine.curated_designs import render_template_svg

from ai_engine.model import (
    ModelNotAvailableError,
    OllamaConnectionError,
    OllamaTimeoutError,
    StructuredOutputError,
)
from ai_engine.orchestrator import ClarivioOrchestrator
from ai_engine.schemas import (
    AnalyzeProjectRequest,
    ClientMessage,
    DeliverableItem,
    DeliverableStatusUpdateRequest,
    DesignConceptActionRequest,
    DesignConceptActionResponse,
    DesignConceptExportResponse,
    DesignConceptPreviewResponse,
    ProjectAnalysisOutput,
    ProjectBriefReport,
    ProjectHistoryResponse,
    ReanalyzeProjectRequest,
    RefreshSectionName,
    RefreshSectionRequest,
    RetryDesignImageRequest,
    ShowMoreDesignsRequest,
    ShowMoreDesignsResponse,
)


class _RefreshSectionBody(BaseModel):
    section: RefreshSectionName
    generate_images: bool = True
    preserve_user_edits: bool = True
    provider_overrides: dict[str, str] | None = None
    previous_analysis: ProjectAnalysisOutput | None = None
    message_history: list[ClientMessage] = Field(default_factory=list)


def create_app(orchestrator: ClarivioOrchestrator | None = None) -> FastAPI:
    """Create a FastAPI application wired to a ClarivioOrchestrator instance."""
    engine = orchestrator or ClarivioOrchestrator()
    app = FastAPI(
        title="CLARIVIO AI Engine API",
        version="2.0.0",
        description=(
            "Dynamic agentic AI microservice powering all 6 CLARIVIO pages "
            "(Ollama Qwen 3.5 4B + separate image generation + persistent history)."
        ),
    )

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        """Redirect root URL directly to interactive Swagger API docs."""
        return RedirectResponse(url="/docs")

    @app.get("/health")
    def health() -> dict[str, object]:
        """Check AI service, Ollama connectivity, Qwen model, and image provider."""
        try:
            details = engine.health_check(require_model=True)
            return {"status": "ok", **details}
        except (OllamaConnectionError, ModelNotAvailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/analyze", response_model=ProjectAnalysisOutput)
    def analyze_project(request: AnalyzeProjectRequest) -> ProjectAnalysisOutput:
        """Analyze an initial or follow-up client message across all pages."""
        try:
            return engine.analyze_project(request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OllamaTimeoutError as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except (OllamaConnectionError, ModelNotAvailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except StructuredOutputError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/reanalyze", response_model=ProjectAnalysisOutput)
    def reanalyze_project(request: ReanalyzeProjectRequest) -> ProjectAnalysisOutput:
        """Re-analyse a saved project from its original messages into a new version."""
        try:
            return engine.reanalyze_project(request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OllamaTimeoutError as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except (OllamaConnectionError, ModelNotAvailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except StructuredOutputError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post(
        "/projects/{project_id}/refresh-section",
        response_model=ProjectAnalysisOutput,
    )
    def refresh_project_section(
        project_id: str,
        body: _RefreshSectionBody | None = Body(default=None),
        section: RefreshSectionName | None = Query(default=None),
        generate_images: bool = Query(default=True),
        preserve_user_edits: bool = Query(default=True),
    ) -> ProjectAnalysisOutput:
        """Refresh a single section cleanly without re-running unrelated agents."""
        chosen_section = body.section if body is not None else section
        if chosen_section is None:
            raise HTTPException(status_code=422, detail="'section' is required.")
        try:
            return engine.refresh_section(
                RefreshSectionRequest(
                    project_id=project_id,
                    section=chosen_section,
                    generate_images=body.generate_images if body is not None else generate_images,
                    preserve_user_edits=(
                        body.preserve_user_edits if body is not None else preserve_user_edits
                    ),
                    provider_overrides=body.provider_overrides if body is not None else None,
                    previous_analysis=body.previous_analysis if body is not None else None,
                    message_history=list(body.message_history) if body is not None else [],
                )
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OllamaTimeoutError as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except (OllamaConnectionError, ModelNotAvailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except StructuredOutputError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/projects/{project_id}", response_model=ProjectAnalysisOutput)
    def get_project_analysis(project_id: str) -> ProjectAnalysisOutput:
        """Retrieve the latest stored analysis report for a project."""
        analysis = engine.get_project_analysis(project_id)
        if analysis is None:
            raise HTTPException(
                status_code=404,
                detail=f"No analysis found for project '{project_id}'.",
            )
        return analysis

    @app.get("/projects/{project_id}/brief", response_model=ProjectBriefReport)
    def get_project_brief(
        project_id: str,
        version: int | None = Query(default=None, ge=1),
    ) -> ProjectBriefReport:
        """Retrieve consolidated Project Brief report for Page 5."""
        brief = engine.get_project_brief(project_id, version=version)
        if brief is None:
            raise HTTPException(
                status_code=404,
                detail=f"No project brief found for project '{project_id}'.",
            )
        return brief

    @app.get("/projects/{project_id}/history", response_model=ProjectHistoryResponse)
    def get_project_history(project_id: str) -> ProjectHistoryResponse:
        """Retrieve conversation history and all archived report versions for Page 6."""
        history = engine.get_project_history(project_id)
        if history is None:
            raise HTTPException(
                status_code=404,
                detail=f"No history found for project '{project_id}'.",
            )
        return history

    @app.get(
        "/projects/{project_id}/reports/{version}",
        response_model=ProjectAnalysisOutput,
    )
    def get_project_report_version(
        project_id: str, version: int
    ) -> ProjectAnalysisOutput:
        """Retrieve a specific historical report version (v1, v2, ...) for Page 6."""
        report = engine.get_project_report_version(project_id, version)
        if report is None:
            raise HTTPException(
                status_code=404,
                detail=f"Report version {version} not found for project '{project_id}'.",
            )
        return report

    @app.post("/design-concepts/more", response_model=ShowMoreDesignsResponse)
    def show_more_designs(request: ShowMoreDesignsRequest) -> ShowMoreDesignsResponse:
        """Generate 5 additional unique visual concepts with real preview images."""
        try:
            return engine.show_more_designs(request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OllamaTimeoutError as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except (OllamaConnectionError, ModelNotAvailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except StructuredOutputError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/design-concepts/action", response_model=DesignConceptActionResponse)
    def design_concept_action(
        request: DesignConceptActionRequest,
    ) -> DesignConceptActionResponse:
        """Save, unsave, copy, edit, or reset edits on a visual design concept."""
        try:
            return engine.handle_design_concept_action(request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get(
        "/projects/{project_id}/designs/{concept_id}/preview",
        response_model=DesignConceptPreviewResponse,
    )
    def preview_design_concept(
        project_id: str, concept_id: str
    ) -> DesignConceptPreviewResponse:
        """Return concept preview metadata, AI original, and separate user edits."""
        try:
            return engine.get_design_preview(project_id, concept_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/design-templates/{category}/{variant_slug}.svg", include_in_schema=False)
    def get_curated_design_template(category: str, variant_slug: str) -> Response:
        """Serve crisp category-matched curated website template UI SVGs immediately."""
        svg_bytes = render_template_svg(category, variant_slug)
        return Response(
            content=svg_bytes,
            media_type="image/svg+xml",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/projects/{project_id}/designs/{concept_id}/image")
    def get_design_concept_image(project_id: str, concept_id: str) -> Response:
        """Serve the generated or curated preview image for a design concept."""
        try:
            image_bytes, mime_type = engine.get_design_image_bytes(project_id, concept_id)
            return Response(content=image_bytes, media_type=mime_type)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/projects/{project_id}/designs/{concept_id}/export",
        response_model=DesignConceptExportResponse,
    )
    def export_design_concept_route(
        project_id: str, concept_id: str
    ) -> DesignConceptExportResponse:
        """Export a concept's CSS variables, JSON tokens, Markdown spec, and image info."""
        try:
            return engine.export_design_concept(project_id, concept_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/projects/{project_id}/designs/{concept_id}/retry-image",
        response_model=DesignConceptActionResponse,
    )
    def retry_design_concept_image_route(
        project_id: str,
        concept_id: str,
        body: RetryDesignImageRequest | None = Body(default=None),
    ) -> DesignConceptActionResponse:
        """Retry image generation for a single design concept."""
        try:
            return engine.retry_design_concept_image(
                project_id,
                concept_id,
                provider_overrides=body.provider_overrides if body is not None else None,
                design_suite=body.design_suite if body is not None else None,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/deliverables/status", response_model=DeliverableItem)
    def update_deliverable_status(
        request: DeliverableStatusUpdateRequest,
    ) -> DeliverableItem:
        """Independently update client confirmation or freelancer completion status."""
        try:
            return engine.update_deliverable_status(request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


app = create_app()
