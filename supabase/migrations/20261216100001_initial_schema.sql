-- ============================================================================
-- CLARIVIO Supabase Migration 1: Initial Schema (Profiles, Guest Sessions, Projects)
-- Adapts V1__create_initial_tables.sql for Supabase Auth (UUID) & Anonymous Sign-ins.
-- ============================================================================

-- Reusable trigger function to automatically keep updated_at current on row updates.
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- 1. User Profiles (replaces local PostgreSQL public.users; auth lives in auth.users)
-- Password hashes are intentionally omitted because Supabase Auth manages credentials.
CREATE TABLE public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name VARCHAR(150),
    username VARCHAR(50) UNIQUE,
    email VARCHAR(255) UNIQUE,
    phone_number VARCHAR(20),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_profiles_username_nonempty CHECK (username IS NULL OR LENGTH(TRIM(username)) > 0)
);

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

-- 2. Guest Sessions (linked to Supabase Anonymous Auth users)
CREATE TABLE public.guest_sessions (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_active_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '7 days'),

    CONSTRAINT chk_guest_session_expiry CHECK (expires_at > created_at)
);

-- 3. Projects (owned either by a registered profile UUID or an active guest session)
CREATE TABLE public.projects (
    project_id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES public.profiles(id) ON DELETE CASCADE,
    session_id UUID REFERENCES public.guest_sessions(session_id) ON DELETE CASCADE,
    project_name VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT project_owner_check CHECK (
        (user_id IS NOT NULL AND session_id IS NULL)
        OR
        (user_id IS NULL AND session_id IS NOT NULL)
    )
);

CREATE TRIGGER trg_projects_updated_at
    BEFORE UPDATE ON public.projects
    FOR EACH ROW
    EXECUTE FUNCTION public.set_updated_at();

CREATE INDEX idx_projects_user_id ON public.projects(user_id);
CREATE INDEX idx_projects_session_id ON public.projects(session_id);
