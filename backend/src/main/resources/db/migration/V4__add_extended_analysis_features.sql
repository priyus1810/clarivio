-- ==========================================
-- CLARIVIO V4: EXTENDED DATABASE FEATURES
-- ==========================================


-- 1. UPDATE DELIVERABLES TABLE

ALTER TABLE deliverables
ADD COLUMN client_confirmed BOOLEAN DEFAULT FALSE;

ALTER TABLE deliverables
ADD COLUMN freelancer_completed BOOLEAN DEFAULT FALSE;

ALTER TABLE deliverables
ADD COLUMN origin VARCHAR(50);


-- 2. UPDATE ANALYSIS REPORTS

ALTER TABLE analysis_reports
ADD COLUMN confirmed_facts JSONB;

ALTER TABLE analysis_reports
ADD COLUMN gaps JSONB;


-- 3. CLARITY DIMENSIONS

CREATE TABLE clarity_dimensions (
    dimension_id BIGSERIAL PRIMARY KEY,

    report_id BIGINT NOT NULL
        REFERENCES analysis_reports(report_id)
        ON DELETE CASCADE,

    dimension_name VARCHAR(50) NOT NULL,

    score NUMERIC(5,2),

    confirmed_information TEXT,

    missing_information TEXT,

    explanation TEXT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_report_dimension
        UNIQUE(report_id, dimension_name)
);


-- 4. VAGUE WORDS

CREATE TABLE vague_words (
    vague_word_id BIGSERIAL PRIMARY KEY,

    report_id BIGINT NOT NULL
        REFERENCES analysis_reports(report_id)
        ON DELETE CASCADE,

    term VARCHAR(255) NOT NULL,

    source_quote TEXT,

    why_vague TEXT,

    clarification_needed TEXT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 5. CONTRADICTIONS

CREATE TABLE contradictions (
    contradiction_id BIGSERIAL PRIMARY KEY,

    report_id BIGINT NOT NULL
        REFERENCES analysis_reports(report_id)
        ON DELETE CASCADE,

    topic VARCHAR(255),

    description TEXT NOT NULL,

    severity VARCHAR(30),

    supporting_statements JSONB,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 6. FREELANCER SUGGESTIONS

CREATE TABLE freelancer_suggestions (
    suggestion_id BIGSERIAL PRIMARY KEY,

    report_id BIGINT NOT NULL
        REFERENCES analysis_reports(report_id)
        ON DELETE CASCADE,

    category VARCHAR(100),

    title VARCHAR(255) NOT NULL,

    recommendation TEXT NOT NULL,

    rationale TEXT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 7. DESIGN SUITES

CREATE TABLE design_suites (
    suite_id BIGSERIAL PRIMARY KEY,

    report_id BIGINT NOT NULL
        REFERENCES analysis_reports(report_id)
        ON DELETE CASCADE,

    suite_name VARCHAR(255),

    description TEXT,

    color_palette JSONB,

    typography JSONB,

    layout_structure JSONB,

    batch_number INTEGER DEFAULT 1,

    is_saved BOOLEAN DEFAULT FALSE,

    is_copied BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 8. DESIGN CONCEPTS

CREATE TABLE design_concepts (
    concept_id BIGSERIAL PRIMARY KEY,

    suite_id BIGINT NOT NULL
        REFERENCES design_suites(suite_id)
        ON DELETE CASCADE,

    concept_name VARCHAR(255),

    description TEXT,

    image_url TEXT,

    image_path TEXT,

    image_status VARCHAR(50),

    design_metadata JSONB,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 9. USER EDITS

CREATE TABLE user_edits (
    edit_id BIGSERIAL PRIMARY KEY,

    report_id BIGINT NOT NULL
        REFERENCES analysis_reports(report_id)
        ON DELETE CASCADE,

    concept_id BIGINT
        REFERENCES design_concepts(concept_id)
        ON DELETE SET NULL,

    content_type VARCHAR(100) NOT NULL,

    ai_generated_snapshot JSONB NOT NULL,

    user_edited_content JSONB NOT NULL,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 10. UPDATE PROJECT BRIEFS

ALTER TABLE project_briefs
ADD COLUMN structured_sections JSONB;


-- 11. UPDATE SCOPE VERSIONS

ALTER TABLE scope_versions
ADD COLUMN clarity_score_before NUMERIC(5,2);

ALTER TABLE scope_versions
ADD COLUMN clarity_score_after NUMERIC(5,2);

ALTER TABLE scope_versions
ADD COLUMN resolved_unclear_items JSONB;

ALTER TABLE scope_versions
ADD COLUMN newly_confirmed_deliverables JSONB;


-- 12. CREATE INDEXES

CREATE INDEX idx_clarity_dimensions_report
ON clarity_dimensions(report_id);

CREATE INDEX idx_vague_words_report
ON vague_words(report_id);

CREATE INDEX idx_contradictions_report
ON contradictions(report_id);

CREATE INDEX idx_freelancer_suggestions_report
ON freelancer_suggestions(report_id);

CREATE INDEX idx_design_suites_report
ON design_suites(report_id);

CREATE INDEX idx_design_concepts_suite
ON design_concepts(suite_id);

CREATE INDEX idx_user_edits_report
ON user_edits(report_id);