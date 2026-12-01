-- Read-only role used by the app, the pipeline and the evaluation harness.
-- Run as the admin user AFTER loading data (src/load_data.py --create-ro-role does this for you).
-- Replace __RO_PASSWORD__ with a strong password.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'text2sql_ro') THEN
    CREATE ROLE text2sql_ro LOGIN PASSWORD '__RO_PASSWORD__';
  ELSE
    ALTER ROLE text2sql_ro PASSWORD '__RO_PASSWORD__';
  END IF;
END $$;

GRANT USAGE ON SCHEMA public TO text2sql_ro;
REVOKE CREATE ON SCHEMA public FROM text2sql_ro;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM text2sql_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO text2sql_ro;

-- Hard limits enforced by the server itself, whatever the client sends:
ALTER ROLE text2sql_ro SET default_transaction_read_only = on;
ALTER ROLE text2sql_ro SET statement_timeout = '15s';
ALTER ROLE text2sql_ro SET idle_in_transaction_session_timeout = '20s';
ALTER ROLE text2sql_ro CONNECTION LIMIT 10;
