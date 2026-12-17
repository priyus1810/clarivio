# CLARIVIO

CLARIVIO is an AI-powered client requirement clarity and scope management platform.

## Database Architecture (Supabase)

On the `DATABASE` branch, the PostgreSQL schema has been structured for **Supabase** using timestamped Supabase CLI migrations, Supabase Auth (`auth.users` + `public.profiles`), Anonymous Sign-ins (`public.guest_sessions`), and Row Level Security (RLS).

- **Supabase Migrations:** [`supabase/migrations/`](supabase/migrations/)
- **Supabase Config:** [`supabase/config.toml`](supabase/config.toml)
- **Full Database Documentation:** [`database/README.md`](database/README.md)

> **Migration Transition Note:** Legacy local PostgreSQL/Flyway migrations in `backend/src/main/resources/db/migration/` are preserved temporarily until backend integration is approved.
