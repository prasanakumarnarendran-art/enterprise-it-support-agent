-- The official PostgreSQL image runs this only when initializing a new volume.
\set ON_ERROR_STOP on
BEGIN;
\i /docker-entrypoint-initdb.d/schema.txt
CREATE ROLE it_support_app LOGIN;
DO $$
DECLARE secret text := trim(pg_read_file('/run/secrets/app_password'));
BEGIN
    IF length(secret) < 32 THEN RAISE EXCEPTION 'Invalid application password'; END IF;
    EXECUTE format('ALTER ROLE it_support_app PASSWORD %L', secret);
END $$;
REVOKE CONNECT ON DATABASE enterprise_it_support FROM PUBLIC;
GRANT CONNECT ON DATABASE enterprise_it_support TO it_support_app;
GRANT USAGE ON SCHEMA public TO it_support_app;
GRANT SELECT, INSERT, UPDATE ON users, chats, messages, tickets TO it_support_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO it_support_app;
COMMIT;
