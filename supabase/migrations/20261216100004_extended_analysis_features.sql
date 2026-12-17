-- ============================================================================
-- CLARIVIO Supabase Migration 4: Extended Analysis Features
-- Preserves all V4__add_extended_analysis_features.sql tables, columns, and indexes.
-- ============================================================================

-- 1. Extend Deliverables Table
ALTER TABLE public.deliverables
    ADD COLUMN client_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN freelancer_completed BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN origin VARCHAR(50);

-- 2. Extend Analysis Reports Table
ALTER TABLE public.analysis_reports
    ADD COLUMN confirmed_facts JSONB,
    ADD COLUMN gaps JSONB;

-- 13. Clarity Dimensions (unique_report_dimension index covers report_id lookups)
CREATE TABLE public.clarity_dimensions (
    dimension_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    dimension_name VARCHAR(50) NOT NULL,
    score NUMERIC(5,2),
    confirmed_information TEXT,
    missing_information TEXT,
    explanation TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_report_dimension UNIQUE (report_id, dimension_name),
    CONSTRAINT chk_clarity_dimensions_score CHECK (
        score IS NULL OR (score >= 0 AND score <= 100)
    )
);

-- 14. Vague Words
CREATE TABLE public.vague_words (
    vague_word_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    term VARCHAR(255) NOT NULL,
    source_quote TEXT,
    why_vague TEXT,
    clarification_needed TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_vague_words_report ON public.vague_words(report_id);

-- 15. Contradictions
CREATE TABLE public.contradictions (
    contradiction_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    topic VARCHAR(255),
    description TEXT NOT NULL,
    severity VARCHAR(30),
    supporting_statements JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_contradictions_report ON public.contradictions(report_id);

-- 16. Freelancer Suggestions
CREATE TABLE public.freelancer_suggestions (
    suggestion_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    category VARCHAR(100),
    title VARCHAR(255) NOT NULL,
    recommendation TEXT NOT NULL,
    rationale TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_freelancer_suggestions_report ON public.freelancer_suggestions(report_id);

-- 17. Design Suites
CREATE TABLE public.design_suites (
    suite_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    suite_name VARCHAR(255),
    description TEXT,
    color_palette JSONB,
    typography JSONB,
    layout_structure JSONB,
    batch_number INTEGER NOT NULL DEFAULT 1,
    is_saved BOOLEAN NOT NULL DEFAULT FALSE,
    is_copied BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_design_suites_batch_number CHECK (batch_number >= 1)
);

CREATE INDEX idx_design_suites_report ON public.design_suites(report_id);

-- 18. Design Concepts
CREATE TABLE public.design_concepts (
    concept_id BIGSERIAL PRIMARY KEY,
    suite_id BIGINT NOT NULL REFERENCES public.design_suites(suite_id) ON DELETE CASCADE,
    concept_name VARCHAR(255),
    description TEXT,
    image_url TEXT,
    image_path TEXT,
    image_status VARCHAR(50),
    design_metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_design_concepts_suite ON public.design_concepts(suite_id);

-- 19. User Edits
CREATE TABLE public.user_edits (
    edit_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES public.analysis_reports(report_id) ON DELETE CASCADE,
    concept_id BIGINT REFERENCES public.design_concepts(concept_id) ON DELETE SET NULL,
    content_type VARCHAR(100) NOT NULL,
    ai_generated_snapshot JSONB NOT NULL,
    user_edited_content JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER trg_user_edits_updated_at
    BEFORE UPDATE ON public.user_edits
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX idx_user_edits_report ON public.user_edits(report_id);
CREATE INDEX idx_user_edits_concept ON public.user_edits(concept_id);

-- 10. Extend Project Briefs Table
ALTER TABLE public.project_briefs
    ADD COLUMN structured_sections JSONB;

-- 11. Extend Scope Versions Table
ALTER TABLE public.scope_versions
    ADD COLUMN clarity_score_before NUMERIC(5,2),
    ADD COLUMN clarity_score_after NUMERIC(5,2),
    ADD COLUMN resolved_unclear_items JSONB,
    ADD COLUMN newly_confirmed_deliverables JSONB,
    ADD CONSTRAINT chk_scope_versions_clarity_before CHECK (
        clarity_score_before IS NULL OR (clarity_score_before >= 0 AND clarity_score_before <= 100)
    ),
    ADD CONSTRAINT chk_scope_versions_clarity_after CHECK (
        clarity_score_after IS NULL OR (clarity_score_after >= 0 AND clarity_score_after <= 100)
    );
