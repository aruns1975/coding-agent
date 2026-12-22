--liquibase formatted sql

-- read_only_role: reporting and analytics: SELECT only.

--changeset {{service-name}}:read_only_role-001-create
--preconditions onFail:MARK_RAN
--precondition-sql-check expectedResult:0 SELECT COUNT(*) FROM pg_roles WHERE rolname = '${read_only_role}'
--comment: {{TICKET}}: create ${read_only_role}
CREATE ROLE ${read_only_role} NOLOGIN;
--rollback DROP ROLE ${read_only_role};
