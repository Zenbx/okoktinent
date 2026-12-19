-- ==============================================================================
-- OkokTinent — PostgreSQL 16 (Instance unique, 5 schémas isolés + rôle IA RO)
-- ==============================================================================

REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- Rôles SQL exclusifs par microservice
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'svc_auth') THEN
        CREATE ROLE svc_auth LOGIN PASSWORD 'CHANGE_ME_AUTH_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'svc_boutique') THEN
        CREATE ROLE svc_boutique LOGIN PASSWORD 'CHANGE_ME_BOUTIQUE_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'svc_paiement') THEN
        CREATE ROLE svc_paiement LOGIN PASSWORD 'CHANGE_ME_PAIEMENT_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'svc_livraison') THEN
        CREATE ROLE svc_livraison LOGIN PASSWORD 'CHANGE_ME_LIVRAISON_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'svc_notification') THEN
        CREATE ROLE svc_notification LOGIN PASSWORD 'CHANGE_ME_NOTIF_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ia_readonly') THEN
        CREATE ROLE ia_readonly LOGIN PASSWORD 'CHANGE_ME_IA_RO_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE CONNECTION LIMIT 5;
        ALTER ROLE ia_readonly SET statement_timeout = '5s';
    END IF;
END
$$;

-- Création des 5 schémas strictement cloisonnés
CREATE SCHEMA IF NOT EXISTS schema_auth AUTHORIZATION svc_auth;
CREATE SCHEMA IF NOT EXISTS schema_boutique AUTHORIZATION svc_boutique;
CREATE SCHEMA IF NOT EXISTS schema_paiement AUTHORIZATION svc_paiement;
CREATE SCHEMA IF NOT EXISTS schema_livraison AUTHORIZATION svc_livraison;
CREATE SCHEMA IF NOT EXISTS schema_notification AUTHORIZATION svc_notification;

-- Schéma dédié aux vues en lecture seule sans PII pour le Module IA (v4.0)
CREATE SCHEMA IF NOT EXISTS schema_ia_ro;

REVOKE ALL ON SCHEMA schema_auth FROM PUBLIC;
REVOKE ALL ON SCHEMA schema_boutique FROM PUBLIC;
REVOKE ALL ON SCHEMA schema_paiement FROM PUBLIC;
REVOKE ALL ON SCHEMA schema_livraison FROM PUBLIC;
REVOKE ALL ON SCHEMA schema_notification FROM PUBLIC;
REVOKE ALL ON SCHEMA schema_ia_ro FROM PUBLIC;

GRANT USAGE ON SCHEMA schema_ia_ro TO ia_readonly;

-- Extension UUID si nécessaire
CREATE EXTENSION IF NOT EXISTS pgcrypto;
