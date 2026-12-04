-- Role database untuk pipeline. Jalankan sebagai superuser postgres.
-- Aman dijalankan berulang (idempoten). Password diatur terpisah dengan \password.
\set ON_ERROR_STOP on

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'stocks_owner') THEN
        CREATE ROLE stocks_owner LOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'stocks_app') THEN
        CREATE ROLE stocks_app LOGIN;
    END IF;
END
$$;

-- Database: hanya dua role ini yang boleh terhubung.
ALTER DATABASE stocks OWNER TO stocks_owner;
REVOKE ALL ON DATABASE stocks FROM PUBLIC;
GRANT CONNECT ON DATABASE stocks TO stocks_owner, stocks_app;

-- Schema milik owner; app hanya boleh memakai, tidak boleh membuat objek.
CREATE SCHEMA IF NOT EXISTS market AUTHORIZATION stocks_owner;
GRANT USAGE ON SCHEMA market TO stocks_app;

-- Tabel dan sequence yang nanti dibuat owner otomatis bisa dibaca-tulis app.
ALTER DEFAULT PRIVILEGES FOR ROLE stocks_owner IN SCHEMA market
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO stocks_app;
ALTER DEFAULT PRIVILEGES FOR ROLE stocks_owner IN SCHEMA market
    GRANT USAGE, SELECT ON SEQUENCES TO stocks_app;

ALTER ROLE stocks_owner SET search_path = market;
ALTER ROLE stocks_app SET search_path = market;
