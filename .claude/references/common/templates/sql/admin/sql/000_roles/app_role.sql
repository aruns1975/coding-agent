--liquibase formatted sql

-- app_role: the application's runtime rights: SELECT, INSERT, UPDATE, DELETE.

--changeset {{service-name}}:app_role-001-create
--preconditions onFail:MARK_RAN
--precondition-sql-check expectedResult:0 SELECT COUNT(*) FROM pg_roles WHERE rolname = '${app_role}'
--comment: {{TICKET}}: create ${app_role}
CREATE ROLE ${app_role} NOLOGIN;
--rollback DROP ROLE ${app_role};
