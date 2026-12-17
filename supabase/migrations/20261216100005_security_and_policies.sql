-- ============================================================================
-- CLARIVIO Supabase Migration 5: Auth Triggers, Ownership Helpers, & RLS Policies
-- Secures all 19 application tables for registered users & anonymous guests.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Supabase Auth Integration Triggers (profiles & guest_sessions)
-- ----------------------------------------------------------------------------

-- Automatically provisions a profile (for registered users) or an active
-- guest_sessions row (for anonymous sign-ins) when a user is created in auth.users.
CREATE OR REPLACE FUNCTION public.handle_auth_user_created()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_username VARCHAR(50);
    v_full_name VARCHAR(150);
    v_phone VARCHAR(20);
BEGIN
    IF COALESCE(NEW.is_anonymous, FALSE) THEN
        INSERT INTO public.guest_sessions (auth_user_id)
        VALUES (NEW.id)
        ON CONFLICT (auth_user_id) DO NOTHING;
    ELSE
        v_username := NULLIF(TRIM(NEW.raw_user_meta_data ->> 'username'), '');
        v_full_name := NULLIF(TRIM(COALESCE(
            NEW.raw_user_meta_data ->> 'full_name',
            NEW.raw_user_meta_data ->> 'name',
            ''
        )), '');
        v_phone := NULLIF(TRIM(COALESCE(
            NULLIF(NEW.phone, ''),
            NEW.raw_user_meta_data ->> 'phone_number',
            ''
        )), '');

        -- Avoid failing auth.users signup if an OAuth/metadata username collides.
        IF v_username IS NOT NULL AND EXISTS (
            SELECT 1 FROM public.profiles p WHERE p.username = v_username
        ) THEN
            v_username := NULL;
        END IF;

        INSERT INTO public.profiles (id, full_name, username, email, phone_number)
        VALUES (NEW.id, v_full_name, v_username, NEW.email, v_phone)
        ON CONFLICT (id) DO NOTHING;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_auth_user_created();

-- Automatically converts an anonymous user's profile and guest projects when
-- they upgrade to a permanent account via Supabase Auth updateUser(), and keeps
-- profile email synchronized on auth.users email updates.
CREATE OR REPLACE FUNCTION public.handle_auth_user_updated()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_username VARCHAR(50);
    v_full_name VARCHAR(150);
    v_phone VARCHAR(20);
BEGIN
    IF COALESCE(OLD.is_anonymous, FALSE) = TRUE AND COALESCE(NEW.is_anonymous, FALSE) = FALSE THEN
        v_username := NULLIF(TRIM(NEW.raw_user_meta_data ->> 'username'), '');
        v_full_name := NULLIF(TRIM(COALESCE(
            NEW.raw_user_meta_data ->> 'full_name',
            NEW.raw_user_meta_data ->> 'name',
            ''
        )), '');
        v_phone := NULLIF(TRIM(COALESCE(
            NULLIF(NEW.phone, ''),
            NEW.raw_user_meta_data ->> 'phone_number',
            ''
        )), '');

        IF v_username IS NOT NULL AND EXISTS (
            SELECT 1 FROM public.profiles p WHERE p.username = v_username AND p.id <> NEW.id
        ) THEN
            v_username := NULL;
        END IF;

        INSERT INTO public.profiles (id, full_name, username, email, phone_number)
        VALUES (NEW.id, v_full_name, v_username, NEW.email, v_phone)
        ON CONFLICT (id) DO NOTHING;

        -- Transfer guest-owned projects to the newly registered profile UUID.
        UPDATE public.projects p
        SET user_id = NEW.id,
            session_id = NULL
        FROM public.guest_sessions gs
        WHERE p.session_id = gs.session_id
          AND gs.auth_user_id = NEW.id;

        UPDATE public.guest_sessions
        SET is_active = FALSE,
            last_active_at = NOW()
        WHERE auth_user_id = NEW.id;
    ELSIF COALESCE(NEW.is_anonymous, FALSE) = FALSE AND NEW.email IS DISTINCT FROM OLD.email THEN
        UPDATE public.profiles
        SET email = NEW.email
        WHERE id = NEW.id;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER on_auth_user_updated
    AFTER UPDATE OF is_anonymous, email, phone, raw_user_meta_data ON auth.users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_auth_user_updated();

-- Safe helper for anonymous users to refresh their session activity timestamp.
CREATE OR REPLACE FUNCTION public.touch_guest_session()
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    UPDATE public.guest_sessions
    SET last_active_at = NOW()
    WHERE auth_user_id = auth.uid()
      AND is_active = TRUE
      AND expires_at > NOW()
      AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = TRUE;
END;
$$;

-- ----------------------------------------------------------------------------
-- 2. Ownership Helper Functions for RLS
-- ----------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.owns_project(p_project_id BIGINT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.projects p
        LEFT JOIN public.guest_sessions gs ON gs.session_id = p.session_id
        WHERE p.project_id = p_project_id
          AND auth.uid() IS NOT NULL
          AND (
              (
                  p.user_id = auth.uid()
                  AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = FALSE
              )
              OR
              (
                  p.session_id IS NOT NULL
                  AND gs.auth_user_id = auth.uid()
                  AND gs.is_active = TRUE
                  AND gs.expires_at > NOW()
                  AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = TRUE
              )
          )
    );
$$;

CREATE OR REPLACE FUNCTION public.owns_report(p_report_id BIGINT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.analysis_reports ar
        JOIN public.client_requests cr ON cr.request_id = ar.request_id
        WHERE ar.report_id = p_report_id
          AND public.owns_project(cr.project_id)
    );
$$;

-- ----------------------------------------------------------------------------
-- 3. Role Privilege Hardening (Block PUBLIC & Unauthenticated anon Role)
-- ----------------------------------------------------------------------------

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon;

REVOKE ALL ON FUNCTION public.set_updated_at()
FROM PUBLIC, anon, authenticated;

REVOKE ALL ON FUNCTION public.handle_auth_user_created()
FROM PUBLIC, anon, authenticated;

REVOKE ALL ON FUNCTION public.handle_auth_user_updated()
FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.owns_project(BIGINT) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.owns_report(BIGINT) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.touch_guest_session() FROM PUBLIC, anon;

-- Profile email is synchronized exclusively from auth.users via handle_auth_user_updated().
GRANT SELECT ON public.profiles TO authenticated;
GRANT UPDATE (full_name, username, phone_number) ON public.profiles TO authenticated;
GRANT SELECT ON public.guest_sessions TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.projects,
    public.client_requests,
    public.analysis_reports,
    public.requirements,
    public.evidence_records,
    public.questions,
    public.deliverables,
    public.project_briefs,
    public.scope_versions,
    public.scope_changes,
    public.clarity_dimensions,
    public.vague_words,
    public.contradictions,
    public.freelancer_suggestions,
    public.design_suites,
    public.design_concepts,
    public.user_edits
TO authenticated;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;
GRANT EXECUTE ON FUNCTION public.owns_project(BIGINT) TO authenticated;
GRANT EXECUTE ON FUNCTION public.owns_report(BIGINT) TO authenticated;
GRANT EXECUTE ON FUNCTION public.touch_guest_session() TO authenticated;

-- ----------------------------------------------------------------------------
-- 4. Enable Row Level Security (RLS) on All 19 Application Tables
-- ----------------------------------------------------------------------------

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.guest_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.client_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.analysis_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.requirements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidence_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.deliverables ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.project_briefs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scope_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scope_changes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clarity_dimensions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vague_words ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.contradictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.freelancer_suggestions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.design_suites ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.design_concepts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_edits ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 5. RLS Policies
-- ----------------------------------------------------------------------------

-- Profiles: strictly private to the owning registered user
CREATE POLICY profiles_select_own ON public.profiles
    FOR SELECT TO authenticated
    USING (
        id = auth.uid()
        AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = FALSE
    );

CREATE POLICY profiles_update_own ON public.profiles
    FOR UPDATE TO authenticated
    USING (
        id = auth.uid()
        AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = FALSE
    )
    WITH CHECK (
        id = auth.uid()
        AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = FALSE
    );

-- Guest Sessions: strictly readable only by the owning active anonymous user
CREATE POLICY guest_sessions_select_own ON public.guest_sessions
    FOR SELECT TO authenticated
    USING (
        auth_user_id = auth.uid()
        AND is_active = TRUE
        AND expires_at > NOW()
        AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = TRUE
    );

-- Projects: registered users own via user_id; anonymous users own via active guest_session
CREATE POLICY projects_select_own ON public.projects
    FOR SELECT TO authenticated
    USING (public.owns_project(project_id));

CREATE POLICY projects_insert_own ON public.projects
    FOR INSERT TO authenticated
    WITH CHECK (
        auth.uid() IS NOT NULL
        AND (
            (
                user_id = auth.uid()
                AND session_id IS NULL
                AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = FALSE
            )
            OR
            (
                user_id IS NULL
                AND session_id IS NOT NULL
                AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = TRUE
                AND EXISTS (
                    SELECT 1
                    FROM public.guest_sessions gs
                    WHERE gs.session_id = projects.session_id
                      AND gs.auth_user_id = auth.uid()
                      AND gs.is_active = TRUE
                      AND gs.expires_at > NOW()
                )
            )
        )
    );

CREATE POLICY projects_update_own ON public.projects
    FOR UPDATE TO authenticated
    USING (public.owns_project(project_id))
    WITH CHECK (
        auth.uid() IS NOT NULL
        AND (
            (
                user_id = auth.uid()
                AND session_id IS NULL
                AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = FALSE
            )
            OR
            (
                user_id IS NULL
                AND session_id IS NOT NULL
                AND COALESCE((auth.jwt() ->> 'is_anonymous')::BOOLEAN, FALSE) = TRUE
                AND EXISTS (
                    SELECT 1
                    FROM public.guest_sessions gs
                    WHERE gs.session_id = projects.session_id
                      AND gs.auth_user_id = auth.uid()
                      AND gs.is_active = TRUE
                      AND gs.expires_at > NOW()
                )
            )
        )
    );

CREATE POLICY projects_delete_own ON public.projects
    FOR DELETE TO authenticated
    USING (public.owns_project(project_id));

-- Client Requests: inherit ownership from projects
CREATE POLICY client_requests_own_all ON public.client_requests
    FOR ALL TO authenticated
    USING (public.owns_project(project_id))
    WITH CHECK (public.owns_project(project_id));

-- Analysis Reports: inherit ownership through client_requests -> projects
CREATE POLICY analysis_reports_own_all ON public.analysis_reports
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.client_requests cr
            WHERE cr.request_id = analysis_reports.request_id
              AND public.owns_project(cr.project_id)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.client_requests cr
            WHERE cr.request_id = analysis_reports.request_id
              AND public.owns_project(cr.project_id)
        )
    );

-- Requirements: inherit ownership from analysis_reports
CREATE POLICY requirements_own_all ON public.requirements
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Evidence Records: inherit ownership from requirements -> analysis_reports
CREATE POLICY evidence_records_own_all ON public.evidence_records
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.requirements r
            WHERE r.requirement_id = evidence_records.requirement_id
              AND public.owns_report(r.report_id)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.requirements r
            WHERE r.requirement_id = evidence_records.requirement_id
              AND public.owns_report(r.report_id)
        )
    );

-- Questions: inherit ownership from analysis_reports
CREATE POLICY questions_own_all ON public.questions
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Deliverables: inherit ownership from analysis_reports
CREATE POLICY deliverables_own_all ON public.deliverables
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Project Briefs: validate both project and report ownership (prevents cross-project links)
CREATE POLICY project_briefs_own_all ON public.project_briefs
    FOR ALL TO authenticated
    USING (public.owns_project(project_id) AND public.owns_report(report_id))
    WITH CHECK (
        public.owns_project(project_id)
        AND public.owns_report(report_id)
        AND EXISTS (
            SELECT 1
            FROM public.analysis_reports ar
            JOIN public.client_requests cr ON cr.request_id = ar.request_id
            WHERE ar.report_id = project_briefs.report_id
              AND cr.project_id = project_briefs.project_id
        )
    );

-- Scope Versions: inherit ownership from projects
CREATE POLICY scope_versions_own_all ON public.scope_versions
    FOR ALL TO authenticated
    USING (public.owns_project(project_id))
    WITH CHECK (public.owns_project(project_id));

-- Scope Changes: inherit ownership from scope_versions -> projects
CREATE POLICY scope_changes_own_all ON public.scope_changes
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.scope_versions sv
            WHERE sv.scope_version_id = scope_changes.scope_version_id
              AND public.owns_project(sv.project_id)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.scope_versions sv
            WHERE sv.scope_version_id = scope_changes.scope_version_id
              AND public.owns_project(sv.project_id)
        )
    );

-- Clarity Dimensions: inherit ownership from analysis_reports
CREATE POLICY clarity_dimensions_own_all ON public.clarity_dimensions
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Vague Words: inherit ownership from analysis_reports
CREATE POLICY vague_words_own_all ON public.vague_words
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Contradictions: inherit ownership from analysis_reports
CREATE POLICY contradictions_own_all ON public.contradictions
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Freelancer Suggestions: inherit ownership from analysis_reports
CREATE POLICY freelancer_suggestions_own_all ON public.freelancer_suggestions
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Design Suites: inherit ownership from analysis_reports
CREATE POLICY design_suites_own_all ON public.design_suites
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (public.owns_report(report_id));

-- Design Concepts: inherit ownership from design_suites -> analysis_reports
CREATE POLICY design_concepts_own_all ON public.design_concepts
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.design_suites ds
            WHERE ds.suite_id = design_concepts.suite_id
              AND public.owns_report(ds.report_id)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.design_suites ds
            WHERE ds.suite_id = design_concepts.suite_id
              AND public.owns_report(ds.report_id)
        )
    );

-- User Edits: inherit ownership from analysis_reports and verify optional concept_id belongs to same report
CREATE POLICY user_edits_own_all ON public.user_edits
    FOR ALL TO authenticated
    USING (public.owns_report(report_id))
    WITH CHECK (
        public.owns_report(report_id)
        AND (
            concept_id IS NULL
            OR EXISTS (
                SELECT 1
                FROM public.design_concepts dc
                JOIN public.design_suites ds ON ds.suite_id = dc.suite_id
                WHERE dc.concept_id = user_edits.concept_id
                  AND ds.report_id = user_edits.report_id
            )
        )
    );
