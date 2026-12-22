--liquibase formatted sql

-- support_role: production support: SELECT only.

--changeset {{service-name}}:support_role-001-create
--preconditions onFail:MARK_RAN
--precondition-sql-check expectedResult:0 SELECT COUNT(*) FROM pg_roles WHERE rolname = '${support_role}'
--comment: {{TICKET}}: create ${support_role}
CREATE ROLE ${support_role} NOLOGIN;
--rollback DROP ROLE ${support_role};
