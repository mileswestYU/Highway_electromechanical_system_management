BEGIN;
SET LOCAL ROLE traffic_owner;
CREATE TABLE IF NOT EXISTS "OperationLog" (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id bigint NOT NULL,
    actor text NOT NULL,
    action text NOT NULL,
    target text NOT NULL,
    description text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS idx_log_action ON "OperationLog"(action, id DESC);
GRANT INSERT, SELECT ON "OperationLog" TO traffic_app;
GRANT USAGE ON SEQUENCE "OperationLog_id_seq" TO traffic_app;
GRANT UPDATE(real_name, department, email, password_hash, role, is_active)
    ON "UserInfo" TO traffic_app;

-- A transaction updating either business table invalidates the same snapshot.
CREATE TABLE IF NOT EXISTS "SyncRevision" (
    singleton boolean PRIMARY KEY CHECK (singleton),
    revision bigint NOT NULL DEFAULT 1
);
INSERT INTO "SyncRevision"(singleton) VALUES (true) ON CONFLICT DO NOTHING;
GRANT SELECT ON "SyncRevision" TO traffic_app;
CREATE OR REPLACE FUNCTION public.advance_revision() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
    UPDATE public."SyncRevision" SET revision=revision+1;
    RETURN NULL;
END;
$$;
CREATE OR REPLACE TRIGGER equipment_sync AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE
    ON "EquipmentInfo" FOR EACH STATEMENT EXECUTE FUNCTION public.advance_revision();
CREATE OR REPLACE TRIGGER maintenance_sync AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE
    ON "MaintainInfo" FOR EACH STATEMENT EXECUTE FUNCTION public.advance_revision();
COMMIT;