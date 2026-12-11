from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime
from uuid import uuid4

app = FastAPI(title="Clarivio Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

history = []

class ClientRequest(BaseModel):
    message: str

@app.get("/")
def home():
    return {"message": "Clarivio Backend is running!"}

@app.post("/api/analyze")
def analyze(data: ClientRequest):
    message = data.message
    text = message.lower()

    project = {
        "id": str(uuid4()),
        "message": message,
        "confirmed": [],
        "unclear": [],
        "missing": [],
        "evidence": [],
        "questions": [],
        "created_at": datetime.now().isoformat()
    }

    # Confirmed requirements
    if "website" in text or "portfolio" in text:
        project["confirmed"].append("Website project")
        project["evidence"].append({
            "requirement": "Website project",
            "source": message
        })

    if "5-page" in text or "5 page" in text:
        project["confirmed"].append("5 pages")
        project["evidence"].append({
            "requirement": "5 pages",
            "source": "5-page" if "5-page" in text else "5 page"
        })

    if "contact form" in text:
        project["confirmed"].append("Contact form")
        project["evidence"].append({
            "requirement": "Contact form",
            "source": "contact form"
        })

    # Unclear requirements
    if "modern" in text:
        project["unclear"].append("Modern design")

    if "asap" in text or "quickly" in text:
        project["unclear"].append("Exact project deadline")

    # Missing requirements
    project["missing"] = [
        "Budget",
        "Target audience",
        "Content details"
    ]

    # Clarification questions
    project["questions"] = [
        "What is your project budget?",
        "Who is your target audience?",
        "Do you have the website content and images ready?",
        "What is your exact expected launch date?"
    ]

    history.append(project)
    return project


@app.get("/api/history")
def get_history():
    return history

# Deliverables Checklist
class ChecklistItem(BaseModel):
    id: str
    title: str
    client_confirmed: bool = False
    freelancer_completed: bool = False


class ChecklistRequest(BaseModel):
    project_id: str
    items: list[ChecklistItem]


checklists = {}


@app.post("/api/checklist")
def save_checklist(data: ChecklistRequest):
    checklists[data.project_id] = [
        item.model_dump() for item in data.items
    ]

    return {
        "message": "Checklist saved successfully",
        "project_id": data.project_id,
        "items": checklists[data.project_id]
    }


@app.get("/api/checklist/{project_id}")
def get_checklist(project_id: str):
    return {
        "project_id": project_id,
        "items": checklists.get(project_id, [])
    }


# Visual Decision Studio
class DesignSelectionRequest(BaseModel):
    project_id: str
    selected_style: str


design_selections = {}

AVAILABLE_DESIGNS = [
    "Minimal & Clean",
    "Dark & Premium",
    "Creative & Colorful",
    "Corporate & Professional"
]


@app.get("/api/design-options")
def get_design_options():
    return {
        "design_options": AVAILABLE_DESIGNS
    }


@app.post("/api/design-selection")
def save_design_selection(data: DesignSelectionRequest):
    if data.selected_style not in AVAILABLE_DESIGNS:
        return {
            "message": "Invalid design style",
            "available_options": AVAILABLE_DESIGNS
        }

    design_selections[data.project_id] = data.selected_style

    return {
        "message": "Design selection saved successfully",
        "project_id": data.project_id,
        "selected_style": data.selected_style
    }


@app.get("/api/design-selection/{project_id}")
def get_design_selection(project_id: str):
    return {
        "project_id": project_id,
        "selected_style": design_selections.get(project_id)
    }


# Client Clarification Answers
class ClarificationAnswer(BaseModel):
    question: str
    answer: str


class ClarificationRequest(BaseModel):
    project_id: str
    answers: list[ClarificationAnswer]


clarification_answers = {}


@app.post("/api/clarifications")
def save_clarifications(data: ClarificationRequest):
    clarification_answers[data.project_id] = [
        item.model_dump() for item in data.answers
    ]

    return {
        "message": "Clarification answers saved successfully",
        "project_id": data.project_id,
        "answers": clarification_answers[data.project_id]
    }


@app.get("/api/clarifications/{project_id}")
def get_clarifications(project_id: str):
    return {
        "project_id": project_id,
        "answers": clarification_answers.get(project_id, [])

    }


# Project Brief APIs
class ProjectBriefRequest(BaseModel):
    project_id: str
    brief: dict


project_briefs = {}


@app.post("/api/brief")
def save_project_brief(data: ProjectBriefRequest):
    project_briefs[data.project_id] = data.brief

    return {
        "message": "Project brief saved successfully",
        "project_id": data.project_id,
        "brief": project_briefs[data.project_id]
    }


@app.get("/api/brief/{project_id}")
def get_project_brief(project_id: str):
    return {
        "project_id": project_id,
        "brief": project_briefs.get(project_id)
    }
