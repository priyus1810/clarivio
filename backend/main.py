"""CLARIVIO Python Backend API wired to the local CLARIVIO AI Engine.

Connects Backend endpoints (/api/...) to `ai_engine` (via HTTP microservice
when running, with automatic in-process fallback to ClarivioOrchestrator) while
preserving compatibility with existing Backend checklist, clarification, brief,
and design-selection endpoints.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response, status as http_status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import httpx

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

AVAILABLE_DESIGNS = [
    "Minimal & Clean",
    "Dark & Premium",
    "Creative & Colorful",
    "Corporate & Professional",
]


def _ensure_repo_root_on_path() -> None:
    """Allow importing ai_engine even when uvicorn starts inside backend/."""
    root_str = str(REPO_ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def _rewrite_image_urls(obj: Any) -> Any:
    """Rewrite ai_engine relative image URLs to Backend proxy routes."""
    if isinstance(obj, list):
        return [_rewrite_image_urls(item) for item in obj]
    if isinstance(obj, dict):
        updated: dict[str, Any] = {}
        for key, value in obj.items():
            if (
                key in ("image_url", "thumbnail_url")
                and isinstance(value, str)
                and (value.startswith("/projects/") or value.startswith("/design-templates/"))
            ):
                updated[key] = f"/api{value}"
            else:
                updated[key] = _rewrite_image_urls(value)
        return updated
    return obj


def _is_raw_or_generic_title(title: str | None) -> bool:
    cleaned = " ".join((title or "").split()).strip()
    if not cleaned:
        return True
    lower = cleaned.lower()
    if lower in {
        "untitled project",
        "project brief",
        "project overview",
        "new project",
        "client website",
        "client website project",
        "website project",
        "custom digital product",
        "budget expectation",
        "budget expectation project",
        "timeline requirement",
        "timeline requirement project",
    }:
        return True
    if cleaned.endswith("...") or len(cleaned) > 64:
        return True
    raw_starts = (
        "hi ",
        "hi,",
        "hi",
        "hello",
        "hey",
        "dear ",
        "i'm ",
        "im ",
        "i am ",
        "i need ",
        "we need ",
        "we want ",
        "looking for ",
        "can you ",
        "please ",
    )
    return lower == "hi" or any(lower.startswith(prefix) for prefix in raw_starts)


def _derive_clean_project_title(
    formatted: dict[str, Any],
    *,
    explicit_title: str | None = None,
    existing_title: str | None = None,
) -> str:
    brief_title = str(
        (formatted.get("project_brief") or {}).get("project_title") or ""
    ).strip()[:70]
    website_type = (
        ((formatted.get("design") or {}).get("intelligence") or {}).get("website_type")
        or ""
    ).strip()
    brief_goal = (
        (formatted.get("project_brief") or {}).get("project_type_and_goal") or ""
    ).split(":")[0].strip()
    candidate_ai = (website_type or brief_goal).strip()[:70]

    explicit_cleaned = (explicit_title or "").strip()
    if explicit_cleaned and not _is_raw_or_generic_title(explicit_cleaned):
        return explicit_cleaned[:70]

    formatted_title = str(formatted.get("project_title") or "").strip()[:70]
    for ai_candidate in (brief_title, formatted_title, candidate_ai):
        if ai_candidate and not _is_raw_or_generic_title(ai_candidate):
            return ai_candidate

    existing_cleaned = (existing_title or "").strip()
    if existing_cleaned and not _is_raw_or_generic_title(existing_cleaned):
        return existing_cleaned[:70]

    confirmed_titles = [
        str(req.get("title", "")).strip()
        for req in (formatted.get("requirements") or [])
        if req.get("status") == "confirmed"
        and req.get("title")
        and str(req.get("category") or "").lower() not in {"budget", "timeline", "constraints", "responsibilities"}
    ]
    if confirmed_titles and not _is_raw_or_generic_title(confirmed_titles[0]):
        return f"{confirmed_titles[0][:50]} Project"

    return "Project Overview"


def _extract_error_detail(response: httpx.Response) -> str:
    """Extract readable error details from an upstream FastAPI response."""
    try:
        payload = response.json()
        if isinstance(payload, dict) and "detail" in payload:
            return str(payload["detail"])
    except Exception:
        pass
    text = response.text.strip()
    return text or f"AI Engine returned HTTP {response.status_code}."


class AIEngineGateway:
    """Gateway connecting Backend endpoints to Clarivio AI Engine."""

    def __init__(
        self,
        *,
        ai_engine_url: str | None = None,
        mode: str | None = None,
        timeout_seconds: float | None = None,
        orchestrator: Any | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.ai_engine_url = (
            ai_engine_url or os.getenv("CLARIVIO_AI_URL", "http://127.0.0.1:8001")
        ).rstrip("/")
        raw_mode = (mode or os.getenv("CLARIVIO_AI_MODE", "auto")).strip().lower()
        if raw_mode not in {"auto", "http", "in_process"}:
            raw_mode = "auto"
        if raw_mode == "auto" and os.getenv("VERCEL"):
            raw_mode = "http"
        self.mode = raw_mode
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else float(os.getenv("CLARIVIO_AI_TIMEOUT", "600"))
        )
        self._orchestrator = orchestrator
        self._http_client = http_client
        self._fallback_active = False
        self.last_transport_used: str = (
            "in_process" if (orchestrator is not None or self.mode == "in_process") else "http"
        )

    def _get_orchestrator(self) -> Any:
        if self._orchestrator is None:
            _ensure_repo_root_on_path()
            from ai_engine.orchestrator import ClarivioOrchestrator

            self._orchestrator = ClarivioOrchestrator()
        return self._orchestrator

    def _build_timeout(self) -> httpx.Timeout:
        return httpx.Timeout(
            timeout=self.timeout_seconds,
            connect=2.5,
            read=self.timeout_seconds,
            write=30.0,
            pool=30.0,
        )

    def _http_request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        cleaned_params = (
            {k: v for k, v in params.items() if v is not None} if params else None
        )
        try:
            if self._http_client is not None:
                response = self._http_client.request(
                    method,
                    path,
                    json=json_body,
                    params=cleaned_params,
                )
            else:
                with httpx.Client(
                    base_url=self.ai_engine_url,
                    timeout=self._build_timeout(),
                ) as client:
                    response = client.request(
                        method,
                        path,
                        json=json_body,
                        params=cleaned_params,
                    )
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=504,
                detail=f"AI Engine request timed out ({path}): {exc}",
            ) from exc

        if response.status_code >= 400:
            raise HTTPException(
                status_code=response.status_code,
                detail=_extract_error_detail(response),
            )
        return response

    def _call_http_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = self._http_request(
            method, path, json_body=json_body, params=params
        )
        self.last_transport_used = "http"
        return response.json()

    def _run_in_process(self, fn: Callable[[Any], Any]) -> Any:
        _ensure_repo_root_on_path()
        from pydantic import ValidationError
        from ai_engine.model import (
            ModelNotAvailableError,
            OllamaConnectionError,
            OllamaTimeoutError,
            StructuredOutputError,
        )

        orchestrator = self._get_orchestrator()
        try:
            result = fn(orchestrator)
            self.last_transport_used = "in_process"
            return result
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except OllamaTimeoutError as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except (OllamaConnectionError, ModelNotAvailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except StructuredOutputError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    def _dispatch(
        self,
        http_fn: Callable[[], Any],
        local_fn: Callable[[Any], Any],
    ) -> Any:
        if self.mode == "in_process" or self._fallback_active or (
            self._orchestrator is not None and self._http_client is None and self.mode == "auto"
        ):
            return self._run_in_process(local_fn)

        if self.mode == "http":
            try:
                return http_fn()
            except httpx.ConnectError as exc:
                raise HTTPException(
                    status_code=503,
                    detail=f"Cannot connect to AI Engine at {self.ai_engine_url}: {exc}",
                ) from exc

        try:
            return http_fn()
        except httpx.ConnectError:
            self._fallback_active = True
            return self._run_in_process(local_fn)

    def _to_dict(self, model_or_dict: Any) -> dict[str, Any]:
        if isinstance(model_or_dict, BaseModel):
            return model_or_dict.model_dump(mode="json")
        return dict(model_or_dict)

    def health(self) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            details = orch.health_check(require_model=True)
            return {"status": "ok", **details}

        return self._dispatch(
            lambda: self._call_http_json("GET", "/health"),
            _local,
        )

    def analyze(
        self,
        payload: dict[str, Any],
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            _ensure_repo_root_on_path()
            from ai_engine.schemas import AnalyzeProjectRequest

            req = AnalyzeProjectRequest.model_validate(payload)
            return self._to_dict(orch.analyze_project(req, on_progress=on_progress))

        return self._dispatch(
            lambda: self._call_http_json("POST", "/analyze", json_body=payload),
            _local,
        )

    def get_project(self, project_id: str) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            result = orch.get_project_analysis(project_id)
            if result is None:
                raise KeyError(f"No analysis found for project '{project_id}'.")
            return self._to_dict(result)

        return self._dispatch(
            lambda: self._call_http_json("GET", f"/projects/{project_id}"),
            _local,
        )

    def get_brief(
        self, project_id: str, *, version: int | None = None
    ) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            brief = orch.get_project_brief(project_id, version=version)
            if brief is None:
                raise KeyError(f"No project brief found for project '{project_id}'.")
            return self._to_dict(brief)

        return self._dispatch(
            lambda: self._call_http_json(
                "GET", f"/projects/{project_id}/brief", params={"version": version}
            ),
            _local,
        )

    def get_history(self, project_id: str) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            history = orch.get_project_history(project_id)
            if history is None:
                raise KeyError(f"No history found for project '{project_id}'.")
            return self._to_dict(history)

        return self._dispatch(
            lambda: self._call_http_json("GET", f"/projects/{project_id}/history"),
            _local,
        )

    def get_report_version(self, project_id: str, version: int) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            report = orch.get_project_report_version(project_id, version)
            if report is None:
                raise KeyError(
                    f"Report version {version} not found for project '{project_id}'."
                )
            return self._to_dict(report)

        return self._dispatch(
            lambda: self._call_http_json(
                "GET", f"/projects/{project_id}/reports/{version}"
            ),
            _local,
        )

    def show_more_designs(
        self,
        payload: dict[str, Any],
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            _ensure_repo_root_on_path()
            from ai_engine.schemas import ShowMoreDesignsRequest

            req = ShowMoreDesignsRequest.model_validate(payload)
            return self._to_dict(
                orch.show_more_designs(req, on_progress=on_progress)
            )

        return self._dispatch(
            lambda: self._call_http_json(
                "POST", "/design-concepts/more", json_body=payload
            ),
            _local,
        )

    def design_concept_action(self, payload: dict[str, Any]) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            _ensure_repo_root_on_path()
            from ai_engine.schemas import DesignConceptActionRequest

            req = DesignConceptActionRequest.model_validate(payload)
            return self._to_dict(orch.handle_design_concept_action(req))

        return self._dispatch(
            lambda: self._call_http_json(
                "POST", "/design-concepts/action", json_body=payload
            ),
            _local,
        )

    def get_design_preview(self, project_id: str, concept_id: str) -> dict[str, Any]:
        return self._dispatch(
            lambda: self._call_http_json(
                "GET", f"/projects/{project_id}/designs/{concept_id}/preview"
            ),
            lambda orch: self._to_dict(orch.get_design_preview(project_id, concept_id)),
        )

    def get_design_image(self, project_id: str, concept_id: str) -> tuple[bytes, str]:
        def _http() -> tuple[bytes, str]:
            response = self._http_request(
                "GET", f"/projects/{project_id}/designs/{concept_id}/image"
            )
            self.last_transport_used = "http"
            media_type = response.headers.get("content-type", "image/png")
            return response.content, media_type

        def _local(orch: Any) -> tuple[bytes, str]:
            return orch.get_design_image_bytes(project_id, concept_id)

        return self._dispatch(_http, _local)

    def export_design_concept(self, project_id: str, concept_id: str) -> dict[str, Any]:
        return self._dispatch(
            lambda: self._call_http_json(
                "GET", f"/projects/{project_id}/designs/{concept_id}/export"
            ),
            lambda orch: self._to_dict(orch.export_design_concept(project_id, concept_id)),
        )

    def retry_design_image(
        self,
        project_id: str,
        concept_id: str,
        *,
        provider_overrides: dict[str, str] | None = None,
        design_suite: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if provider_overrides is not None:
            body["provider_overrides"] = provider_overrides
        if design_suite is not None:
            body["design_suite"] = design_suite
        return self._dispatch(
            lambda: self._call_http_json(
                "POST",
                f"/projects/{project_id}/designs/{concept_id}/retry-image",
                json_body=body if body else None,
            ),
            lambda orch: self._to_dict(
                orch.retry_design_concept_image(
                    project_id,
                    concept_id,
                    provider_overrides=provider_overrides,
                    design_suite=design_suite,
                )
            ),
        )

    def build_instant_intake(self, payload: dict[str, Any]) -> dict[str, Any]:
        msg_text = str(payload.get("new_message") or "").strip()
        msg_id = str(payload.get("message_id") or "msg_1")
        project_id = str(payload.get("project_id") or "pending")
        try:
            _ensure_repo_root_on_path()
            from ai_engine.agents.instant_intake import build_instant_intake_snapshot
            from ai_engine.schemas import AnalyzeProjectRequest, ClientMessage
        except ImportError:
            import re as _re

            history_msgs: list[dict[str, str]] = []
            for h_idx, h_item in enumerate(payload.get("message_history") or [], start=1):
                if isinstance(h_item, dict):
                    h_txt = str(h_item.get("text") or "").strip()
                    if h_txt:
                        history_msgs.append(
                            {
                                "message_id": str(h_item.get("message_id") or f"msg_{h_idx}"),
                                "sender": "freelancer" if h_item.get("sender") == "freelancer" else "client",
                                "text": h_txt,
                            }
                        )
            if msg_text and not any(m["text"].strip() == msg_text for m in history_msgs):
                history_msgs.append(
                    {
                        "message_id": f"msg_{len(history_msgs) + 1}" if history_msgs else msg_id,
                        "sender": "client",
                        "text": msg_text,
                    }
                )
            combined_client_text = " ".join(
                m["text"] for m in history_msgs if m["sender"] == "client"
            ) or msg_text

            sentences = [
                s.strip()
                for s in _re.split(r"(?<=[.!?])\s+|\n+", combined_client_text)
                if s.strip()
            ]
            confirmed: list[dict[str, Any]] = []
            unclear: list[dict[str, Any]] = []
            vague_words: list[dict[str, Any]] = []
            vague_terms = (
                "simple",
                "attractive",
                "modern",
                "clean",
                "nice",
                "as soon as possible",
                "asap",
                "popular",
                "major",
                "unique",
                "fast",
            )
            budget_re = _re.compile(
                r"(?:\bbudget\b|(?:₹|\$|€|£)\s*\d|\b(?:rs\.?|inr|usd|eur|gbp)\s*\d|\b\d+\s*(?:rs\.?|inr|usd|eur|gbp|dollars|rupees)\b)",
                _re.IGNORECASE,
            )
            timeline_re = _re.compile(
                r"(?:\b(?:timeline|deadline|launch|delivery)\b|\b\d+\s*(?:days?|weeks?|months?)\b|\bwithin\s+\d+\s+(?:days?|weeks?|months?)\b)",
                _re.IGNORECASE,
            )
            constraints_re = _re.compile(
                r"\b(?:wordpress|shopify|react|next\.?js|stripe|razorpay|paypal|ios|android|mobile|responsive|seo|hosting|cms|api)\b",
                _re.IGNORECASE,
            )
            content_re = _re.compile(
                r"\b(?:logo|copy|copywriting|content|photos|images|photography|branding|videos)\b",
                _re.IGNORECASE,
            )
            resp_re = _re.compile(
                r"\b(?:hosting|deploy|deployment|maintenance|maintain|domain|approvals?)\b",
                _re.IGNORECASE,
            )
            budget_ev: list[dict[str, str]] = []
            timeline_ev: list[dict[str, str]] = []
            feat_evs: list[dict[str, str]] = []
            constraint_ev: list[dict[str, str]] = []
            content_ev: list[dict[str, str]] = []
            resp_ev: list[dict[str, str]] = []

            for idx, sent in enumerate(sentences[:8]):
                lower_s = sent.lower()
                ev = [{"message_id": msg_id, "quote": sent}]
                is_budget = bool(budget_re.search(sent))
                is_timeline = bool(timeline_re.search(sent))
                if is_budget:
                    budget_ev.extend(ev)
                    confirmed.append(
                        {
                            "id": f"req_inst_budget_{idx}",
                            "category": "budget",
                            "title": "Budget Expectation",
                            "description": sent,
                            "status": "confirmed",
                            "evidence": ev,
                        }
                    )
                elif is_timeline:
                    timeline_ev.extend(ev)
                    confirmed.append(
                        {
                            "id": f"req_inst_time_{idx}",
                            "category": "timeline",
                            "title": "Timeline Target",
                            "description": sent,
                            "status": "confirmed",
                            "evidence": ev,
                        }
                    )
                else:
                    feat_evs.extend(ev)
                    feat_split_re = _re.compile(
                        r"\b(?:where\s+(?:users?|patients?|customers?|clients?|doctors?|students?|visitors?)\s+can|to\s+|with\s+|including\s+|featuring\s+)\s*(.+)",
                        _re.IGNORECASE,
                    )
                    m_clause = feat_split_re.search(sent)
                    segment = (m_clause.group(1) if m_clause else sent).strip(" .!?")
                    raw_parts = _re.split(r"\s*,\s*(?:and\s+)?|\s+\band\b\s+", segment)
                    added_atomic = False
                    for part in raw_parts:
                        p_clean = part.strip(" .,;:-")
                        p_clean = _re.sub(
                            r"^(?:it\s+should\s+also\s+allow\s+(?:\w+\s+to\s+)?|also\s+allow\s+(?:\w+\s+to\s+)?|i\s+need\s+(?:a|an|the)?\s*|we\s+need\s+(?:a|an|the)?\s*|users?\s+should\s+be\s+able\s+to\s+)",
                            "",
                            p_clean,
                            flags=_re.IGNORECASE,
                        ).strip(" .,;:-")
                        words = p_clean.split()
                        if 2 <= len(words) <= 8:
                            title_case = " ".join(w[:1].upper() + w[1:] for w in words[:5])
                            confirmed.append(
                                {
                                    "id": f"req_inst_feat_{idx}_{len(confirmed)}",
                                    "category": "features",
                                    "title": title_case,
                                    "description": sent,
                                    "status": "confirmed",
                                    "evidence": [{"message_id": msg_id, "quote": p_clean if p_clean in sent else sent}],
                                }
                            )
                            added_atomic = True
                    if not added_atomic:
                        confirmed.append(
                            {
                                "id": f"req_inst_feat_{idx}",
                                "category": "features",
                                "title": sent[:72] + ("..." if len(sent) > 72 else ""),
                                "description": sent,
                                "status": "confirmed",
                                "evidence": ev,
                            }
                        )
                if constraints_re.search(sent):
                    constraint_ev.extend(ev)
                if content_re.search(sent):
                    content_ev.extend(ev)
                if resp_re.search(sent):
                    resp_ev.extend(ev)

                for vt in vague_terms:
                    if _re.search(rf"\b{_re.escape(vt)}\b", lower_s):
                        unclear.append(
                            {
                                "id": f"req_inst_unclear_{idx}_{vt.replace(' ', '_')}",
                                "category": "design" if vt in {"simple", "attractive", "modern", "clean", "unique"} else "features",
                                "title": f"Clarify '{vt}'",
                                "description": sent,
                                "status": "unclear",
                                "evidence": ev,
                            }
                        )
                        vague_words.append(
                            {
                                "term": vt,
                                "why_vague": f"'{vt}' is subjective and needs measurable criteria.",
                                "clarification_needed": f"Ask the client what '{vt}' means specifically.",
                                "source_quote": {"message_id": msg_id, "quote": sent},
                            }
                        )
                        break

            present_cats = {r["category"] for r in confirmed}
            missing = []
            for mcat, mtitle in (
                ("budget", "Confirmed Budget Scope"),
                ("timeline", "Delivery Timeline & Milestones"),
                ("constraints", "Technical & Hosting Constraints"),
                ("content", "Brand Assets & Copy Responsibility"),
                ("responsibilities", "Client vs Freelancer Responsibilities"),
            ):
                if mcat not in present_cats:
                    missing.append(
                        {
                            "id": f"req_inst_miss_{mcat}",
                            "category": mcat,
                            "title": mtitle,
                            "description": "Not specified in initial client message.",
                            "status": "missing",
                            "evidence": [],
                        }
                    )

            all_reqs = confirmed + unclear + missing
            lower_all = combined_client_text.lower()
            domain_titles = (
                ("bakery", ("Bakery Storefront Website", "ecommerce")),
                ("cafe", ("Cafe & Bakery Website", "restaurant")),
                ("restaurant", ("Restaurant Website", "restaurant")),
                ("real estate", ("Real Estate Listing Portal", "realestate")),
                ("property", ("Real Estate Listing Portal", "realestate")),
                ("properties", ("Real Estate Listing Portal", "realestate")),
                ("renting", ("Real Estate Listing Portal", "realestate")),
                ("rental", ("Real Estate Listing Portal", "realestate")),
                ("dental", ("Dental Clinic Website", "healthcare")),
                ("hospital", ("Healthcare Appointment Platform", "healthcare")),
                ("clinic", ("Healthcare Appointment Platform", "healthcare")),
                ("doctor", ("Healthcare Appointment Platform", "healthcare")),
                ("patient", ("Healthcare Appointment Platform", "healthcare")),
                ("appointment", ("Healthcare Appointment Platform", "healthcare")),
                ("clothing", ("Clothing Storefront Website", "ecommerce")),
                ("fashion", ("Fashion E-Commerce Store", "ecommerce")),
                ("ecommerce", ("E-Commerce Storefront", "ecommerce")),
                ("e-commerce", ("E-Commerce Storefront", "ecommerce")),
                ("shopping", ("Online Shopping Storefront", "ecommerce")),
                ("fitness", ("Fitness App & Workout Tracker", "fitness")),
                ("workout", ("Fitness App & Workout Tracker", "fitness")),
                ("education", ("Education & Learning Platform", "education")),
                ("event", ("Event Management Website", "agency")),
                ("portfolio", ("Portfolio Showcase Website", "portfolio")),
                ("saas", ("SaaS Web Application", "saas")),
                ("dashboard", ("Dashboard Web Application", "saas")),
                ("mobile app", ("Mobile Application", "saas")),
            )
            inferred_title, inferred_cat = next(
                (pair for kw, pair in domain_titles if kw in lower_all),
                ("Custom Digital Website", "saas"),
            )
            clean_lead = _re.sub(
                r"^\s*(?:hi|hello|hey|dear\s+\w+|greetings)[,!.\s:-]+",
                "",
                " ".join((msg_text or combined_client_text).split()),
                flags=_re.IGNORECASE,
            ).strip()
            lead_sents = [
                s.strip() for s in _re.split(r"(?<=[.!?])\s+", clean_lead) if s.strip()
            ]
            lead_snippet = " ".join(lead_sents[:2]) if lead_sents else clean_lead
            if len(lead_snippet) > 210:
                lead_snippet = lead_snippet[:207].rsplit(" ", 1)[0] + "..."
            summary_text = (
                f"{inferred_title}: {lead_snippet}"
                if lead_snippet and not lead_snippet.lower().startswith(inferred_title.lower())
                else (lead_snippet or inferred_title)
            )

            feat_score = 75 if len(feat_evs) >= 2 else (55 if feat_evs else 15)
            dim_specs = [
                (
                    "features",
                    feat_score,
                    [r["title"] for r in confirmed if r["category"] == "features"][:3],
                    ["Confirm detailed edge cases and user interactions"] if feat_score < 85 else [],
                    feat_evs[:2],
                ),
                (
                    "constraints",
                    55 if constraint_ev else 0,
                    [constraint_ev[0]["quote"][:80]] if constraint_ev else [],
                    ["Confirm hosting platform and integration requirements"] if constraint_ev else ["No hosting, tech stack, or integration constraints stated"],
                    constraint_ev[:1],
                ),
                (
                    "budget",
                    80 if budget_ev else 0,
                    [budget_ev[0]["quote"][:80]] if budget_ev else [],
                    [] if budget_ev else ["No budget ceiling provided"],
                    budget_ev[:1],
                ),
                (
                    "timeline",
                    80 if timeline_ev else 0,
                    [timeline_ev[0]["quote"][:80]] if timeline_ev else [],
                    [] if timeline_ev else ["No target launch date provided"],
                    timeline_ev[:1],
                ),
                (
                    "content",
                    55 if content_ev else 0,
                    [content_ev[0]["quote"][:80]] if content_ev else [],
                    ["Confirm copy and media asset ownership"] if content_ev else ["Brand copy and media asset ownership not mentioned"],
                    content_ev[:1],
                ),
                (
                    "responsibilities",
                    55 if resp_ev else 0,
                    [resp_ev[0]["quote"][:80]] if resp_ev else [],
                    [] if resp_ev else ["Approval, deployment, and maintenance roles not mentioned"],
                    resp_ev[:1],
                ),
            ]
            dimensions = []
            for d_name, d_score, d_facts, d_gaps, d_ev in dim_specs:
                if not d_ev:
                    d_score = 0
                    d_facts = []
                d_level = "clear" if d_score >= 70 else ("partial" if d_score >= 30 else "missing")
                dimensions.append(
                    {
                        "dimension": d_name,
                        "score": d_score,
                        "level": d_level,
                        "confirmed_facts": d_facts,
                        "gaps": d_gaps,
                        "evidence": d_ev,
                    }
                )
            overall_score = round(sum(d["score"] for d in dimensions) / len(dimensions))
            overall_level = (
                "clear" if overall_score >= 70 else ("partial" if overall_score >= 30 else "missing")
            )

            fast_questions: list[dict[str, Any]] = [
                {
                    "id": "q_1",
                    "target_area": "features",
                    "question": f"For the {inferred_title.lower()}, what specific user steps or screens are top priority for launch?",
                    "why_it_matters": "Defines exact functional scope and launch priorities.",
                    "priority": "high",
                    "origin": "ai_suggestion",
                }
            ]
            if not budget_ev:
                fast_questions.append(
                    {
                        "id": f"q_{len(fast_questions) + 1}",
                        "target_area": "budget",
                        "question": f"What target budget range have you allocated for this {inferred_title.lower()}?",
                        "why_it_matters": "Aligns implementation depth with approved budget.",
                        "priority": "high",
                        "origin": "ai_suggestion",
                    }
                )
            if not timeline_ev:
                fast_questions.append(
                    {
                        "id": f"q_{len(fast_questions) + 1}",
                        "target_area": "timeline",
                        "question": "What target launch date or milestone schedule are you working toward?",
                        "why_it_matters": "Establishes realistic delivery milestones and review dates.",
                        "priority": "high",
                        "origin": "ai_suggestion",
                    }
                )
            if vague_words:
                vw_sample = ", ".join(f"'{v['term']}'" for v in vague_words[:2])
                fast_questions.append(
                    {
                        "id": f"q_{len(fast_questions) + 1}",
                        "target_area": "design",
                        "question": f"You described {vw_sample} — can you share 1-2 reference apps or sites matching that look?",
                        "why_it_matters": "Clarifies subjective style expectations upfront.",
                        "priority": "medium",
                        "origin": "ai_suggestion",
                    }
                )

            fast_deliverables = [
                {
                    "id": f"deliv_{idx + 1}",
                    "title": r["title"],
                    "description": f"Verify client requirement: {r['description'][:110]}",
                    "category": r["category"],
                    "client_confirmed": True,
                    "freelancer_completed": False,
                    "origin": "client_confirmed",
                    "client_evidence": r["evidence"],
                }
                for idx, r in enumerate(confirmed[:4])
            ]
            if not budget_ev:
                fast_deliverables.append(
                    {
                        "id": f"deliv_{len(fast_deliverables) + 1}",
                        "title": "Confirm Budget Range & Payment Terms",
                        "description": "Verify client-approved budget limit and milestone payment schedule.",
                        "category": "budget",
                        "client_confirmed": False,
                        "freelancer_completed": False,
                        "origin": "ai_suggested",
                        "client_evidence": [],
                    }
                )
            if not timeline_ev:
                fast_deliverables.append(
                    {
                        "id": f"deliv_{len(fast_deliverables) + 1}",
                        "title": "Confirm Launch Date & Review Checkpoints",
                        "description": "Verify target delivery deadline and client feedback windows.",
                        "category": "timeline",
                        "client_confirmed": False,
                        "freelancer_completed": False,
                        "origin": "ai_suggested",
                        "client_evidence": [],
                    }
                )

            default_palette = {
                "primary_hex": "#6D1F35",
                "secondary_hex": "#F4EDE6",
                "accent_hex": "#B84A62",
                "background_hex": "#FAF7F2",
                "text_hex": "#1A1615",
                "mood_explanation": f"Editorial warm palette tailored for {inferred_title}.",
            }
            default_typo = {
                "heading_font": "Cormorant Garamond",
                "body_font": "Inter",
                "pairing_rationale": "Expressive serif display paired with legible sans-serif UI.",
            }
            slugs = (
                ("split_editorial", "Split Editorial Showcase"),
                ("minimal_clean", "Clean Modern System"),
                ("bento_mosaic", "Modular Feature Grid"),
                ("action_widget", "Focused Conversion Flow"),
                ("brand_moodboard", "Brand Identity Board"),
            )
            curated_concepts = [
                {
                    "concept_id": f"concept_{idx + 1}",
                    "name": f"{inferred_title.split()[0]} {c_title}",
                    "fit_reason": f"Structured visual layout tailored for {inferred_title}.",
                    "layout_architecture": slug,
                    "design_category": inferred_title,
                    "visual_style_summary": c_title,
                    "layout_blueprint": ["Hero Header", "Core Features", "Social Proof", "Action CTA"],
                    "color_palette": default_palette,
                    "typography": default_typo,
                    "style_tags": ["curated", slug.replace("_", "-")],
                    "prompt_or_template_notes": f"Instant preview layout for {inferred_title}.",
                    "image_status": "generated",
                    "image_url": f"/design-templates/{inferred_cat}/{slug}.svg",
                    "thumbnail_url": f"/design-templates/{inferred_cat}/{slug}.svg",
                    "image_mime_type": "image/svg+xml",
                    "image_generator_model": f"curated_template:{inferred_cat}:{slug}",
                    "image_source": "curated_template",
                    "is_curated_template": True,
                    "template_key": f"{inferred_cat}:{slug}",
                    "ai_image_state": "idle",
                    "relevance_rank": idx + 1,
                    "batch_number": 1,
                }
                for idx, (slug, c_title) in enumerate(slugs)
            ]

            return {
                "project_id": project_id,
                "project_title": inferred_title,
                "is_instant_partial": True,
                "analysis_version": max(1, len(history_msgs)),
                "summary": summary_text,
                "message_history": history_msgs
                or [{"message_id": msg_id, "sender": "client", "text": msg_text}],
                "requirements": all_reqs,
                "clarity": {
                    "overall_score": overall_score,
                    "overall_level": overall_level,
                    "dimensions": dimensions,
                },
                "vague_words": vague_words,
                "contradictions": [],
                "deliverables": fast_deliverables,
                "clarification_questions": fast_questions,
                "freelancer_suggestions": [],
                "design": {
                    "intelligence": {
                        "website_type": inferred_title,
                        "primary_purpose": f"Present core {inferred_title.lower()} offerings and guide visitors cleanly.",
                        "target_audience": "Prospective clients and end users",
                        "key_user_actions": [r["title"] for r in confirmed if r["category"] == "features"][:4]
                        or ["Explore offerings", "Submit inquiry"],
                    },
                    "recommendations": {
                        "layout_structure": ["Hero Header", "Core Features", "Trust & Social Proof", "Contact / CTA"],
                        "color_palette": default_palette,
                        "typography": default_typo,
                        "visual_style_direction": f"Clean editorial hierarchy adapted for {inferred_title}.",
                        "ui_components_to_prioritize": ["Primary Navigation", "Feature Cards", "Interactive Form"],
                    },
                    "concepts": curated_concepts,
                },
                "project_brief": None,
                "comparison": None,
            }

        if (
            self.mode == "in_process"
            or self._fallback_active
            or (self._orchestrator is not None and self._http_client is None)
        ):
            req = AnalyzeProjectRequest.model_validate(payload)
            return self._get_orchestrator().build_instant_intake(req)

        return build_instant_intake_snapshot(
            project_id=project_id,
            full_history=[ClientMessage(message_id=msg_id, sender="client", text=msg_text)],
        )

    def build_cache_key(self, payload: dict[str, Any]) -> str:
        if (
            self.mode == "in_process"
            or self._fallback_active
            or (self._orchestrator is not None and self._http_client is None)
        ):
            _ensure_repo_root_on_path()
            from ai_engine.schemas import AnalyzeProjectRequest

            req = AnalyzeProjectRequest.model_validate(payload)
            return self._get_orchestrator().build_cache_key(req)
        canonical = " ".join(str(payload.get("new_message") or "").split()).lower()
        return hashlib.sha256(f"http:{canonical}".encode("utf-8")).hexdigest()

    def rehydrate_cached_output(
        self, payload: dict[str, Any], cached_dict: dict[str, Any]
    ) -> dict[str, Any] | None:
        if (
            self.mode == "in_process"
            or self._fallback_active
            or (self._orchestrator is not None and self._http_client is None)
        ):
            _ensure_repo_root_on_path()
            from ai_engine.schemas import AnalyzeProjectRequest

            req = AnalyzeProjectRequest.model_validate(payload)
            rebound = self._get_orchestrator().rehydrate_cached_output(req, cached_dict)
            return self._to_dict(rebound)
        return None

    def warmup_model(self) -> None:
        if self.mode == "http" or self._http_client is not None:
            return
        try:
            self._get_orchestrator().model_client.preload_model()
        except Exception:
            pass

    def update_deliverable_status(self, payload: dict[str, Any]) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            _ensure_repo_root_on_path()
            from ai_engine.schemas import DeliverableStatusUpdateRequest

            req = DeliverableStatusUpdateRequest.model_validate(payload)
            return self._to_dict(orch.update_deliverable_status(req))

        return self._dispatch(
            lambda: self._call_http_json(
                "POST", "/deliverables/status", json_body=payload
            ),
            _local,
        )

    def reanalyze(
        self,
        payload: dict[str, Any],
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            _ensure_repo_root_on_path()
            from ai_engine.schemas import ReanalyzeProjectRequest

            req = ReanalyzeProjectRequest.model_validate(payload)
            return self._to_dict(orch.reanalyze_project(req, on_progress=on_progress))

        return self._dispatch(
            lambda: self._call_http_json("POST", "/reanalyze", json_body=payload),
            _local,
        )

    def refresh_section(
        self, project_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        def _local(orch: Any) -> dict[str, Any]:
            _ensure_repo_root_on_path()
            from ai_engine.schemas import RefreshSectionRequest

            req = RefreshSectionRequest.model_validate(
                {"project_id": project_id, **payload}
            )
            return self._to_dict(orch.refresh_section(req))

        return self._dispatch(
            lambda: self._call_http_json(
                "POST",
                f"/projects/{project_id}/refresh-section",
                json_body=payload,
            ),
            _local,
        )


def _format_analysis_response(
    ai_output: dict[str, Any],
    *,
    latest_message: str | None = None,
) -> dict[str, Any]:
    """Attach legacy Backend convenience keys alongside full 6-page AI fields."""
    rewritten = _rewrite_image_urls(ai_output)
    requirements = rewritten.get("requirements") or []
    messages = rewritten.get("message_history") or []
    resolved_message = (
        latest_message
        or (messages[-1]["text"] if messages else "")
    )

    confirmed: list[str] = []
    unclear: list[str] = []
    missing: list[str] = []
    evidence: list[dict[str, Any]] = []

    for req in requirements:
        status = req.get("status")
        title = req.get("title", "")
        if status == "confirmed":
            confirmed.append(title)
        elif status == "unclear":
            unclear.append(title)
        elif status == "missing":
            missing.append(title)

        for ev in req.get("evidence") or []:
            evidence.append(
                {
                    "requirement_id": req.get("id"),
                    "requirement": title,
                    "status": status,
                    "message_id": ev.get("message_id"),
                    "source": ev.get("quote"),
                    "note": ev.get("note"),
                }
            )

    questions = [
        item.get("question", "")
        for item in (rewritten.get("clarification_questions") or [])
        if item.get("question")
    ]

    return {
        **rewritten,
        "id": rewritten["project_id"],
        "message": resolved_message,
        "confirmed": confirmed,
        "unclear": unclear,
        "missing": missing,
        "evidence": evidence,
        "questions": questions,
        "created_at": rewritten.get("analyzed_at", datetime.now(timezone.utc).isoformat()),
    }


class ClientRequest(BaseModel):
    """Input payload for /api/analyze supporting both simple and follow-up calls."""

    project_id: str | None = None
    user_id: str | None = None
    project_title: str | None = None
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    message: str | None = None
    new_message: str | None = None
    message_id: str | None = None
    message_history: list[dict[str, Any]] = Field(default_factory=list)
    regenerate_design: bool = False
    generate_images: bool = True
    force_refresh: bool = False
    ai_preferences: dict[str, Any] | None = None


class BackendReanalyzeRequest(BaseModel):
    """Re-analyse a saved project from its original messages into a new version."""

    project_id: str | None = None
    user_id: str | None = None
    generate_images: bool = True
    preserve_user_edits: bool = True
    ai_preferences: dict[str, Any] | None = None
    message_history: list[dict[str, Any]] = Field(default_factory=list)


class BackendRefreshSectionRequest(BaseModel):
    """Refresh an individual section without re-running unrelated agents."""

    section: Literal[
        "summary",
        "classification",
        "evidence",
        "vague_terms",
        "clarity",
        "questions",
        "checklist",
        "visual_resources",
        "project_brief",
    ]
    generate_images: bool = True
    preserve_user_edits: bool = True
    ai_preferences: dict[str, Any] | None = None
    message_history: list[dict[str, Any]] = Field(default_factory=list)


class SignUpRequest(BaseModel):
    """User registration request payload matching AuthPage."""

    fullName: str = Field(..., min_length=1)
    username: str = Field(..., min_length=1)
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    contactNumber: str = ""


class LoginRequest(BaseModel):
    """User login request payload matching AuthPage."""

    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    credentialToken: str | None = None


class GuestAuthRequest(BaseModel):
    """Guest session request payload."""

    user_id: str = "guest"


class UserProfileUpdateRequest(BaseModel):
    """User profile/theme/language update payload matching SettingsPage & ProfileModal."""

    fullName: str | None = None
    username: str | None = None
    email: str | None = None
    contactNumber: str | None = None
    profilePicture: str | None = None
    preferredLanguage: str | None = None
    themePreference: str | None = None


class UserPreferencesUpdateRequest(BaseModel):
    """Extended user AI & Appearance settings persisted cleanly per user."""

    ai: dict[str, Any] | None = None
    appearance: dict[str, Any] | None = None


class ChangePasswordRequest(BaseModel):
    """Authenticated password update payload."""

    currentPassword: str = Field(..., min_length=1)
    newPassword: str = Field(..., min_length=6)


class DeleteAccountRequest(BaseModel):
    """Confirmed account deletion payload."""

    password: str = Field(..., min_length=1)


class IntegrationConnectRequest(BaseModel):
    """Server-only API credential or endpoint payload for supported providers."""

    credential: str = Field(..., min_length=1)


class ProjectMetadataUpdateRequest(BaseModel):
    """Update user-facing project metadata (status, title, attachments)."""

    user_id: str | None = None
    project_title: str | None = None
    status: str | None = None
    attachments: list[dict[str, Any]] | None = None


class ChecklistItem(BaseModel):
    """Deliverable checklist row supporting dual client/freelancer status flags."""

    id: str
    title: str
    description: str | None = None
    category: str | None = None
    client_confirmed: bool = False
    freelancer_completed: bool = False
    origin: str | None = None


class ChecklistRequest(BaseModel):
    """Input payload to save or update a project's deliverables checklist."""

    project_id: str = Field(..., min_length=1)
    items: list[ChecklistItem]


class DeliverableStatusRequest(BaseModel):
    """Input payload to toggle client confirmation or freelancer completion."""

    project_id: str = Field(..., min_length=1)
    deliverable_id: str = Field(..., min_length=1)
    client_confirmed: bool | None = None
    freelancer_completed: bool | None = None
    client_evidence: dict[str, Any] | None = None


class DesignSelectionRequest(BaseModel):
    """Select an AI concept ID or style label for a project."""

    project_id: str = Field(..., min_length=1)
    selected_style: str | None = None
    concept_id: str | None = None


class BackendShowMoreDesignsRequest(BaseModel):
    """Request 5 additional unique AI visual concepts and real preview images."""

    project_id: str = Field(..., min_length=1)
    count: int = Field(default=5, ge=1, le=10)
    report_version: int | None = None
    generate_images: bool = True
    ai_preferences: dict[str, Any] | None = None


class BackendRetryDesignImageRequest(BaseModel):
    """Optional payload when retrying/generating a single design concept image."""

    design_suite: dict[str, Any] | None = None


class BackendDesignActionRequest(BaseModel):
    """Save, unsave, copy, edit, or reset edits on a visual design concept."""

    project_id: str = Field(..., min_length=1)
    concept_id: str = Field(..., min_length=1)
    action: Literal["save", "unsave", "copy", "edit", "reset_edits"]
    name: str | None = None
    fit_reason: str | None = None
    layout_blueprint: list[str] | None = None
    color_palette: dict[str, Any] | None = None
    typography: dict[str, Any] | None = None
    style_tags: list[str] | None = None
    prompt_or_template_notes: str | None = None


class ClarificationAnswer(BaseModel):
    """Single answered clarification question from the client."""

    question: str
    answer: str


class ClarificationRequest(BaseModel):
    """Save client clarification answers and optionally re-run AI analysis."""

    project_id: str = Field(..., min_length=1)
    user_id: str | None = None
    answers: list[ClarificationAnswer]
    reanalyze: bool = False
    generate_images: bool = False
    ai_preferences: dict[str, Any] | None = None


class ProjectBriefRequest(BaseModel):
    """Save custom edits or overrides to a project brief."""

    project_id: str = Field(..., min_length=1)
    brief: dict[str, Any]


class _SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window limiter for auth and heavy AI routes."""

    def __init__(self, *, max_requests: int = 30, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1.0, window_seconds)
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = {}

    def check(self, key: str) -> None:
        if os.getenv("CLARIVIO_DISABLE_RATE_LIMIT", "0").strip() == "1":
            return
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            recent = [ts for ts in self._hits.get(key, []) if ts > cutoff]
            if len(recent) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please wait briefly before retrying.",
                )
            recent.append(now)
            self._hits[key] = recent


class BackgroundJobManager:
    """Persistent-backed async worker streaming progressive stages without HTTP timeouts."""

    def __init__(self, max_workers: int = 1, store: Any | None = None) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="clarivio-job"
        )
        self._store = store
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def _persist_locked(self, job: dict[str, Any]) -> None:
        if self._store is None or not hasattr(self._store, "upsert_background_job"):
            return
        try:
            self._store.upsert_background_job(
                dict(job), user_id=str(job.get("user_id") or "")
            )
        except Exception:
            pass

    def submit(
        self,
        *,
        job_type: str,
        project_id: str,
        fn: Callable[..., dict[str, Any]],
        user_id: str = "",
        initial_stage: str = "Queued for processing",
        initial_stage_key: str = "queued",
        initial_ready_stages: list[str] | None = None,
        initial_pending_pages: list[str] | None = None,
        initial_partial_result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        job_id = f"job_{uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        record: dict[str, Any] = {
            "job_id": job_id,
            "user_id": user_id,
            "job_type": job_type,
            "project_id": project_id,
            "status": "queued",
            "stage": initial_stage,
            "stage_key": initial_stage_key,
            "ready_stages": list(initial_ready_stages or []),
            "pending_pages": list(initial_pending_pages or []),
            "image_progress": None,
            "partial_result": initial_partial_result,
            "result": None,
            "error": None,
            "error_status": None,
            "cancelled": False,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._jobs[job_id] = record
            self._persist_locked(record)

        def _update_progress(event: dict[str, Any]) -> None:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None or job.get("cancelled"):
                    return
                if event.get("message"):
                    job["stage"] = str(event["message"])
                if event.get("stage"):
                    job["stage_key"] = str(event["stage"])
                if "ready_stages" in event:
                    job["ready_stages"] = list(event["ready_stages"] or [])
                if "pending_pages" in event:
                    job["pending_pages"] = list(event["pending_pages"] or [])
                if "image_progress" in event:
                    job["image_progress"] = event["image_progress"]
                if "partial_result" in event and event["partial_result"] is not None:
                    job["partial_result"] = event["partial_result"]
                job["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._persist_locked(job)

        def _runner() -> None:
            with self._lock:
                job = self._jobs[job_id]
                if job.get("cancelled"):
                    return
                job["status"] = "running"
                if not job.get("ready_stages"):
                    job["stage_key"] = "running"
                    job["stage"] = (
                        "Generating additional design concepts and images"
                        if job_type == "show_more_designs"
                        else "Refining requirement breakdown and clarity checks..."
                    )
                job["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._persist_locked(job)

            try:
                import inspect

                if len(inspect.signature(fn).parameters) >= 1:
                    result = fn(_update_progress)
                else:
                    result = fn()
            except HTTPException as exc:
                with self._lock:
                    job = self._jobs[job_id]
                    if not job.get("cancelled"):
                        job["status"] = "failed"
                        job["stage"] = "Failed"
                        job["stage_key"] = "failed"
                        job["error"] = str(exc.detail)
                        job["error_status"] = exc.status_code
                        job["updated_at"] = datetime.now(timezone.utc).isoformat()
                        self._persist_locked(job)
            except Exception as exc:  # pragma: no cover - defensive fallback
                with self._lock:
                    job = self._jobs[job_id]
                    if not job.get("cancelled"):
                        job["status"] = "failed"
                        job["stage"] = "Failed"
                        job["stage_key"] = "failed"
                        job["error"] = str(exc)
                        job["error_status"] = 500
                        job["updated_at"] = datetime.now(timezone.utc).isoformat()
                        self._persist_locked(job)
            else:
                with self._lock:
                    job = self._jobs[job_id]
                    if not job.get("cancelled"):
                        job["status"] = "completed"
                        job["stage"] = "Completed"
                        job["stage_key"] = "completed"
                        job["pending_pages"] = []
                        job["partial_result"] = result
                        job["result"] = result
                        job["updated_at"] = datetime.now(timezone.utc).isoformat()
                        self._persist_locked(job)

        if os.getenv("VERCEL") or os.getenv("CLARIVIO_SYNC_JOBS", "").strip() == "1":
            _runner()
            with self._lock:
                finished = dict(self._jobs[job_id])
            if finished.get("status") == "failed":
                raise HTTPException(
                    status_code=int(finished.get("error_status") or 500),
                    detail=str(finished.get("error") or "AI job failed."),
                )
            return finished

        self._executor.submit(_runner)
        return dict(record)

    def submit_completed(
        self,
        *,
        job_type: str,
        project_id: str,
        result: dict[str, Any],
        user_id: str = "",
    ) -> dict[str, Any]:
        job_id = f"job_{uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        record: dict[str, Any] = {
            "job_id": job_id,
            "user_id": user_id,
            "job_type": job_type,
            "project_id": project_id,
            "status": "completed",
            "stage": "Completed",
            "stage_key": "completed",
            "ready_stages": [
                "new_request",
                "clarity_hub",
                "questions_checklist",
                "visual_resources",
                "project_brief",
            ],
            "pending_pages": [],
            "image_progress": None,
            "partial_result": result,
            "result": result,
            "error": None,
            "error_status": None,
            "cancelled": False,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._jobs[job_id] = record
            self._persist_locked(record)
        return dict(record)

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None and self._store is not None and hasattr(self._store, "get_background_job"):
                job = self._store.get_background_job(job_id)
                if job is not None:
                    self._jobs[job_id] = job
            if job is None:
                return None
            if job["status"] in ("queued", "running"):
                job["cancelled"] = True
                job["status"] = "cancelled"
                job["stage"] = "Cancelled"
                job["stage_key"] = "cancelled"
                job["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._persist_locked(job)
            return dict(job)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                return dict(job)
        if self._store is not None and hasattr(self._store, "get_background_job"):
            persisted = self._store.get_background_job(job_id)
            if persisted is not None:
                return persisted
        return None


def _load_default_store() -> Any:
    _ensure_repo_root_on_path()
    try:
        from backend.store import BackendStore
    except ImportError:
        from store import BackendStore

    return BackendStore()


def _wants_html_response(request: Request) -> bool:
    """Return True when the caller expects HTML rather than a JSON API response."""
    accept = request.headers.get("accept", "").lower()
    sec_fetch_dest = request.headers.get("sec-fetch-dest", "").lower()
    return "text/html" in accept or sec_fetch_dest == "document"


def _resolve_dist_file(dist_root: Path, relative_path: str) -> Path | None:
    """Resolve a built static asset path safely inside dist_root."""
    cleaned = relative_path.lstrip("/")
    if not cleaned:
        return None
    try:
        root_resolved = dist_root.resolve()
        candidate = (root_resolved / cleaned).resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(root_resolved) or not candidate.is_file():
        return None
    return candidate


def create_backend_app(
    gateway: AIEngineGateway | None = None,
    store: Any | None = None,
    frontend_dir: Path | str | None = None,
) -> FastAPI:
    """Create the CLARIVIO Backend FastAPI app connected to ai_engine and SQLite store."""
    if frontend_dir is not None:
        dist_dir = Path(frontend_dir)
    elif (REPO_ROOT / "frontend" / "dist").is_dir():
        dist_dir = REPO_ROOT / "frontend" / "dist"
    else:
        dist_dir = REPO_ROOT / "dist"
    dist_index = dist_dir / "index.html"
    ai = gateway or AIEngineGateway()
    db = store or _load_default_store()
    jobs = BackgroundJobManager(max_workers=3, store=db)
    auth_limiter = _SlidingWindowRateLimiter(
        max_requests=int(os.getenv("CLARIVIO_AUTH_RATE_LIMIT_MAX", "20")),
        window_seconds=60.0,
    )
    ai_limiter = _SlidingWindowRateLimiter(
        max_requests=int(os.getenv("CLARIVIO_RATE_LIMIT_MAX", "30")),
        window_seconds=60.0,
    )
    env_provider_defaults = {
        "nvidia": (
            os.getenv("NVIDIA_API_KEY") or os.getenv("CLARIVIO_NVIDIA_API_KEY", "")
        ).strip(),
    }
    default_warmup = "0" if os.getenv("VERCEL") else "1"
    should_warmup = (
        gateway is None
        and os.getenv("CLARIVIO_ENABLE_WARMUP", default_warmup).strip() != "0"
    )

    def _client_rate_key(request: Request, bucket: str) -> str:
        host = request.client.host if request.client and request.client.host else "local"
        return f"{host}:{bucket}"

    def _extract_bearer_token(request: Request) -> str | None:
        auth_header = request.headers.get("authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            return auth_header[7:].strip() or None
        return None

    def _authorize_actor(
        request: Request,
        *,
        target_user_id: str | None = None,
        project_id: str | None = None,
        job_record: dict[str, Any] | None = None,
    ) -> str | None:
        token = _extract_bearer_token(request)
        require_auth = os.getenv("CLARIVIO_REQUIRE_AUTH", "0").strip() == "1"
        if token:
            if not hasattr(db, "verify_session_token"):
                raise HTTPException(status_code=401, detail="Session validation unavailable.")
            actor_id = db.verify_session_token(token)
            if not actor_id:
                raise HTTPException(status_code=401, detail="Invalid or expired session token.")
            if hasattr(db, "ensure_user_exists"):
                db.ensure_user_exists(actor_id)
            if target_user_id and target_user_id.strip() and target_user_id.strip() != actor_id:
                raise HTTPException(status_code=403, detail="Access forbidden for this user account.")
            if project_id:
                meta = db.get_project(project_id)
                owner = str((meta or {}).get("user_id") or "").strip()
                if meta is not None and owner and owner != actor_id:
                    raise HTTPException(status_code=403, detail="Access forbidden for this project.")
            if job_record is not None:
                job_owner = str(job_record.get("user_id") or "").strip()
                if job_owner and job_owner != actor_id:
                    raise HTTPException(status_code=403, detail="Access forbidden for this job.")
            return actor_id
        if require_auth:
            raise HTTPException(status_code=401, detail="Authentication required.")
        return target_user_id

    def _apply_runtime_provider_secret(provider_id: str, value: str | None) -> None:
        if ai._orchestrator is None:
            if not (value or "").strip():
                return
            try:
                ai._get_orchestrator()
            except Exception:
                return
        if ai._orchestrator is None:
            return
        from dataclasses import replace

        cfg = ai._orchestrator.image_generator.config
        clean = (value or "").strip()
        if provider_id == "nvidia":
            ai._orchestrator.image_generator.config = replace(cfg, nvidia_api_key=clean)

    def _reset_runtime_secrets_to_env() -> None:
        for pid, env_val in env_provider_defaults.items():
            _apply_runtime_provider_secret(pid, env_val)

    def _user_provider_overrides(user_id: str | None) -> dict[str, str] | None:
        if not hasattr(db, "get_integration_secrets_raw") or not hasattr(db, "count_secret_owners"):
            return None
        try:
            if db.count_secret_owners() == 0:
                return None
            user_secrets = db.get_integration_secrets_raw(user_id) if user_id else {}
        except Exception:
            return None
        return {
            "nvidia": user_secrets.get("nvidia") or env_provider_defaults["nvidia"],
        }

    def _resolve_ai_preferences(
        user_id: str | None, request_prefs: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        merged: dict[str, Any] = {}
        if user_id and hasattr(db, "get_user_preferences"):
            try:
                stored_ai = (db.get_user_preferences(user_id) or {}).get("ai")
                if isinstance(stored_ai, dict):
                    merged.update(stored_ai)
            except Exception:
                pass
        if isinstance(request_prefs, dict):
            for key, val in request_prefs.items():
                if val is not None:
                    merged[key] = val
        return merged or None

    def _hydrate_saved_provider_secrets() -> None:
        if not hasattr(db, "list_all_integration_secrets_raw"):
            return
        try:
            owners = db.count_secret_owners() if hasattr(db, "count_secret_owners") else 1
            if owners > 1:
                _reset_runtime_secrets_to_env()
                return
            saved = db.list_all_integration_secrets_raw()
        except Exception:
            return
        for pid, val in saved.items():
            if val:
                _apply_runtime_provider_secret(pid, val)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if hasattr(db, "mark_stale_jobs_failed"):
            try:
                db.mark_stale_jobs_failed()
            except Exception:
                pass
        _hydrate_saved_provider_secrets()
        if should_warmup:
            threading.Thread(
                target=ai.warmup_model,
                name="clarivio-ollama-warmup",
                daemon=True,
            ).start()
        yield

    app = FastAPI(
        title="Clarivio Backend",
        version="2.2.0",
        description=(
            "CLARIVIO Backend API connected to CLARIVIO Agentic AI Engine, "
            "persistent SQLite relational store, auth sessions, and instant progressive job runner."
        ),
        lifespan=lifespan,
    )

    raw_cors = os.getenv("CLARIVIO_CORS_ORIGINS", "").strip()
    allowed_origins = (
        [origin.strip() for origin in raw_cors.split(",") if origin.strip()]
        if raw_cors
        else [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ]
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    def _enrich_with_project_meta(
        project_id: str, formatted: dict[str, Any]
    ) -> dict[str, Any]:
        meta = db.get_project(project_id)
        base_deliverables = list(formatted.get("deliverables") or [])
        custom_items = db.get_extra(project_id, "custom_checklists_json", default=[]) or []
        custom_by_id = {
            item["id"]: item for item in custom_items if isinstance(item, dict) and item.get("id")
        }
        existing_deliv_ids = {d.get("id") for d in base_deliverables if d.get("id")}
        merged_deliverables = [
            *[custom_by_id.get(d.get("id"), d) for d in base_deliverables],
            *[item for item in custom_items if item.get("id") not in existing_deliv_ids],
        ]
        custom_brief = db.get_extra(project_id, "custom_brief_json")
        clarification_answers = (
            db.get_extra(project_id, "clarification_answers_json", default=[]) or []
        )
        design_selection = db.get_extra(project_id, "design_selection_json")
        enriched: dict[str, Any] = {
            **formatted,
            "deliverables": merged_deliverables,
        }
        if custom_brief is not None:
            enriched["custom_brief"] = custom_brief
        if clarification_answers:
            enriched["clarification_answers"] = clarification_answers
        if design_selection is not None:
            enriched["design_selection"] = design_selection
        if not meta:
            return enriched
        clean_title = _derive_clean_project_title(
            enriched, existing_title=meta.get("project_title")
        )
        return {
            **enriched,
            "user_id": meta["user_id"],
            "project_title": clean_title,
            "status": meta["status"],
            "attachments": meta["attachments"],
            "created_at": meta["created_at"],
        }

    def _persist_formatted_project(
        project_id: str,
        formatted: dict[str, Any],
        *,
        user_id: str | None = None,
        project_title: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        status: str | None = None,
        sync_relational: bool = True,
    ) -> dict[str, Any]:
        existing_meta = db.get_project(project_id)
        resolved_user = user_id or (existing_meta["user_id"] if existing_meta else "guest")
        resolved_title = _derive_clean_project_title(
            formatted,
            explicit_title=project_title,
            existing_title=(existing_meta["project_title"] if existing_meta else None),
        )
        resolved_attachments = (
            attachments
            if attachments is not None
            else (existing_meta["attachments"] if existing_meta else [])
        )
        resolved_status = status or (existing_meta["status"] if existing_meta else "In Progress")

        stored = db.upsert_project(
            project_id=project_id,
            user_id=resolved_user,
            project_title=resolved_title,
            status=resolved_status,
            attachments=resolved_attachments,
            latest_record=formatted,
        )
        if sync_relational:
            db.sync_analysis_snapshot(project_id, {**formatted, "project_title": stored["project_title"]})
        return _enrich_with_project_meta(
            project_id, {**formatted, "project_title": stored["project_title"]}
        )

    def _try_fetch_project(project_id: str) -> dict[str, Any] | None:
        try:
            raw = ai.get_project(project_id)
            formatted = _format_analysis_response(raw)
            return _enrich_with_project_meta(project_id, formatted)
        except HTTPException as exc:
            if exc.status_code == 404:
                meta = db.get_project(project_id)
                if meta and meta.get("latest_record"):
                    return _enrich_with_project_meta(project_id, meta["latest_record"])
                return None
            raise

    def _try_cached_analyze(
        data: ClientRequest,
        project_id: str,
        message_text: str,
        ai_payload: dict[str, Any],
        *,
        is_fresh_project: bool | None = None,
    ) -> dict[str, Any] | None:
        if data.regenerate_design or data.force_refresh:
            return None
        if is_fresh_project is None:
            existing_meta = db.get_project(project_id)
            is_fresh_project = existing_meta is None or not existing_meta.get("latest_record")
        if not is_fresh_project:
            return None
        cache_key = ai.build_cache_key(ai_payload)
        cached_raw = db.get_cached_analysis(cache_key)
        if not cached_raw:
            return None
        rebound = ai.rehydrate_cached_output(ai_payload, cached_raw)
        if rebound is None:
            return None
        formatted = _format_analysis_response(rebound, latest_message=message_text)
        return _persist_formatted_project(
            project_id,
            formatted,
            user_id=data.user_id,
            project_title=data.project_title,
            attachments=data.attachments if data.attachments else None,
        )

    def _is_complete_analysis_record(raw: Any) -> bool:
        if not isinstance(raw, dict) or raw.get("is_instant_partial"):
            return False
        if not raw.get("model_used"):
            return False
        clarity = raw.get("clarity")
        if not isinstance(clarity, dict) or len(clarity.get("dimensions") or []) < 6:
            return False
        design = raw.get("design")
        if not isinstance(design, dict) or len(design.get("concepts") or []) < 5:
            return False
        intel = design.get("intelligence")
        if not isinstance(intel, dict) or not str(intel.get("primary_purpose") or "").strip():
            return False
        if not isinstance(raw.get("project_brief"), dict):
            return False
        if not isinstance(raw.get("comparison"), dict):
            return False
        return bool(raw.get("summary"))

    def _attach_follow_up_context(
        ai_payload: dict[str, Any],
        project_id: str,
        existing_meta: dict[str, Any] | None,
        *,
        fallback_history: list[dict[str, Any]] | None = None,
    ) -> None:
        """Forward stored conversation history & validated prior analysis for stateless/HTTP calls."""
        history_record = db.get_project_history(project_id) if existing_meta else None
        latest_record = (existing_meta or {}).get("latest_record") or {}
        raw_prior = (history_record or {}).get("latest_analysis") or latest_record

        prior_messages: list[dict[str, Any]] = []
        candidate_msgs = (
            (history_record or {}).get("message_history")
            or (
                raw_prior.get("message_history")
                if isinstance(raw_prior, dict) and _is_complete_analysis_record(raw_prior)
                else None
            )
            or fallback_history
            or []
        )
        for idx, msg in enumerate(candidate_msgs, start=1):
            if not isinstance(msg, dict):
                continue
            txt = str(msg.get("text") or "").strip()
            if not txt:
                continue
            prior_messages.append(
                {
                    "message_id": str(msg.get("message_id") or f"msg_{idx}"),
                    "sender": "freelancer" if msg.get("sender") == "freelancer" else "client",
                    "text": txt,
                    "timestamp": msg.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                }
            )
        if not prior_messages and isinstance(latest_record, dict):
            prev_text = str(latest_record.get("message") or "").strip()
            if prev_text:
                prior_messages.append(
                    {
                        "message_id": "msg_1",
                        "sender": "client",
                        "text": prev_text,
                        "timestamp": latest_record.get("created_at")
                        or datetime.now(timezone.utc).isoformat(),
                    }
                )
        if prior_messages:
            ai_payload["message_history"] = prior_messages

        if _is_complete_analysis_record(raw_prior):
            prior_msgs = raw_prior.get("message_history") or prior_messages
            if prior_msgs:
                schema_keys = (
                    "project_id",
                    "analysis_version",
                    "analyzed_at",
                    "model_used",
                    "message_history",
                    "summary",
                    "requirements",
                    "clarity",
                    "vague_words",
                    "contradictions",
                    "deliverables",
                    "clarification_questions",
                    "freelancer_suggestions",
                    "design",
                    "project_brief",
                    "comparison",
                    "section_timestamps",
                )
                prev_snapshot = {
                    k: raw_prior[k]
                    for k in schema_keys
                    if k in raw_prior and raw_prior[k] is not None
                }
                if isinstance(prev_snapshot.get("deliverables"), list):
                    prev_snapshot["deliverables"] = [
                        d
                        for d in prev_snapshot["deliverables"]
                        if isinstance(d, dict)
                        and d.get("origin") in ("client_confirmed", "ai_suggested")
                        and (not d.get("client_confirmed") or d.get("client_evidence"))
                    ]
                prev_snapshot["message_history"] = prior_msgs
                ai_payload["previous_analysis"] = prev_snapshot

    def _execute_analyze_request(
        data: ClientRequest,
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
        is_fresh_project: bool | None = None,
    ) -> dict[str, Any]:
        message_text = (data.new_message or data.message or "").strip()
        if not message_text:
            raise HTTPException(
                status_code=400,
                detail="Either 'message' or 'new_message' must be a non-empty string.",
            )

        project_id = (data.project_id or "").strip() or str(uuid4())
        ai_payload: dict[str, Any] = {
            "project_id": project_id,
            "new_message": message_text,
            "regenerate_design": data.regenerate_design,
            "generate_images": data.generate_images,
            "force_refresh": data.force_refresh,
        }
        resolved_ai_prefs = _resolve_ai_preferences(data.user_id, data.ai_preferences)
        if resolved_ai_prefs is not None:
            ai_payload["ai_preferences"] = resolved_ai_prefs
        provider_overrides = _user_provider_overrides(data.user_id)
        if provider_overrides is not None:
            ai_payload["provider_overrides"] = provider_overrides
        if data.message_id:
            ai_payload["message_id"] = data.message_id

        existing_meta = db.get_project(project_id)
        if is_fresh_project is None:
            is_fresh_project = (
                existing_meta is None
                or not _is_complete_analysis_record(existing_meta.get("latest_record"))
            )

        if not is_fresh_project or data.message_history:
            _attach_follow_up_context(
                ai_payload,
                project_id,
                existing_meta,
                fallback_history=data.message_history,
            )

        if is_fresh_project and on_progress is None and not data.force_refresh:
            cached_hit = _try_cached_analyze(
                data,
                project_id,
                message_text,
                ai_payload,
                is_fresh_project=True,
            )
            if cached_hit is not None:
                return cached_hit

        initial_cache_key = ai.build_cache_key(ai_payload) if is_fresh_project else None

        def _handle_progress(event: dict[str, Any]) -> None:
            if on_progress is None:
                return
            partial_result = None
            raw_partial = event.get("partial_analysis")
            if raw_partial is not None:
                formatted_partial = _format_analysis_response(
                    raw_partial, latest_message=message_text
                )
                partial_result = _persist_formatted_project(
                    project_id,
                    formatted_partial,
                    user_id=data.user_id,
                    project_title=data.project_title,
                    attachments=data.attachments if data.attachments else None,
                )
            on_progress(
                {
                    "stage": event.get("stage"),
                    "message": event.get("message"),
                    "ready_stages": event.get("ready_stages", []),
                    "pending_pages": event.get("pending_pages", []),
                    "image_progress": event.get("image_progress"),
                    "partial_result": partial_result,
                }
            )

        raw_output = ai.analyze(
            ai_payload,
            on_progress=_handle_progress if on_progress is not None else None,
        )
        formatted = _format_analysis_response(raw_output, latest_message=message_text)
        persisted = _persist_formatted_project(
            project_id,
            formatted,
            user_id=data.user_id,
            project_title=data.project_title,
            attachments=data.attachments if data.attachments else None,
        )
        if is_fresh_project and initial_cache_key and not data.regenerate_design:
            try:
                db.set_cached_analysis(
                    initial_cache_key,
                    str(raw_output.get("model_used") or "qwen3.5:4b"),
                    raw_output,
                )
            except Exception:
                pass
        return persisted

    def _execute_reanalyze_request(
        project_id: str,
        *,
        user_id: str | None = None,
        generate_images: bool = True,
        preserve_user_edits: bool = True,
        ai_preferences: dict[str, Any] | None = None,
        fallback_history: list[dict[str, Any]] | None = None,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        meta = db.get_project(project_id)
        existing_latest = (meta or {}).get("latest_record") or {}
        message_text = str(existing_latest.get("message") or "").strip()

        def _handle_progress(event: dict[str, Any]) -> None:
            if on_progress is None:
                return
            partial_result = None
            raw_partial = event.get("partial_analysis")
            if raw_partial is not None:
                formatted_partial = _format_analysis_response(
                    raw_partial, latest_message=message_text or None
                )
                partial_result = _persist_formatted_project(
                    project_id,
                    formatted_partial,
                    user_id=user_id or (meta["user_id"] if meta else None),
                    sync_relational=False,
                )
            on_progress(
                {
                    "stage": event.get("stage"),
                    "message": event.get("message"),
                    "ready_stages": event.get("ready_stages", []),
                    "pending_pages": event.get("pending_pages", []),
                    "image_progress": event.get("image_progress"),
                    "partial_result": partial_result,
                }
            )

        resolved_user_id = user_id or (meta["user_id"] if meta else None)
        provider_overrides = _user_provider_overrides(resolved_user_id)
        resolved_ai_prefs = _resolve_ai_preferences(resolved_user_id, ai_preferences)
        reanalyze_payload: dict[str, Any] = {
            "project_id": project_id,
            "generate_images": generate_images,
            "preserve_user_edits": preserve_user_edits,
        }
        if resolved_ai_prefs is not None:
            reanalyze_payload["ai_preferences"] = resolved_ai_prefs
        if provider_overrides is not None:
            reanalyze_payload["provider_overrides"] = provider_overrides
        _attach_follow_up_context(
            reanalyze_payload, project_id, meta, fallback_history=fallback_history
        )
        if (
            "previous_analysis" not in reanalyze_payload
            and "message_history" not in reanalyze_payload
            and message_text
        ):
            reanalyze_payload["message_history"] = [
                {
                    "message_id": "msg_1",
                    "sender": "client",
                    "text": message_text,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ]
        raw_output = ai.reanalyze(
            reanalyze_payload,
            on_progress=_handle_progress if on_progress is not None else None,
        )
        formatted = _format_analysis_response(
            raw_output, latest_message=message_text or None
        )
        return _persist_formatted_project(
            project_id,
            formatted,
            user_id=user_id or (meta["user_id"] if meta else None),
        )

    def _execute_show_more_designs(
        data: BackendShowMoreDesignsRequest,
        *,
        user_id: str | None = None,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        payload = data.model_dump(exclude_none=True)
        meta = db.get_project(data.project_id)
        owner_id = user_id or (meta.get("user_id") if meta else None)
        resolved_ai_prefs = _resolve_ai_preferences(owner_id, data.ai_preferences)
        if resolved_ai_prefs is not None:
            payload["ai_preferences"] = resolved_ai_prefs
        provider_overrides = _user_provider_overrides(owner_id)
        if provider_overrides is not None:
            payload["provider_overrides"] = provider_overrides

        def _handle_progress(event: dict[str, Any]) -> None:
            if on_progress is None:
                return
            partial_result = None
            raw_suite = event.get("design_suite")
            if raw_suite is not None:
                rewritten_suite = _rewrite_image_urls(raw_suite)
                partial_result = {
                    "project_id": data.project_id,
                    "design_suite": rewritten_suite,
                }
            on_progress(
                {
                    "stage": event.get("stage"),
                    "message": event.get("message"),
                    "ready_stages": event.get("ready_stages", []),
                    "pending_pages": event.get("pending_pages", []),
                    "image_progress": event.get("image_progress"),
                    "partial_result": partial_result,
                }
            )

        try:
            result = _rewrite_image_urls(
                ai.show_more_designs(
                    payload,
                    on_progress=_handle_progress if on_progress is not None else None,
                )
            )
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            meta = db.get_project(data.project_id)
            latest = (meta or {}).get("latest_record") or {}
            if not latest.get("design"):
                raise
            seeded_payload = {
                **payload,
                "design_suite": latest["design"],
                "message_history": latest.get("message_history")
                or (
                    [{"message_id": "msg_1", "sender": "client", "text": latest.get("message", "")}]
                    if latest.get("message")
                    else []
                ),
            }
            result = _rewrite_image_urls(
                ai.show_more_designs(
                    seeded_payload,
                    on_progress=_handle_progress if on_progress is not None else None,
                )
            )
        latest = _try_fetch_project(data.project_id)
        if latest is not None:
            _persist_formatted_project(data.project_id, latest)
        return result

    def _execute_save_clarifications(
        data: ClarificationRequest,
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        saved = [item.model_dump() for item in data.answers]
        db.set_extra(data.project_id, "clarification_answers_json", saved)

        updated_analysis: dict[str, Any] | None = None
        if data.reanalyze and saved:
            lines = [
                f"Clarification for '{item['question']}': {item['answer']}"
                for item in saved
                if item.get("answer", "").strip()
            ]
            if lines:
                combined_reply = "\n".join(lines)

                def _handle_progress(event: dict[str, Any]) -> None:
                    if on_progress is None:
                        return
                    partial_result = None
                    raw_partial = event.get("partial_analysis")
                    if raw_partial is not None:
                        formatted_partial = _format_analysis_response(
                            raw_partial, latest_message=combined_reply
                        )
                        partial_analysis = _persist_formatted_project(
                            data.project_id,
                            formatted_partial,
                            user_id=data.user_id,
                        )
                        partial_result = {
                            "message": "Clarification answers saved; refreshing analysis",
                            "project_id": data.project_id,
                            "answers": saved,
                            "updated_analysis": partial_analysis,
                        }
                    on_progress(
                        {
                            "stage": event.get("stage"),
                            "message": event.get("message"),
                            "ready_stages": event.get("ready_stages", []),
                            "pending_pages": event.get("pending_pages", []),
                            "image_progress": event.get("image_progress"),
                            "partial_result": partial_result,
                        }
                    )

                clarify_payload: dict[str, Any] = {
                    "project_id": data.project_id,
                    "new_message": combined_reply,
                    "generate_images": data.generate_images,
                }
                clarify_prefs = _resolve_ai_preferences(data.user_id, data.ai_preferences)
                if clarify_prefs is not None:
                    clarify_payload["ai_preferences"] = clarify_prefs
                _attach_follow_up_context(
                    clarify_payload,
                    data.project_id,
                    db.get_project(data.project_id),
                )
                raw = ai.analyze(
                    clarify_payload,
                    on_progress=_handle_progress if on_progress is not None else None,
                )
                formatted = _format_analysis_response(
                    raw, latest_message=combined_reply
                )
                updated_analysis = _persist_formatted_project(
                    data.project_id,
                    formatted,
                    user_id=data.user_id,
                )

        response: dict[str, Any] = {
            "message": "Clarification answers saved successfully",
            "project_id": data.project_id,
            "answers": saved,
        }
        if updated_analysis is not None:
            response["updated_analysis"] = updated_analysis
        return response

    @app.get("/")
    def home(request: Request) -> Response:
        if dist_index.is_file() and _wants_html_response(request):
            return FileResponse(dist_index)
        return JSONResponse(
            {
                "message": "Clarivio Backend is running!",
                "ai_engine_url": ai.ai_engine_url,
                "ai_mode": ai.mode,
                "docs_url": "/docs",
                "frontend_served": dist_index.is_file(),
            }
        )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        ai_health = ai.health()
        return {
            "status": "ok",
            "backend": "ok",
            "database": "sqlite",
            "ai_transport": ai.last_transport_used,
            "ai_engine": ai_health,
        }

    def _attach_session_token(
        user_dict: dict[str, Any], *, include_credential: bool = False
    ) -> dict[str, Any]:
        enriched = dict(user_dict)
        uid = enriched.get("userId")
        if uid and hasattr(db, "issue_session_token"):
            enriched["sessionToken"] = db.issue_session_token(str(uid))
        if (
            include_credential
            and uid
            and not enriched.get("isGuest")
            and hasattr(db, "issue_account_credential_token")
        ):
            cred_token = db.issue_account_credential_token(str(uid))
            if cred_token:
                enriched["credentialToken"] = cred_token
        return enriched

    # Auth & Users (Persistent SQLite)
    @app.post("/api/auth/signup")
    def signup(data: SignUpRequest) -> dict[str, Any]:
        try:
            created = db.create_user(
                full_name=data.fullName,
                username=data.username,
                email=data.email,
                password=data.password,
                contact_number=data.contactNumber,
            )
            return _attach_session_token(created, include_credential=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/auth/login")
    def login(data: LoginRequest, request: Request) -> dict[str, Any]:
        auth_limiter.check(_client_rate_key(request, "login"))
        if data.credentialToken and hasattr(db, "rehydrate_user_from_credential_token"):
            db.rehydrate_user_from_credential_token(
                data.credentialToken,
                email_hint=data.email,
            )
        try:
            authenticated = db.authenticate_user(email=data.email, password=data.password)
            return _attach_session_token(authenticated, include_credential=True)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.post("/api/auth/guest")
    def start_guest(data: GuestAuthRequest | None = None) -> dict[str, Any]:
        guest_id = data.user_id if data else "guest"
        return _attach_session_token(db.ensure_guest_user(guest_id))

    @app.post("/api/auth/logout")
    def logout(request: Request) -> dict[str, str]:
        token = _extract_bearer_token(request)
        if token and hasattr(db, "revoke_session_token"):
            db.revoke_session_token(token)
        return {"status": "ok"}

    @app.put("/api/users/{user_id}")
    def update_user(
        user_id: str, data: UserProfileUpdateRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            updated = db.update_user(user_id, data.model_dump(exclude_unset=True))
            if (
                not updated.get("isGuest")
                and hasattr(db, "issue_account_credential_token")
            ):
                cred_token = db.issue_account_credential_token(user_id)
                if cred_token:
                    return {**updated, "credentialToken": cred_token}
            return updated
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Background Async Jobs (Streams progressive page stages without HTTP timeouts)
    @app.post("/api/jobs/analyze", status_code=http_status.HTTP_202_ACCEPTED)
    def enqueue_analyze(data: ClientRequest, request: Request) -> dict[str, Any]:
        actor_id = _authorize_actor(
            request,
            target_user_id=data.user_id,
            project_id=(data.project_id or "").strip() or None,
        )
        ai_limiter.check(_client_rate_key(request, "analyze"))
        message_text = (data.new_message or data.message or "").strip()
        if not message_text:
            raise HTTPException(
                status_code=400,
                detail="Either 'message' or 'new_message' must be a non-empty string.",
            )
        project_id = (data.project_id or "").strip() or str(uuid4())
        resolved_user = data.user_id or actor_id
        request_copy = data.model_copy(
            update={"project_id": project_id, "user_id": resolved_user}
        )
        ai_payload: dict[str, Any] = {
            "project_id": project_id,
            "new_message": message_text,
            "regenerate_design": data.regenerate_design,
            "generate_images": data.generate_images,
            "force_refresh": data.force_refresh,
        }
        resolved_ai_prefs = _resolve_ai_preferences(resolved_user, data.ai_preferences)
        if resolved_ai_prefs is not None:
            ai_payload["ai_preferences"] = resolved_ai_prefs
        provider_overrides = _user_provider_overrides(resolved_user)
        if provider_overrides is not None:
            ai_payload["provider_overrides"] = provider_overrides
        if data.message_id:
            ai_payload["message_id"] = data.message_id

        existing_meta = db.get_project(project_id)
        is_fresh = (
            existing_meta is None
            or not _is_complete_analysis_record(existing_meta.get("latest_record"))
        )

        if not is_fresh or data.message_history:
            _attach_follow_up_context(
                ai_payload,
                project_id,
                existing_meta,
                fallback_history=data.message_history,
            )

        cached_result = (
            None
            if data.force_refresh
            else _try_cached_analyze(
                request_copy,
                project_id,
                message_text,
                ai_payload,
                is_fresh_project=is_fresh,
            )
        )
        if cached_result is not None:
            return jobs.submit_completed(
                job_type="analyze",
                project_id=project_id,
                result=cached_result,
                user_id=resolved_user or "",
            )

        instant_partial: dict[str, Any] | None = None
        try:
            raw_instant = ai.build_instant_intake(ai_payload)
            formatted_instant = _format_analysis_response(
                raw_instant, latest_message=message_text
            )
            instant_partial = _persist_formatted_project(
                project_id,
                formatted_instant,
                user_id=data.user_id,
                project_title=data.project_title,
                attachments=data.attachments if data.attachments else None,
                sync_relational=False,
            )
        except Exception:
            instant_partial = None

        if os.getenv("VERCEL") or os.getenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "").strip() == "1":
            job_id = f"job_{uuid4().hex[:12]}"
            now_iso = datetime.now(timezone.utc).isoformat()
            return {
                "job_id": job_id,
                "user_id": resolved_user or "",
                "job_type": "analyze",
                "project_id": project_id,
                "status": "queued",
                "execution_mode": "client_driven",
                "stream_images": bool(data.generate_images),
                "followup_endpoint": "/api/analyze",
                "followup_payload": {
                    "project_id": project_id,
                    "user_id": resolved_user,
                    "project_title": data.project_title,
                    "attachments": data.attachments,
                    "new_message": message_text,
                    "message_id": data.message_id,
                    "message_history": ai_payload.get("message_history", []),
                    "regenerate_design": data.regenerate_design,
                    "generate_images": False,
                    "force_refresh": data.force_refresh,
                    **({"ai_preferences": resolved_ai_prefs} if resolved_ai_prefs else {}),
                },
                "stage": "Initial analysis ready. Running full AI analysis...",
                "stage_key": "new_request",
                "ready_stages": ["new_request"],
                "pending_pages": [
                    "clarity_hub",
                    "questions_checklist",
                    "visual_resources",
                    "project_brief",
                ],
                "image_progress": None,
                "partial_result": instant_partial,
                "result": None,
                "error": None,
                "error_status": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }

        return jobs.submit(
            job_type="analyze",
            project_id=project_id,
            user_id=resolved_user or "",
            fn=lambda progress_cb: _execute_analyze_request(
                request_copy,
                on_progress=progress_cb,
                is_fresh_project=is_fresh,
            ),
            initial_stage=(
                "Initial analysis, questions, checklist, and curated visual previews ready."
                if instant_partial is not None
                else "Queued for processing"
            ),
            initial_stage_key="new_request" if instant_partial is not None else "queued",
            initial_ready_stages=(
                ["new_request", "clarity_hub", "questions_checklist", "visual_resources"]
                if instant_partial is not None
                else []
            ),
            initial_pending_pages=(
                [
                    "clarity_hub",
                    "questions_checklist",
                    "visual_resources",
                    "project_brief",
                ]
                if instant_partial is not None
                else []
            ),
            initial_partial_result=instant_partial,
        )

    @app.post("/api/jobs/reanalyze", status_code=http_status.HTTP_202_ACCEPTED)
    def enqueue_reanalyze(data: BackendReanalyzeRequest, request: Request) -> dict[str, Any]:
        project_id = (data.project_id or "").strip()
        if not project_id:
            raise HTTPException(status_code=400, detail="'project_id' is required.")
        actor_id = _authorize_actor(
            request, target_user_id=data.user_id, project_id=project_id
        )
        ai_limiter.check(_client_rate_key(request, "reanalyze"))
        resolved_user = data.user_id or actor_id
        resolved_ai_prefs = _resolve_ai_preferences(resolved_user, data.ai_preferences)
        if os.getenv("VERCEL") or os.getenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "").strip() == "1":
            job_id = f"job_{uuid4().hex[:12]}"
            now_iso = datetime.now(timezone.utc).isoformat()
            return {
                "job_id": job_id,
                "user_id": resolved_user or "",
                "job_type": "reanalyze",
                "project_id": project_id,
                "status": "queued",
                "execution_mode": "client_driven",
                "stream_images": bool(data.generate_images),
                "followup_endpoint": f"/api/projects/{project_id}/reanalyze",
                "followup_payload": {
                    "project_id": project_id,
                    "user_id": resolved_user,
                    "generate_images": False,
                    "preserve_user_edits": data.preserve_user_edits,
                    **({"ai_preferences": resolved_ai_prefs} if resolved_ai_prefs else {}),
                    **({"message_history": data.message_history} if data.message_history else {}),
                },
                "stage": "Re-analysing project requirements, clarity, and visuals...",
                "stage_key": "queued",
                "ready_stages": [],
                "pending_pages": [
                    "new_request",
                    "clarity_hub",
                    "questions_checklist",
                    "visual_resources",
                    "project_brief",
                ],
                "image_progress": None,
                "partial_result": None,
                "result": None,
                "error": None,
                "error_status": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }

        return jobs.submit(
            job_type="reanalyze",
            project_id=project_id,
            user_id=resolved_user or "",
            fn=lambda progress_cb: _execute_reanalyze_request(
                project_id,
                user_id=resolved_user,
                generate_images=data.generate_images,
                preserve_user_edits=data.preserve_user_edits,
                ai_preferences=resolved_ai_prefs,
                fallback_history=data.message_history,
                on_progress=progress_cb,
            ),
            initial_stage="Re-analysing project requirements, clarity, and visuals...",
            initial_stage_key="queued",
            initial_ready_stages=[],
            initial_pending_pages=[
                "new_request",
                "clarity_hub",
                "questions_checklist",
                "visual_resources",
                "project_brief",
            ],
        )

    @app.post("/api/projects/{project_id}/reanalyze")
    def reanalyze_project(
        project_id: str, request: Request, data: BackendReanalyzeRequest | None = None
    ) -> dict[str, Any]:
        actor_id = _authorize_actor(
            request,
            target_user_id=data.user_id if data is not None else None,
            project_id=project_id,
        )
        return _execute_reanalyze_request(
            project_id,
            user_id=(data.user_id if data is not None and data.user_id else actor_id),
            generate_images=data.generate_images if data is not None else True,
            preserve_user_edits=data.preserve_user_edits if data is not None else True,
            ai_preferences=data.ai_preferences if data is not None else None,
            fallback_history=data.message_history if data is not None else None,
        )

    @app.post("/api/projects/{project_id}/refresh-section")
    def refresh_project_section(
        project_id: str, data: BackendRefreshSectionRequest, request: Request
    ) -> dict[str, Any]:
        actor_id = _authorize_actor(request, project_id=project_id)
        meta = db.get_project(project_id)
        owner_id = (meta or {}).get("user_id") or actor_id
        provider_overrides = _user_provider_overrides(owner_id)
        resolved_ai_prefs = _resolve_ai_preferences(owner_id, data.ai_preferences)
        payload: dict[str, Any] = {
            "section": data.section,
            "generate_images": data.generate_images,
            "preserve_user_edits": data.preserve_user_edits,
        }
        if resolved_ai_prefs is not None:
            payload["ai_preferences"] = resolved_ai_prefs
        if provider_overrides is not None:
            payload["provider_overrides"] = provider_overrides
        _attach_follow_up_context(
            payload, project_id, meta, fallback_history=data.message_history
        )
        latest_rec = (meta or {}).get("latest_record") or {}
        if (
            "message_history" not in payload
            and isinstance(latest_rec, dict)
            and str(latest_rec.get("message") or "").strip()
        ):
            payload["message_history"] = [
                {
                    "message_id": "msg_1",
                    "sender": "client",
                    "text": str(latest_rec["message"]).strip(),
                    "timestamp": latest_rec.get("created_at")
                    or datetime.now(timezone.utc).isoformat(),
                }
            ]
        try:
            raw_output = ai.refresh_section(project_id, payload)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            msgs = payload.get("message_history") or []
            if not msgs:
                raise
            last_text = str(msgs[-1].get("text") or "").strip()
            if not last_text:
                raise
            analyze_fallback: dict[str, Any] = {
                "project_id": project_id,
                "new_message": last_text,
                "message_history": msgs[:-1],
                "regenerate_design": data.section == "visual_resources",
                "generate_images": data.generate_images,
                "force_refresh": True,
            }
            if provider_overrides is not None:
                analyze_fallback["provider_overrides"] = provider_overrides
            raw_output = ai.analyze(analyze_fallback)
        formatted = _format_analysis_response(raw_output)
        return _persist_formatted_project(project_id, formatted, user_id=owner_id)

    @app.post(
        "/api/jobs/design-concepts/more", status_code=http_status.HTTP_202_ACCEPTED
    )
    def enqueue_show_more_designs(
        data: BackendShowMoreDesignsRequest, request: Request
    ) -> dict[str, Any]:
        actor_id = _authorize_actor(request, project_id=data.project_id)
        if os.getenv("VERCEL") or os.getenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "").strip() == "1":
            job_id = f"job_{uuid4().hex[:12]}"
            now_iso = datetime.now(timezone.utc).isoformat()
            return {
                "job_id": job_id,
                "user_id": actor_id or "",
                "job_type": "show_more_designs",
                "project_id": data.project_id,
                "status": "queued",
                "execution_mode": "client_driven",
                "followup_endpoint": "/api/design-concepts/more",
                "followup_payload": data.model_dump(mode="json", exclude_none=True),
                "stage": "Generating 5 additional visual concepts...",
                "stage_key": "visual_specs",
                "ready_stages": [],
                "pending_pages": ["visual_resources", "design_images"],
                "image_progress": None,
                "partial_result": None,
                "result": None,
                "error": None,
                "error_status": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }

        return jobs.submit(
            job_type="show_more_designs",
            project_id=data.project_id,
            user_id=actor_id or "",
            fn=lambda progress_cb: _execute_show_more_designs(
                data, user_id=actor_id, on_progress=progress_cb
            ),
        )

    @app.post("/api/jobs/clarifications", status_code=http_status.HTTP_202_ACCEPTED)
    def enqueue_clarifications(
        data: ClarificationRequest, request: Request
    ) -> dict[str, Any]:
        actor_id = _authorize_actor(
            request, target_user_id=data.user_id, project_id=data.project_id
        )
        if os.getenv("VERCEL") or os.getenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "").strip() == "1":
            resolved_clar_user = data.user_id or actor_id or ""
            job_id = f"job_{uuid4().hex[:12]}"
            now_iso = datetime.now(timezone.utc).isoformat()
            return {
                "job_id": job_id,
                "user_id": resolved_clar_user,
                "job_type": "clarifications",
                "project_id": data.project_id,
                "status": "queued",
                "execution_mode": "client_driven",
                "followup_endpoint": "/api/clarifications",
                "followup_payload": {
                    **data.model_dump(mode="json"),
                    "user_id": resolved_clar_user or data.user_id,
                },
                "stage": "Saving client answers and re-analysing project...",
                "stage_key": "new_request",
                "ready_stages": [],
                "pending_pages": [
                    "clarity_hub",
                    "questions_checklist",
                    "visual_resources",
                    "project_brief",
                ],
                "image_progress": None,
                "partial_result": None,
                "result": None,
                "error": None,
                "error_status": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }

        return jobs.submit(
            job_type="clarifications",
            project_id=data.project_id,
            user_id=(data.user_id or actor_id or ""),
            fn=lambda progress_cb: _execute_save_clarifications(
                data, on_progress=progress_cb
            ),
        )

    @app.get("/api/jobs/{job_id}")
    def get_job_status(job_id: str, request: Request) -> dict[str, Any]:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        _authorize_actor(
            request,
            project_id=job.get("project_id") or None,
            job_record=job,
        )
        return job

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job_status(job_id: str, request: Request) -> dict[str, Any]:
        existing = jobs.get(job_id)
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        _authorize_actor(
            request,
            project_id=existing.get("project_id") or None,
            job_record=existing,
        )
        job = jobs.cancel(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        return job

    # Synchronous Analysis, Project List & History
    @app.post("/api/analyze")
    def analyze(data: ClientRequest, request: Request) -> dict[str, Any]:
        actor_id = _authorize_actor(
            request,
            target_user_id=data.user_id,
            project_id=(data.project_id or "").strip() or None,
        )
        ai_limiter.check(_client_rate_key(request, "analyze"))
        effective = (
            data
            if data.user_id or not actor_id
            else data.model_copy(update={"user_id": actor_id})
        )
        return _execute_analyze_request(effective)

    @app.get("/api/projects")
    def list_projects(
        request: Request, user_id: str | None = Query(default=None)
    ) -> list[dict[str, Any]]:
        actor_id = _authorize_actor(request, target_user_id=user_id)
        effective_user = user_id or actor_id
        rows = db.list_projects(user_id=effective_user)
        results: list[dict[str, Any]] = []
        for meta in rows:
            pid = meta["project_id"]
            if meta.get("latest_record"):
                results.append(_enrich_with_project_meta(pid, meta["latest_record"]))
                continue
            live_latest = _try_fetch_project(pid)
            if live_latest is not None:
                results.append(live_latest)
        return results

    @app.patch("/api/projects/{project_id}")
    def update_project_metadata(
        project_id: str, data: ProjectMetadataUpdateRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(
            request, target_user_id=data.user_id, project_id=project_id
        )
        meta = db.get_project(project_id)
        if meta is None:
            raise HTTPException(
                status_code=404, detail=f"Project '{project_id}' not found."
            )
        updated = db.upsert_project(
            project_id=project_id,
            user_id=data.user_id or meta["user_id"],
            project_title=data.project_title,
            status=data.status,
            attachments=data.attachments,
        )
        if updated.get("latest_record"):
            return _enrich_with_project_meta(project_id, updated["latest_record"])
        return updated

    @app.get("/api/history")
    def get_history(
        request: Request, user_id: str | None = Query(default=None)
    ) -> list[dict[str, Any]]:
        return list_projects(request=request, user_id=user_id)

    @app.get("/api/history/{project_id}")
    @app.get("/api/projects/{project_id}/history")
    def get_project_history(project_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        try:
            history = _rewrite_image_urls(ai.get_history(project_id))
            if history.get("latest_analysis"):
                history["latest_analysis"] = _enrich_with_project_meta(
                    project_id, _format_analysis_response(history["latest_analysis"])
                )
            return history
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            db_history = db.get_project_history(project_id)
            if db_history is None:
                raise
            if db_history.get("latest_analysis"):
                db_history["latest_analysis"] = _enrich_with_project_meta(
                    project_id, db_history["latest_analysis"]
                )
            return db_history

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        try:
            raw = ai.get_project(project_id)
            formatted = _format_analysis_response(raw)
            return _persist_formatted_project(project_id, formatted)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            meta = db.get_project(project_id)
            if meta and meta.get("latest_record"):
                return _enrich_with_project_meta(project_id, meta["latest_record"])
            raise

    @app.get("/api/projects/{project_id}/reports/{version}")
    def get_project_report_version(
        project_id: str, version: int, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        try:
            raw = ai.get_report_version(project_id, version)
            return _enrich_with_project_meta(project_id, _format_analysis_response(raw))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            db_report = db.get_report_version(project_id, version)
            if db_report is None:
                raise
            return _enrich_with_project_meta(project_id, db_report)

    # Deliverables Checklist (Page 4)
    @app.post("/api/deliverables/status")
    def update_deliverable_status(
        data: DeliverableStatusRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=data.project_id)
        updated: dict[str, Any] | None = None
        try:
            updated = ai.update_deliverable_status(data.model_dump(exclude_none=True))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise

        db_updated = db.toggle_deliverable_status_in_db(
            data.project_id,
            data.deliverable_id,
            client_confirmed=data.client_confirmed,
            freelancer_completed=data.freelancer_completed,
        )
        resolved = updated or db_updated
        if resolved is None:
            raise HTTPException(
                status_code=404,
                detail=f"Deliverable '{data.deliverable_id}' not found in project '{data.project_id}'.",
            )
        latest = _try_fetch_project(data.project_id)
        if latest is not None:
            _persist_formatted_project(data.project_id, latest)
        return resolved

    @app.post("/api/checklist")
    def save_checklist(data: ChecklistRequest, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=data.project_id)
        existing = _try_fetch_project(data.project_id)
        base_items = existing.get("deliverables", []) if existing else []
        ai_ids = {
            item["id"]: item
            for item in base_items
            if item.get("id") and item.get("origin") != "user_custom" and not str(item["id"]).startswith("custom_")
        }

        synced_items: list[dict[str, Any]] = []
        extra_custom_items: list[dict[str, Any]] = []

        for item in data.items:
            dumped = item.model_dump()
            if item.id in ai_ids:
                updated = ai.update_deliverable_status(
                    {
                        "project_id": data.project_id,
                        "deliverable_id": item.id,
                        "client_confirmed": item.client_confirmed,
                        "freelancer_completed": item.freelancer_completed,
                    }
                )
                synced_items.append(updated)
            else:
                synced_items.append(dumped)
                extra_custom_items.append(dumped)

        if extra_custom_items or not ai_ids:
            db.set_extra(data.project_id, "custom_checklists_json", extra_custom_items)

        refreshed = _try_fetch_project(data.project_id)
        if refreshed is not None:
            _persist_formatted_project(data.project_id, refreshed)

        return {
            "message": "Checklist saved successfully",
            "project_id": data.project_id,
            "items": synced_items,
        }

    @app.get("/api/checklist/{project_id}")
    def get_checklist(project_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        project = _try_fetch_project(project_id)
        ai_items = project.get("deliverables", []) if project else []
        custom_items = db.get_extra(project_id, "custom_checklists_json", default=[])
        return {
            "project_id": project_id,
            "items": [*ai_items, *custom_items],
            "ai_deliverables_count": len(ai_items),
            "custom_items_count": len(custom_items),
        }

    # Visual Resources / Design Studio (Page 3)
    @app.get("/api/design-options")
    def get_design_options(
        request: Request, project_id: str | None = Query(default=None)
    ) -> dict[str, Any]:
        if project_id:
            _authorize_actor(request, project_id=project_id)
            project = _try_fetch_project(project_id)
            if project is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"No project analysis found for '{project_id}'.",
                )
            design = project.get("design", {})
            return {
                "project_id": project_id,
                "design_options": AVAILABLE_DESIGNS,
                "design": design,
                "concepts": design.get("concepts", []),
                "total_concepts": len(design.get("concepts", [])),
            }

        return {
            "design_options": AVAILABLE_DESIGNS,
            "note": "Pass ?project_id=<id> to retrieve project-specific AI concepts and images.",
        }

    @app.get("/api/projects/{project_id}/designs")
    def get_project_designs(project_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        project = _format_analysis_response(ai.get_project(project_id))
        design = project.get("design", {})
        return {
            "project_id": project_id,
            "report_version": project.get("analysis_version", 1),
            "design": design,
            "total_concepts": len(design.get("concepts", [])),
        }

    @app.post("/api/design-concepts/more")
    def show_more_designs(
        data: BackendShowMoreDesignsRequest, request: Request
    ) -> dict[str, Any]:
        actor_id = _authorize_actor(request, project_id=data.project_id)
        return _execute_show_more_designs(data, user_id=actor_id)

    @app.post("/api/design-concepts/action")
    def design_concept_action(
        data: BackendDesignActionRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=data.project_id)
        payload = data.model_dump(exclude_none=True)
        try:
            result = _rewrite_image_urls(ai.design_concept_action(payload))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            meta = db.get_project(data.project_id)
            latest_record = (meta or {}).get("latest_record") or {}
            if not latest_record.get("design"):
                raise
            result = _rewrite_image_urls(
                ai.design_concept_action(
                    {**payload, "design_suite": latest_record["design"]}
                )
            )
            latest_record["design"] = result.get("design_suite", latest_record["design"])
            _persist_formatted_project(data.project_id, latest_record)
            return result
        latest = _try_fetch_project(data.project_id)
        if latest is not None:
            _persist_formatted_project(data.project_id, latest)
        return result

    @app.get("/api/projects/{project_id}/designs/{concept_id}/preview")
    def preview_design_concept(
        project_id: str, concept_id: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        return _rewrite_image_urls(ai.get_design_preview(project_id, concept_id))

    @app.get("/api/design-templates/{category}/{variant_slug}.svg", include_in_schema=False)
    @app.get("/design-templates/{category}/{variant_slug}.svg", include_in_schema=False)
    def get_curated_design_template(
        category: str,
        variant_slug: str,
        variant: str | None = Query(default=None),
    ) -> Response:
        try:
            _ensure_repo_root_on_path()
            from ai_engine.curated_designs import render_template_svg

            svg_bytes = render_template_svg(category, variant_slug)
        except ImportError:
            svg_bytes = ai._http_request(
                "GET", f"/design-templates/{category}/{variant_slug}.svg"
            ).content
        return Response(
            content=svg_bytes,
            media_type="image/svg+xml",
            headers={
                "Cache-Control": "public, max-age=3600, stale-while-revalidate=86400",
                "X-Clarivio-Variant": variant or "full",
            },
        )

    @app.get("/api/projects/{project_id}/designs/{concept_id}/image")
    def get_design_concept_image(
        project_id: str,
        concept_id: str,
        variant: str | None = Query(default=None),
        template_key: str | None = Query(default=None),
    ) -> Response:
        try:
            image_bytes, mime_type = ai.get_design_image(project_id, concept_id)
            etag = f'"clarivio-{project_id}-{concept_id}-{len(image_bytes)}"'
            return Response(
                content=image_bytes,
                media_type=mime_type,
                headers={
                    "Cache-Control": "public, max-age=1800, stale-while-revalidate=86400",
                    "ETag": etag,
                    "X-Clarivio-Variant": variant or "full",
                },
            )
        except HTTPException as exc:
            if exc.status_code in {404, 503}:
                meta = db.get_project(project_id)
                latest_design = (meta or {}).get("latest_record", {}).get("design") or {}
                matched_concept = None
                resolved_tkey = (template_key or "").strip()
                for concept in latest_design.get("concepts") or []:
                    if concept.get("concept_id") == concept_id:
                        matched_concept = concept
                        if not resolved_tkey:
                            resolved_tkey = str(concept.get("template_key") or "").strip()
                        break

                if matched_concept is not None:
                    data_url = str(matched_concept.get("image_data_url") or "").strip()
                    if data_url.startswith("data:") and ";base64," in data_url:
                        header_part, b64_part = data_url.split(";base64,", 1)
                        mime = header_part[5:] or "image/webp"
                        try:
                            raw_bytes = base64.b64decode(b64_part)
                            return Response(
                                content=raw_bytes,
                                media_type=mime,
                                headers={
                                    "Cache-Control": "public, max-age=3600",
                                    "X-Clarivio-Variant": variant or "full",
                                },
                            )
                        except Exception:
                            pass

                if resolved_tkey or matched_concept is not None:
                    fallback_tkey = resolved_tkey or "saas:minimal_clean"
                    try:
                        _ensure_repo_root_on_path()
                        from ai_engine.curated_designs import (
                            parse_template_key,
                            render_concept_svg,
                        )

                        cat, slug = parse_template_key(fallback_tkey)
                        if matched_concept is not None:
                            svg_bytes = render_concept_svg(
                                matched_concept,
                                intelligence=latest_design.get("intelligence"),
                                category_key=cat,
                                variant_slug=slug,
                            )
                        else:
                            from ai_engine.curated_designs import render_template_svg

                            svg_bytes = render_template_svg(cat, slug)
                    except ImportError:
                        cat, _, slug = fallback_tkey.partition(":")
                        svg_bytes = ai._http_request(
                            "GET",
                            f"/design-templates/{cat or 'saas'}/{slug or 'minimal_clean'}.svg",
                        ).content
                    return Response(
                        content=svg_bytes,
                        media_type="image/svg+xml",
                        headers={
                            "Cache-Control": "public, max-age=3600",
                            "X-Clarivio-Variant": variant or "full",
                        },
                    )
            raise

    @app.get("/api/projects/{project_id}/designs/{concept_id}/export")
    def export_design_concept(
        project_id: str, concept_id: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        return _rewrite_image_urls(ai.export_design_concept(project_id, concept_id))

    @app.post("/api/projects/{project_id}/designs/{concept_id}/retry-image")
    def retry_design_concept_image(
        project_id: str,
        concept_id: str,
        request: Request,
        data: BackendRetryDesignImageRequest | None = None,
    ) -> dict[str, Any]:
        actor_id = _authorize_actor(request, project_id=project_id)
        meta = db.get_project(project_id)
        owner_id = (meta or {}).get("user_id") or actor_id
        provider_overrides = _user_provider_overrides(owner_id)
        latest_record = (meta or {}).get("latest_record")
        stored_design = (
            latest_record.get("design")
            if isinstance(latest_record, dict)
            else None
        ) or (data.design_suite if data is not None else None)
        try:
            result = _rewrite_image_urls(
                ai.retry_design_image(
                    project_id,
                    concept_id,
                    provider_overrides=provider_overrides,
                    design_suite=stored_design,
                )
            )
        except HTTPException as exc:
            if exc.status_code != 404 or not isinstance(stored_design, dict):
                raise
            result = _rewrite_image_urls(
                ai.retry_design_image(
                    project_id,
                    concept_id,
                    provider_overrides=provider_overrides,
                    design_suite=stored_design,
                )
            )
        fresh_meta = db.get_project(project_id)
        fresh_latest = (fresh_meta or {}).get("latest_record")
        base_record = (
            fresh_latest
            if isinstance(fresh_latest, dict)
            else (latest_record if isinstance(latest_record, dict) else None)
        )
        updated_concept = result.get("concept")
        if isinstance(base_record, dict) and isinstance(result.get("design_suite"), dict):
            existing_design = base_record.get("design")
            if (
                isinstance(existing_design, dict)
                and isinstance(existing_design.get("concepts"), list)
                and isinstance(updated_concept, dict)
            ):
                merged_concepts = [
                    updated_concept if c.get("concept_id") == concept_id else c
                    for c in existing_design["concepts"]
                ]
                merged_design = {**existing_design, "concepts": merged_concepts}
            else:
                merged_design = result["design_suite"]
            updated_record = {**base_record, "design": merged_design}
            _persist_formatted_project(project_id, updated_record, user_id=owner_id)
        else:
            latest = _try_fetch_project(project_id)
            if latest is not None:
                _persist_formatted_project(project_id, latest, user_id=owner_id)
        return result

    @app.post("/api/design-selection")
    def save_design_selection(
        data: DesignSelectionRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=data.project_id)
        if not data.concept_id and not data.selected_style:
            raise HTTPException(
                status_code=400,
                detail="Provide either 'concept_id' or 'selected_style'.",
            )

        saved_concept: dict[str, Any] | None = None
        if data.concept_id:
            action_res = _rewrite_image_urls(
                ai.design_concept_action(
                    {
                        "project_id": data.project_id,
                        "concept_id": data.concept_id,
                        "action": "save",
                    }
                )
            )
            saved_concept = action_res.get("concept")
        elif data.selected_style not in AVAILABLE_DESIGNS:
            return {
                "message": "Invalid design style",
                "available_options": AVAILABLE_DESIGNS,
            }

        selection_record = {
            "project_id": data.project_id,
            "selected_style": data.selected_style
            or (saved_concept["name"] if saved_concept else None),
            "concept_id": data.concept_id,
            "saved_concept": saved_concept,
        }
        db.set_extra(data.project_id, "design_selection_json", selection_record)

        return {
            "message": "Design selection saved successfully",
            **selection_record,
        }

    @app.get("/api/design-selection/{project_id}")
    def get_design_selection(project_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        selection = db.get_extra(project_id, "design_selection_json")
        project = _try_fetch_project(project_id)
        saved_concepts = (
            [
                concept
                for concept in project.get("design", {}).get("concepts", [])
                if concept.get("is_saved")
            ]
            if project
            else []
        )
        return {
            "project_id": project_id,
            "selected_style": selection.get("selected_style") if selection else None,
            "concept_id": selection.get("concept_id") if selection else None,
            "saved_concepts": saved_concepts,
        }

    # Client Clarification Answers & Freelancer Questions/Advice (Page 4)
    @app.post("/api/clarifications")
    def save_clarifications(
        data: ClarificationRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=data.user_id, project_id=data.project_id)
        return _execute_save_clarifications(data)

    @app.get("/api/clarifications/{project_id}")
    def get_clarifications(project_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        project = _try_fetch_project(project_id)
        answers = db.get_extra(project_id, "clarification_answers_json", default=[])
        return {
            "project_id": project_id,
            "answers": answers,
            "clarification_questions": (
                project.get("clarification_questions", []) if project else []
            ),
            "freelancer_suggestions": (
                project.get("freelancer_suggestions", []) if project else []
            ),
        }

    # Project Brief APIs (Page 5)
    @app.post("/api/brief")
    def save_project_brief(
        data: ProjectBriefRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=data.project_id)
        db.set_extra(data.project_id, "custom_brief_json", data.brief)
        existing = db.get_project(data.project_id)
        if existing is not None:
            new_title = (
                data.brief.get("projectOverview", {}).get("projectTitle", "").strip()
                or existing["project_title"]
            )
            latest = existing.get("latest_record")
            if isinstance(latest, dict):
                latest = {
                    **latest,
                    "custom_brief": data.brief,
                    "project_title": new_title,
                    "status": "Completed",
                }
            db.upsert_project(
                project_id=data.project_id,
                project_title=new_title,
                status="Completed",
                latest_record=latest,
            )
        return {
            "message": "Project brief saved successfully",
            "project_id": data.project_id,
            "brief": data.brief,
        }

    @app.get("/api/brief/{project_id}")
    def get_project_brief(
        project_id: str,
        request: Request,
        version: int | None = Query(default=None, ge=1),
    ) -> dict[str, Any]:
        _authorize_actor(request, project_id=project_id)
        custom_brief = db.get_extra(project_id, "custom_brief_json")
        ai_brief: dict[str, Any] | None = None
        try:
            ai_brief = ai.get_brief(project_id, version=version)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise

        return {
            "project_id": project_id,
            "brief": custom_brief if (custom_brief is not None and version is None) else ai_brief,
            "ai_brief": ai_brief,
            "custom_brief": custom_brief,
        }

    # ------------------------------------------------------------------
    # Extended Settings, Preferences, Storage & Integrations APIs
    # ------------------------------------------------------------------
    def _resolve_images_dir() -> Path:
        if ai._orchestrator is not None:
            return Path(ai._orchestrator.image_generator.config.generated_images_dir)
        try:
            _ensure_repo_root_on_path()
            from ai_engine.config import DEFAULT_CONFIG

            return Path(DEFAULT_CONFIG.generated_images_dir)
        except ImportError:
            fallback_dir = (
                "/tmp/clarivio_ai_data/generated_images"
                if os.getenv("VERCEL")
                else str(REPO_ROOT / "ai_engine" / ".local_data" / "generated_images")
            )
            return Path(os.getenv("CLARIVIO_GENERATED_IMAGES_DIR", fallback_dir))

    def _build_integrations_payload(user_id: str) -> dict[str, Any]:
        try:
            _ensure_repo_root_on_path()
            from ai_engine.config import DEFAULT_CONFIG

            default_model = DEFAULT_CONFIG.model_name
        except ImportError:
            default_model = os.getenv("CLARIVIO_OLLAMA_MODEL", "qwen3.5:4b")

        secrets_raw = db.get_integration_secrets_raw(user_id)
        try:
            ai_health = ai.check_health()
        except Exception:
            ai_health = {"connected": False, "model_name": default_model, "available_models": []}

        available_models = ai_health.get("available_models") or [
            ai_health.get("model_name") or default_model
        ]
        cf_secret = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
        nv_secret = secrets_raw.get("nvidia") or (
            os.getenv("NVIDIA_API_KEY") or os.getenv("CLARIVIO_NVIDIA_API_KEY", "")
        ).strip()

        def _mask(v: str) -> str:
            c = v.strip()
            if not c:
                return ""
            return "••••" if len(c) <= 6 else f"{c[:3]}••••{c[-4:]}"

        api_providers = [
            {
                "id": "cloudflare",
                "name": "Cloudflare Workers AI",
                "description": "Fast FLUX.1-schnell visual concept generation via Cloudflare Workers AI.",
                "category": "api_key",
                "inputType": "password",
                "credentialLabel": "Cloudflare API Token",
                "placeholder": "cf_...",
                "supported": True,
                "connected": bool(cf_secret and os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()),
                "source": "server_env" if (cf_secret and os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()) else "none",
                "maskedCredential": _mask(cf_secret),
            },
            {
                "id": "nvidia",
                "name": "NVIDIA FLUX.2",
                "description": "High-craft visual concept generation via NVIDIA NIM FLUX.2 Klein 4B.",
                "category": "api_key",
                "inputType": "password",
                "credentialLabel": "NVIDIA API Key",
                "placeholder": "nvapi-...",
                "supported": True,
                "connected": bool(nv_secret),
                "source": "user_saved" if secrets_raw.get("nvidia") else ("server_env" if (os.getenv("NVIDIA_API_KEY") or os.getenv("CLARIVIO_NVIDIA_API_KEY", "")).strip() else "none"),
                "maskedCredential": _mask(nv_secret),
            },
        ]

        google_oauth_ready = bool(os.getenv("CLARIVIO_GOOGLE_CLIENT_ID", "").strip())
        github_oauth_ready = bool(os.getenv("CLARIVIO_GITHUB_CLIENT_ID", "").strip())

        oauth_apps = [
            {
                "id": "google_drive",
                "name": "Google Drive",
                "description": "Import client specs and export project briefs directly to Drive folders.",
                "category": "oauth",
                "supported": google_oauth_ready,
                "available": google_oauth_ready,
                "connected": False,
                "status": "ready" if google_oauth_ready else "coming_soon",
                "statusLabel": "Available" if google_oauth_ready else "Coming Soon · OAuth Setup Required",
            },
            {
                "id": "gmail",
                "name": "Gmail",
                "description": "Pull client email threads directly into Clarivio request intake.",
                "category": "oauth",
                "supported": google_oauth_ready,
                "available": google_oauth_ready,
                "connected": False,
                "status": "ready" if google_oauth_ready else "coming_soon",
                "statusLabel": "Available" if google_oauth_ready else "Coming Soon · OAuth Setup Required",
            },
            {
                "id": "github",
                "name": "GitHub",
                "description": "Sync deliverables checklists with repository issues and milestones.",
                "category": "oauth",
                "supported": github_oauth_ready,
                "available": github_oauth_ready,
                "connected": False,
                "status": "ready" if github_oauth_ready else "coming_soon",
                "statusLabel": "Available" if github_oauth_ready else "Coming Soon · OAuth Setup Required",
            },
        ]

        connected_apps = [
            {
                "id": "ollama",
                "name": (
                    "Cloud LLM Engine"
                    if ai_health.get("provider") == "openai_compatible"
                    else "Local Ollama Engine"
                ),
                "type": (
                    "Cloud AI Runtime"
                    if ai_health.get("provider") == "openai_compatible"
                    else "Local AI Runtime"
                ),
                "status": "connected" if ai_health.get("connected") else "disconnected",
                "detail": (
                    f"{ai_health.get('model_name')} at {ai_health.get('host', 'http://127.0.0.1:11434')}"
                    if ai_health.get("connected")
                    else "Configure GROQ_API_KEY / GEMINI_API_KEY / OPENAI_API_KEY or start Ollama locally."
                ),
                "canDisconnect": False,
            },
            *[
                {
                    "id": p["id"],
                    "name": p["name"],
                    "type": "Visual Generation Provider",
                    "status": "connected",
                    "detail": (
                        f"Configured ({p['maskedCredential']})"
                        if p["maskedCredential"]
                        else "Connected"
                    ),
                    "canDisconnect": p["source"] == "user_saved",
                }
                for p in api_providers
                if p["connected"]
            ],
        ]

        return {
            "availableModels": list(dict.fromkeys(str(m) for m in available_models if m)),
            "defaultModel": str(ai_health.get("model_name") or default_model),
            "ollamaConnected": bool(ai_health.get("connected")),
            "apiProviders": api_providers,
            "oauthApps": oauth_apps,
            "connectedApplications": connected_apps,
        }

    @app.get("/api/users/{user_id}/preferences")
    def get_user_preferences(user_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            prefs = db.get_user_preferences(user_id)
            try:
                ai_health = ai.check_health()
            except Exception:
                ai_health = {"available_models": ["qwen3.5:4b"]}
            prefs["supportedModels"] = list(
                dict.fromkeys(
                    str(m)
                    for m in (ai_health.get("available_models") or ["qwen3.5:4b"])
                    if m
                )
            )
            return prefs
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/users/{user_id}/preferences")
    def save_user_preferences(
        user_id: str, data: UserPreferencesUpdateRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            updates = data.model_dump(exclude_none=True)
            return db.save_user_preferences(user_id, updates)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/users/{user_id}/password")
    def change_user_password(
        user_id: str, data: ChangePasswordRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            db.change_user_password(
                user_id,
                current_password=data.currentPassword,
                new_password=data.newPassword,
            )
            payload: dict[str, Any] = {
                "status": "ok",
                "message": "Password updated successfully.",
            }
            if hasattr(db, "issue_account_credential_token"):
                cred_token = db.issue_account_credential_token(user_id)
                if cred_token:
                    payload["credentialToken"] = cred_token
            return payload
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/users/{user_id}/export")
    def export_user_account(user_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            return db.export_user_data(user_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/users/{user_id}")
    def delete_user_account(
        user_id: str, data: DeleteAccountRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            images_dir = _resolve_images_dir()
            result = db.delete_user_account(
                user_id, password=data.password, generated_images_dir=images_dir
            )
            return {"status": "ok", **result}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/users/{user_id}/storage")
    def get_user_storage(user_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            return db.get_storage_summary(user_id, generated_images_dir=_resolve_images_dir())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/users/{user_id}/storage/clear-temp")
    def clear_user_temporary_files(user_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            db.get_user_preferences(user_id)
            cleared = db.clear_temporary_cache(generated_images_dir=_resolve_images_dir())
            summary = db.get_storage_summary(user_id, generated_images_dir=_resolve_images_dir())
            return {"status": "ok", **cleared, "storage": summary}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/users/{user_id}/projects/{project_id}")
    def delete_user_project(
        user_id: str, project_id: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id, project_id=project_id)
        try:
            db.delete_user_project(
                user_id, project_id, generated_images_dir=_resolve_images_dir()
            )
            if ai._orchestrator is not None:
                ai._orchestrator.memory_store._projects.pop(project_id, None)
                ai._orchestrator.memory_store._persist()
            summary = db.get_storage_summary(user_id, generated_images_dir=_resolve_images_dir())
            return {"status": "ok", "deletedProjectId": project_id, "storage": summary}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/users/{user_id}/projects/{project_id}/clear-chat")
    def clear_project_chat(
        user_id: str, project_id: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id, project_id=project_id)
        try:
            cleared_count = db.clear_project_chat_history(user_id, project_id)
            summary = db.get_storage_summary(user_id, generated_images_dir=_resolve_images_dir())
            return {
                "status": "ok",
                "projectId": project_id,
                "clearedMessages": cleared_count,
                "storage": summary,
            }
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/users/{user_id}/projects/{project_id}/attachments/{attachment_id}")
    def delete_project_attachment_route(
        user_id: str, project_id: str, attachment_id: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id, project_id=project_id)
        try:
            remaining = db.delete_project_attachment(user_id, project_id, attachment_id)
            summary = db.get_storage_summary(user_id, generated_images_dir=_resolve_images_dir())
            return {"status": "ok", "attachments": remaining, "storage": summary}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/users/{user_id}/projects/{project_id}/images/{filename}")
    def delete_generated_image_route(
        user_id: str, project_id: str, filename: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id, project_id=project_id)
        try:
            freed = db.delete_generated_image_file(
                user_id, project_id, filename, generated_images_dir=_resolve_images_dir()
            )
            summary = db.get_storage_summary(user_id, generated_images_dir=_resolve_images_dir())
            return {"status": "ok", "freedBytes": freed, "storage": summary}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/users/{user_id}/integrations")
    def get_integrations_route(user_id: str, request: Request) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        try:
            return _build_integrations_payload(user_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/users/{user_id}/integrations/{provider_id}/connect")
    def connect_integration_route(
        user_id: str, provider_id: str, data: IntegrationConnectRequest, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        if provider_id not in {"nvidia"}:
            raise HTTPException(
                status_code=400,
                detail=f"Integration '{provider_id}' requires server configuration and cannot accept manual tokens.",
            )
        credential = data.credential.strip()
        try:
            db.save_integration_secret(user_id, provider_id, credential)
            owners = db.count_secret_owners() if hasattr(db, "count_secret_owners") else 1
            if owners <= 1:
                _apply_runtime_provider_secret(provider_id, credential)
            else:
                _reset_runtime_secrets_to_env()
            return {"status": "ok", "integrations": _build_integrations_payload(user_id)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/users/{user_id}/integrations/{provider_id}/disconnect")
    def disconnect_integration_route(
        user_id: str, provider_id: str, request: Request
    ) -> dict[str, Any]:
        _authorize_actor(request, target_user_id=user_id)
        if provider_id not in {"nvidia"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot disconnect '{provider_id}' directly.",
            )
        try:
            db.save_integration_secret(user_id, provider_id, None)
            owners = db.count_secret_owners() if hasattr(db, "count_secret_owners") else 1
            if owners <= 1:
                remaining = (
                    db.list_all_integration_secrets_raw()
                    if hasattr(db, "list_all_integration_secrets_raw")
                    else {}
                )
                _apply_runtime_provider_secret(
                    provider_id,
                    remaining.get(provider_id) or env_provider_defaults.get(provider_id),
                )
            else:
                _reset_runtime_secrets_to_env()
            return {"status": "ok", "integrations": _build_integrations_payload(user_id)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=str(assets_dir)),
            name="frontend-assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str, request: Request) -> Response:
        normalized = full_path.lstrip("/")
        if (
            normalized == "api"
            or normalized.startswith("api/")
            or normalized in {"docs", "redoc", "openapi.json"}
            or normalized.startswith("docs/")
        ):
            raise HTTPException(status_code=404, detail="Not Found")

        asset_file = _resolve_dist_file(dist_dir, normalized)
        if asset_file is not None:
            return FileResponse(asset_file)

        if dist_index.is_file() and _wants_html_response(request):
            return FileResponse(dist_index)

        raise HTTPException(status_code=404, detail="Not Found")

    return app


app = create_backend_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host=os.getenv("CLARIVIO_HOST", "127.0.0.1"),
        port=int(os.getenv("CLARIVIO_PORT", "8000")),
    )
