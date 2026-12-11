-- 1. Project Briefs
CREATE TABLE project_briefs (
    brief_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    report_id BIGINT NOT NULL REFERENCES analysis_reports(report_id) ON DELETE CASCADE,
    brief_content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(report_id)
);

-- 2. Scope Versions
CREATE TABLE scope_versions (
    scope_version_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    scope_content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_id, version_number)
);

-- 3. Scope Changes
CREATE TABLE scope_changes (
    change_id BIGSERIAL PRIMARY KEY,
    scope_version_id BIGINT NOT NULL REFERENCES scope_versions(scope_version_id) ON DELETE CASCADE,
    change_type VARCHAR(20) NOT NULL
        CHECK (change_type IN ('ADDED', 'MODIFIED', 'REMOVED')),
    old_value TEXT,
    new_value TEXT,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);