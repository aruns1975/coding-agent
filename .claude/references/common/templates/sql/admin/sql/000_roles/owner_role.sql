--liquibase formatted sql

-- owner_role: owns every object in the schema; only the migration user is a member.

--changeset {{service-name}}:owner_role-001-create
--preconditions onFail:MARK_RAN
--precondition-sql-check expectedResult:0 SELECT COUNT(*) FROM pg_roles WHERE rolname = '${owner_role}'
--comment: {{TICKET}}: create ${owner_role}
CREATE ROLE ${owner_role} NOLOGIN;
--rollback DROP ROLE ${owner_role};
