"""Persistent store for conversation history, versioned reports, and design actions.

Supports both in-memory testing (`storage_path=None`) and persistent JSON file
storage across server restarts (`storage_path=DEFAULT_CONFIG.storage_path`).
Preserves every report version (`v1`, `v2`, ...) so Page 6 (HISTORY) can
retrieve prior reports alongside updated ones.
"""

from __future__ import annotations

import json
from pathlib import Path
import threading

from pydantic import BaseModel, Field

from ai_engine.agents.design_agent import apply_concept_action_to_suite
from ai_engine.schemas import (
    ClientMessage,
    DeliverableItem,
    DeliverableStatusUpdateRequest,
    DesignConcept,
    DesignConceptActionRequest,
    DesignSuite,
    ProjectAnalysisOutput,
    ProjectHistoryResponse,
    ProjectReportSummary,
)


class _StoredProjectState(BaseModel):
    project_id: str
    messages: list[ClientMessage] = Field(default_factory=list)
    latest_analysis: ProjectAnalysisOutput | None = None
    reports: list[ProjectAnalysisOutput] = Field(default_factory=list)
    design_suite: DesignSuite | None = None


class ProjectMemoryStore:
    """In-memory and JSON-file-backed store for CLARIVIO project state."""

    def __init__(self, storage_path: Path | str | None = None) -> None:
        self._storage_path = Path(storage_path) if storage_path else None
        self._projects: dict[str, _StoredProjectState] = {}
        self._lock = threading.RLock()
        if self._storage_path and self._storage_path.exists():
            self._load()

    def _load(self) -> None:
        if not self._storage_path:
            return
        raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
        loaded: dict[str, _StoredProjectState] = {}
        for pid, payload in raw.items():
            state = _StoredProjectState.model_validate(payload)
            if state.latest_analysis is not None and not state.reports:
                state.reports = [state.latest_analysis]
            loaded[pid] = state
        self._projects = loaded

    def _persist(self) -> None:
        if not self._storage_path:
            return
        with self._lock:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = {
                pid: state.model_dump(mode="json")
                for pid, state in self._projects.items()
            }
            self._storage_path.write_text(
                json.dumps(serialized, indent=2), encoding="utf-8"
            )

    def _get_or_create(self, project_id: str) -> _StoredProjectState:
        cleaned_id = project_id.strip()
        if not cleaned_id:
            raise ValueError("project_id must not be empty.")
        if cleaned_id not in self._projects:
            self._projects[cleaned_id] = _StoredProjectState(project_id=cleaned_id)
        return self._projects[cleaned_id]

    def get_messages(self, project_id: str) -> list[ClientMessage]:
        """Return stored conversation history for a project."""
        state = self._projects.get(project_id.strip())
        return list(state.messages) if state else []

    def append_message(
        self, project_id: str, message: ClientMessage
    ) -> list[ClientMessage]:
        """Append a message to conversation memory unless duplicate message_id exists."""
        state = self._get_or_create(project_id)
        if not any(existing.message_id == message.message_id for existing in state.messages):
            state.messages.append(message)
            self._persist()
        return list(state.messages)

    def save_analysis(self, analysis: ProjectAnalysisOutput) -> ProjectAnalysisOutput:
        """Archive a versioned analysis report while keeping all previous versions intact."""
        state = self._get_or_create(analysis.project_id)
        state.messages = list(analysis.message_history)
        state.design_suite = analysis.design

        updated_reports = [
            report
            for report in state.reports
            if report.analysis_version != analysis.analysis_version
        ]
        updated_reports.append(analysis)
        updated_reports.sort(key=lambda r: r.analysis_version)
        state.reports = updated_reports
        state.latest_analysis = updated_reports[-1]
        self._persist()
        return analysis

    def get_analysis(self, project_id: str) -> ProjectAnalysisOutput | None:
        """Return the latest saved analysis for a project, or None if new."""
        state = self._projects.get(project_id.strip())
        return state.latest_analysis if state else None

    def get_report_version(
        self, project_id: str, version: int
    ) -> ProjectAnalysisOutput | None:
        """Return a specific historical analysis report version for a project."""
        state = self._projects.get(project_id.strip())
        if state is None:
            return None
        for report in state.reports:
            if report.analysis_version == version:
                return report
        return None

    def list_reports(self, project_id: str) -> list[ProjectReportSummary]:
        """Return concise summaries for every archived report version."""
        state = self._projects.get(project_id.strip())
        if state is None:
            return []
        return [
            ProjectReportSummary(
                report_version=report.analysis_version,
                analyzed_at=report.analyzed_at,
                summary=report.summary,
                clarity_score=report.clarity.overall_score,
                total_requirements=len(report.requirements),
                total_concepts=len(report.design.concepts),
                scope_changes_count=len(report.comparison.scope_changes),
                has_project_brief=report.project_brief is not None,
            )
            for report in state.reports
        ]

    def get_history(self, project_id: str) -> ProjectHistoryResponse | None:
        """Return full conversation history and all archived report summaries."""
        state = self._projects.get(project_id.strip())
        if state is None:
            return None
        return ProjectHistoryResponse(
            project_id=state.project_id,
            total_reports=len(state.reports),
            message_history=list(state.messages),
            reports=self.list_reports(state.project_id),
            latest_analysis=state.latest_analysis,
        )

    def save_design_suite(self, project_id: str, design: DesignSuite) -> DesignSuite:
        """Store or replace the active DesignSuite and sync the latest report snapshot."""
        with self._lock:
            state = self._get_or_create(project_id)
            state.design_suite = design
            if state.latest_analysis is not None:
                updated_latest = state.latest_analysis.model_copy(update={"design": design})
                state.latest_analysis = updated_latest
                state.reports = [
                    updated_latest
                    if report.analysis_version == updated_latest.analysis_version
                    else report
                    for report in state.reports
                ]
            self._persist()
            return design

    def get_design_suite(self, project_id: str) -> DesignSuite | None:
        """Return stored DesignSuite for a project, if present."""
        state = self._projects.get(project_id.strip())
        return state.design_suite if state else None

    def apply_design_concept_action(
        self, request: DesignConceptActionRequest
    ) -> DesignConcept:
        """Save, unsave, copy, edit, or reset edits on a stored design concept."""
        state = self._projects.get(request.project_id.strip())
        if state is None or state.design_suite is None:
            raise KeyError(
                f"No design suite found for project '{request.project_id}'."
            )

        updated_suite, affected_concept = apply_concept_action_to_suite(
            state.design_suite, request
        )
        self.save_design_suite(request.project_id, updated_suite)
        return affected_concept

    def update_deliverable_status(
        self, request: DeliverableStatusUpdateRequest
    ) -> DeliverableItem:
        """Update client_confirmed or freelancer_completed independently on a deliverable."""
        state = self._projects.get(request.project_id.strip())
        if state is None or state.latest_analysis is None:
            raise KeyError(
                f"No saved project analysis found for '{request.project_id}'."
            )

        deliverables = [
            item.model_copy(deep=True) for item in state.latest_analysis.deliverables
        ]
        target_idx = next(
            (i for i, item in enumerate(deliverables) if item.id == request.deliverable_id),
            None,
        )
        if target_idx is None:
            raise KeyError(
                f"Deliverable '{request.deliverable_id}' not found in project '{request.project_id}'."
            )

        current = deliverables[target_idx]
        updates: dict[str, object] = {}
        if request.client_confirmed is not None:
            updates["client_confirmed"] = request.client_confirmed
            if request.client_confirmed:
                updates["origin"] = "client_confirmed"
                if request.client_evidence is not None:
                    updates["client_evidence"] = [
                        *current.client_evidence,
                        request.client_evidence,
                    ]
        if request.freelancer_completed is not None:
            updates["freelancer_completed"] = request.freelancer_completed

        updated_item = DeliverableItem.model_validate({**current.model_dump(), **updates})
        deliverables[target_idx] = updated_item
        updated_latest = state.latest_analysis.model_copy(
            update={"deliverables": deliverables}
        )
        state.latest_analysis = updated_latest
        state.reports = [
            updated_latest
            if report.analysis_version == updated_latest.analysis_version
            else report
            for report in state.reports
        ]
        self._persist()
        return updated_item
