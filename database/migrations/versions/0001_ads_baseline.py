"""Ads baseline: single squashed initial schema for the Metuse Ads split.

Revision ID: 0001_ads_baseline
Revises: None (squash of the Metuse-AI 0001..0014 chain, ads + platform core only)

Covers 28 tables: identity/tenancy (users, user_identities, roles, workspaces,
workspace_memberships, clients, client_memberships), brand (brand_profiles,
brand_assets), assets, projects, creative_versions, approvals, audit_logs,
Meta Connect (meta_connections, meta_connected_assets, meta_webhook_events),
publishing/content (content_calendars, content_items, publishing_jobs,
publishing_results, insights_snapshots), ads (ad_accounts,
ad_campaign_snapshots, ad_set_snapshots, ad_snapshots, ad_campaign_drafts),
and secret_vault.

Dropped with the other products (their code left with the monolith):
skill_*, worker_jobs, model_runs, usage_records, workspace_budgets,
research_*, video_*, media_metadata, editing_plans, render_jobs,
revision_requests, ai_*.

Schema comes from database.models metadata (Base.metadata.create_all) so the
baseline can never drift from the app; RLS/policies/grants/triggers/functions
are transcribed verbatim from the original chain.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from database.models import Base

revision: str = "0001_ads_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Tables with the original 0001 set_updated_at trigger naming.
_SET_UPDATED_AT_TABLES = (
    "users",
    "user_identities",
    "workspaces",
    "workspace_memberships",
    "clients",
    "client_memberships",
    "brand_profiles",
)

# Tables with the later-phase updated_at trigger naming.
_UPDATED_AT_TABLES = (
    "projects",
    "assets",
    "approvals",
    "meta_connections",
    "meta_connected_assets",
    "content_calendars",
    "content_items",
    "publishing_jobs",
    "ad_accounts",
    "ad_campaign_snapshots",
    "ad_set_snapshots",
    "ad_snapshots",
    "ad_campaign_drafts",
)

# Tables under the uniform tenant_isolation policy + full CRUD grants.
_TENANT_ISOLATION_TABLES = (
    "projects",
    "assets",
    "creative_versions",
    "approvals",
    "meta_connections",
    "meta_connected_assets",
    "meta_webhook_events",
    "content_calendars",
    "content_items",
    "publishing_jobs",
    "publishing_results",
    "insights_snapshots",
    "ad_accounts",
    "ad_campaign_snapshots",
    "ad_set_snapshots",
    "ad_snapshots",
    "ad_campaign_drafts",
    "secret_vault",
)

# Core RLS tables with bespoke policies (mirrors original 0001).
_CORE_RLS_TABLES = (
    "workspaces",
    "workspace_memberships",
    "clients",
    "client_memberships",
    "brand_profiles",
    "brand_assets",
    "audit_logs",
)

_FUNCTIONS = (
    "public.current_app_workspace_id()",
    "public.current_app_user_id()",
    "public.set_updated_at()",
    "public.enforce_workspace_member_limit()",
    "public.prevent_audit_log_mutation()",
)


def upgrade() -> None:
    # 1. Runtime role (idempotent; mirrors original 0001).
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'metuse_app') THEN
                CREATE ROLE metuse_app WITH
                    LOGIN
                    NOSUPERUSER
                    NOCREATEDB
                    NOCREATEROLE
                    NOBYPASSRLS
                    NOREPLICATION
                    PASSWORD 'change-me-app';
            END IF;
        END
        $$;
        """
    )

    # 2. Full ads-core schema from the app metadata.
    Base.metadata.create_all(bind=op.get_bind())

    # 3. Draft idempotency guard (original 0009 partial unique index).
    op.execute(
        """
        CREATE UNIQUE INDEX uq_ad_drafts_ws_idempotency
        ON public.ad_campaign_drafts (workspace_id, idempotency_key)
        WHERE idempotency_key IS NOT NULL;
        """
    )
    op.create_index(
        "ix_meta_connected_assets_external_id",
        "meta_connected_assets",
        ["external_asset_id"],
    )

    # 4. RLS helper functions (mirrors original 0001).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.current_app_workspace_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_workspace_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.current_app_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$;
        """
    )

    # 5. updated_at triggers (original per-table naming preserved).
    for tbl in _SET_UPDATED_AT_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_set_updated_at
            BEFORE UPDATE ON public.{tbl}
            FOR EACH ROW
            EXECUTE FUNCTION public.set_updated_at();
            """
        )
    for tbl in _UPDATED_AT_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_updated_at
            BEFORE UPDATE ON public.{tbl}
            FOR EACH ROW
            EXECUTE FUNCTION public.set_updated_at();
            """
        )
    op.execute(
        """
        CREATE TRIGGER trg_secret_vault_updated_at
        BEFORE UPDATE ON public.secret_vault
        FOR EACH ROW
        EXECUTE FUNCTION public.set_updated_at();
        """
    )

    # 6. Workspace member cap + audit immutability (mirrors original 0001).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.enforce_workspace_member_limit()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_max_members integer;
            v_effective_max integer;
            v_active_count integer;
        BEGIN
            IF NEW.status = 'removed' THEN
                RETURN NEW;
            END IF;

            IF TG_OP = 'UPDATE'
               AND OLD.status <> 'removed'
               AND NEW.workspace_id IS NOT DISTINCT FROM OLD.workspace_id THEN
                RETURN NEW;
            END IF;

            PERFORM pg_advisory_xact_lock(hashtextextended(NEW.workspace_id::text, 0));

            SELECT max_members
            INTO v_max_members
            FROM public.workspaces
            WHERE id = NEW.workspace_id
            FOR UPDATE;

            v_effective_max := LEAST(COALESCE(v_max_members, 5), 5);

            SELECT COUNT(*)
            INTO v_active_count
            FROM public.workspace_memberships
            WHERE workspace_id = NEW.workspace_id
              AND status <> 'removed'
              AND id <> NEW.id;

            IF v_active_count >= v_effective_max THEN
                RAISE EXCEPTION
                    'WORKSPACE_MEMBER_LIMIT_EXCEEDED: workspace cannot exceed % members',
                    v_effective_max
                    USING ERRCODE = 'check_violation',
                          HINT = 'WORKSPACE_MEMBER_LIMIT_EXCEEDED',
                          DETAIL = 'WORKSPACE_MEMBER_LIMIT_EXCEEDED';
            END IF;

            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_workspace_memberships_member_limit
        BEFORE INSERT OR UPDATE ON public.workspace_memberships
        FOR EACH ROW
        EXECUTE FUNCTION public.enforce_workspace_member_limit();
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.prevent_audit_log_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only; % is prohibited', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_no_update_delete
        BEFORE UPDATE OR DELETE ON public.audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION public.prevent_audit_log_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_no_truncate
        BEFORE TRUNCATE ON public.audit_logs
        FOR EACH STATEMENT
        EXECUTE FUNCTION public.prevent_audit_log_mutation();
        """
    )

    # 7. Harden function search_path (mirrors original 0002).
    for fn_signature in _FUNCTIONS:
        op.execute(f"ALTER FUNCTION {fn_signature} SET search_path = pg_catalog, public;")

    # 8. FORCE RLS everywhere the old chain had it.
    for tbl in (*_CORE_RLS_TABLES, *_TENANT_ISOLATION_TABLES):
        op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY;")

    # 9a. workspaces policies (mirrors original 0001).
    op.execute(
        """
        CREATE POLICY workspaces_select_policy ON public.workspaces
        FOR SELECT
        USING (
            CASE
                WHEN public.current_app_workspace_id() IS NOT NULL THEN
                    id = public.current_app_workspace_id()
                WHEN public.current_app_user_id() IS NOT NULL THEN (
                    created_by_user_id = public.current_app_user_id()
                    OR EXISTS (
                        SELECT 1
                        FROM public.workspace_memberships wm
                        WHERE wm.workspace_id = workspaces.id
                          AND wm.user_id = public.current_app_user_id()
                          AND wm.status <> 'removed'
                    )
                )
                ELSE false
            END
        );
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_insert_policy ON public.workspaces
        FOR INSERT
        WITH CHECK (
            public.current_app_user_id() IS NOT NULL
            AND created_by_user_id = public.current_app_user_id()
            AND (
                public.current_app_workspace_id() IS NULL
                OR id = public.current_app_workspace_id()
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_update_policy ON public.workspaces
        FOR UPDATE
        USING (
            public.current_app_workspace_id() IS NOT NULL
            AND id = public.current_app_workspace_id()
        )
        WITH CHECK (
            public.current_app_workspace_id() IS NOT NULL
            AND id = public.current_app_workspace_id()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_delete_policy ON public.workspaces
        FOR DELETE
        USING (
            public.current_app_workspace_id() IS NOT NULL
            AND id = public.current_app_workspace_id()
        );
        """
    )

    # 9b. workspace_memberships policies (mirrors original 0001).
    op.execute(
        """
        CREATE POLICY workspace_memberships_select_policy ON public.workspace_memberships
        FOR SELECT
        USING (
            CASE
                WHEN public.current_app_workspace_id() IS NOT NULL THEN
                    workspace_id = public.current_app_workspace_id()
                WHEN public.current_app_user_id() IS NOT NULL THEN
                    user_id = public.current_app_user_id()
                ELSE false
            END
        );
        """
    )
    op.execute(
        """
        CREATE POLICY workspace_memberships_insert_policy ON public.workspace_memberships
        FOR INSERT
        WITH CHECK (
            public.current_app_workspace_id() IS NOT NULL
            AND workspace_id = public.current_app_workspace_id()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY workspace_memberships_update_policy ON public.workspace_memberships
        FOR UPDATE
        USING (
            public.current_app_workspace_id() IS NOT NULL
            AND workspace_id = public.current_app_workspace_id()
        )
        WITH CHECK (
            public.current_app_workspace_id() IS NOT NULL
            AND workspace_id = public.current_app_workspace_id()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY workspace_memberships_delete_policy ON public.workspace_memberships
        FOR DELETE
        USING (
            public.current_app_workspace_id() IS NOT NULL
            AND workspace_id = public.current_app_workspace_id()
        );
        """
    )

    # 9c. Standard tenant tables (mirrors original 0001).
    for tbl in ("clients", "client_memberships", "brand_profiles", "brand_assets"):
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_policy ON public.{tbl}
            FOR ALL
            USING (
                public.current_app_workspace_id() IS NOT NULL
                AND workspace_id = public.current_app_workspace_id()
            )
            WITH CHECK (
                public.current_app_workspace_id() IS NOT NULL
                AND workspace_id = public.current_app_workspace_id()
            );
            """
        )

    # 9d. audit_logs append-only policies (mirrors original 0001).
    op.execute(
        """
        CREATE POLICY audit_logs_select_policy ON public.audit_logs
        FOR SELECT
        USING (
            (
                public.current_app_workspace_id() IS NOT NULL
                AND workspace_id = public.current_app_workspace_id()
            )
            OR (
                public.current_app_workspace_id() IS NULL
                AND public.current_app_user_id() IS NOT NULL
                AND workspace_id IS NULL
                AND actor_user_id = public.current_app_user_id()
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY audit_logs_insert_policy ON public.audit_logs
        FOR INSERT
        WITH CHECK (
            (
                workspace_id IS NOT NULL
                AND workspace_id = public.current_app_workspace_id()
                AND (
                    actor_user_id IS NULL
                    OR public.current_app_user_id() IS NULL
                    OR actor_user_id = public.current_app_user_id()
                )
            )
            OR (
                public.current_app_workspace_id() IS NULL
                AND workspace_id IS NULL
                AND (
                    actor_user_id IS NULL
                    OR (
                        public.current_app_user_id() IS NOT NULL
                        AND actor_user_id = public.current_app_user_id()
                    )
                )
            )
        );
        """
    )

    # 9e. Uniform tenant isolation (mirrors original 0005-0011).
    for tbl in _TENANT_ISOLATION_TABLES:
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON public.{tbl}
            FOR ALL TO metuse_app
            USING (workspace_id = public.current_app_workspace_id())
            WITH CHECK (workspace_id = public.current_app_workspace_id());
            """
        )

    # 10. Least-privilege grants (mirrors original 0001 + phase files).
    op.execute("GRANT USAGE ON SCHEMA public TO metuse_app;")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        "public.users, public.user_identities, public.workspaces, "
        "public.workspace_memberships, public.clients, public.client_memberships, "
        "public.brand_profiles, public.brand_assets TO metuse_app;"
    )
    op.execute("GRANT SELECT ON TABLE public.roles TO metuse_app;")
    op.execute("GRANT SELECT, INSERT ON TABLE public.audit_logs TO metuse_app;")
    op.execute(
        "REVOKE UPDATE, DELETE, TRUNCATE ON TABLE public.audit_logs FROM metuse_app, PUBLIC;"
    )
    for tbl in _TENANT_ISOLATION_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON public.{tbl} TO metuse_app;")

    # 11. Global webhook router helper (mirrors original 0012).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.lookup_meta_asset_workspaces(
            p_external_asset_ids text[]
        )
        RETURNS TABLE (workspace_id uuid)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT DISTINCT mca.workspace_id
            FROM public.meta_connected_assets AS mca
            WHERE mca.external_asset_id = ANY(p_external_asset_ids)
              AND mca.status = 'active';
        $$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.lookup_meta_asset_workspaces(text[]) FROM PUBLIC;")
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.lookup_meta_asset_workspaces(text[]) TO metuse_app;"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.lookup_meta_asset_workspaces(text[]);")
    op.drop_index("ix_meta_connected_assets_external_id", table_name="meta_connected_assets")
    op.execute("DROP INDEX IF EXISTS public.uq_ad_drafts_ws_idempotency;")

    for tbl in reversed(_TENANT_ISOLATION_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON public.{tbl};")
    op.execute("DROP POLICY IF EXISTS audit_logs_insert_policy ON public.audit_logs;")
    op.execute("DROP POLICY IF EXISTS audit_logs_select_policy ON public.audit_logs;")
    for tbl in ("brand_assets", "brand_profiles", "client_memberships", "clients"):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_policy ON public.{tbl};")
    for op_name in ("delete", "update", "insert", "select"):
        op.execute(
            f"DROP POLICY IF EXISTS workspace_memberships_{op_name}_policy "
            "ON public.workspace_memberships;"
        )
        op.execute(f"DROP POLICY IF EXISTS workspaces_{op_name}_policy ON public.workspaces;")

    for tbl in (*_CORE_RLS_TABLES, *_TENANT_ISOLATION_TABLES):
        op.execute(f"ALTER TABLE IF EXISTS public.{tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE IF EXISTS public.{tbl} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_no_truncate ON public.audit_logs;")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_no_update_delete ON public.audit_logs;")
    op.execute(
        "DROP TRIGGER IF EXISTS trg_workspace_memberships_member_limit "
        "ON public.workspace_memberships;"
    )
    op.execute("DROP TRIGGER IF EXISTS trg_secret_vault_updated_at ON public.secret_vault;")
    for tbl in _UPDATED_AT_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_updated_at ON public.{tbl};")
    for tbl in _SET_UPDATED_AT_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_set_updated_at ON public.{tbl};")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'metuse_app') THEN
                REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM metuse_app;
                REVOKE USAGE ON SCHEMA public FROM metuse_app;
            END IF;
        END
        $$;
        """
    )

    Base.metadata.drop_all(bind=op.get_bind())

    for fn_signature in (
        *reversed(_FUNCTIONS),
        "public.lookup_meta_asset_workspaces(text[])",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {fn_signature};")
