--liquibase formatted sql

-- Login users are created per environment by the platform team (credentials live in the secret store).
-- This file only grants them their group role and default search_path.

--changeset {{service-name}}:role-membership-001 runOnChange:true
--comment: {{TICKET}}: migration user owns objects, app user gets runtime rights
GRANT ${owner_role} TO ${migration_user};
GRANT ${app_role} TO ${app_user};
ALTER ROLE ${app_user} SET search_path = ${schema};
--rollback REVOKE ${owner_role} FROM ${migration_user};
--rollback REVOKE ${app_role} FROM ${app_user};
