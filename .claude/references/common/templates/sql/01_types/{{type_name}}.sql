--liquibase formatted sql

-- {{type_name}}: {{one line — what the values mean}}. Used by: {{table}}.{{column}}.

--changeset {{service-name}}:{{type_name}}-001-create
--comment: {{TICKET}}: create {{type_name}}
CREATE TYPE ${schema}.{{type_name}} AS ENUM ('{{VALUE_1}}', '{{VALUE_2}}');
ALTER TYPE ${schema}.{{type_name}} OWNER TO ${owner_role};
GRANT USAGE ON TYPE ${schema}.{{type_name}} TO ${app_role}, ${read_only_role}, ${support_role};
--rollback DROP TYPE ${schema}.{{type_name}};

-- Modifications are appended below as new changesets; never edit one that has been released (C-SQL-05).
-- --changeset {{service-name}}:{{type_name}}-002-add-{{value}}
-- --comment: {{TICKET}}: add {{VALUE_3}}
-- ALTER TYPE ${schema}.{{type_name}} ADD VALUE IF NOT EXISTS '{{VALUE_3}}';
-- --rollback SELECT 1;  -- enum values cannot be removed; contract in a later release (C-SQL-09)
