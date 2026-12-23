\getenv check_password POSTGRES_CHECK_PASSWORD

BEGIN;
CREATE ROLE postgres_check NOLOGIN;
CREATE ROLE postgres_check_login LOGIN NOINHERIT PASSWORD :'check_password';
GRANT postgres_check TO postgres_check_login;

CREATE SCHEMA postgres_check;
CREATE VIEW postgres_check.health AS SELECT 1 AS ok;
GRANT USAGE ON SCHEMA postgres_check TO postgres_check;
GRANT SELECT ON postgres_check.health TO postgres_check;
COMMIT;
