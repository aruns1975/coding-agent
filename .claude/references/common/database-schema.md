---
id: common/database-schema
title: Database Schema — Liquibase SQL in packaging/sql
code: SQL
load_when: creating or changing tables, columns, types, sequences, indexes, constraints, foreign keys or database roles; implementing a use case that persists data
related: [java25/persistence-jpa, python/persistence, common/helm-deployment]
---

# Database Schema — Liquibase SQL in packaging/sql

The schema of every service (Java or Python) is defined as **Liquibase formatted SQL** in
`packaging/sql/`, created and maintained together with the code that uses it. One file per database
object. Modifications are appended to that object's file as new changesets, so each file tells the
full history of one object. PostgreSQL is the target.

```
packaging/sql/
├── properties.yaml                       ← ${schema}, ${owner_role}, ${app_role}, ${read_only_role}, ${support_role}
├── changelog-test.yaml                   ← admin + owner, for integration tests
├── run-liquibase.sh                      ← admin | owner, local and CI
├── admin/                                ← privileged connection, once per environment
│   ├── changelog.yaml                    ← 000 → 001 → 002
│   └── sql/
│       ├── 000_roles/<role>.sql          ← owner_role, app_role, read_only_role, support_role
│       ├── 001_schema/schema.sql         ← schema owned by owner_role, USAGE for the other three
│       └── 002_membership/role_membership.sql ← migration user → owner_role, app user → app_role
└── owner/                                ← migration user (member of owner_role), every release
    ├── changelog.yaml                    ← 01 → 02 → 03 → 04 → 90
    └── sql/
        ├── 01_types/<type>.sql           ← one file per type (enum, domain, composite)
        ├── 02_sequences/<sequence>.sql   ← one file per sequence
        ├── 03_tables/<table>.sql         ← one file per table, with every constraint except foreign keys
        ├── 04_indexes/<table>_indexes.sql← one file per table, with all its indexes
        └── 90_reference/<table>_fk.sql   ← one file per table, with all its foreign keys
```

Templates (copy, then fill `{{…}}`): `.claude/references/common/templates/sql/`. They were verified
against PostgreSQL with Liquibase 4.33: `update-testing-rollback`, idempotent re-runs, and the role
privileges listed below.

## Roles and privileges

| Role | Login? | Gets | Who is a member |
|---|---|---|---|
| `owner_role` | no | owns every object (`OWNER TO`) | the migration user only |
| `app_role` | no | tables: `SELECT, INSERT, UPDATE, DELETE` · sequences: `USAGE, SELECT` · types: `USAGE` | the application's login user |
| `read_only_role` | no | tables, sequences: `SELECT` · types: `USAGE` | reporting / analytics users |
| `support_role` | no | tables, sequences: `SELECT` · types: `USAGE` | production-support users |

Login users and their passwords are created per environment by the platform team and stored in the
secret store. They are never created in these files.

## Rules

| ID | Level | Rule |
|---|---|---|
| C-SQL-01 | MUST | All DDL lives in `packaging/sql/` as Liquibase **formatted SQL** (`--liquibase formatted sql`). No Flyway, no Alembic, no `ddl-auto`/`create_all`, and no DDL in application code. |
| C-SQL-02 | MUST | Use the folder layout above: `admin/` and `owner/`, each with its own `changelog.yaml` and a `sql/` folder. Admin order is 000_roles → 001_schema → 002_membership; owner order is 01_types → 02_sequences → 03_tables → 04_indexes → 90_reference. |
| C-SQL-03 | MUST | Qualify every object with `${schema}.` and grant only to `${…_role}` parameters from `properties.yaml`. Never hard-code a schema or role name. |
| C-SQL-04 | MUST | One file per object: one per type, one per sequence, one per table, one indexes file per table, one FK file per table. File name = object name (snake_case). Never rename or move a file once released. Liquibase tracks changesets by file path. |
| C-SQL-05 | MUST | The first changeset creates the object. Every later change is a **new changeset appended** to the same file. Never edit, reorder or delete a released changeset. |
| C-SQL-06 | MUST | Changeset ID: `<object>-<nnn>-<desc>` (`shipment-002-add-eta`); author: the service name; a `--comment:` with the ticket ID and the use case. Every changeset has a `--rollback`. Irreversible ones use `--rollback SELECT 1;` with a comment. |
| C-SQL-07 | MUST | Every create changeset sets `OWNER TO ${owner_role}` and grants: tables `SELECT, INSERT, UPDATE, DELETE` → `app_role`; sequences `USAGE, SELECT` → `app_role`; types `USAGE` → `app_role`; `SELECT` (types: `USAGE`) → `read_only_role` and `support_role`. |
| C-SQL-08 | MUST | Table files hold PK, UNIQUE, CHECK and NOT NULL. FKs only in `90_reference`. Every FK column, and every column in a hot `WHERE`/`ORDER BY`, gets an index in `04_indexes`, named after the query it serves. Don't duplicate indexes that PK/UNIQUE already create. |
| C-SQL-09 | MUST | Destructive changes (drop or rename a column, table or enum value, tighten NOT NULL) use expand → contract over **two releases**: release N adds the new form and stops using the old; release N+1 removes the old. This is also what keeps the folder order valid. |
| C-SQL-10 | MUST | On tables that already hold data, new indexes use `CREATE INDEX CONCURRENTLY` in their own changeset with `runInTransaction:false`. New FKs are added `NOT VALID`, then `VALIDATE CONSTRAINT` in a second changeset. |
| C-SQL-11 | MUST | Names: `pk_<table>`, `uk_<table>_<cols>`, `ck_<table>_<rule>`, `fk_<table>_<parent>`, `ix_<table>_<cols>`. Types: `UUID` ids, `TIMESTAMPTZ` times, `NUMERIC(p,s)` money, `VARCHAR(n)` with a limit, `BIGINT` version, a `tenant_id` column on tenant-owned tables. If several services share one PostgreSQL cluster, override the four role names with a service prefix in `properties.yaml`. |
| C-SQL-12 | MUST | `admin/changelog.yaml` runs with a privileged user, once per environment and when a file in `admin/` changes. `owner/changelog.yaml` runs as the migration user (a member of `owner_role`) **before** the new application version starts. The application user never runs migrations. |
| C-SQL-13 | MUST | The ORM only validates: Hibernate `ddl-auto: validate`, and SQLAlchemy models that match the SQL. A model change without a SQL change, or the other way round, fails CI. |
| C-SQL-14 | MUST | Integration tests build the database from `changelog-test.yaml` (Testcontainers), with `migration_user` and `app_user` set to the container user. Tests never create the schema any other way. |
| C-SQL-15 | MUST | CI runs `update-testing-rollback` against a throwaway PostgreSQL on every change to `packaging/sql/`. |

## Example — modifying a table (C-SQL-05/09)

```sql
-- owner/sql/03_tables/shipment.sql (existing file: changeset 001 is released, so append)
--changeset shipment-service:shipment-002-add-eta
--comment: ABC-1234: add eta for UC-04 track shipment
ALTER TABLE ${schema}.shipment ADD COLUMN eta TIMESTAMPTZ;
--rollback ALTER TABLE ${schema}.shipment DROP COLUMN eta;
```

```sql
-- owner/sql/04_indexes/shipment_indexes.sql (table already has data → CONCURRENTLY, own changeset)
--changeset shipment-service:shipment-indexes-002 runInTransaction:false
--comment: ABC-1234: find shipments by eta (UC-04)
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_shipment_eta ON ${schema}.shipment (eta);
--rollback DROP INDEX CONCURRENTLY IF EXISTS ${schema}.ix_shipment_eta;
```

```sql
-- ❌ editing the released create changeset: the checksum changes and every environment's update fails
CREATE TABLE ${schema}.shipment ( …, eta TIMESTAMPTZ, … );
```

## Running

| Where | How |
|---|---|
| Local / CI | `DB_URL=… DB_USERNAME=… DB_PASSWORD=… packaging/sql/run-liquibase.sh owner` (`admin` adds `MIGRATION_USER`, `APP_USER`) |
| Dry run | `packaging/sql/run-liquibase.sh owner update-sql` |
| Deployment | a Liquibase job runs `owner/changelog.yaml` before the rollout, with the migration user's credentials from the secret store (`helm-deployment.md`) |
| Java tests | `spring-boot-starter-liquibase` (test scope) + `spring.liquibase.change-log=file:packaging/sql/changelog-test.yaml` |
| Python tests | the `liquibase/liquibase` container runs `changelog-test.yaml` against the Testcontainers database (`python/testing.md`) |

## Review checklist

- [ ] C-SQL-02/04 Every new object has its own file in the right folder. No renamed files.
- [ ] C-SQL-05/06 Released changesets untouched. New changesets have an ID, ticket comment and rollback.
- [ ] C-SQL-07 Owner and all grants for app, read-only and support roles are present.
- [ ] C-SQL-08 FKs only in `90_reference`. Every FK column and hot filter is indexed.
- [ ] C-SQL-09/10 Destructive changes are expand/contract. Indexes/FKs on populated tables are online.
- [ ] C-SQL-13 Entity/model changes and SQL changes are in the same commit.
