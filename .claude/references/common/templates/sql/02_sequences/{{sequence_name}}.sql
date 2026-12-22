--liquibase formatted sql

-- {{sequence_name}}: {{what it numbers}}. Used by: {{table}}.{{column}}.

--changeset {{service-name}}:{{sequence_name}}-001-create
--comment: {{TICKET}}: create {{sequence_name}}
CREATE SEQUENCE ${schema}.{{sequence_name}} AS BIGINT START WITH 1 INCREMENT BY 50 CACHE 50;   -- = JPA allocationSize
ALTER SEQUENCE ${schema}.{{sequence_name}} OWNER TO ${owner_role};
GRANT USAGE, SELECT ON SEQUENCE ${schema}.{{sequence_name}} TO ${app_role};
GRANT SELECT ON SEQUENCE ${schema}.{{sequence_name}} TO ${read_only_role}, ${support_role};
--rollback DROP SEQUENCE ${schema}.{{sequence_name}};
