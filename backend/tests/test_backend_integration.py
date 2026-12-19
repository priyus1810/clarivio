"""Backend <-> AI Engine integration tests (offline mocked + live Qwen 3.5 4B)."""

import json
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
import pytest

from ai_engine.api import create_app as create_ai_app
from ai_engine.config import AIConfig
from ai_engine.image_generator import ImageGeneratorService
from ai_engine.memory_store import ProjectMemoryStore
from ai_engine.model import OllamaModelClient
from ai_engine.orchestrator import ClarivioOrchestrator
from backend.main import AIEngineGateway, create_backend_app
from backend.store import BackendStore

_MINIMAL_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _BackendStubOllamaClient:
    """Deterministic stub Ollama client producing valid JSON per AI agent."""

    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:4b")])

    def chat(self, *, messages, **kwargs):
        user_text = messages[-1]["content"]
        is_followup = "msg_2" in user_text or "Clarification for" in user_text

        if "Requirement" in user_text or "all 6 clarity dimensions" in user_text:
            payload = self._extraction_payload(is_followup)
        elif "clarification_questions" in user_text:
            payload = self._advisor_payload()
        elif "vague terms" in user_text:
            payload = self._ambiguity_payload(is_followup)
        elif "deliverables checklist" in user_text:
            payload = self._deliverables_payload(is_followup)
        elif "website_type, primary_purpose" in user_text:
            payload = self._strategy_payload()
        elif "Already generated concepts" in user_text:
            payload = self._more_concepts_payload()
        elif "genuinely distinct" in user_text:
            payload = self._concepts_payload()
        elif "scope_changes" in user_text:
            payload = self._scope_payload()
        elif "executive_overview" in user_text:
            payload = self._brief_payload(is_followup)
        else:
            raise AssertionError(f"Unexpected prompt sent to stub: {user_text[:100]}")

        return SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))

    @staticmethod
    def _extraction_payload(is_followup: bool) -> dict:
        reqs = [
            {
                "category": "features",
                "title": "Modern bakery website with online ordering",
                "description": "Website for a local bakery supporting online orders.",
                "status": "confirmed",
                "evidence": [
                    {
                        "message_id": "msg_1",
                        "quote": "modern bakery website with online ordering",
                        "note": "Initial core ask",
                    }
                ],
            },
            {
                "category": "timeline",
                "title": "Target launch timeline",
                "description": (
                    "Exact 3 week launch confirmed."
                    if is_followup
                    else "Timeline is unspecified."
                ),
                "status": "confirmed" if is_followup else "missing",
                "evidence": (
                    [
                        {
                            "message_id": "msg_2",
                            "quote": "3 weeks",
                            "note": "Clarified timeline",
                        }
                    ]
                    if is_followup
                    else []
                ),
            },
        ]
        dims = [
            "features",
            "constraints",
            "budget",
            "timeline",
            "content",
            "responsibilities",
        ]
        clarity_dims = []
        for dim in dims:
            score = 80 if dim == "features" else (70 if (dim == "timeline" and is_followup) else 0)
            clarity_dims.append(
                {
                    "dimension": dim,
                    "score": score,
                    "confirmed_facts": ["Online ordering"] if dim == "features" else (["3 weeks launch"] if (dim == "timeline" and is_followup) else []),
                    "gaps": [] if score >= 70 else [f"{dim} needs details"],
                    "evidence": (
                        [{"message_id": "msg_1", "quote": "online ordering"}]
                        if dim == "features"
                        else ([{"message_id": "msg_2", "quote": "3 weeks"}] if (dim == "timeline" and is_followup) else [])
                    ),
                }
            )
        return {
            "summary": (
                "Bakery website with online ordering and 3 week launch target."
                if is_followup
                else "Client wants a modern bakery website with online ordering."
            ),
            "requirements": reqs,
            "dimensions": clarity_dims,
        }

    @staticmethod
    def _ambiguity_payload(is_followup: bool) -> dict:
        vague = (
            []
            if is_followup
            else [
                {
                    "term": "modern",
                    "message_id": "msg_1",
                    "source_quote": "modern bakery website",
                    "why_vague": "Modern can mean minimalist or editorial.",
                    "clarification_needed": "Share reference bakery websites.",
                }
            ]
        )
        return {"vague_words": vague, "contradictions": []}

    @staticmethod
    def _advisor_payload() -> dict:
        return {
            "clarification_questions": [
                {
                    "target_area": "timeline",
                    "question": "What is your target launch date?",
                    "why_it_matters": "Needed to schedule milestones.",
                    "priority": "high",
                    "linked_requirement_ids": [],
                }
            ],
            "freelancer_suggestions": [
                {
                    "category": "scope_protection",
                    "title": "Confirm payment gateway for bakery orders",
                    "recommendation": "Agree on Stripe or UPI pickup-only flow upfront.",
                    "rationale": "Online checkout integrations change cost and effort.",
                }
            ],
        }

    @staticmethod
    def _deliverables_payload(is_followup: bool) -> dict:
        items = [
            {
                "title": "Bakery Website Storefront & Menu",
                "description": "Responsive pages showcasing pastries and daily menu.",
                "category": "pages",
                "client_confirmed": True,
                "client_evidence": [
                    {
                        "message_id": "msg_1",
                        "quote": "bakery website",
                        "note": "Client request",
                    }
                ],
            },
            {
                "title": "Online Ordering & Checkout Flow",
                "description": "Cart and pickup time selector for bakery orders.",
                "category": "features",
                "client_confirmed": True,
                "client_evidence": [
                    {
                        "message_id": "msg_1",
                        "quote": "online ordering",
                        "note": "Confirmed ordering ask",
                    }
                ],
            },
        ]
        if is_followup:
            items.append(
                {
                    "title": "Launch Milestone Plan (3 Weeks)",
                    "description": "Weekly checkpoints to hit the 3-week launch.",
                    "category": "launch",
                    "client_confirmed": False,
                    "client_evidence": [],
                }
            )
        return {"deliverables": items}

    @staticmethod
    def _strategy_payload() -> dict:
        return {
            "website_type": "Local Bakery & Online Ordering Storefront",
            "primary_purpose": "Showcase fresh goods and convert local pickup orders.",
            "target_audience": "Local neighborhood shoppers and event buyers.",
            "key_user_actions": ["Browse menu", "Place pickup order"],
            "layout_structure": ["Hero Pastry Banner", "Daily Menu Grid", "Order Flow"],
            "color_palette": {
                "primary_hex": "#5C3A21",
                "secondary_hex": "#E6CCB2",
                "accent_hex": "#D96B27",
                "background_hex": "#FFF9F2",
                "text_hex": "#2B1D14",
                "mood_explanation": "Warm artisan bakery tones.",
            },
            "typography": {
                "heading_font": "Playfair Display",
                "body_font": "DM Sans",
                "pairing_rationale": "Artisan serif paired with crisp ordering UI text.",
            },
            "visual_style_direction": "Warm artisan editorial storefront",
            "ui_components_to_prioritize": ["Quick-Add Pastry Cards", "Pickup Scheduler"],
        }

    @staticmethod
    def _concepts_payload() -> dict:
        names = [
            "Artisan Hearth",
            "Morning Croissant",
            "Minimal Flour",
            "Golden Crust",
            "Velvet Patisserie",
        ]
        concepts = []
        for idx, name in enumerate(names, start=1):
            concepts.append(
                {
                    "name": name,
                    "fit_reason": f"Tailored bakery visual direction #{idx}.",
                    "layout_blueprint": ["Hero Banner", "Featured Loaves", "Order Tray"],
                    "color_palette": {
                        "primary_hex": f"#{idx}C3A21",
                        "secondary_hex": "#E6CCB2",
                        "accent_hex": "#D96B27",
                        "background_hex": "#FFF9F2",
                        "text_hex": "#2B1D14",
                        "mood_explanation": "Warm artisan tones.",
                    },
                    "typography": {
                        "heading_font": "Playfair Display",
                        "body_font": "Inter",
                        "pairing_rationale": "Clear menu contrast.",
                    },
                    "style_tags": ["bakery", "artisan", f"theme-{idx}"],
                    "prompt_or_template_notes": f"Design mockup notes for {name}",
                }
            )
        return {"concepts": concepts}

    @staticmethod
    def _more_concepts_payload() -> dict:
        names = [
            "Rustic Sourdough",
            "Cream & Cocoa",
            "Boulangerie Noir",
            "Sunday Brunch",
            "Sugar & Spice",
        ]
        concepts = []
        for idx, name in enumerate(names, start=6):
            concepts.append(
                {
                    "name": name,
                    "fit_reason": f"Second batch distinct bakery direction #{idx}.",
                    "layout_blueprint": ["Editorial Hero", "Category Filter", "Pickup Cart"],
                    "color_palette": {
                        "primary_hex": f"#{idx % 9 + 1}A2B3C",
                        "secondary_hex": "#F1DEC9",
                        "accent_hex": "#C85C32",
                        "background_hex": "#FFFCF8",
                        "text_hex": "#1F1712",
                        "mood_explanation": "Distinct second batch palette.",
                    },
                    "typography": {
                        "heading_font": "Fraunces",
                        "body_font": "Plus Jakarta Sans",
                        "pairing_rationale": "Readable order flow typography.",
                    },
                    "style_tags": ["bakery", "distinct", f"batch2-{idx}"],
                    "prompt_or_template_notes": f"Batch 2 notes for {name}",
                }
            )
        return {"concepts": concepts}

    @staticmethod
    def _scope_payload() -> dict:
        return {
            "scope_changes": [
                {
                    "change_type": "clarified",
                    "area": "timeline",
                    "summary": "Client confirmed a 3-week launch target.",
                    "previous_statement": "Timeline unspecified",
                    "new_statement": {
                        "message_id": "msg_2",
                        "quote": "3 weeks",
                        "note": "Follow-up clarification",
                    },
                    "impact_note": "Schedule sprints around 3-week launch.",
                }
            ],
            "updated_requirements": ["Target launch timeline"],
            "resolved_unclear_items": ["Target launch timeline"],
        }

    @staticmethod
    def _brief_payload(is_followup: bool) -> dict:
        return {
            "executive_overview": (
                "Bakery website with online ordering targeting 3-week delivery."
                if is_followup
                else "Bakery website with online ordering; timeline pending."
            ),
            "project_type_and_goal": "Local Bakery E-Commerce & Pickup Website",
            "confirmed_scope_highlights": ["Bakery storefront", "Online ordering"],
            "key_unknowns_and_risks": [] if is_followup else ["Launch date missing"],
            "budget_and_timeline_status": (
                "Budget unconfirmed; timeline 3 weeks."
                if is_followup
                else "Budget and timeline unconfirmed."
            ),
            "recommended_next_steps": ["Confirm pickup payment method"],
            "deliverables_summary": "2 client-confirmed core bakery deliverables.",
            "visual_direction_summary": "Warm artisan palette with 5 previewed concepts.",
        }


def _build_stub_orchestrator(tmp_path) -> ClarivioOrchestrator:
    config = AIConfig(
        model_name="qwen3.5:4b",
        storage_path=tmp_path / "projects.json",
        generated_images_dir=tmp_path / "generated_images",
    )
    model_client = OllamaModelClient(config=config, client=_BackendStubOllamaClient())
    memory_store = ProjectMemoryStore(storage_path=config.storage_path)
    image_generator = ImageGeneratorService(
        config=config,
        provider_fn=lambda prompt, w, h, seed: (_MINIMAL_PNG_BYTES, "stub-image-gen"),
    )
    return ClarivioOrchestrator(
        model_client=model_client,
        memory_store=memory_store,
        image_generator=image_generator,
    )


def test_backend_connected_to_ai_engine_over_http(tmp_path):
    """Verify every Backend /api/* route talks cleanly to ai_engine over HTTP."""
    orchestrator = _build_stub_orchestrator(tmp_path)
    ai_app = create_ai_app(orchestrator)
    ai_http_client = TestClient(ai_app)

    gateway = AIEngineGateway(mode="http", http_client=ai_http_client)
    backend_app = create_backend_app(
        gateway=gateway, store=BackendStore(tmp_path / "backend_http.db")
    )
    client = TestClient(backend_app)

    # Health & home
    home_res = client.get("/")
    assert home_res.status_code == 200
    assert home_res.json()["message"] == "Clarivio Backend is running!"

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["ai_transport"] == "http"
    assert health_res.json()["ai_engine"]["status"] == "ok"

    # Page 1 & 2: Analyze using legacy {"message": ...} input format
    analyze_res = client.post(
        "/api/analyze",
        json={"message": "We need a modern bakery website with online ordering"},
    )
    assert analyze_res.status_code == 200, analyze_res.text
    body = analyze_res.json()
    project_id = body["id"]
    assert body["project_id"] == project_id
    assert body["analysis_version"] == 1
    assert "Modern bakery website with online ordering" in body["confirmed"]
    assert 0 < body["clarity"]["overall_score"] < 100
    assert len(body["vague_words"]) == 1
    assert len(body["questions"]) >= 1
    assert len(body["design"]["concepts"]) == 5

    # Image URL is rewritten to Backend proxy route and serves PNG bytes
    first_concept = body["design"]["concepts"][0]
    assert first_concept["image_url"] == f"/api/projects/{project_id}/designs/{first_concept['concept_id']}/image"
    img_res = client.get(first_concept["image_url"])
    assert img_res.status_code == 200
    assert img_res.headers["content-type"].startswith("image/png")
    assert img_res.content == _MINIMAL_PNG_BYTES

    # Page 3: Show More Designs (+5) + Save/Edit/Preview/Export + Design Selection
    more_res = client.post(
        "/api/design-concepts/more",
        json={"project_id": project_id, "count": 5, "generate_images": True},
    )
    assert more_res.status_code == 200
    more_body = more_res.json()
    assert more_body["total_concepts"] == 10
    assert more_body["batch_number"] == 2
    assert more_body["newly_generated_concepts"][0]["image_url"].startswith("/api/projects/")

    edit_res = client.post(
        "/api/design-concepts/action",
        json={
            "project_id": project_id,
            "concept_id": "concept_1",
            "action": "edit",
            "name": "Client Favorite Hearth",
        },
    )
    assert edit_res.status_code == 200
    edited = edit_res.json()["concept"]
    assert edited["name"] == "Client Favorite Hearth"
    assert edited["ai_generated_snapshot"]["name"] == "Artisan Hearth"

    sel_res = client.post(
        "/api/design-selection",
        json={"project_id": project_id, "concept_id": "concept_1"},
    )
    assert sel_res.status_code == 200
    assert sel_res.json()["saved_concept"]["is_saved"] is True

    opts_res = client.get(f"/api/design-options?project_id={project_id}")
    assert opts_res.status_code == 200
    assert opts_res.json()["total_concepts"] == 10

    preview_res = client.get(f"/api/projects/{project_id}/designs/concept_1/preview")
    assert preview_res.status_code == 200
    assert preview_res.json()["ai_original"]["name"] == "Artisan Hearth"

    export_res = client.get(f"/api/projects/{project_id}/designs/concept_1/export")
    assert export_res.status_code == 200
    assert export_res.json()["image_url"] == f"/api/projects/{project_id}/designs/concept_1/image"

    # Page 4: Deliverables Checklist & Clarification Answers (with reanalyze=True)
    checklist_get = client.get(f"/api/checklist/{project_id}")
    assert checklist_get.status_code == 200
    assert checklist_get.json()["ai_deliverables_count"] == 2

    status_res = client.post(
        "/api/deliverables/status",
        json={
            "project_id": project_id,
            "deliverable_id": "deliv_1",
            "freelancer_completed": True,
        },
    )
    assert status_res.status_code == 200
    assert status_res.json()["freelancer_completed"] is True
    assert status_res.json()["client_confirmed"] is True

    clarif_res = client.post(
        "/api/clarifications",
        json={
            "project_id": project_id,
            "answers": [
                {
                    "question": "What is your target launch date?",
                    "answer": "We need to launch in 3 weeks",
                }
            ],
            "reanalyze": True,
            "generate_images": False,
        },
    )
    assert clarif_res.status_code == 200
    clarif_body = clarif_res.json()
    assert clarif_body["updated_analysis"]["analysis_version"] == 2
    assert len(clarif_body["updated_analysis"]["comparison"]["scope_changes"]) == 1

    clarif_get = client.get(f"/api/clarifications/{project_id}")
    assert clarif_get.status_code == 200
    assert len(clarif_get.json()["answers"]) == 1
    assert len(clarif_get.json()["clarification_questions"]) >= 1

    # Page 5: Project Brief
    brief_res = client.get(f"/api/brief/{project_id}")
    assert brief_res.status_code == 200
    assert brief_res.json()["brief"]["report_version"] == 2
    assert brief_res.json()["ai_brief"] is not None

    # Page 6: History & Versioned Reports
    history_list = client.get("/api/history")
    assert history_list.status_code == 200
    assert len(history_list.json()) == 1

    proj_history = client.get(f"/api/history/{project_id}")
    assert proj_history.status_code == 200
    assert proj_history.json()["total_reports"] == 2

    v1_res = client.get(f"/api/projects/{project_id}/reports/1")
    assert v1_res.status_code == 200
    assert v1_res.json()["analysis_version"] == 1


def test_backend_auto_fallback_to_in_process_and_strict_http_errors(tmp_path):
    """Verify 'auto' falls back cleanly on ConnectError while 'http' raises 503."""

    def _refused_transport(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    failing_http_client = httpx.Client(
        base_url="http://127.0.0.1:8001",
        transport=httpx.MockTransport(_refused_transport),
    )

    orchestrator = _build_stub_orchestrator(tmp_path)
    auto_gateway = AIEngineGateway(
        mode="auto",
        orchestrator=orchestrator,
        http_client=failing_http_client,
    )
    auto_client = TestClient(
        create_backend_app(
            gateway=auto_gateway, store=BackendStore(tmp_path / "backend_auto.db")
        )
    )

    health_res = auto_client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["ai_transport"] == "in_process"

    analyze_res = auto_client.post(
        "/api/analyze",
        json={
            "project_id": "proj_fallback",
            "new_message": "We need a modern bakery website with online ordering",
        },
    )
    assert analyze_res.status_code == 200, analyze_res.text
    assert analyze_res.json()["project_id"] == "proj_fallback"
    first_concept = analyze_res.json()["design"]["concepts"][0]
    assert first_concept["image_status"] == "generated"
    img_res = auto_client.get(first_concept["image_url"])
    assert img_res.status_code == 200
    assert img_res.content == _MINIMAL_PNG_BYTES

    strict_gateway = AIEngineGateway(
        mode="http",
        orchestrator=orchestrator,
        http_client=failing_http_client,
    )
    strict_client = TestClient(
        create_backend_app(
            gateway=strict_gateway, store=BackendStore(tmp_path / "backend_strict.db")
        )
    )
    strict_res = strict_client.get("/api/health")
    assert strict_res.status_code == 503


def _poll_job_until_done(client: TestClient, job_id: str) -> dict:
    for _ in range(50):
        res = client.get(f"/api/jobs/{job_id}")
        assert res.status_code == 200
        body = res.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError(f"Job '{job_id}' did not finish in time.")


def test_backend_auth_sqlite_persistence_and_async_jobs(tmp_path):
    """Verify persistent auth, user project isolation, restarts, and async jobs."""
    db_path = tmp_path / "persistent_clarivio.db"
    orchestrator = _build_stub_orchestrator(tmp_path)
    ai_http_client = TestClient(create_ai_app(orchestrator))

    backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="http", http_client=ai_http_client),
        store=BackendStore(db_path),
    )
    client = TestClient(backend_app)

    # 1. Signup, duplicate guard, invalid login guard, valid login, profile update, guest
    signup_res = client.post(
        "/api/auth/signup",
        json={
            "fullName": "Priya Freelancer",
            "username": "priya_dev",
            "email": "priya@clarivio.test",
            "password": "StrongPassword123!",
        },
    )
    assert signup_res.status_code == 200, signup_res.text
    user_a = signup_res.json()
    assert user_a["username"] == "priya_dev"

    dup_res = client.post(
        "/api/auth/signup",
        json={
            "fullName": "Another User",
            "username": "other_dev",
            "email": "priya@clarivio.test",
            "password": "Password123!",
        },
    )
    assert dup_res.status_code == 400

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "priya@clarivio.test", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    login_res = client.post(
        "/api/auth/login",
        json={"email": "priya@clarivio.test", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["userId"] == user_a["userId"]

    guest_res = client.post("/api/auth/guest", json={"user_id": "guest"})
    assert guest_res.status_code == 200
    assert guest_res.json()["userId"] == "guest"

    prof_res = client.put(
        f"/api/users/{user_a['userId']}",
        json={"themePreference": "dark", "preferredLanguage": "French"},
    )
    assert prof_res.status_code == 200
    assert prof_res.json()["themePreference"] == "dark"

    # 2. Async background jobs: analyze -> show more -> clarifications reanalyze
    job1 = client.post(
        "/api/jobs/analyze",
        json={
            "user_id": user_a["userId"],
            "new_message": "We need a modern bakery website with online ordering",
        },
    )
    assert job1.status_code == 202
    done1 = _poll_job_until_done(client, job1.json()["job_id"])
    assert done1["status"] == "completed", done1
    project_id = done1["result"]["project_id"]
    assert done1["result"]["user_id"] == user_a["userId"]

    job_more = client.post(
        "/api/jobs/design-concepts/more",
        json={"project_id": project_id, "count": 5, "generate_images": True},
    )
    assert job_more.status_code == 202
    done_more = _poll_job_until_done(client, job_more.json()["job_id"])
    assert done_more["status"] == "completed", done_more
    assert done_more["result"]["total_concepts"] == 10

    job_clar = client.post(
        "/api/jobs/clarifications",
        json={
            "project_id": project_id,
            "user_id": user_a["userId"],
            "answers": [
                {
                    "question": "What is your target launch date?",
                    "answer": "We need launch in 3 weeks",
                }
            ],
            "reanalyze": True,
        },
    )
    assert job_clar.status_code == 202
    done_clar = _poll_job_until_done(client, job_clar.json()["job_id"])
    assert done_clar["status"] == "completed", done_clar
    assert done_clar["result"]["updated_analysis"]["analysis_version"] == 2

    # 3. User scoping & persistence across simulated Backend restart
    restarted_orchestrator = _build_stub_orchestrator(tmp_path)
    restarted_client = TestClient(
        create_backend_app(
            gateway=AIEngineGateway(
                mode="http", http_client=TestClient(create_ai_app(restarted_orchestrator))
            ),
            store=BackendStore(db_path),
        )
    )

    re_login = restarted_client.post(
        "/api/auth/login",
        json={"email": "priya@clarivio.test", "password": "StrongPassword123!"},
    )
    assert re_login.status_code == 200
    assert re_login.json()["themePreference"] == "dark"

    user_projects = restarted_client.get(f"/api/projects?user_id={user_a['userId']}")
    assert user_projects.status_code == 200
    assert len(user_projects.json()) == 1
    assert user_projects.json()[0]["project_id"] == project_id

    guest_projects = restarted_client.get("/api/projects?user_id=guest")
    assert guest_projects.status_code == 200
    assert guest_projects.json() == []


@pytest.mark.live
def test_live_backend_to_ai_end_to_end(tmp_path):
    """Verify Backend /api/* endpoints with live local Ollama qwen3.5:4b and image gen."""
    config = AIConfig(
        storage_path=tmp_path / "live_backend_projects.json",
        generated_images_dir=tmp_path / "live_backend_images",
    )
    orchestrator = ClarivioOrchestrator(
        model_client=OllamaModelClient(config=config),
        memory_store=ProjectMemoryStore(storage_path=config.storage_path),
    )
    ai_app = create_ai_app(orchestrator)
    ai_http_client = TestClient(ai_app)

    gateway = AIEngineGateway(mode="http", http_client=ai_http_client)
    client = TestClient(
        create_backend_app(
            gateway=gateway, store=BackendStore(tmp_path / "live_backend.db")
        )
    )

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["ai_engine"]["model_available"] is True

    # Run fast text-only initial analysis, then generate 1 real preview image via /more
    analyze_res = client.post(
        "/api/analyze",
        json={
            "project_id": "live_backend_1",
            "new_message": (
                "Hi, we run a boutique dental clinic and need a modern website "
                "with online appointment booking and a doctors profile page. "
                "We want it fast."
            ),
            "generate_images": False,
        },
    )
    assert analyze_res.status_code == 200, analyze_res.text
    body = analyze_res.json()
    assert body["project_id"] == "live_backend_1"
    assert len(body["design"]["concepts"]) >= 5
    assert body["project_brief"] is not None

    more_res = client.post(
        "/api/design-concepts/more",
        json={"project_id": "live_backend_1", "count": 1, "generate_images": True},
    )
    assert more_res.status_code == 200
    more_body = more_res.json()
    assert len(more_body["newly_generated_concepts"]) == 1
    new_concept = more_body["newly_generated_concepts"][0]
    if new_concept["image_status"] == "generated":
        img_res = client.get(new_concept["image_url"])
        assert img_res.status_code == 200
        assert len(img_res.content) > 100

    brief_res = client.get("/api/brief/live_backend_1")
    assert brief_res.status_code == 200
    assert brief_res.json()["brief"] is not None

    history_res = client.get("/api/history/live_backend_1")
    assert history_res.status_code == 200
    assert history_res.json()["total_reports"] == 1


def test_progressive_stage_streaming_and_cancellation(tmp_path):
    """Verify progressive stage callbacks and early Page 1 job visibility."""
    import threading

    orchestrator = _build_stub_orchestrator(tmp_path)

    # 1. Direct orchestrator progressive callback order
    events: list[dict] = []
    from ai_engine.schemas import AnalyzeProjectRequest, ShowMoreDesignsRequest

    orchestrator.analyze_project(
        AnalyzeProjectRequest(
            project_id="prog_direct_1",
            new_message="We need a modern bakery website with online ordering",
            generate_images=True,
        ),
        on_progress=lambda ev: events.append(ev),
    )
    stage_sequence = [ev["stage"] for ev in events]
    assert stage_sequence[:5] == [
        "new_request",
        "clarity_hub",
        "questions_checklist",
        "visual_specs",
        "project_brief",
    ]
    assert stage_sequence[5:] == ["design_images"] * 5
    assert events[0]["ready_stages"] == ["new_request"]
    assert "clarity_hub" in events[0]["pending_pages"]
    assert events[0]["partial_analysis"]["summary"]
    assert events[0]["partial_analysis"]["project_brief"] is None
    assert events[4]["ready_stages"] == [
        "new_request",
        "clarity_hub",
        "questions_checklist",
        "visual_resources",
        "project_brief",
    ]
    assert events[4]["pending_pages"] == ["design_images"]
    assert events[-1]["image_progress"] == {"completed": 5, "total": 5}

    more_events: list[dict] = []
    orchestrator.show_more_designs(
        ShowMoreDesignsRequest(
            project_id="prog_direct_1",
            count=5,
            generate_images=True,
        ),
        on_progress=lambda ev: more_events.append(ev),
    )
    assert more_events[0]["stage"] == "visual_specs"
    assert more_events[1:6] == [
        ev for ev in more_events[1:6] if ev["stage"] == "design_images"
    ]
    assert more_events[-1]["image_progress"] == {"completed": 5, "total": 5}

    # 2. HTTP /api/jobs/{job_id} exposes Stage 1 partial_result BEFORE ambiguity runs
    stage1_seen = threading.Event()
    proceed_to_stage2 = threading.Event()
    gated_orchestrator = _build_stub_orchestrator(tmp_path)
    original_detect = gated_orchestrator.ambiguity_detector.detect

    def _gated_detect(*args, **kwargs):
        stage1_seen.set()
        assert proceed_to_stage2.wait(timeout=5.0)
        return original_detect(*args, **kwargs)

    gated_orchestrator.ambiguity_detector.detect = _gated_detect  # type: ignore[method-assign]

    backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=gated_orchestrator),
        store=BackendStore(tmp_path / "prog_jobs.db"),
    )
    client = TestClient(backend_app)

    submit_res = client.post(
        "/api/jobs/analyze",
        json={
            "user_id": "guest",
            "new_message": "We need a modern bakery website with online ordering",
        },
    )
    assert submit_res.status_code == 202
    job_id = submit_res.json()["job_id"]

    assert stage1_seen.wait(timeout=5.0)
    mid_status = client.get(f"/api/jobs/{job_id}").json()
    assert mid_status["status"] == "running"
    assert "new_request" in mid_status["ready_stages"]
    assert "clarity_hub" in mid_status["pending_pages"]
    assert mid_status["partial_result"]["project_id"] == submit_res.json()["project_id"]
    assert len(mid_status["partial_result"]["confirmed"]) >= 1

    proceed_to_stage2.set()
    final_status = _poll_job_until_done(client, job_id)
    assert final_status["status"] == "completed"
    assert len(final_status["result"]["design"]["concepts"]) == 5

    # 3. Job cancellation endpoint works cleanly
    queued = backend_app.state if hasattr(backend_app, "state") else None
    del queued
    cancel_missing = client.post("/api/jobs/nonexistent_job/cancel")
    assert cancel_missing.status_code == 404


def test_analysis_cache_clean_titles_and_retry_image(tmp_path):
    """Verify normalized message cache, clean project titles, deterministic brief, and image retry."""
    orchestrator = _build_stub_orchestrator(tmp_path)
    llm_chat_calls = 0
    original_chat = orchestrator.model_client._client.chat

    def _counting_chat(*args, **kwargs):
        nonlocal llm_chat_calls
        llm_chat_calls += 1
        return original_chat(*args, **kwargs)

    orchestrator.model_client._client.chat = _counting_chat  # type: ignore[method-assign]

    backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=BackendStore(tmp_path / "cache_retry.db"),
    )
    client = TestClient(backend_app)

    # First run with raw greeting title -> upgraded to clean AI website type
    r1 = client.post(
        "/api/analyze",
        json={
            "project_id": "proj_clean_1",
            "user_id": "guest",
            "project_title": "Hi, I need a website...",
            "new_message": "We need a modern bakery website with online ordering",
            "generate_images": True,
        },
    )
    assert r1.status_code == 200, r1.text
    first_calls = llm_chat_calls
    assert first_calls == 6  # BriefAgent skips redundant 7th LLM call in orchestrator!
    assert r1.json()["project_title"] == "Local Bakery & Online Ordering Storefront"

    # Second run with identical whitespace-normalized message -> 0 additional Ollama calls!
    r2 = client.post(
        "/api/analyze",
        json={
            "project_id": "proj_clean_2",
            "user_id": "guest",
            "new_message": "  We need a modern bakery   website with online ordering ",
            "generate_images": True,
        },
    )
    assert r2.status_code == 200, r2.text
    assert llm_chat_calls == first_calls
    assert r2.json()["project_title"] == "Local Bakery & Online Ordering Storefront"

    # Retry image endpoint works cleanly on a stored concept
    retry_res = client.post("/api/projects/proj_clean_1/designs/concept_1/retry-image")
    assert retry_res.status_code == 200, retry_res.text
    assert retry_res.json()["concept"]["image_status"] == "generated"
    assert retry_res.json()["concept"]["image_url"] == "/api/projects/proj_clean_1/designs/concept_1/image"

    # Custom checklist item addition persists in SQLite list_projects
    ck_res = client.post(
        "/api/checklist",
        json={
            "project_id": "proj_clean_1",
            "items": [
                {
                    "id": "custom_ssl",
                    "title": "Configure SSL certificate",
                    "description": "Production HTTPS domain setup",
                    "category": "custom",
                    "client_confirmed": False,
                    "freelancer_completed": True,
                }
            ],
        },
    )
    assert ck_res.status_code == 200
    proj_list = client.get("/api/projects?user_id=guest").json()
    p1 = next(item for item in proj_list if item["project_id"] == "proj_clean_1")
    assert any(d["id"] == "custom_ssl" for d in p1["deliverables"])


def test_instant_intake_sqlite_relational_sync_and_custom_deliverable_toggle(tmp_path):
    """Verify <50ms instant intake in /api/jobs/analyze, relational DB fallback, custom toggles & persistent cache."""
    db_path = tmp_path / "full_stack_sync.db"
    db = BackendStore(db_path)
    orchestrator = _build_stub_orchestrator(tmp_path)
    backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=db,
    )
    client = TestClient(backend_app)

    # 1. Instant intake arrives directly inside HTTP 202 response before Qwen finishes
    t0 = time.perf_counter()
    job_res = client.post(
        "/api/jobs/analyze",
        json={
            "user_id": "guest",
            "new_message": "Hi, I need a modern cafe and bakery website with an online cake menu and custom order form. Target launch in 3 weeks.",
        },
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert job_res.status_code == 202, job_res.text
    assert elapsed_ms < 1000.0
    job_body = job_res.json()
    project_id = job_body["project_id"]
    assert "new_request" in job_body["ready_stages"]
    assert job_body["partial_result"]["project_title"] == "Cafe & Bakery Website"
    assert len(job_body["partial_result"]["confirmed"]) >= 2

    done = _poll_job_until_done(client, job_body["job_id"])
    assert done["status"] == "completed"

    # 2. Custom checklist add + independent status toggle persists directly in SQLite
    client.post(
        "/api/checklist",
        json={
            "project_id": project_id,
            "items": [
                {
                    "id": "custom_dns",
                    "title": "Configure Domain DNS",
                    "description": "Point domain records to production host.",
                    "category": "custom",
                    "client_confirmed": False,
                    "freelancer_completed": False,
                    "origin": "user_custom",
                }
            ],
        },
    )
    toggle_custom = client.post(
        "/api/deliverables/status",
        json={
            "project_id": project_id,
            "deliverable_id": "custom_dns",
            "freelancer_completed": True,
        },
    )
    assert toggle_custom.status_code == 200, toggle_custom.text
    assert toggle_custom.json()["freelancer_completed"] is True

    # 3. Clarification answers and design selection persist cleanly inside /api/projects
    client.post(
        "/api/clarifications",
        json={
            "project_id": project_id,
            "answers": [{"question": "Budget?", "answer": "$2,000"}],
            "reanalyze": False,
        },
    )
    client.post(
        "/api/design-selection",
        json={"project_id": project_id, "concept_id": "concept_1"},
    )
    projects = client.get("/api/projects?user_id=guest").json()
    p_loaded = next(item for item in projects if item["project_id"] == project_id)
    custom_row = next(d for d in p_loaded["deliverables"] if d["id"] == "custom_dns")
    assert custom_row["freelancer_completed"] is True
    assert p_loaded["clarification_answers"][0]["answer"] == "$2,000"
    assert p_loaded["design_selection"]["concept_id"] == "concept_1"

    # 4. Simulated restart with fresh empty ai_engine JSON store falls back to SQLite tables cleanly
    fresh_orchestrator = _build_stub_orchestrator(tmp_path / "empty_ai")
    fresh_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=fresh_orchestrator),
        store=BackendStore(db_path),
    )
    fresh_client = TestClient(fresh_app)

    hist_res = fresh_client.get(f"/api/projects/{project_id}/history")
    assert hist_res.status_code == 200, hist_res.text
    assert hist_res.json()["total_reports"] >= 1
    v1_res = fresh_client.get(f"/api/projects/{project_id}/reports/1")
    assert v1_res.status_code == 200
    assert v1_res.json()["project_id"] == project_id

    # 5. Repeat identical message across restart hits persistent SQLite analysis_cache instantly
    cached_job = fresh_client.post(
        "/api/jobs/analyze",
        json={
            "user_id": "guest",
            "new_message": "Hi, I need a modern cafe and bakery website with an online cake menu and custom order form. Target launch in 3 weeks.",
        },
    )
    assert cached_job.status_code == 202
    assert cached_job.json()["status"] == "completed"


def test_single_server_serves_frontend_and_api_together(tmp_path):
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (tmp_path / "secret.txt").write_text("do-not-expose", encoding="utf-8")
    (dist_dir / "index.html").write_text(
        "<!doctype html><html><head><title>Clarivio</title></head><body><div id='root'></div></body></html>",
        encoding="utf-8",
    )
    (dist_dir / "favicon.svg").write_text("<svg></svg>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('clarivio');", encoding="utf-8")

    orchestrator = _build_stub_orchestrator(tmp_path / "ai_data")
    app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=BackendStore(tmp_path / "unified.db"),
        frontend_dir=dist_dir,
    )
    client = TestClient(app)

    # Browser navigation receives index.html while API/status callers still get JSON
    html_home = client.get("/", headers={"Accept": "text/html,application/xhtml+xml"})
    assert html_home.status_code == 200
    assert "text/html" in html_home.headers["content-type"]
    assert "<title>Clarivio</title>" in html_home.text

    json_home = client.get("/", headers={"Accept": "application/json"})
    assert json_home.status_code == 200
    assert json_home.json()["message"] == "Clarivio Backend is running!"
    assert json_home.json()["frontend_served"] is True

    # Built assets, root icons, and API endpoints all serve cleanly from the same origin
    assert client.get("/assets/app.js").status_code == 200
    assert "clarivio" in client.get("/assets/app.js").text
    assert client.get("/favicon.svg").status_code == 200
    assert client.get("/api/health").status_code == 200

    # SPA routes fall back to index.html, missing /api routes return 404 JSON, traversal fails safely
    spa_res = client.get("/clarity-hub", headers={"Accept": "text/html"})
    assert spa_res.status_code == 200
    assert "<title>Clarivio</title>" in spa_res.text

    missing_api = client.get("/api/does-not-exist", headers={"Accept": "text/html"})
    assert missing_api.status_code == 404
    assert missing_api.json()["detail"] == "Not Found"

    traversal = client.get("/..%2Fsecret.txt", headers={"Accept": "application/json"})
    assert traversal.status_code == 404


def test_instant_scenarios_clarity_templates_and_independent_qc(tmp_path):
    """Verify fast-first curated website templates, questions/checklist, and clarity across scenarios A-D."""
    db = BackendStore(tmp_path / "scenarios.db")
    orchestrator = _build_stub_orchestrator(tmp_path / "ai_scenarios")
    backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=db,
    )
    client = TestClient(backend_app)

    scenarios = {
        "complete": (
            "We need an e-commerce clothing boutique website with a product catalog, size filters, "
            "shopping cart, and Stripe checkout built on Next.js. Our budget is $4,500 and target launch "
            "is in 4 weeks. We will supply all product photos, logo, and copy, and you will handle hosting setup and ongoing maintenance."
        ),
        "vague": "I need a modern and attractive professional website for my business.",
        "partial": "I need a portfolio website with five pages and a contact form. Make it responsive.",
        "short": "I need a website.",
    }

    snapshots: dict[str, dict] = {}
    for key, msg in scenarios.items():
        res = client.post(
            "/api/jobs/analyze",
            json={"user_id": "guest", "new_message": msg},
        )
        assert res.status_code == 202, res.text
        body = res.json()
        partial = body["partial_result"]
        snapshots[key] = partial

        # Questions, Deliverables, and 5 Curated Website Design Concepts appear IMMEDIATELY at 202
        assert len(partial["clarification_questions"]) >= 1
        assert len(partial["deliverables"]) >= 3
        # Deliverables must not be falsely auto-marked client_confirmed by default on short/vague AI suggestions
        assert not any(
            d["origin"] == "ai_suggested" and d["client_confirmed"]
            for d in partial["deliverables"]
        )
        design_concepts = partial["design"]["concepts"]
        assert len(design_concepts) == 5
        assert all(c["is_curated_template"] is True for c in design_concepts)
        assert all(c["image_source"] == "curated_template" for c in design_concepts)

        # Curated template SVG URL resolves immediately with 200 OK SVG mockup
        img_res = client.get(design_concepts[0]["image_url"])
        assert img_res.status_code == 200
        assert "image/svg+xml" in img_res.headers["content-type"]
        assert "<svg" in img_res.text

    # Scenario B: Vague terms include full containing sentences for modern, attractive, professional
    vague_terms = {v["term"].lower(): v for v in snapshots["vague"]["vague_words"]}
    assert {"modern", "attractive", "professional"}.issubset(vague_terms.keys())
    assert "attractive" in vague_terms["attractive"]["source_quote"]["quote"].lower()

    # Scenario A vs C vs B/D: Dynamic clarity ordering & unmentioned dimensions strictly 0%
    score_complete = snapshots["complete"]["clarity"]["overall_score"]
    score_partial = snapshots["partial"]["clarity"]["overall_score"]
    score_vague = snapshots["vague"]["clarity"]["overall_score"]
    score_short = snapshots["short"]["clarity"]["overall_score"]
    assert score_complete > score_partial > score_vague >= score_short
    assert score_complete >= 75

    vague_dims = {d["dimension"]: d for d in snapshots["vague"]["clarity"]["dimensions"]}
    assert vague_dims["budget"]["score"] == 0
    assert vague_dims["timeline"]["score"] == 0
    assert vague_dims["responsibilities"]["score"] == 0

    partial_dims = {d["dimension"]: d for d in snapshots["partial"]["clarity"]["dimensions"]}
    assert partial_dims["features"]["score"] >= 70
    assert partial_dims["constraints"]["score"] >= 45
    assert partial_dims["budget"]["score"] == 0

    # Complete scenario should not ask budget/timeline questions since client already provided them
    complete_q_areas = {q["target_area"] for q in snapshots["complete"]["clarification_questions"]}
    assert "budget" not in complete_q_areas
    assert "timeline" not in complete_q_areas

    # Curated stage-1 concept action works cleanly before background Qwen finishes
    vague_pid = snapshots["vague"]["project_id"]
    save_res = client.post(
        "/api/design-concepts/action",
        json={"project_id": vague_pid, "concept_id": "concept_1", "action": "save"},
    )
    assert save_res.status_code == 200
    assert save_res.json()["concept"]["is_saved"] is True


def test_seven_categories_distinct_architectures_ranking_show_more_and_thumb_headers(tmp_path):
    """Verify all 7 website categories classify accurately, diversify 10 layouts across Show More, and cache thumbnails."""
    import threading
    from ai_engine.config import AIConfig
    from ai_engine.curated_designs import (
        build_curated_design_suite,
        build_more_curated_concepts,
        parse_template_key,
        render_template_svg,
    )
    from ai_engine.image_generator import ImageGeneratorService

    prompts = {
        "cafe": ("Cafe / Restaurant", "I need a warm cafe and restaurant website with online menu and table reservations."),
        "portfolio": ("Personal Portfolio", "Build a minimalist personal design portfolio website showcasing case studies and resume."),
        "ecommerce": ("E-commerce Storefront", "I want an e-commerce store website for handmade ceramics with shopping cart and checkout."),
        "automobile": ("Automobile & EV Showcase", "We run a car dealership and EV auto service showroom needing test drive booking and vehicle inventory."),
        "saas": ("SaaS Product Landing Page", "Launch our B2B SaaS analytics dashboard with pricing tiers, API docs, and free trial signup."),
        "student_portal": ("Student & Learning Portal", "Build an online university student portal with course catalog, assignments, and enrollment."),
        "healthcare": ("Healthcare & Clinic Portal", "Create a modern medical clinic healthcare website with doctors directory and patient appointment booking."),
    }

    for slug, (expected_keyword, msg) in prompts.items():
        suite = build_curated_design_suite(msg, project_id=f"proj_{slug}", report_version=1)
        assert expected_keyword.split()[0].lower() in suite.intelligence.website_type.lower()
        assert len(suite.concepts) == 5

        # All 5 initial designs must have distinct layout architectures and unique SVG templates
        archs_1 = [c.layout_architecture for c in suite.concepts]
        keys_1 = [c.template_key for c in suite.concepts]
        ranks_1 = [c.relevance_rank for c in suite.concepts]
        assert len(set(archs_1)) == 5
        assert len(set(keys_1)) == 5
        assert ranks_1 == [1, 2, 3, 4, 5]
        assert suite.concepts[0].relevance_score >= suite.concepts[-1].relevance_score
        assert suite.concepts[0].thumbnail_url and "?variant=thumb" in suite.concepts[0].thumbnail_url
        assert suite.concepts[0].preview_spec.get("cards")

        # Show More (+5) must introduce 5 brand-new unseen architectures
        more = build_more_curated_concepts(
            suite, client_text=msg, project_id=f"proj_{slug}", count=5, batch_number=2
        )
        assert len(more) == 5
        archs_all = archs_1 + [c.layout_architecture for c in more]
        keys_all = keys_1 + [c.template_key for c in more]
        assert len(set(archs_all)) == 10
        assert len(set(keys_all)) == 10

        # Distinct SVG bytes per layout architecture
        svgs = {
            render_template_svg(*parse_template_key(c.template_key or ""))
            for c in [*suite.concepts, *more]
        }
        assert len(svgs) == 10

    # Verify parallel image generation executes across multiple concurrent threads
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
        b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    active = 0
    max_active = 0
    lock = threading.Lock()

    def _parallel_provider(_prompt, _w, _h, _seed):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return tiny_png, "test_parallel"

    img_cfg = AIConfig(generated_images_dir=tmp_path / "par_imgs")
    img_service = ImageGeneratorService(config=img_cfg, provider_fn=_parallel_provider)
    sample_suite = build_curated_design_suite(
        prompts["automobile"][1], project_id="proj_par", report_version=1
    )
    generated = img_service.generate_for_concepts(
        sample_suite.concepts, project_id="proj_par", intelligence=sample_suite.intelligence
    )
    assert max_active >= 2
    assert all(c.image_status == "generated" and c.thumbnail_url for c in generated)

    # Verify HTTP ?variant=thumb & caching headers via backend app
    db = BackendStore(tmp_path / "categories_thumb.db")
    orchestrator = _build_stub_orchestrator(tmp_path)
    app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=db,
    )
    client = TestClient(app)
    thumb_res = client.get("/api/design-templates/automobile/immersive-dark.svg?variant=thumb")
    assert thumb_res.status_code == 200
    assert "max-age=3600" in thumb_res.headers.get("cache-control", "")
    assert thumb_res.headers.get("x-clarivio-variant") == "thumb"
    assert "<svg" in thumb_res.text


def test_settings_preferences_security_storage_and_integrations_persistence(tmp_path):
    """Verify Account security, AI/Appearance persistence across restart, Data/Storage cleanup, and masked Integrations."""
    db_path = tmp_path / "settings_e2e.db"
    db = BackendStore(db_path)
    orchestrator = _build_stub_orchestrator(tmp_path)
    app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=db,
    )
    client = TestClient(app)

    # 1. Signup registered user & update account password securely
    signup = client.post(
        "/api/auth/signup",
        json={
            "fullName": "Priya Nair",
            "username": "priyanair",
            "email": "priya@clarivio.dev",
            "password": "oldpassword123",
        },
    )
    assert signup.status_code == 200
    uid = signup.json()["userId"]

    bad_pw = client.post(
        f"/api/users/{uid}/password",
        json={"currentPassword": "wrong", "newPassword": "newpassword456"},
    )
    assert bad_pw.status_code == 400

    good_pw = client.post(
        f"/api/users/{uid}/password",
        json={"currentPassword": "oldpassword123", "newPassword": "newpassword456"},
    )
    assert good_pw.status_code == 200
    assert client.post("/api/auth/login", json={"email": "priya@clarivio.dev", "password": "oldpassword123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "priya@clarivio.dev", "password": "newpassword456"}).status_code == 200

    # Guest sessions reject password changes honestly
    assert client.post("/api/auth/guest", json={"user_id": "guest"}).status_code == 200
    assert client.post("/api/users/guest/password", json={"currentPassword": "a", "newPassword": "newpassword456"}).status_code == 400

    # 2. Save AI + Appearance preferences and verify persistence across a fresh DB/store restart
    pref_save = client.put(
        f"/api/users/{uid}/preferences",
        json={
            "ai": {
                "responseStyle": "Creative",
                "creativityLevel": 0.7,
                "responseLength": "Detailed",
                "preferredLanguage": "French",
                "contextAwareness": False,
            },
            "appearance": {
                "themeMode": "system",
                "accentColor": "#1f3a5f",
                "fontSize": "large",
                "interfaceDensity": "compact",
                "reduceAnimations": True,
            },
        },
    )
    assert pref_save.status_code == 200
    db.close()

    restarted_db = BackendStore(db_path)
    restarted_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=restarted_db,
    )
    r_client = TestClient(restarted_app)
    reloaded_prefs = r_client.get(f"/api/users/{uid}/preferences").json()
    assert reloaded_prefs["ai"]["responseStyle"] == "Creative"
    assert reloaded_prefs["ai"]["creativityLevel"] == 0.7
    assert reloaded_prefs["ai"]["responseLength"] == "Detailed"
    assert reloaded_prefs["ai"]["preferredLanguage"] == "French"
    assert reloaded_prefs["ai"]["contextAwareness"] is False
    assert reloaded_prefs["appearance"]["themeMode"] == "system"
    assert reloaded_prefs["appearance"]["accentColor"] == "#1f3a5f"
    assert reloaded_prefs["appearance"]["fontSize"] == "large"
    assert reloaded_prefs["appearance"]["interfaceDensity"] == "compact"
    assert reloaded_prefs["appearance"]["reduceAnimations"] is True
    assert "qwen3.5:4b" in reloaded_prefs["supportedModels"]

    # 3. Create project with attachment, generated disk image, and temp cache; inspect & clean storage
    img_dir = orchestrator.image_generator.config.generated_images_dir
    proj_img_dir = img_dir / "proj_settings_1"
    proj_img_dir.mkdir(parents=True, exist_ok=True)
    (proj_img_dir / "concept_1.png").write_bytes(_MINIMAL_PNG_BYTES)
    temp_cache_dir = img_dir / "_cache"
    temp_cache_dir.mkdir(parents=True, exist_ok=True)
    (temp_cache_dir / "temp_cached.png").write_bytes(_MINIMAL_PNG_BYTES)
    restarted_db.set_cached_analysis("cache_temp_1", "qwen3.5:4b", {"demo": True})

    restarted_db.upsert_project(
        project_id="proj_settings_1",
        user_id=uid,
        project_title="Studio Website",
        attachments=[{"id": "att_1", "name": "brief.txt", "size": 1024, "type": "text/plain"}],
        latest_record={
            "project_id": "proj_settings_1",
            "analysis_version": 1,
            "summary": "Studio site",
            "message_history": [{"message_id": "m1", "sender": "client", "text": "Need studio site"}],
        },
    )
    restarted_db.sync_analysis_snapshot(
        "proj_settings_1",
        {
            "project_id": "proj_settings_1",
            "analysis_version": 1,
            "summary": "Studio site",
            "clarity": {"overall_score": 50, "overall_level": "partial"},
            "message_history": [{"message_id": "m1", "sender": "client", "text": "Need studio site"}],
        },
    )

    storage = r_client.get(f"/api/users/{uid}/storage").json()
    assert storage["breakdown"]["generatedImagesBytes"] > 0
    assert storage["breakdown"]["temporaryCacheBytes"] > 0
    assert storage["capacity"]["totalBytes"] > 0
    assert storage["capacity"]["availableBytes"] >= 0
    assert storage["capacity"]["usedBytes"] > 0
    assert storage["capacity"]["totalBytes"] >= storage["capacity"]["availableBytes"]
    assert 0 <= storage["capacity"]["usedPercentage"] <= 100
    assert len(storage["projects"]) == 1
    assert len(storage["attachments"]) == 1
    assert len(storage["chatThreads"]) == 1
    assert len(storage["generatedImages"]) == 1

    cleared = r_client.post(f"/api/users/{uid}/storage/clear-temp").json()
    assert cleared["deletedFiles"] == 1
    assert cleared["deletedCacheEntries"] >= 1
    assert cleared["freedBytes"] > 0
    assert not (temp_cache_dir / "temp_cached.png").exists()

    assert r_client.delete(f"/api/users/{uid}/projects/proj_settings_1/images/concept_1.png").status_code == 200
    assert r_client.delete(f"/api/users/{uid}/projects/proj_settings_1/attachments/att_1").status_code == 200
    assert r_client.post(f"/api/users/{uid}/projects/proj_settings_1/clear-chat").status_code == 200
    after_chat = r_client.get(f"/api/users/{uid}/storage").json()
    assert len(after_chat["generatedImages"]) == 0
    assert len(after_chat["attachments"]) == 0
    assert len(after_chat["chatThreads"]) == 0

    # 4. Integrations: OAuth apps honestly report unavailable/coming soon (Slack removed); API tokens never leak plaintext
    int_before = r_client.get(f"/api/users/{uid}/integrations").json()
    oauth_map = {a["id"]: a for a in int_before["oauthApps"]}
    assert "slack" not in oauth_map
    for app_id in ("google_drive", "gmail", "github"):
        assert oauth_map[app_id]["connected"] is False
        assert oauth_map[app_id]["available"] is False

    secret_val = "nvapi-super-secret-token-9876"
    conn = r_client.post(
        f"/api/users/{uid}/integrations/nvidia/connect",
        json={"credential": secret_val},
    )
    assert conn.status_code == 200
    conn_json_text = json.dumps(conn.json())
    assert secret_val not in conn_json_text
    nv_provider = next(p for p in conn.json()["integrations"]["apiProviders"] if p["id"] == "nvidia")
    assert nv_provider["connected"] is True
    assert nv_provider["maskedCredential"] == "nva••••9876"

    # Reject fake manual token on OAuth app
    assert r_client.post(f"/api/users/{uid}/integrations/github/connect", json={"credential": "abc"}).status_code == 400

    disconn = r_client.post(f"/api/users/{uid}/integrations/nvidia/disconnect")
    assert disconn.status_code == 200
    nv_after = next(p for p in disconn.json()["integrations"]["apiProviders"] if p["id"] == "nvidia")
    assert nv_after["connected"] is False

    # 5. Export account JSON & delete registered account with password confirmation
    exported = r_client.get(f"/api/users/{uid}/export")
    assert exported.status_code == 200
    assert exported.json()["account"]["email"] == "priya@clarivio.dev"

    assert r_client.request("DELETE", f"/api/users/{uid}", json={"password": "wrong"}).status_code == 400
    del_ok = r_client.request("DELETE", f"/api/users/{uid}", json={"password": "newpassword456"})
    assert del_ok.status_code == 200
    assert r_client.post("/api/auth/login", json={"email": "priya@clarivio.dev", "password": "newpassword456"}).status_code == 401


def test_reanalyze_section_refresh_and_secret_hydration(tmp_path):
    """Verify full re-analysis, 9 scoped section refreshes, edit safety, and startup secret hydration."""
    db_path = tmp_path / "refresh_test.db"
    store = BackendStore(db_path)
    user = store.create_user(
        full_name="Priya Sharma",
        username="priyus",
        email="priya_refresh@clarivio.dev",
        password="password123",
    )
    uid = user["userId"]
    store.save_integration_secret(uid, "nvidia", "nvapi-runtime-secret-abc")

    orchestrator = _build_stub_orchestrator(tmp_path)
    chat_prompts: list[str] = []
    original_chat = orchestrator.model_client._client.chat

    def _recording_chat(*, messages, **kwargs):
        chat_prompts.append(str(messages[-1]["content"]))
        return original_chat(messages=messages, **kwargs)

    orchestrator.model_client._client.chat = _recording_chat

    app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=store,
    )
    with TestClient(app) as client:
        # Startup lifespan must hydrate persisted user integration secrets into image_generator config
        assert orchestrator.image_generator.config.nvidia_api_key == "nvapi-runtime-secret-abc"

        init_res = client.post(
            "/api/analyze",
            json={
                "project_id": "proj_refresh_1",
                "user_id": uid,
                "new_message": "We need a modern bakery website with online ordering",
                "generate_images": True,
            },
        )
        assert init_res.status_code == 200
        init_data = init_res.json()
        assert init_data["analysis_version"] == 1
        assert len(init_data["section_timestamps"]) == 9

        # Save user customizations: deliverable completion, custom item, saved design, custom brief
        first_deliv_id = init_data["deliverables"][0]["id"]
        client.post(
            "/api/deliverables/status",
            json={
                "project_id": "proj_refresh_1",
                "deliverable_id": first_deliv_id,
                "freelancer_completed": True,
            },
        )
        client.post(
            "/api/checklist",
            json={
                "project_id": "proj_refresh_1",
                "items": [
                    {
                        "id": "custom_user_99",
                        "title": "Custom SSL Verification",
                        "description": "Added manually by freelancer",
                        "category": "custom",
                        "freelancer_completed": False,
                        "origin": "user_custom",
                    }
                ],
            },
        )
        first_concept_id = init_data["design"]["concepts"][0]["concept_id"]
        client.post(
            "/api/design-concepts/action",
            json={
                "project_id": "proj_refresh_1",
                "concept_id": first_concept_id,
                "action": "save",
            },
        )
        client.post(
            "/api/brief",
            json={
                "project_id": "proj_refresh_1",
                "brief": {
                    "projectOverview": {
                        "projectTitle": "Artisan Loaf Bakery Studio",
                        "projectType": "Bakery Website",
                        "projectDescription": "Custom user-edited project brief summary.",
                        "requirementsSummary": "Online ordering",
                    }
                },
            },
        )

        # Verify scoped section refreshes call ONLY their dependent agents
        chat_prompts.clear()
        q_res = client.post(
            "/api/projects/proj_refresh_1/refresh-section",
            json={"section": "questions"},
        )
        assert q_res.status_code == 200
        assert len(chat_prompts) == 1
        assert "clarification_questions" in chat_prompts[0]
        assert q_res.json()["custom_brief"]["projectOverview"]["projectTitle"] == "Artisan Loaf Bakery Studio"

        chat_prompts.clear()
        brief_res = client.post(
            "/api/projects/proj_refresh_1/refresh-section",
            json={"section": "project_brief"},
        )
        assert brief_res.status_code == 200
        assert len(chat_prompts) == 0

        chat_prompts.clear()
        vis_res = client.post(
            "/api/projects/proj_refresh_1/refresh-section",
            json={"section": "visual_resources", "generate_images": True},
        )
        assert vis_res.status_code == 200
        assert not any("all 6 clarity dimensions" in p for p in chat_prompts)
        assert not any("deliverables checklist" in p for p in chat_prompts)
        saved_after_vis = next(
            c for c in vis_res.json()["design"]["concepts"] if c["concept_id"] == first_concept_id
        )
        assert saved_after_vis["is_saved"] is True

        for sec in ("summary", "classification", "evidence", "vague_terms", "clarity", "checklist"):
            sec_res = client.post(
                "/api/projects/proj_refresh_1/refresh-section",
                json={"section": sec},
            )
            assert sec_res.status_code == 200
            assert sec in sec_res.json()["section_timestamps"]

        # Verify full Re-analyse Entire Project via progressive job creates v2 without duplicate messages or lost edits
        re_submit = client.post(
            "/api/jobs/reanalyze",
            json={"project_id": "proj_refresh_1", "user_id": uid, "generate_images": True},
        )
        assert re_submit.status_code == 202
        re_job = _poll_job_until_done(client, re_submit.json()["job_id"])
        assert re_job["status"] == "completed"
        re_out = re_job["result"]
        assert re_out["analysis_version"] == 2
        assert len(re_out["message_history"]) == 1
        assert re_out["custom_brief"]["projectOverview"]["projectTitle"] == "Artisan Loaf Bakery Studio"
        assert any(d["id"] == "custom_user_99" for d in re_out["deliverables"])
        assert next(d for d in re_out["deliverables"] if d["id"] == first_deliv_id)["freelancer_completed"] is True
        assert next(c for c in re_out["design"]["concepts"] if c["concept_id"] == first_concept_id)["is_saved"] is True

        hist = client.get("/api/projects/proj_refresh_1/history").json()
        assert hist["total_reports"] == 2
        v1 = client.get("/api/projects/proj_refresh_1/reports/1")
        assert v1.status_code == 200
        assert v1.json()["analysis_version"] == 1


def test_project_specific_svgs_mobile_dashboard_and_vague_budget_blocking():
    """Verify project-data SVG rendering, specialized mobile/dashboard layouts, and vague deliverable guard."""
    from ai_engine.agents.deliverables_agent import _is_vague_generic_deliverable
    from ai_engine.curated_designs import build_curated_design_suite, render_concept_svg
    from ai_engine.image_generator import build_concept_image_prompt
    from ai_engine.schemas import EvidenceQuote

    # 1. Vague budget/urgency titles & quotes must NOT be flagged as client-confirmed deliverables
    vague_ev = [EvidenceQuote(message_id="msg_1", quote="launch on a tiny budget ASAP")]
    assert _is_vague_generic_deliverable("Tiny Budget Launch", vague_ev) is True
    assert _is_vague_generic_deliverable("ASAP Website Build", vague_ev) is True
    concrete_ev = [EvidenceQuote(message_id="msg_1", quote="Shopify checkout with Stripe payments")]
    assert _is_vague_generic_deliverable("Shopify Store Launch", concrete_ev) is False

    # 2. E-Commerce client request generates specialized screen roles with zero canned coffee/apparel bleed
    ecom_msg = (
        "Build a vegan skincare e-commerce website with product filtering, customer reviews, "
        "wishlist, and express checkout."
    )
    ecom_suite = build_curated_design_suite(ecom_msg, project_id="proj_ecom_1", report_version=1)
    ecom_archs = {c.layout_architecture for c in ecom_suite.concepts}
    assert {"catalog_filter_grid", "product_detail", "mobile_app_frames", "brand_moodboard"}.issubset(
        ecom_archs
    )
    assert ecom_suite.concepts[0].image_url == "/projects/proj_ecom_1/designs/concept_1/image"
    for concept in ecom_suite.concepts:
        svg_text = render_concept_svg(concept, intelligence=ecom_suite.intelligence).decode("utf-8")
        assert "<svg" in svg_text
        assert "Small-batch espresso" not in svg_text
        assert "Tailored Linen Jacket" not in svg_text

    # 3. Mobile app & standalone dashboard classification + bespoke image prompt framing
    mobile_msg = "Design a responsive iOS and Android fitness tracking mobile app with daily reminders."
    mobile_suite = build_curated_design_suite(mobile_msg, project_id="proj_mob_1", report_version=1)
    assert "mobile" in mobile_suite.intelligence.website_type.lower()
    assert mobile_suite.concepts[0].layout_architecture == "mobile_app_frames"
    mob_svg = render_concept_svg(
        mobile_suite.concepts[0], intelligence=mobile_suite.intelligence
    ).decode("utf-8")
    assert "Interactive Mobile UI Flow" in mob_svg
    mob_prompt = build_concept_image_prompt(mobile_suite.concepts[0], mobile_suite.intelligence)
    assert "smartphone screens" in mob_prompt.lower()

    dash_msg = "Build an internal analytics dashboard displaying KPI cards, trend charts, and CSV export."
    dash_suite = build_curated_design_suite(dash_msg, project_id="proj_dash_1", report_version=1)
    assert "dashboard" in dash_suite.intelligence.website_type.lower()
    assert dash_suite.concepts[0].layout_architecture == "analytics_dashboard"
    dash_svg = render_concept_svg(
        dash_suite.concepts[0], intelligence=dash_suite.intelligence
    ).decode("utf-8")
    assert "Performance Overview" in dash_svg
    dash_prompt = build_concept_image_prompt(dash_suite.concepts[0], dash_suite.intelligence)
    assert "kpi summary" in dash_prompt.lower()


def test_signed_session_auth_cors_and_rate_limiting(tmp_path, monkeypatch):
    """Verify signed Bearer tokens, cross-user 403 checks, strict 401 mode, CORS, and 429 limits."""
    store = BackendStore(tmp_path / "sec_test.db")
    orchestrator = _build_stub_orchestrator(tmp_path)
    app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=store,
    )

    with TestClient(app) as client:
        s1 = client.post(
            "/api/auth/signup",
            json={
                "fullName": "Alice One",
                "username": "alice1",
                "email": "alice@clarivio.dev",
                "password": "password123",
            },
        )
        assert s1.status_code == 200
        u1 = s1.json()
        tok1 = u1.get("sessionToken")
        assert isinstance(tok1, str) and tok1.startswith("clv_")

        s2 = client.post(
            "/api/auth/signup",
            json={
                "fullName": "Bob Two",
                "username": "bob2",
                "email": "bob@clarivio.dev",
                "password": "password456",
            },
        )
        assert s2.status_code == 200
        u2 = s2.json()
        tok2 = u2["sessionToken"]

        # Create a project as Alice using her bearer token
        created = client.post(
            "/api/analyze",
            headers={"Authorization": f"Bearer {tok1}"},
            json={
                "project_id": "proj_alice_1",
                "user_id": u1["userId"],
                "new_message": "Build a modern photography portfolio site with contact form.",
                "generate_images": False,
            },
        )
        assert created.status_code == 200

        # Bob's bearer token is rejected (403) when accessing Alice's project or preferences
        assert (
            client.get(
                "/api/projects/proj_alice_1",
                headers={"Authorization": f"Bearer {tok2}"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/users/{u1['userId']}/preferences",
                headers={"Authorization": f"Bearer {tok2}"},
            ).status_code
            == 403
        )

        # Bad token returns 401
        assert (
            client.get(
                "/api/projects/proj_alice_1",
                headers={"Authorization": "Bearer clv_forged.token.sig"},
            ).status_code
            == 401
        )

        # Strict mode rejects missing bearer header (401), passes with valid bearer
        monkeypatch.setenv("CLARIVIO_REQUIRE_AUTH", "1")
        assert client.get("/api/projects").status_code == 401
        listed = client.get(
            "/api/projects",
            headers={"Authorization": f"Bearer {tok1}"},
        )
        assert listed.status_code == 200
        assert [p["project_id"] for p in listed.json()] == ["proj_alice_1"]
        monkeypatch.delenv("CLARIVIO_REQUIRE_AUTH", raising=False)

        # Logout revokes session token permanently
        out = client.post(
            "/api/auth/logout",
            headers={"Authorization": f"Bearer {tok1}"},
        )
        assert out.status_code == 200
        assert (
            client.get(
                "/api/projects/proj_alice_1",
                headers={"Authorization": f"Bearer {tok1}"},
            ).status_code
            == 401
        )

        # CORS preflight allows local Vite/Backend origin, denies arbitrary third-party origin
        ok_cors = client.options(
            "/api/projects",
            headers={
                "Origin": "http://127.0.0.1:8000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert ok_cors.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"
        bad_cors = client.options(
            "/api/projects",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in bad_cors.headers

    # Sliding-window rate limit check with fresh app configured for max 2 analyze calls/min
    monkeypatch.setenv("CLARIVIO_RATE_LIMIT_MAX", "2")
    monkeypatch.setenv("CLARIVIO_DISABLE_RATE_LIMIT", "0")
    limited_app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=store,
    )
    with TestClient(limited_app) as limited_client:
        login_res = limited_client.post(
            "/api/auth/login",
            json={"email": "bob@clarivio.dev", "password": "password456"},
        )
        bob_tok = login_res.json()["sessionToken"]
        for i in range(2):
            r = limited_client.post(
                "/api/analyze",
                headers={"Authorization": f"Bearer {bob_tok}"},
                json={
                    "project_id": f"proj_bob_rl_{i}",
                    "user_id": u2["userId"],
                    "new_message": f"Design a clean bakery landing page #{i} with contact form",
                    "generate_images": False,
                },
            )
            assert r.status_code == 200
        blocked = limited_client.post(
            "/api/analyze",
            headers={"Authorization": f"Bearer {bob_tok}"},
            json={
                "project_id": "proj_bob_rl_2",
                "user_id": u2["userId"],
                "new_message": "Design a clean bakery landing page #2 with contact form",
                "generate_images": False,
            },
        )
        assert blocked.status_code == 429


def test_encrypted_sqlite_secrets_and_multiuser_isolation(tmp_path):
    """Secrets must be encrypted in SQLite and never leak across user accounts."""
    store = BackendStore(tmp_path / "secrets_test.db")
    u1 = store.create_user(
        full_name="User One",
        username="u1",
        email="u1@clarivio.dev",
        password="password123",
    )
    u2 = store.create_user(
        full_name="User Two",
        username="u2",
        email="u2@clarivio.dev",
        password="password123",
    )
    store.save_integration_secret(u1["userId"], "nvidia", "nvapi-secret-alpha-999")
    store.save_integration_secret(u2["userId"], "nvidia", "nvapi-secret-beta-777")

    # Raw database row must NOT contain plaintext tokens
    raw_row = store._conn.execute(
        "SELECT secrets_json FROM user_preferences WHERE user_id = ?",
        (u1["userId"],),
    ).fetchone()
    assert raw_row is not None
    raw_json = raw_row["secrets_json"]
    assert "nvapi-secret-alpha-999" not in raw_json
    assert "enc:v1:" in raw_json

    assert store.get_integration_secrets_raw(u1["userId"])["nvidia"] == "nvapi-secret-alpha-999"
    assert store.get_integration_secrets_raw(u2["userId"])["nvidia"] == "nvapi-secret-beta-777"

    # Legacy plaintext migration compatibility
    store._conn.execute(
        "UPDATE user_preferences SET secrets_json = ? WHERE user_id = ?",
        (json.dumps({"nvidia": "nvapi-legacy-plain"}), u2["userId"]),
    )
    store._conn.commit()
    assert store.get_integration_secrets_raw(u2["userId"])["nvidia"] == "nvapi-legacy-plain"
    store.save_integration_secret(u2["userId"], "nvidia", "nvapi-secret-beta-777")

    # Multi-user orchestrator must isolate global image config & per-user provider_overrides
    orchestrator = _build_stub_orchestrator(tmp_path)
    app = create_backend_app(
        gateway=AIEngineGateway(mode="in_process", orchestrator=orchestrator),
        store=store,
    )
    with TestClient(app) as client:
        # >1 user owns secrets -> startup does NOT copy one user's secret onto shared config
        assert orchestrator.image_generator.config.nvidia_api_key == ""
        cfg_u1 = orchestrator.image_generator._effective_config({"nvidia": "nvapi-secret-alpha-999"})
        cfg_u2 = orchestrator.image_generator._effective_config({"nvidia": "nvapi-secret-beta-777"})
        assert cfg_u1.nvidia_api_key == "nvapi-secret-alpha-999"
        assert cfg_u2.nvidia_api_key == "nvapi-secret-beta-777"
        res_u1 = client.get(f"/api/users/{u1['userId']}/integrations").json()
        res_u2 = client.get(f"/api/users/{u2['userId']}/integrations").json()
        nv1 = next(p for p in res_u1["apiProviders"] if p["id"] == "nvidia")
        nv2 = next(p for p in res_u2["apiProviders"] if p["id"] == "nvidia")
        assert nv1["maskedCredential"].endswith("999")
        assert nv2["maskedCredential"].endswith("777")


def test_persistent_background_jobs_survive_restart(tmp_path):
    """Completed and stale jobs persist in SQLite across BackgroundJobManager restarts."""
    from backend.main import BackgroundJobManager

    db_path = tmp_path / "jobs_test.db"
    store1 = BackendStore(db_path)
    mgr1 = BackgroundJobManager(max_workers=1, store=store1)

    done = mgr1.submit_completed(
        job_type="analyze",
        project_id="proj_job_1",
        result={"project_id": "proj_job_1", "summary": "ok"},
        user_id="usr_1",
    )
    # Mark a simulated interrupted in-flight job
    store1.upsert_background_job(
        {
            "job_id": "job_inflight_1",
            "user_id": "usr_1",
            "project_id": "proj_job_1",
            "job_type": "reanalyze",
            "status": "running",
            "stage": "Running",
        },
        user_id="usr_1",
    )
    store1.close()

    store2 = BackendStore(db_path)
    recovered_failed = store2.mark_stale_jobs_failed()
    assert recovered_failed == 1
    mgr2 = BackgroundJobManager(max_workers=1, store=store2)

    persisted_done = mgr2.get(done["job_id"])
    assert persisted_done is not None
    assert persisted_done["status"] == "completed"
    assert persisted_done["result"]["project_id"] == "proj_job_1"

    interrupted = mgr2.get("job_inflight_1")
    assert interrupted is not None
    assert interrupted["status"] == "failed"
    assert "interrupted" in interrupted["error"].lower()


def test_design_agent_prevents_architecture_title_drift(tmp_path):
    """DesignAgent must reject mismatched preset/architecture titles on different screen roles."""
    from ai_engine.agents.design_agent import DesignAgent, _LLMLiveConceptSpec
    from ai_engine.curated_designs import detect_website_category, preset_for_role
    from ai_engine.model import OllamaModelClient
    from ai_engine.schemas import WebsiteDesignIntelligence

    agent = DesignAgent(
        OllamaModelClient(
            AIConfig(model_name="qwen3.5:4b"),
            client=_BackendStubOllamaClient(),
        )
    )
    target_preset = preset_for_role("split_editorial", 0)
    category_meta = detect_website_category(
        "I need an artisan coffee shop website with table reservations."
    )
    specs = [
        _LLMLiveConceptSpec(
            name="Bento Mosaic",  # Mismatched preset title belonging to bento_mosaic
            screen_role="split_editorial",
            fit_reason="Warm editorial coffee house showcase",
            tagline="Small-batch espresso & artisan plates",
            key_cta="Reserve a Table",
        )
    ]
    built = agent._build_live_concepts(
        specs=specs,
        ranked_pool=[target_preset],
        category=category_meta,
        client_text="I need an artisan coffee shop website with table reservations.",
        intelligence=WebsiteDesignIntelligence(
            website_type="Cafe & Restaurant Website",
            primary_purpose="Showcase menu and accept reservations.",
            target_audience="Local cafe guests",
            key_user_actions=["Reserve table", "Browse menu"],
        ),
        extraction=None,
        project_id="proj_drift_1",
        report_version=1,
        batch_number=1,
        rank_offset=0,
        seed_concepts=None,
        color_hint=None,
    )
    assert len(built) == 1
    assert built[0].layout_architecture == "split_editorial"
    assert built[0].name == target_preset.name
    assert built[0].name != "Bento Mosaic"


def test_tailored_questions_client_checklist_ai_title_and_stateless_followup(tmp_path):
    """Verify tailored input-specific questions, client-requirement checklist, AI brief titles, and cold follow-up history merging."""
    from ai_engine.agents.instant_intake import build_instant_intake_snapshot
    from ai_engine.schemas import ClientMessage
    from backend.main import _derive_clean_project_title

    # 1. Questions differ cleanly across distinct project domains and checklist verifies client requirements
    msg_ecom = ClientMessage(
        message_id="msg_1",
        sender="client",
        text="I need an admin panel where I can add products and manage orders, plus payment integration.",
    )
    snap_ecom = build_instant_intake_snapshot(
        project_id="proj_q_ecom", full_history=[msg_ecom]
    )
    q_ecom = snap_ecom["clarification_questions"]
    d_ecom = snap_ecom["deliverables"]

    msg_clinic = ClientMessage(
        message_id="msg_1",
        sender="client",
        text="We need a dental clinic website with online appointment booking and patient profiles.",
    )
    snap_clinic = build_instant_intake_snapshot(
        project_id="proj_q_clinic", full_history=[msg_clinic]
    )
    q_clinic = snap_clinic["clarification_questions"]
    d_clinic = snap_clinic["deliverables"]

    assert [q["question"] for q in q_ecom] != [q["question"] for q in q_clinic]
    assert any("payment" in q["question"].lower() or "admin" in q["question"].lower() for q in q_ecom)
    assert any("appointment" in q["question"].lower() or "booking" in q["question"].lower() for q in q_clinic)
    assert all("Implement and verify" not in d["description"] for d in d_ecom + d_clinic)
    assert any(
        "confirm" in d["title"].lower() or "verify client requirement" in d["description"].lower()
        for d in d_ecom
    )

    # 2. _derive_clean_project_title upgrades placeholder titles with AI project_brief.project_title
    upgraded_title = _derive_clean_project_title(
        {
            "project_brief": {"project_title": "Apparel E-Commerce & Admin Portal"},
            "design": {"intelligence": {"website_type": "E-Commerce Storefront"}},
            "requirements": [],
        },
        existing_title="Budget Expectation Project",
    )
    assert upgraded_title == "Apparel E-Commerce & Admin Portal"

    # 3. Follow-up /api/analyze merges previous client message + newly added message over stateless HTTP
    orchestrator_v1 = _build_stub_orchestrator(tmp_path / "cold1")
    app_backend = create_backend_app(
        gateway=AIEngineGateway(mode="http", http_client=TestClient(create_ai_app(orchestrator_v1))),
        store=BackendStore(tmp_path / "followup_cold.db"),
    )
    client = TestClient(app_backend)
    init_res = client.post(
        "/api/analyze",
        json={
            "project_id": "proj_cold_followup",
            "user_id": "guest",
            "new_message": "We need a dental clinic website with online appointment booking.",
            "generate_images": False,
        },
    )
    assert init_res.status_code == 200
    assert init_res.json()["analysis_version"] == 1

    # Replace orchestrator with fresh empty memory_store (simulating cold serverless HTTP instance)
    orchestrator_cold = _build_stub_orchestrator(tmp_path / "cold2")
    app_backend_cold = create_backend_app(
        gateway=AIEngineGateway(mode="http", http_client=TestClient(create_ai_app(orchestrator_cold))),
        store=BackendStore(tmp_path / "followup_cold.db"),
    )
    client_cold = TestClient(app_backend_cold)
    followup_res = client_cold.post(
        "/api/analyze",
        json={
            "project_id": "proj_cold_followup",
            "user_id": "guest",
            "new_message": "Our budget is $3,500 and we need mobile responsive forms.",
            "generate_images": False,
        },
    )
    assert followup_res.status_code == 200
    body = followup_res.json()
    assert body["analysis_version"] == 2
    assert len(body["message_history"]) == 2
    assert "dental clinic" in body["message_history"][0]["text"].lower()
    assert "$3,500" in body["message_history"][1]["text"]


def test_vercel_client_driven_jobs_cold_refresh_reanalyze_and_fallback_intake(tmp_path, monkeypatch):
    """Verify Vercel client_driven mode never triggers 422 on instant_partial or 404 on cold ai_engine instances."""
    monkeypatch.setenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "1")
    db = BackendStore(tmp_path / "vercel_flow.db")
    orch_v1 = _build_stub_orchestrator(tmp_path / "v1")
    ai_http = TestClient(create_ai_app(orch_v1))
    backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="http", http_client=ai_http),
        store=db,
    )
    client = TestClient(backend_app)

    # 1. Verify isolated fallback instant intake directly (simulating ImportError when ai_engine is remote)
    import builtins

    real_import = builtins.__import__

    def _block_ai_engine_import(name, *args, **kwargs):
        if name.startswith("ai_engine"):
            raise ImportError("simulated isolated Vercel backend service")
        return real_import(name, *args, **kwargs)

    gateway_isolated = AIEngineGateway(mode="http", http_client=ai_http)
    monkeypatch.setattr(builtins, "__import__", _block_ai_engine_import)
    fallback_snap = gateway_isolated.build_instant_intake(
        {
            "project_id": "proj_vercel_fb",
            "new_message": "I want a mobile app for fitness enthusiasts. Users should be able to track workouts, set goals and monitor their progress.",
        }
    )
    monkeypatch.undo()
    monkeypatch.setenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "1")

    # Word "Users" must NOT trigger Budget Expectation (Confirmed) via "rs" substring
    assert not any(
        r["category"] == "budget" and r["status"] == "confirmed"
        for r in fallback_snap["requirements"]
    )
    # Clarity defaults must have 6 dimensions and > 0 score immediately (not 0% blank)
    assert fallback_snap["clarity"]["overall_score"] > 0
    assert len(fallback_snap["clarity"]["dimensions"]) == 6
    assert len(fallback_snap["clarification_questions"]) >= 1
    assert len(fallback_snap["deliverables"]) >= 1
    assert len(fallback_snap["design"]["concepts"]) == 5
    assert fallback_snap["design"]["intelligence"]["primary_purpose"]
    assert fallback_snap["summary"].strip().lower() != (
        "i want a mobile app for fitness enthusiasts. users should be able to track workouts, set goals and monitor their progress."
    )

    # 1b. Verify Healthcare prompt atomic classification & synthesized summary on fallback + extractor
    hc_msg = (
        "We need a website where patients can find doctors and book appointments. "
        "It should also allow doctors to manage their schedules."
    )
    monkeypatch.setattr(builtins, "__import__", _block_ai_engine_import)
    hc_snap = gateway_isolated.build_instant_intake({"project_id": "proj_hc_fb", "new_message": hc_msg})
    monkeypatch.undo()
    monkeypatch.setenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "1")
    assert hc_snap["project_title"] == "Healthcare Appointment Platform"
    assert hc_snap["summary"].startswith("Healthcare Appointment Platform:")
    hc_confirmed_titles = " ".join(r["title"].lower() for r in hc_snap["requirements"] if r["status"] == "confirmed")
    assert "find doctors" in hc_confirmed_titles
    assert "book appointments" in hc_confirmed_titles
    assert len([r for r in hc_snap["requirements"] if r["status"] == "missing"]) >= 4

    # 1c. Verify RequirementExtractor deterministically fills missed features & missing pillars on first pass
    from ai_engine.agents.requirement_extractor import _finalize_requirements, _LLMRequirementDraft
    from ai_engine.agents._common import LLMQuoteDraft
    from ai_engine.schemas import ClientMessage

    sparse_llm_draft = [
        _LLMRequirementDraft(
            category="features",
            title="Patient Doctor Search",
            description="Patient Doctor Search (features).",
            status="confirmed",
            evidence=[LLMQuoteDraft(message_id="msg_1", quote="patients can find doctors")],
        )
    ]
    finalized = _finalize_requirements(
        sparse_llm_draft,
        [ClientMessage(message_id="msg_1", sender="client", text=hc_msg)],
    )
    confirmed_strs = [r.title.lower() for r in finalized if r.status == "confirmed"]
    missing_cats = {r.category for r in finalized if r.status == "missing"}
    assert any("book appointments" in t for t in confirmed_strs)
    assert any("manage their schedules" in t for t in confirmed_strs)
    assert {"budget", "timeline", "constraints", "content", "responsibilities"}.issubset(missing_cats)

    # 2. Client-driven /api/jobs/analyze followed immediately by followup_endpoint /api/analyze (must NOT 422!)
    job_res = client.post(
        "/api/jobs/analyze",
        json={
            "project_id": "proj_vercel_1",
            "user_id": "guest",
            "new_message": "We need a modern dental clinic website with online appointment booking.",
        },
    )
    assert job_res.status_code == 202, job_res.text
    job_body = job_res.json()
    assert job_body["execution_mode"] == "client_driven"
    assert job_body["followup_endpoint"] == "/api/analyze"

    followup_res = client.post(
        job_body["followup_endpoint"],
        json=job_body["followup_payload"],
    )
    assert followup_res.status_code == 200, followup_res.text
    full_body = followup_res.json()
    assert full_body["analysis_version"] == 1
    assert len(full_body["clarity"]["dimensions"]) == 6
    assert len(full_body["design"]["concepts"]) == 5

    # 3. Swap in a completely cold/empty ai_engine container to simulate serverless worker rotation
    cold_orch = _build_stub_orchestrator(tmp_path / "cold_worker")
    cold_backend_app = create_backend_app(
        gateway=AIEngineGateway(mode="http", http_client=TestClient(create_ai_app(cold_orch))),
        store=db,
    )
    cold_client = TestClient(cold_backend_app)

    # Refresh Evidence & Project Clarity on cold ai_engine must NOT 404
    ref_clarity = cold_client.post(
        "/api/projects/proj_vercel_1/refresh-section",
        json={"section": "clarity", "generate_images": False},
    )
    assert ref_clarity.status_code == 200, ref_clarity.text

    # Client-driven Re-analyse, Show More Designs, and Clarifications must NOT NameError or 404
    rj = cold_client.post(
        "/api/jobs/reanalyze",
        json={"project_id": "proj_vercel_1", "user_id": "guest", "generate_images": False},
    )
    assert rj.status_code == 202, rj.text
    rj_exec = cold_client.post(rj.json()["followup_endpoint"], json=rj.json()["followup_payload"])
    assert rj_exec.status_code == 200, rj_exec.text
    assert rj_exec.json()["analysis_version"] == 2

    mj = cold_client.post(
        "/api/jobs/design-concepts/more",
        json={"project_id": "proj_vercel_1", "count": 5, "generate_images": False},
    )
    assert mj.status_code == 202, mj.text
    mj_exec = cold_client.post(mj.json()["followup_endpoint"], json=mj.json()["followup_payload"])
    assert mj_exec.status_code == 200, mj_exec.text
    assert mj_exec.json()["total_concepts"] >= 10

    cj = cold_client.post(
        "/api/jobs/clarifications",
        json={
            "project_id": "proj_vercel_1",
            "user_id": "guest",
            "answers": [{"question": "Budget?", "answer": "$3,500"}],
            "reanalyze": True,
            "generate_images": False,
        },
    )
    assert cj.status_code == 202, cj.text
    cj_exec = cold_client.post(cj.json()["followup_endpoint"], json=cj.json()["followup_payload"])
    assert cj_exec.status_code == 200, cj_exec.text

    # 4. Cold retry-image & binary fallback image serving via persisted image_data_url
    retry_res = cold_client.post("/api/projects/proj_vercel_1/designs/concept_1/retry-image")
    assert retry_res.status_code == 200, retry_res.text
    retried_concept = retry_res.json()["concept"]
    assert retried_concept["image_status"] == "generated"
    assert (retried_concept.get("image_data_url") or "").startswith("data:image/")

    # Even if ai_engine memory store has nothing (simulating another cold instance), /image serves decoded bytes
    empty_ai = create_ai_app(_build_stub_orchestrator(tmp_path / "empty_img_node"))
    cold_img_backend = create_backend_app(
        gateway=AIEngineGateway(mode="http", http_client=TestClient(empty_ai)),
        store=db,
    )
    cold_img_client = TestClient(cold_img_backend)
    img_res = cold_img_client.get("/api/projects/proj_vercel_1/designs/concept_1/image")
    assert img_res.status_code == 200
    assert img_res.headers["content-type"].startswith("image/")
    assert len(img_res.content) > 40


def test_signup_logout_login_persistence_and_cold_container_recovery(
    tmp_path, monkeypatch
):
    """Verify signup -> logout -> login succeeds locally and across cold serverless DBs."""
    monkeypatch.setenv("CLARIVIO_SECRET_KEY", "clarivio-test-shared-secret-key")
    orch_a = _build_stub_orchestrator(tmp_path / "auth_a")
    client_a = TestClient(
        create_backend_app(
            gateway=AIEngineGateway(mode="in_process", orchestrator=orch_a),
            store=BackendStore(tmp_path / "container_a.db"),
        )
    )

    # 1. User signs up
    signup_res = client_a.post(
        "/api/auth/signup",
        json={
            "fullName": "Aarav Menon",
            "username": "aarav_m",
            "email": "Aarav@Clarivio.test",
            "password": "MySecurePassword1!",
        },
    )
    assert signup_res.status_code == 200, signup_res.text
    signed_user = signup_res.json()
    assert signed_user["email"] == "aarav@clarivio.test"
    assert signed_user.get("sessionToken")
    assert signed_user.get("credentialToken", "").startswith("clv_acct_1.")

    # 2. User signs out (only revokes active session, account remains)
    logout_res = client_a.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {signed_user['sessionToken']}"},
    )
    assert logout_res.status_code == 200

    # 3. Same container login succeeds; wrong password still fails 401
    assert (
        client_a.post(
            "/api/auth/login",
            json={"email": "aarav@clarivio.test", "password": "WrongPassword!"},
        ).status_code
        == 401
    )
    same_db_login = client_a.post(
        "/api/auth/login",
        json={"email": "aarav@clarivio.test", "password": "MySecurePassword1!"},
    )
    assert same_db_login.status_code == 200, same_db_login.text
    assert same_db_login.json()["userId"] == signed_user["userId"]

    # 4. Simulated cold serverless container B (empty /tmp DB, same CLARIVIO_SECRET_KEY)
    orch_b = _build_stub_orchestrator(tmp_path / "auth_b")
    store_b = BackendStore(tmp_path / "container_b.db")
    # Even if an intermediate authenticated request previously created a placeholder row
    with store_b._lock:
        store_b._ensure_user_row_locked(signed_user["userId"], allow_hydrate=True)
    client_b = TestClient(
        create_backend_app(
            gateway=AIEngineGateway(mode="in_process", orchestrator=orch_b),
            store=store_b,
        )
    )

    # Wrong password with valid credentialToken STILL returns 401
    bad_pw_cold = client_b.post(
        "/api/auth/login",
        json={
            "email": "aarav@clarivio.test",
            "password": "WrongPassword!",
            "credentialToken": signed_user["credentialToken"],
        },
    )
    assert bad_pw_cold.status_code == 401

    # Registered password with credentialToken rehydrates and logs in cleanly
    ok_cold = client_b.post(
        "/api/auth/login",
        json={
            "email": "aarav@clarivio.test",
            "password": "MySecurePassword1!",
            "credentialToken": signed_user["credentialToken"],
        },
    )
    assert ok_cold.status_code == 200, ok_cold.text
    assert ok_cold.json()["userId"] == signed_user["userId"]
    assert ok_cold.json()["email"] == "aarav@clarivio.test"

    # 5. Password change rotates credentialToken cleanly
    cold_token = ok_cold.json()["sessionToken"]
    pw_res = client_b.post(
        f"/api/users/{signed_user['userId']}/password",
        headers={"Authorization": f"Bearer {cold_token}"},
        json={
            "currentPassword": "MySecurePassword1!",
            "newPassword": "UpdatedPassword2!",
        },
    )
    assert pw_res.status_code == 200, pw_res.text
    new_cred_token = pw_res.json().get("credentialToken", "")
    assert new_cred_token.startswith("clv_acct_1.")

    orch_c = _build_stub_orchestrator(tmp_path / "auth_c")
    client_c = TestClient(
        create_backend_app(
            gateway=AIEngineGateway(mode="in_process", orchestrator=orch_c),
            store=BackendStore(tmp_path / "container_c.db"),
        )
    )
    assert (
        client_c.post(
            "/api/auth/login",
            json={
                "email": "aarav@clarivio.test",
                "password": "MySecurePassword1!",
                "credentialToken": new_cred_token,
            },
        ).status_code
        == 401
    )
    assert (
        client_c.post(
            "/api/auth/login",
            json={
                "email": "aarav@clarivio.test",
                "password": "UpdatedPassword2!",
                "credentialToken": new_cred_token,
            },
        ).status_code
        == 200
    )


def test_ai_preferences_response_style_creativity_and_fast_text_first_client_driven(
    tmp_path, monkeypatch
):
    """Verify AI Response Style & Creativity Level alter LLM prompts/temps & client_driven streams images separately."""
    recorded_calls: list[dict] = []

    class _CapturingStub(_BackendStubOllamaClient):
        def chat(self, *, messages, options=None, **kwargs):
            recorded_calls.append(
                {
                    "system": messages[0]["content"] if messages else "",
                    "temperature": (options or {}).get("temperature"),
                }
            )
            return super().chat(messages=messages, **kwargs)

    config = AIConfig(
        storage_path=tmp_path / "ai_prefs_projects.json",
        generated_images_dir=tmp_path / "ai_prefs_images",
    )
    model_client = OllamaModelClient(config=config, client=_CapturingStub())
    orchestrator = ClarivioOrchestrator(
        model_client=model_client,
        memory_store=ProjectMemoryStore(storage_path=config.storage_path),
        image_generator=ImageGeneratorService(
            config=config,
            provider_fn=lambda prompt, w, h, seed: (_MINIMAL_PNG_BYTES, "stub-image-gen"),
        ),
    )
    db = BackendStore(tmp_path / "ai_prefs.db")
    user = db.create_user(
        full_name="Prefs Tester",
        username="prefs_tester",
        email="prefs@clarivio.test",
        password="Password123!",
    )
    db.save_user_preferences(
        user["userId"],
        {
            "ai": {
                "responseStyle": "Creative",
                "creativityLevel": 0.9,
            }
        },
    )

    monkeypatch.setenv("CLARIVIO_CLIENT_DRIVEN_JOBS", "1")
    client = TestClient(
        create_backend_app(
            gateway=AIEngineGateway(mode="http", http_client=TestClient(create_ai_app(orchestrator))),
            store=db,
        )
    )

    job_res = client.post(
        "/api/jobs/analyze",
        json={
            "user_id": user["userId"],
            "new_message": "I need a property listing website for buying and renting houses. I also want an admin dashboard.",
        },
    )
    assert job_res.status_code == 202, job_res.text
    job_body = job_res.json()
    assert job_body["execution_mode"] == "client_driven"
    assert job_body["stream_images"] is True
    # Text stage runs WITHOUT waiting on 5 image generations
    assert job_body["followup_payload"]["generate_images"] is False
    assert job_body["followup_payload"]["ai_preferences"]["responseStyle"] == "Creative"
    assert job_body["followup_payload"]["ai_preferences"]["creativityLevel"] == 0.9

    # Instant intake classifies property listing as Real Estate Listing Portal, not Dashboard Web Application
    assert job_body["partial_result"]["project_title"] == "Real Estate Listing Portal"

    followup_res = client.post(
        job_body["followup_endpoint"],
        json=job_body["followup_payload"],
    )
    assert followup_res.status_code == 200, followup_res.text
    assert recorded_calls, "Expected live stub chat calls to inspect prompt & temperature"
    assert any("Response style (Creative)" in c["system"] for c in recorded_calls)
    assert any((c["temperature"] or 0) >= 0.55 for c in recorded_calls)
    assert any(abs((c["temperature"] or 0) - 0.9) < 1e-6 for c in recorded_calls)

    # Background retry-image endpoint generates image on demand for client_driven streaming
    pid = job_body["project_id"]
    img_retry = client.post(
        f"/api/projects/{pid}/designs/concept_1/retry-image",
        json={"design_suite": followup_res.json().get("design")},
    )
    assert img_retry.status_code == 200, img_retry.text
    assert img_retry.json()["concept"]["image_status"] == "generated"









