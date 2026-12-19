# Clarivio
### Clear Requirements. Better Projects.

Clarivio is an AI-powered requirement analysis platform designed to help freelancers understand incomplete, unclear and changing client requests before starting a project.

By analysing client messages, Clarivio identifies confirmed information, unclear requirements and missing details. It generates relevant clarification questions, visual concepts and structured project briefs, helping freelancers make informed decisions without unnecessary assumptions.

---

## About the Project

Freelancers often receive project requests that lack important details about features, design, budget, timelines and expected outcomes.

Misunderstanding these requirements can lead to unnecessary revisions, scope changes and communication gaps.

Clarivio addresses this challenge by transforming unstructured client messages into clear, organised and actionable project requirements.

**Our core principle: No assumptions, only clear requirements.**

---

## Key Features

### 1. AI Requirement Analysis
- Analyses client messages using AI.
- Identifies confirmed, unclear and missing information.
- Detects vague descriptions and incomplete requirements.
- Provides evidence-backed insights and recommendations.

### 2. Visual Innovation
- Generates project-specific visual concepts.
- Creates different design directions based on actual client requirements.
- Supports additional concept generation.
- Helps freelancers explore suitable design possibilities.

### 3. Requirement Refinement
- Accepts additional client messages after initial analysis.
- Compares new information with previously analysed requirements.
- Identifies changes and updates the existing project analysis.
- Combines old and new requirements without restarting the workflow.

### 4. Clarity Hub
Organises analysed requirements into a structured view, making project expectations easier to understand.

### 5. Questions & Checklist
Generates relevant clarification questions and deliverable checklists to help freelancers communicate effectively with clients.

### 6. Project Brief
Creates an organised project brief containing:
- Client Message
- Project Overview
- Expected Outcomes
- Design Direction
- Timeline and Questions
- Constraints and Notes

### 7. Project History
Stores previous projects and provides access to their analysed requirements and generated briefs.

---

## How Clarivio Works

```text
Client Message
      |
      v
AI Requirement Analysis
      |
      v
Confirmed | Unclear | Missing
      |
      v
Clarity Hub
      |
      v
Visual Resources
      |
      v
Questions & Checklist
      |
      v
Project Brief
      |
      v
Project History
```

Freelancers can also submit additional information at any stage supported by the application to refine existing requirements.

---

## Technology Stack

| Category | Technologies |
|---|---|
| Frontend | React.js, Tailwind CSS, JavaScript |
| Build Tool | Vite |
| Backend | Python |
| API Framework | FastAPI |
| AI Engine | Qwen-based AI agent workflow |
| Image Generation | AI image generation integration |
| Version Control | Git & GitHub |
| Deployment | Vercel |

---

## Project Structure

```text
Clarivio/
│
├── frontend/
│   ├── public/
│   └── src/
│       ├── components/
│       ├── context/
│       ├── pages/
│       ├── services/
│       ├── types/
│       └── utils/
│
├── backend/
│   ├── main.py
│   ├── store.py
│   ├── requirements.txt
│   └── tests/
│
├── ai_engine/
│   ├── agents/
│   ├── tests/
│   ├── api.py
│   ├── config.py
│   ├── model.py
│   ├── orchestrator.py
│   └── requirements.txt
│
├── start_clarivio.bat
├── vercel.json
├── .gitignore
└── README.md
```

---

## Getting Started

### Prerequisites

- Node.js and npm
- Python
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/priyus1810/clarivio.git
```

### 2. Navigate to the Project

```bash
cd clarivio
```

### 3. Install Frontend Dependencies

```bash
cd frontend
npm install
```

### 4. Configure Environment Variables

Configure the required environment variables for the frontend, backend and AI engine.

Add the necessary API keys and service configurations using the environment files expected by the application.

**Important:** Never commit API keys, passwords or secret credentials to GitHub.

### 5. Run the Application

Refer to `start_clarivio.bat` and the individual service configurations for the required backend and AI engine startup commands.

To start the frontend development server:

```bash
cd frontend
npm run dev
```

---

## Project Vision

Clarivio aims to make project planning more transparent and efficient by helping freelancers understand what clients actually need before beginning development.

Instead of guessing requirements, freelancers can analyse, clarify, refine and organise project expectations in one place.

---

## Team

**Team Nexora**

Developed as an AI-powered solution focused on improving communication and requirement clarity between freelancers and clients.

---

## Repository

GitHub: https://github.com/priyus1810/clarivio

---

*Clarivio — Turning unclear requests into clear project directions.*