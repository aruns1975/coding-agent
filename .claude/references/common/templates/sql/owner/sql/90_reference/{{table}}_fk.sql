--liquibase formatted sql

-- Foreign keys of {{table}} (R-xx in documentation/design/entity_relationship.md).

--changeset {{service-name}}:{{table}}-fk-001
--comment: {{TICKET}}: {{table}} → {{parent}} (R-xx)
ALTER TABLE ${schema}.{{table}}
    ADD CONSTRAINT fk_{{table}}_{{parent}} FOREIGN KEY ({{parent}}_id)
    REFERENCES ${schema}.{{parent}} (id) ON DELETE RESTRICT;
--rollback ALTER TABLE ${schema}.{{table}} DROP CONSTRAINT fk_{{table}}_{{parent}};

-- On a large, already-populated table add the FK NOT VALID, then validate in a second changeset (C-SQL-10):
-- ALTER TABLE ... ADD CONSTRAINT fk_... FOREIGN KEY (...) REFERENCES ... NOT VALID;
-- ALTER TABLE ... VALIDATE CONSTRAINT fk_...;
