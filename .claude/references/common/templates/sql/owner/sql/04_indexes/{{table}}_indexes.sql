--liquibase formatted sql

-- Indexes of {{table}}. PK/UNIQUE constraints already create their own index: don't repeat them here.
-- Every index names the query it serves (entities.md "Indexes" table).

--changeset {{service-name}}:{{table}}-indexes-001
--comment: {{TICKET}}: indexes for {{table}} ({{UC-xx}})
CREATE INDEX ix_{{table}}_tenant_status ON ${schema}.{{table}} (tenant_id, status);   -- list by status (UC-xx)
CREATE INDEX ix_{{table}}_{{parent}}_id ON ${schema}.{{table}} ({{parent}}_id);       -- FK column (C-SQL-08)
--rollback DROP INDEX ${schema}.ix_{{table}}_{{parent}}_id;
--rollback DROP INDEX ${schema}.ix_{{table}}_tenant_status;

-- A new index on an already-populated table is built CONCURRENTLY, in its own changeset (C-SQL-10):
-- --changeset {{service-name}}:{{table}}-indexes-002 runInTransaction:false
-- --comment: {{TICKET}}: index eta
-- CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_{{table}}_eta ON ${schema}.{{table}} (eta);
-- --rollback DROP INDEX CONCURRENTLY IF EXISTS ${schema}.ix_{{table}}_eta;
