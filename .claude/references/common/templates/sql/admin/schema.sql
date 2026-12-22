--liquibase formatted sql

--changeset {{service-name}}:schema-001-create
--comment: {{TICKET}}: create the service schema, owned by owner_role
CREATE SCHEMA IF NOT EXISTS ${schema} AUTHORIZATION ${owner_role};
REVOKE ALL ON SCHEMA ${schema} FROM PUBLIC;
GRANT USAGE ON SCHEMA ${schema} TO ${app_role}, ${read_only_role}, ${support_role};
--rollback DROP SCHEMA ${schema};
