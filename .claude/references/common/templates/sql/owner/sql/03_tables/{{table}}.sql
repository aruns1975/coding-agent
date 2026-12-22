--liquibase formatted sql

-- {{table}}: {{entity E-xx from documentation/design/entities.md}}.
-- Holds every constraint of the table EXCEPT foreign keys (those are in 90_reference/{{table}}_fk.sql).

--changeset {{service-name}}:{{table}}-001-create
--comment: {{TICKET}}: create {{table}} ({{UC-xx}})
CREATE TABLE ${schema}.{{table}} (
    id           UUID                      NOT NULL,
    tenant_id    VARCHAR(64)               NOT NULL,
    reference    VARCHAR(64)               NOT NULL,
    status       ${schema}.{{type_name}}   NOT NULL,
    {{parent}}_id UUID,
    version      BIGINT                    NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ               NOT NULL,
    updated_at   TIMESTAMPTZ               NOT NULL,
    CONSTRAINT pk_{{table}} PRIMARY KEY (id),
    CONSTRAINT uk_{{table}}_tenant_reference UNIQUE (tenant_id, reference),
    CONSTRAINT ck_{{table}}_reference_not_blank CHECK (length(btrim(reference)) > 0)
);
COMMENT ON TABLE ${schema}.{{table}} IS '{{one-line purpose}}';
ALTER TABLE ${schema}.{{table}} OWNER TO ${owner_role};
GRANT SELECT, INSERT, UPDATE, DELETE ON ${schema}.{{table}} TO ${app_role};
GRANT SELECT ON ${schema}.{{table}} TO ${read_only_role}, ${support_role};
--rollback DROP TABLE ${schema}.{{table}};

-- Modifications are appended below as new changesets (C-SQL-05), e.g.:
-- --changeset {{service-name}}:{{table}}-002-add-eta
-- --comment: {{TICKET}}: add eta ({{UC-xx}})
-- ALTER TABLE ${schema}.{{table}} ADD COLUMN eta TIMESTAMPTZ;
-- --rollback ALTER TABLE ${schema}.{{table}} DROP COLUMN eta;
