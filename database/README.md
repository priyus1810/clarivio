# CLARIVIO Supabase Database Documentation

## 1. Supabase Database Overview

This directory documents the **Supabase PostgreSQL** database architecture for the **CLARIVIO** hackathon project on the `DATABASE` branch.

The schema migrates the original local PostgreSQL + Flyway setup (`V1`–`V4`) into **Supabase CLI timestamped migrations** (`supabase/migrations/`) while:
- Preserving all **19 application tables** and all **V1–V4 features**.
- Integrating **Supabase Auth** (`auth.users`) with `public.profiles` using `UUID` primary keys.
- Supporting **Supabase Anonymous Sign-ins** via `public.guest_sessions` linked to `auth.users(id)`.
- Enforcing **Row Level Security (RLS)** on every application table.
- Upgrading timestamp columns to `TIMESTAMPTZ` with automatic `updated_at` triggers.
- Adding foreign-key indexes without duplicate indexes.

> **Note:** Existing backend files (`backend/pom.xml`, `backend/src/main/resources/application.properties`, and legacy Flyway migrations `backend/src/main/resources/db/migration/V1..V4`) have been left untouched pending team approval to switch the backend datasource and remove Flyway.

---

## 2. Database Architecture

### Migration Files (`supabase/migrations/`)

| Order | Migration File | Purpose | Replaces |
| :--- | :--- | :--- | :--- |
| 1 | `20261216100001_initial_schema.sql` | `set_updated_at()` trigger function, `profiles`, `guest_sessions`, `projects` | `V1__create_initial_tables.sql` |
| 2 | `20261216100002_analysis_tables.sql` | `client_requests`, `analysis_reports`, `requirements`, `evidence_records`, `questions`, `deliverables` | `V2__create_analysis_tables.sql` |
| 3 | `20261216100003_brief_and_scope.sql` | `project_briefs`, `scope_versions`, `scope_changes` | `V3__create_brief_and_scope_tables.sql` |
| 4 | `20261216100004_extended_analysis_features.sql` | V4 `ALTER TABLE` extensions + `clarity_dimensions`, `vague_words`, `contradictions`, `freelancer_suggestions`, `design_suites`, `design_concepts`, `user_edits` | `V4__add_extended_analysis_features.sql` |
| 5 | `20261216100005_security_and_policies.sql` | Auth triggers (`on_auth_user_created`, `on_auth_user_updated`), `owns_project()` / `owns_report()` helpers, `anon` privilege lockdown, RLS enablement & policies | New for Supabase |

### Key Structural Evolution: `BIGINT` (`users.user_id`) → `UUID` (`profiles.id`)

In the legacy V1 schema:
- `public.users` used `user_id BIGSERIAL` and stored `password_hash`.
- `public.projects.user_id` was `BIGINT REFERENCES users(user_id)`.

In the Supabase schema:
- Authentication (passwords, sessions, JWTs, OAuth, anonymous sign-ins) is owned by **`auth.users`** (`id UUID`).
- `public.users` is replaced by **`public.profiles`** with `id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE` and **no `password_hash` column**.
- `public.projects.user_id` is now **`UUID REFERENCES public.profiles(id) ON DELETE CASCADE`**.

---

## 3. All Table Descriptions (19 Application Tables)

### Identity, Guests & Projects
1. **`public.profiles`** — Stores registered user profile metadata (`id` UUID PK/FK → `auth.users.id`, nullable `full_name`, nullable `UNIQUE` `username`, nullable `UNIQUE` `email`, nullable `phone_number`, `created_at`, `updated_at`).
2. **`public.guest_sessions`** — Tracks anonymous Supabase sessions (`session_id` UUID PK with `gen_random_uuid()`, `auth_user_id` UUID `NOT NULL UNIQUE` FK → `auth.users.id`, `is_active`, `created_at`, `last_active_at`, `expires_at` defaulting to +7 days with `expires_at > created_at`).
3. **`public.projects`** — Top-level project workspace (`project_id` BIGSERIAL PK, `user_id` UUID FK → `profiles.id`, `session_id` UUID FK → `guest_sessions.session_id`, `project_name`, `created_at`, `updated_at`). Enforces exclusive ownership via `project_owner_check` (`user_id` XOR `session_id`).

### Core AI Analysis
4. **`public.client_requests`** — Raw client input messages (`request_id` BIGSERIAL PK, `project_id` FK → `projects.project_id`, `original_message`, `created_at`).
5. **`public.analysis_reports`** — Versioned AI clarity reports (`report_id` BIGSERIAL PK, `request_id` FK → `client_requests.request_id`, `report_version` default `1`, `summary`, `clarity_score` `NUMERIC(5,2)`, V4 `confirmed_facts` `JSONB`, V4 `gaps` `JSONB`, `created_at`; `UNIQUE(request_id, report_version)`).
6. **`public.requirements`** — Extracted requirements (`requirement_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `requirement_text`, `category`, `status` `CHECK IN ('CONFIRMED','UNCLEAR','MISSING')`, `created_at`).
7. **`public.evidence_records`** — Source quotes supporting each requirement (`evidence_id` BIGSERIAL PK, `requirement_id` FK → `requirements.requirement_id`, `source_text`, `created_at`).
8. **`public.questions`** — Clarification questions and client answers (`question_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `question_text`, `client_answer`, `status` default `'PENDING'`, `created_at`, `updated_at`).
9. **`public.deliverables`** — Actionable deliverables checklist (`deliverable_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `task_name`, `description`, `is_completed`, V4 `client_confirmed`, V4 `freelancer_completed`, V4 `origin`, `created_at`, `updated_at`).

### Briefs & Scope Versioning
10. **`public.project_briefs`** — Generated project brief per report (`brief_id` BIGSERIAL PK, `project_id` FK → `projects.project_id`, `report_id` `UNIQUE` FK → `analysis_reports.report_id`, `brief_content`, V4 `structured_sections` `JSONB`, `created_at`, `updated_at`).
11. **`public.scope_versions`** — Versioned project scope snapshots (`scope_version_id` BIGSERIAL PK, `project_id` FK → `projects.project_id`, `version_number`, `scope_content`, V4 `clarity_score_before`, V4 `clarity_score_after`, V4 `resolved_unclear_items` `JSONB`, V4 `newly_confirmed_deliverables` `JSONB`, `created_at`; `UNIQUE(project_id, version_number)`).
12. **`public.scope_changes`** — Line-level diffs per scope version (`change_id` BIGSERIAL PK, `scope_version_id` FK → `scope_versions.scope_version_id`, `change_type` `CHECK IN ('ADDED','MODIFIED','REMOVED')`, `old_value`, `new_value`, `changed_at`).

### Extended Analysis, Design & User Edits (V4)
13. **`public.clarity_dimensions`** — Per-dimension clarity breakdown (`dimension_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `dimension_name`, `score`, `confirmed_information`, `missing_information`, `explanation`, `created_at`; `UNIQUE(report_id, dimension_name)`).
14. **`public.vague_words`** — Ambiguous terms flagged in client input (`vague_word_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `term`, `source_quote`, `why_vague`, `clarification_needed`, `created_at`).
15. **`public.contradictions`** — Conflicting statements in client input (`contradiction_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `topic`, `description`, `severity`, `supporting_statements` `JSONB`, `created_at`).
16. **`public.freelancer_suggestions`** — AI recommendations for the freelancer (`suggestion_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `category`, `title`, `recommendation`, `rationale`, `created_at`).
17. **`public.design_suites`** — Generated UI/brand design suites (`suite_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `suite_name`, `description`, `color_palette` `JSONB`, `typography` `JSONB`, `layout_structure` `JSONB`, `batch_number`, `is_saved`, `is_copied`, `created_at`).
18. **`public.design_concepts`** — Individual visual concepts inside a suite (`concept_id` BIGSERIAL PK, `suite_id` FK → `design_suites.suite_id`, `concept_name`, `description`, `image_url`, `image_path`, `image_status`, `design_metadata` `JSONB`, `created_at`).
19. **`public.user_edits`** — Audit of user edits vs. AI output (`edit_id` BIGSERIAL PK, `report_id` FK → `analysis_reports.report_id`, `concept_id` nullable FK → `design_concepts.concept_id ON DELETE SET NULL`, `content_type`, `ai_generated_snapshot` `JSONB`, `user_edited_content` `JSONB`, `created_at`, `updated_at`).

---

## 4. Table Relationships

```text
auth.users (UUID)
  ├── (1:1, registered) ──> public.profiles (id UUID) ──< public.projects (user_id UUID)
  └── (1:1, anonymous)  ──> public.guest_sessions (session_id UUID, auth_user_id UUID) ──< public.projects (session_id UUID)

public.projects (project_id)
  ├──< public.client_requests (request_id)
  │       └──< public.analysis_reports (report_id)
  │               ├──< public.requirements (requirement_id) ──< public.evidence_records
  │               ├──< public.questions
  │               ├──< public.deliverables
  │               ├── (1:1) public.project_briefs (also references project_id)
  │               ├──< public.clarity_dimensions
  │               ├──< public.vague_words
  │               ├──< public.contradictions
  │               ├──< public.freelancer_suggestions
  │               ├──< public.design_suites (suite_id) ──< public.design_concepts (concept_id)
  │               └──< public.user_edits (optional ON DELETE SET NULL -> design_concepts.concept_id)
  └──< public.scope_versions (scope_version_id) ──< public.scope_changes
```

All foreign keys cascade on parent deletion (`ON DELETE CASCADE`), except `user_edits.concept_id` which uses `ON DELETE SET NULL` so edit history tied to a `report_id` is preserved if a concept is removed.

---

## 5. Supabase Auth Structure

1. **Authentication source of truth:** `auth.users` (managed exclusively by Supabase Auth). Never insert into `auth.users` manually via SQL.
2. **Automatic profile provisioning (`on_auth_user_created`):**
   - Fires `AFTER INSERT ON auth.users` for non-anonymous users (`COALESCE(NEW.is_anonymous, FALSE) = FALSE`).
   - Populates `public.profiles` from `NEW.id`, `NEW.email`, `NEW.phone`, and `NEW.raw_user_meta_data` (`full_name`/`name`, `username`, `phone_number`).
   - Uses `ON CONFLICT (id) DO NOTHING` to prevent duplicate profile rows and guards against metadata `username` collisions during OAuth/signup.
3. **Email sync & guest upgrade (`on_auth_user_updated`):**
   - Syncs `email` changes from `auth.users` to `public.profiles`.
   - When an anonymous user upgrades to a permanent account (`OLD.is_anonymous = TRUE` → `NEW.is_anonymous = FALSE`), automatically creates their `public.profiles` row, transfers all `public.projects` from `session_id` to `user_id = NEW.id`, and deactivates the `guest_sessions` row.
4. **Nullable fields:** `full_name`, `username`, `email`, and `phone_number` are nullable in `public.profiles` so email-only, phone-only, or OAuth signups succeed even if optional fields are collected later during onboarding.

---

## 6. Guest User Database Structure

Guest access uses **Supabase Anonymous Sign-ins** (`supabase.auth.signInAnonymously()`), enabled in `supabase/config.toml` (`enable_anonymous_sign_ins = true`):

1. When a guest starts a session, Supabase Auth issues a signed JWT with `auth.uid()` and claim `"is_anonymous": true`.
2. `on_auth_user_created` automatically creates a row in `public.guest_sessions` with:
   - `session_id` (`UUID`, generated via `gen_random_uuid()`)
   - `auth_user_id` (`UUID`, unique FK to `auth.users.id`)
   - `is_active` (`BOOLEAN`, default `TRUE`)
   - `created_at`, `last_active_at`, `expires_at` (default `CURRENT_TIMESTAMP + INTERVAL '7 days'`)
3. Guest projects store `session_id` (with `user_id IS NULL`).
4. **Why this is secure:** A caller cannot access a guest project merely by guessing or passing a `session_id`. RLS verifies `gs.auth_user_id = auth.uid()` from the signed Supabase JWT, `gs.is_active = TRUE`, `gs.expires_at > NOW()`, and `is_anonymous = TRUE`.
5. Anonymous users can refresh `last_active_at` safely via `SELECT public.touch_guest_session();` (without granting direct `UPDATE` on `expires_at` or `auth_user_id`).
6. **Scheduled cleanup:** Configure a Supabase `pg_cron` job (or backend scheduled task) in production to delete expired `guest_sessions` / stale anonymous `auth.users` after expiry.

---

## 7. Row Level Security (RLS) Policies

- **`anon` role lockdown:** All privileges on `public` tables, sequences, and ownership RPCs are **revoked** from `anon`. Unauthenticated requests without a Supabase Auth JWT (registered or anonymous) have zero database access.
- **`authenticated` role + RLS enabled on all 19 tables:**
  - `public.profiles`: `SELECT` and `UPDATE` only where `id = auth.uid()` and `is_anonymous = FALSE`. Direct `INSERT`/`DELETE` is restricted (managed via `auth.users` triggers and `ON DELETE CASCADE`).
  - `public.guest_sessions`: `SELECT` only where `auth_user_id = auth.uid()`, `is_active = TRUE`, `expires_at > NOW()`, and `is_anonymous = TRUE`.
  - `public.projects`: `SELECT`, `INSERT`, `UPDATE`, `DELETE` gated by `public.owns_project(project_id)` and strict `WITH CHECK` rules enforcing `user_id = auth.uid()` (registered) or valid active `guest_sessions.auth_user_id = auth.uid()` (anonymous).
  - **Child tables** (`client_requests`, `analysis_reports`, `requirements`, `evidence_records`, `questions`, `deliverables`, `project_briefs`, `scope_versions`, `scope_changes`, `clarity_dimensions`, `vague_words`, `contradictions`, `freelancer_suggestions`, `design_suites`, `design_concepts`, `user_edits`): All operations (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) inherit project ownership via `public.owns_project(...)` and `public.owns_report(...)`.
  - Cross-reference checks: `project_briefs` verifies `report_id` belongs to `project_id`; `user_edits` verifies optional `concept_id` belongs to the same `report_id`.

### Backend JWT Note
- If Spring Boot connects using the privileged `postgres` / `service_role` database user, **PostgreSQL bypasses RLS by default**. In that setup, the Backend Developer **must** validate the user's Supabase JWT in Spring Security and always filter queries by the authenticated `auth.uid()` (or set `request.jwt.claims` / switch to `authenticated` role per transaction if relying on PostgreSQL RLS from Spring Boot).

---

## 8. Supabase Storage Configuration Plan

Create **private** buckets in Supabase Storage (do **not** mark private user assets as public):

| Asset Type | Recommended Bucket | Public? | Recommended Object Path Pattern | Database Column Link |
| :--- | :--- | :--- | :--- | :--- |
| AI-generated / exported design concept images | `design-concepts` | **No (Private)** | `{project_id}/{suite_id}/{concept_id}/{filename}` | `design_concepts.image_path` (store bucket path) + signed URLs via `image_url` |
| Uploaded client requirement files / attachments | `client-uploads` | **No (Private)** | `{project_id}/requests/{request_id}/{filename}` | Future attachment table or `client_requests` metadata |
| Exported project briefs / scope PDFs | `project-exports` | **No (Private)** | `{project_id}/exports/{filename}` | Optional export URL/path |

### Recommended Storage RLS Policies (`storage.objects`)
- **Bucket access:** Restrict `SELECT`, `INSERT`, `UPDATE`, `DELETE` on `storage.objects` where `bucket_id IN ('design-concepts', 'client-uploads', 'project-exports')` to `authenticated` users whose `public.owns_project((storage.foldername(name))[1]::BIGINT)` is `TRUE`.
- **Delivery to frontend:** Generate short-lived **Signed URLs** (`createSignedUrl`) via Supabase Storage instead of exposing permanent public URLs.
- **No credentials in repo:** Never store `service_role` keys or S3 storage secrets in SQL files, `config.toml`, or Git.

---

## 9. Migration Execution Instructions

1. **Install Supabase CLI** (if not installed locally) and authenticate:
   ```bash
   supabase login
   ```
2. **Link to your Supabase project** (from repository root):
   ```bash
   supabase link --project-ref <YOUR_PROJECT_REF>
   ```
3. **Preview/validate locally with Docker (optional):**
   ```bash
   supabase start
   supabase db reset
   ```
4. **Push migrations to the remote Supabase database:**
   ```bash
   supabase db push
   ```
5. **Configure Supabase Dashboard Auth & Storage:**
   - Enable **Anonymous Sign-Ins** under **Authentication → Providers / Settings**.
   - Create private Storage buckets (`design-concepts`, `client-uploads`, `project-exports`) and apply the folder-scoped RLS policies from Section 8.
   - Optionally schedule a `pg_cron` cleanup job for expired `public.guest_sessions`.

---

## 10. Required Information for the Backend Developer (Spring Boot Integration)

When the Backend Developer is ready to connect Spring Boot to Supabase PostgreSQL:

1. **JDBC Connection Settings (use Session Pooler for IPv4 + Flyway/JPA compatibility):**
   - **Host / Port:** Supabase **Session Pooler** (`aws-0-<region>.pooler.supabase.com:5432`) with `?sslmode=require`.
   - *(Avoid port `6543` Transaction Pooler unless `?prepareThreshold=0` is configured and Flyway is disabled.)*
   - **Username:** `postgres.<YOUR_PROJECT_REF>` (Session Pooler format)
   - **Password:** Supplied via environment variable `${DB_PASSWORD}` (never hardcoded).
2. **Disable Flyway in Spring Boot (`application.properties`):**
   - Because Supabase CLI (`supabase/migrations/`) now owns schema migrations, set `spring.flyway.enabled=false` (and remove Flyway dependencies later if desired) so Flyway does not conflict with `supabase_migrations.schema_migrations`.
3. **Update JPA Entities (`BIGINT` → `UUID` for User IDs):**
   - Replace `User` entity (`user_id: Long`, `passwordHash`) with `Profile` entity (`id: java.util.UUID` mapped to `public.profiles.id`).
   - Update `Project.userId` from `Long` to `java.util.UUID`.
   - Update all `TIMESTAMP` mappings (`LocalDateTime`) to `TIMESTAMPTZ`-compatible types (`OffsetDateTime` or `Instant`).
4. **Authentication & JWT Validation:**
   - Spring Security should validate **Supabase Auth JWTs** (using Supabase JWKS / JWT secret) rather than issuing its own password hashes.
   - Extract `sub` (`UUID`) and `is_anonymous` (`boolean`) from the verified JWT:
     - Registered users (`is_anonymous = false`): resolve ownership via `projects.user_id = sub`.
     - Anonymous guests (`is_anonymous = true`): resolve `session_id` via `guest_sessions.auth_user_id = sub` (where `is_active = true AND expires_at > now()`) and set `projects.session_id`.
5. **RLS Enforcement Reminder:**
   - Direct `postgres` JDBC connections bypass RLS; backend services **must** enforce user/session ownership checks on every query or forward user-scoped JWTs through Supabase Data API / PostgREST.
