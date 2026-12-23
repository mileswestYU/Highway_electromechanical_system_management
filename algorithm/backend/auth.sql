BEGIN;
SET LOCAL ROLE traffic_owner;
CREATE TABLE IF NOT EXISTS "UserInfo" (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE,
    real_name text NOT NULL,
    password_hash text NOT NULL,
    department text NOT NULL DEFAULT '',
    email text NOT NULL DEFAULT '',
    role text NOT NULL DEFAULT 'viewer' CHECK (role IN ('admin','maintainer','viewer')),
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_login timestamptz
);
CREATE TABLE IF NOT EXISTS "UserSession" (
    id uuid PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES "UserInfo"(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '8 hours'
);
CREATE INDEX IF NOT EXISTS idx_session_user ON "UserSession"(user_id);
GRANT SELECT, INSERT, UPDATE(last_login) ON "UserInfo" TO traffic_app;
GRANT SELECT, INSERT, DELETE ON "UserSession" TO traffic_app;
GRANT USAGE ON SEQUENCE "UserInfo_id_seq" TO traffic_app;
COMMIT;
