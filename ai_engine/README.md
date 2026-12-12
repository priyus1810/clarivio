# CLARIVIO AI Engine

Local agentic AI engine for **CLARIVIO** powered by **Ollama** (`qwen3.5:4b`) plus a separate image-generation service for visual design previews.

---

## Six Website Pages Powered by `ai_engine`

1. **NEW REQUEST** — Understanding summary, requirement extraction, classification (`confirmed` / `unclear` / `missing`), and verbatim client evidence.
2. **CLARITY HUB** — Evidence verification, vague word detection, contradiction auditing, and 6-dimension clarity scoring.
3. **VISUAL RESOURCES** — Design intelligence, palettes, typography, layouts, initial 5+ concepts, **Show More Designs** (`+5` non-repeating concepts per click), real generated preview images, plus preview/save/copy/edit/reset/export.
4. **QUESTIONS & CHECKLIST** — Clarification questions, project-specific freelancer advice, and dual-status deliverables (`client_confirmed` vs. `freelancer_completed`).
5. **PROJECT BRIEF** — Consolidated executive Project Brief synthesized from all analysis sections (`GET /projects/{project_id}/brief`).
6. **HISTORY** — Persistent conversation history, archived report versions (`v1`, `v2`, ...), scope comparisons, and requirement updates (`GET /projects/{project_id}/history`, `GET /projects/{project_id}/reports/{version}`).

---

## Quick Setup (Windows PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pip install -r ai_engine/requirements.txt
ollama list
```

### Optional Image Generation Environment Variables

Image generation is kept separate from `qwen3.5:4b` text inference. Configure via environment variables if desired:

- `CLARIVIO_IMAGE_PROVIDER`: `auto` (default), `local_sd`, `huggingface`, or `pollinations`
- `CLARIVIO_LOCAL_SD_URL`: e.g. `http://127.0.0.1:7860` (Automatic1111/Forge local SD)
- `HF_TOKEN`: Hugging Face Inference token + optional `CLARIVIO_HF_IMAGE_MODEL`
- `CLARIVIO_POLLINATIONS_API_KEY`: optional key to bypass Pollinations free per-IP cooldown

If image generation fails or is unreachable, concepts record `image_status: "failed"` and `image_error` without losing text analysis or substituting fake placeholder images.

---

## Running Tests

- **Fast offline tests (no Ollama/network needed):**

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not live" -v
```

- **Live tests using real local `qwen3.5:4b` and real image generation:**

```powershell
.\.venv\Scripts\python.exe -m pytest -m live -v
```

---

## Starting the API Server (for Backend & Frontend Integration)

```powershell
.\.venv\Scripts\python.exe -m uvicorn ai_engine.api:app --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001` (redirects to `/docs` Swagger UI).

### API Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | Checks Ollama, `qwen3.5:4b`, and active image provider. |
| `POST /analyze` | Analyzes initial or follow-up client messages and archives the new report version. |
| `GET /projects/{project_id}` | Gets the latest stored analysis report. |
| `GET /projects/{project_id}/brief` | Gets the consolidated Project Brief report (Page 5). |
| `GET /projects/{project_id}/history` | Gets full message history + all archived report versions (Page 6). |
| `GET /projects/{project_id}/reports/{version}` | Retrieves a specific earlier report version (`v1`, `v2`, ...). |
| `POST /design-concepts/more` | Generates 5 additional non-repeating concepts + 5 real preview images (**Show More Designs**). |
| `POST /design-concepts/action` | Performs `save`, `unsave`, `copy`, `edit`, or `reset_edits` (keeping `user_edits` separate from `ai_generated_snapshot`). |
| `GET /projects/{project_id}/designs/{concept_id}/preview` | Returns preview metadata, AI original, and separate user edits. |
| `GET /projects/{project_id}/designs/{concept_id}/image` | Serves the generated PNG/JPEG/WebP image file. |
| `GET /projects/{project_id}/designs/{concept_id}/export` | Exports CSS variables, JSON tokens, Markdown spec, and image links. |
| `POST /deliverables/status` | Updates `client_confirmed` and `freelancer_completed` independently. |
