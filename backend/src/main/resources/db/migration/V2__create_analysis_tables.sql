-- 1. Original Client Requests
CREATE TABLE client_requests (
    request_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    original_message TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. AI Analysis Reports
CREATE TABLE analysis_reports (
    report_id BIGSERIAL PRIMARY KEY,
    request_id BIGINT NOT NULL REFERENCES client_requests(request_id) ON DELETE CASCADE,
    report_version INTEGER NOT NULL DEFAULT 1,
    summary TEXT,
    clarity_score NUMERIC(5,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(request_id, report_version)
);

-- 3. Requirements
CREATE TABLE requirements (
    requirement_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES analysis_reports(report_id) ON DELETE CASCADE,
    requirement_text TEXT NOT NULL,
    category VARCHAR(50),
    status VARCHAR(20) NOT NULL
        CHECK (status IN ('CONFIRMED', 'UNCLEAR', 'MISSING')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Evidence Records
CREATE TABLE evidence_records (
    evidence_id BIGSERIAL PRIMARY KEY,
    requirement_id BIGINT NOT NULL REFERENCES requirements(requirement_id) ON DELETE CASCADE,
    source_text TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Clarification Questions
CREATE TABLE questions (
    question_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES analysis_reports(report_id) ON DELETE CASCADE,
    question_text TEXT NOT NULL,
    client_answer TEXT,
    status VARCHAR(20) DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. Deliverables Checklist
CREATE TABLE deliverables (
    deliverable_id BIGSERIAL PRIMARY KEY,
    report_id BIGINT NOT NULL REFERENCES analysis_reports(report_id) ON DELETE CASCADE,
    task_name VARCHAR(255) NOT NULL,
    description TEXT,
    is_completed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);