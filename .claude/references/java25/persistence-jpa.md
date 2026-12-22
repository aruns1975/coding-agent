---
id: java25/persistence-jpa
title: Persistence — JPA, Transactions, Migrations
code: JPA
load_when: adding entities, repositories, queries, transactions, or Flyway migrations
related: [java25/code-style, java25/testing]
---

# Persistence — JPA, Transactions, Migrations

PostgreSQL via Spring Data JPA (Hibernate). The schema is owned by Flyway, and Hibernate only
validates it. Transactions start at the service layer. Entities never leave the service.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-JPA-01 | MUST | The schema is managed only by Flyway (`db/migration/V{n}__{snake_desc}.sql`). `ddl-auto: validate`. |
| J-JPA-02 | MUST NOT | Edit a migration that has been merged. Add a new version. |
| J-JPA-03 | MUST | `spring.jpa.open-in-view: false`. |
| J-JPA-04 | MUST | Put `@Transactional` on service methods (`readOnly = true` for reads), never on controllers or repositories. Retryable DB steps use `TransactionTemplate` inside the step instead (J-RETRY-03/04). |
| J-JPA-05 | MUST | Entities use `@Getter`/`@Setter` (no `@Data`), a protected no-arg constructor, and `equals`/`hashCode` based on the ID only, safe for proxies. |
| J-JPA-06 | MUST | Store enums with `@Enumerated(EnumType.STRING)`. |
| J-JPA-07 | MUST | Add `@Version` optimistic locking on aggregates that are updated concurrently. |
| J-JPA-08 | MUST | Default every association to `FetchType.LAZY`. Load graphs explicitly with `@EntityGraph` or `JOIN FETCH` to avoid N+1. |
| J-JPA-09 | MUST | Paginate unbounded queries. Use projections (records/interfaces) for read-only list views. |
| J-JPA-10 | MUST NOT | Concatenate strings into JPQL/SQL. Use parameters. |
| J-JPA-11 | SHOULD | Use `UUID` (v7 if available) or DB identity IDs. Expose an opaque ID externally. |
| J-JPA-12 | MUST | Index every foreign key and every column used in a `WHERE`/`ORDER BY` of a hot query. Indexes go in the same migration. |
| J-JPA-13 | MUST | Store timestamps as `timestamptz` and map them to `Instant`. Set `created_at`/`updated_at` via auditing. |

## Template — entity

```java
package {{base.package}}.{{feature}}.domain;

@Entity
@Table(name = "{{table}}")
@Getter
@Setter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
@EntityListeners(AuditingEntityListener.class)
public class {{Entity}} {

    @Id
    private UUID id;

    @Column(nullable = false, length = 64)
    private String reference;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 32)
    private {{Entity}}Status status;

    @Version
    private long version;

    @CreatedDate
    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    @LastModifiedDate
    @Column(nullable = false)
    private Instant updatedAt;

    public static {{Entity}} create(String reference) {
        var e = new {{Entity}}();
        e.id = UUID.randomUUID();
        e.reference = reference;
        e.status = {{Entity}}Status.NEW;
        return e;
    }

    @Override
    public final boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof {{Entity}} other)) return false;
        return id != null && id.equals(other.getId());
    }

    @Override
    public final int hashCode() { return getClass().hashCode(); }
}
```

Enable auditing once with `@EnableJpaAuditing` on a `@Configuration` class.

## Template — repository

```java
public interface {{Entity}}Repository extends JpaRepository<{{Entity}}, UUID> {

    Optional<{{Entity}}> findByReference(String reference);

    @EntityGraph(attributePaths = "stops")
    Optional<{{Entity}}> findWithStopsById(UUID id);

    @Query("select new {{base.package}}.{{feature}}.persistence.{{Entity}}Summary(e.id, e.reference, e.status) "
         + "from {{Entity}} e where e.status = :status")
    Page<{{Entity}}Summary> findSummaries(@Param("status") {{Entity}}Status status, Pageable pageable);
}
```

## Template — migration `V1__create_{{table}}.sql`

```sql
CREATE TABLE {{table}} (
    id          UUID        PRIMARY KEY,
    reference   VARCHAR(64) NOT NULL,
    status      VARCHAR(32) NOT NULL,
    version     BIGINT      NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL,
    CONSTRAINT uk_{{table}}_reference UNIQUE (reference)
);

CREATE INDEX ix_{{table}}_status ON {{table}} (status);
```

## Examples

### J-JPA-08 — N+1

```java
// ❌ one query for shipments + one per shipment for stops
repo.findAll().forEach(s -> s.getStops().size());
```

```java
// ✅
@EntityGraph(attributePaths = "stops")
List<Shipment> findByStatus(ShipmentStatus status);
```

## Review checklist

- [ ] J-JPA-01/02 Schema change is a new Flyway file. Old files untouched.
- [ ] J-JPA-04 Transactions are on service methods only.
- [ ] J-JPA-05 No `@Data`. `equals`/`hashCode` are ID-based.
- [ ] J-JPA-08 Associations are LAZY. Hot paths use an entity graph or fetch join.
- [ ] J-JPA-12 New query columns and FKs are indexed.
