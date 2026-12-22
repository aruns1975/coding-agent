---
id: java25/language-features
title: Java 25 Language Features
code: LANG
load_when: writing or reviewing any Java code
related: [java25/code-style, java25/concurrency]
---

# Java 25 Language Features

Use the modern language. Data is modelled as records, closed hierarchies as sealed types, and
branching on type is done with pattern-matching `switch` rather than `instanceof` chains or visitors.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-LANG-01 | MUST | Model immutable data carriers (DTOs, events, value objects, commands) as `record`. |
| J-LANG-02 | MUST | Validate/normalise record state in a **compact constructor**, not in callers. |
| J-LANG-03 | MUST | Model closed alternatives (results, states, event families) as `sealed interface` + records. |
| J-LANG-04 | MUST | Branch over sealed types with an exhaustive `switch` expression and **no `default`** — let the compiler flag new cases. |
| J-LANG-05 | SHOULD | Use record deconstruction patterns and `when` guards instead of getters + nested `if`. |
| J-LANG-06 | SHOULD | Use `_` (unnamed variable) for unused lambda params, catch params and pattern components. |
| J-LANG-07 | SHOULD | Use flexible constructor bodies (JEP 513) to validate arguments **before** `super(...)`/`this(...)`. |
| J-LANG-08 | SHOULD | Use `var` for locals when the type is obvious from the right-hand side; not for fields or when it hides intent. |
| J-LANG-09 | SHOULD | Use text blocks for multi-line SQL, JSON fixtures and templates. |
| J-LANG-10 | SHOULD | Use `SequencedCollection` methods (`getFirst()`, `getLast()`, `reversed()`) over index arithmetic. |
| J-LANG-11 | MUST NOT | Use preview features (primitive patterns, structured concurrency, etc.) in production code without an approved exception. |
| J-LANG-12 | MUST NOT | Use `instanceof` + cast chains where a pattern `switch` applies. |

## Examples

### J-LANG-01/02 — Record with compact constructor

```java
// ❌ Mutable POJO, validation scattered in callers
public class Money { private BigDecimal amount; private String currency; /* getters/setters */ }
```

```java
// ✅
public record Money(BigDecimal amount, Currency currency) {
    public Money {
        Objects.requireNonNull(amount, "amount");
        Objects.requireNonNull(currency, "currency");
        if (amount.signum() < 0) throw new IllegalArgumentException("amount must be >= 0");
        amount = amount.setScale(currency.getDefaultFractionDigits(), RoundingMode.HALF_EVEN);
    }
    public Money plus(Money other) {
        if (!currency.equals(other.currency)) throw new IllegalArgumentException("currency mismatch");
        return new Money(amount.add(other.amount), currency);
    }
}
```

### J-LANG-03/04/05 — Sealed result + exhaustive switch

```java
public sealed interface PaymentResult
        permits PaymentResult.Approved, PaymentResult.Declined, PaymentResult.Pending {
    record Approved(String authCode) implements PaymentResult {}
    record Declined(String reason, boolean retryable) implements PaymentResult {}
    record Pending(Duration retryAfter) implements PaymentResult {}
}

String describe(PaymentResult result) {
    return switch (result) {                                   // ✅ no default: exhaustive
        case PaymentResult.Approved(var code)                  -> "approved " + code;
        case PaymentResult.Declined(var reason, var retry) when retry -> "soft decline: " + reason;
        case PaymentResult.Declined(var reason, _)             -> "hard decline: " + reason;
        case PaymentResult.Pending(var after)                  -> "retry in " + after.toSeconds() + "s";
    };
}
```

```java
// ❌ default hides a newly added permitted type until runtime
return switch (result) { case Approved a -> "ok"; default -> "other"; };
```

### J-LANG-06 — Unnamed variables

```java
try { return Integer.parseInt(raw); }
catch (NumberFormatException _) { return fallback; }          // ✅

orders.forEach((_, order) -> publish(order));                   // ✅ Map.forEach, key unused
```

### J-LANG-07 — Flexible constructor bodies

```java
public final class TenantScopedId extends EntityId {
    public TenantScopedId(String tenant, long id) {
        if (tenant == null || tenant.isBlank()) throw new IllegalArgumentException("tenant"); // ✅ before super
        super(tenant + ":" + id);
    }
}
```

### J-LANG-09 — Text block

```java
private static final String FIND_ACTIVE = """
        SELECT id, name
        FROM shipment
        WHERE status = 'ACTIVE'
          AND tenant_id = :tenantId
        """;
```

## Template — sealed domain outcome

```java
package {{base.package}}.{{feature}};

public sealed interface {{Operation}}Result
        permits {{Operation}}Result.Success, {{Operation}}Result.Rejected, {{Operation}}Result.NotFound {

    record Success({{Payload}} value) implements {{Operation}}Result {}

    record Rejected(String code, String message) implements {{Operation}}Result {}

    record NotFound(String id) implements {{Operation}}Result {}
}
```

## Review checklist

- [ ] J-LANG-01 No new mutable DTO/event classes; records used.
- [ ] J-LANG-02 Invariants live in compact constructors.
- [ ] J-LANG-04 No `default` branch in switches over sealed types.
- [ ] J-LANG-11 Build does not pass `--enable-preview` (or exception is documented).
- [ ] J-LANG-12 No `instanceof`/cast ladders.
