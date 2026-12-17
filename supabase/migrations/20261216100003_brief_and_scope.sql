-- ============================================================================
-- CLARIVIO Supabase Migration 3: Project Briefs & Scope Versioning Tables
-- Adapts V3__create_brief_and_scope_tables.sql with TIMESTAMPTZ, triggers, and FK indexes.
-- ============================================================================

-- 10. Project Briefs (extended with structured_sections JSONB in Migration 4)
CREATE TABLE public.project_briefs (
    brief_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    brief_content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_project_brief_report UNIQUE (report_id)
);

CREATE TRIGGER trg_project_briefs_updated_at
    BEFORE UPDATE ON public.project_briefs
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX idx_project_briefs_project_id ON public.project_briefs(project_id);

-- 11. Scope Versions (extended with clarity deltas & JSONB items in Migration 4)
CREATE TABLE public.scope_versions (
    scope_version_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    scope_content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_project_scope_version UNIQUE (project_id, version_number),
    CONSTRAINT chk_scope_versions_number CHECK (version_number >= 1)
);

-- 12. Scope Changes
CREATE TABLE public.scope_changes (
    change_id BIGSERIAL PRIMARY KEY,
    scope_version_id BIGINT NOT NULL REFERENCES public.scope_versions(scope_version_id) ON DELETE CASCADE,
    change_type VARCHAR(20) NOT NULL
        CHECK (change_type IN ('ADDED', 'MODIFIED', 'REMOVED')),
    old_value TEXT,
    new_value TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_scope_changes_scope_version_id ON public.scope_changes(scope_version_id);
