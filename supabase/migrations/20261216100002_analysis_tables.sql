-- ============================================================================
-- CLARIVIO Supabase Migration 2: Core Analysis Tables
-- Adapts V2__create_analysis_tables.sql with TIMESTAMPTZ, triggers, and FK indexes.
-- ============================================================================

-- 4. Original Client Requests
CREATE TABLE public.client_requests (
    request_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    original_message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_client_requests_project_id ON public.client_requests(project_id);

-- 5. AI Analysis Reports (extended with JSONB columns in Migration 4)
CREATE TABLE public.analysis_reports (
    report_id BIGSERIAL PRIMARY KEY,
    request_id BIGINT NOT NULL REFERENCES public.client_requests(request_id) ON DELETE CASCADE,
    report_version INTEGER NOT NULL DEFAULT 1,
    summary TEXT,
    clarity_score NUMERIC(5,2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_request_report_version UNIQUE (request_id, report_version),
    CONSTRAINT chk_analysis_reports_version CHECK (report_version >= 1),
    CONSTRAINT chk_analysis_reports_clarity_score CHECK (
        clarity_score IS NULL OR (clarity_score >= 0 AND clarity_score <= 100)
    )
);

-- 6. Requirements
CREATE TABLE public.requirements (
    requirement_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    requirement_text TEXT NOT NULL,
    category VARCHAR(50),
    status VARCHAR(20) NOT NULL
        CHECK (status IN ('CONFIRMED', 'UNCLEAR', 'MISSING')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_requirements_report_id ON public.requirements(report_id);

-- 7. Evidence Records
CREATE TABLE public.evidence_records (
    evidence_id BIGSERIAL PRIMARY KEY,
    requirement_id BIGINT NOT NULL REFERENCES public.requirements(requirement_id) ON DELETE CASCADE,
    source_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_evidence_records_requirement_id ON public.evidence_records(requirement_id);

-- 8. Clarification Questions
CREATE TABLE public.questions (
    question_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    question_text TEXT NOT NULL,
    client_answer TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER trg_questions_updated_at
    BEFORE UPDATE ON public.questions
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX idx_questions_report_id ON public.questions(report_id);

-- 9. Deliverables Checklist (extended with V4 tracking fields in Migration 4)
CREATE TABLE public.deliverables (
    deliverable_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    task_name VARCHAR(255) NOT NULL,
    description TEXT,
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER trg_deliverables_updated_at
    BEFORE UPDATE ON public.deliverables
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX idx_deliverables_report_id ON public.deliverables(report_id);
