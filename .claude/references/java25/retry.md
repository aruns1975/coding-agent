---
id: java25/retry
title: Retry — Step-level @Retryable with Backoff
code: RETRY
load_when: calling a database, HTTP service, Kafka, queue or cache that can fail transiently; adding @Retryable
related: [java25/error-handling, java25/operation-events, java25/persistence-jpa, java25/http-clients]
---

# Retry — Step-level @Retryable with Backoff

Retry the **step** that failed, never the business operation around it. A step is one call to an
external system (HTTP, Kafka, queue, cache) or one database transaction. Retries use Spring Framework
7 `@Retryable` with exponential backoff and jitter, giving the failing system more time to recover
on each attempt. Whether a failure is worth retrying is decided by `Failures.isRetryable`
(`error-handling.md`), never by the retry code.

```
transferFund(...)                         ← business method: NOT retried, @PublishOutcome("FundTransfer")
 ├─ validate                              ← no I/O, never retried
 ├─ ledger.post(instruction)              ← step: @Retryable, one DB transaction (debit+credit, 4 writes)
 └─ notifier.transferPosted(receipt)      ← step: @Retryable, one Kafka send
```

## Rules

| ID | Level | Rule |
|---|---|---|
| J-RETRY-01 | MUST | Use Spring Framework 7 `@Retryable` (`org.springframework.resilience.annotation`), enabled once by `@EnableResilientMethods`. No hand-written loops, Spring Retry (`org.springframework.retry`) or Resilience4j retry. |
| J-RETRY-02 | MUST | Put `@Retryable` only on **step** methods: one external call, or one database transaction. Never on a business/use-case method, a controller or a listener. |
| J-RETRY-03 | MUST | For the database, the step is the **transaction**, not a statement. After a failure the database rolls back the whole transaction, so re-running only the failed statement cannot work. The step opens its own transaction with `TransactionTemplate` inside the `@Retryable` method. |
| J-RETRY-04 | MUST NOT | Put `@Retryable` and `@Transactional` on the same method, or call a retryable DB step inside an outer transaction. The retry would reuse the failed transaction. The template guards against this. |
| J-RETRY-05 | MUST | Every `@Retryable` uses `predicate = RetryableFailure.class`, so the decision comes from J-ERR-08. Don't use `includes`/`excludes` lists. |
| J-RETRY-06 | MUST | Always use backoff: `delay`, `multiplier = 2`, `maxDelay` and `jitter`. Take the values from the policy table as literals. Don't use the `*String` placeholder attributes (J-CFG-05). |
| J-RETRY-07 | MUST | The worst-case total (attempts × timeout + all delays) must fit within the caller's deadline. Synchronous request paths stay small. |
| J-RETRY-08 | MUST | Retried steps are idempotent. Either they are naturally idempotent (read, PUT, upsert), or they carry an idempotency key that is created **once, outside the step**, and passed in. Examples: a `transferId` with a unique constraint, an `Idempotency-Key` header, a Kafka idempotent producer. |
| J-RETRY-09 | MUST NOT | Nest retries: a retryable step must not call another retryable step, because attempts multiply. |
| J-RETRY-10 | MUST | Put steps in a different bean from their caller. Self-invocation bypasses the proxy, so no retry happens. |
| J-RETRY-11 | MUST | Also annotate each step with `@PublishOutcome`, so every failed attempt emits `<Prefix>AttemptFailed` and the end emits `Succeeded`/`Failed` (`operation-events.md`). |
| J-RETRY-12 | MUST | Test each step for three cases: a retryable failure is retried and then succeeds; a non-retryable failure is not retried; retries stop after `maxRetries`. |

### Policy table (J-RETRY-06)

Total attempts = 1 + `maxRetries`. Delays grow ×2 up to `maxDelay`, each ± `jitter`.

| Step kind | `maxRetries` | `delay` ms | `maxDelay` ms | `jitter` ms |
|---|---|---|---|---|
| DB transaction | 3 | 100 | 1000 | 50 |
| HTTP call on a request path | 2 | 200 | 1000 | 100 |
| Kafka / queue / cache | 4 | 200 | 3000 | 100 |
| Background job / consumer step | 5 | 500 | 10000 | 250 |

## Template — `common/retry/ResilienceConfig.java` and `RetryableFailure.java`

```java
@Configuration(proxyBeanMethods = false)
@EnableResilientMethods
class ResilienceConfig {}
```

```java
/** J-RETRY-05: delegates every retry decision to the error-handling classification. */
public final class RetryableFailure implements MethodRetryPredicate {
    @Override
    public boolean shouldRetry(Method method, Throwable failure) {
        return Failures.isRetryable(failure);
    }
}
```

## Template — database step (one transaction, J-RETRY-03/04/08)

```java
@Component
@RequiredArgsConstructor
class AccountLedger {
    private final TransactionTemplate transactions;
    private final AccountRepository accounts;
    private final LedgerEntryRepository entries;

    @PublishOutcome("LedgerPosting")
    @Retryable(predicate = RetryableFailure.class, maxRetries = 3, delay = 100, multiplier = 2, maxDelay = 1000, jitter = 50)
    public TransferReceipt post(@EventKey("transfer") TransferInstruction transfer) {
        Assert.state(!TransactionSynchronizationManager.isActualTransactionActive(),
                "J-RETRY-04: retryable DB step must not join an outer transaction");
        return transactions.execute(_ -> {
            if (entries.existsByTransferId(transfer.transferId())) {        // J-RETRY-08: an earlier attempt committed
                return TransferReceipt.of(transfer);
            }
            Account source = accounts.findForUpdate(transfer.sourceAccount())
                    .orElseThrow(() -> ApplicationException.notFound("Account", transfer.sourceAccount()));
            Account destination = accounts.findForUpdate(transfer.destinationAccount())
                    .orElseThrow(() -> ApplicationException.notFound("Account", transfer.destinationAccount()));

            source.debit(transfer.amount());                                // BUSINESS_RULE_VIOLATED → not retried
            entries.save(LedgerEntry.debit(transfer, source));
            destination.credit(transfer.amount());
            entries.save(LedgerEntry.credit(transfer, destination));
            return TransferReceipt.of(transfer);
        });
    }
}
```

If the connection drops or a deadlock occurs during any of the four writes, the transaction rolls
back and the whole posting is retried with a fresh transaction. A business rule failure such as
insufficient funds is not retryable, so it fails immediately.

## Template — external step (HTTP; Kafka, queue and cache steps look the same)

```java
@Component
@RequiredArgsConstructor
class TransferNotifier {
    private final NotificationClient notifications;          // @HttpExchange client (http-clients.md)

    @PublishOutcome("TransferNotification")
    @Retryable(predicate = RetryableFailure.class, maxRetries = 2, delay = 200, multiplier = 2, maxDelay = 1000, jitter = 100)
    public void transferPosted(@EventKey(value = "transferId", log = true) UUID transferId, TransferReceipt receipt) {
        // Idempotency-Key header = transferId (J-RETRY-08). HTTP failures are classified by Failures
        // directly; Kafka/Redis steps translate to ApplicationException first (J-ERR-11).
        notifications.transferPosted(transferId.toString(), TransferPostedRequest.from(receipt));
    }
}
```

## Example — the business method stays retry-free (J-RETRY-02)

```java
@Service
@RequiredArgsConstructor
public class FundTransferService {
    private final AccountLedger ledger;
    private final TransferNotifier notifier;

    @PublishOutcome("FundTransfer")
    public TransferReceipt transferFund(@EventKey("sourceAccount") String sourceAccount,
                                        @EventKey("destinationAccount") String destinationAccount,
                                        @EventKey("amount") BigDecimal amount,
                                        LocalDate transferDate, String description) {
        var transfer = TransferInstruction.create(UUID.randomUUID(),    // J-RETRY-08: key created once, outside steps
                sourceAccount, destinationAccount, amount, transferDate, description);  // validates, no I/O
        TransferReceipt receipt = ledger.post(transfer);                // retried on its own
        notifier.transferPosted(transfer.transferId(), receipt);        // retried on its own; never re-posts
        return receipt;
    }
}
```

```java
// ❌ retries the whole business operation: re-validates and re-posts the ledger when only Kafka failed
@Retryable(maxRetries = 3)
public TransferReceipt transferFund(...) { … }

// ❌ one retry per statement: the transaction is already rolled back, or debit commits without credit
@Retryable public void debit(...) { … }      @Retryable public void credit(...) { … }
```

## Template — step test (J-RETRY-12)

```java
@SpringJUnitConfig({ResilienceConfig.class, TransferNotifier.class})
class TransferNotifierRetryTest {
    @MockitoBean NotificationClient notifications;
    @Autowired TransferNotifier notifier;

    @Test
    void retriesRetryableFailureThenSucceeds() {
        willThrow(new ResourceAccessException("connection reset")).willDoNothing()
                .given(notifications).transferPosted(any(), any());
        notifier.transferPosted(TRANSFER_ID, RECEIPT);
        then(notifications).should(times(2)).transferPosted(any(), any());
    }

    @Test
    void doesNotRetryNonRetryableFailure() {
        willThrow(HttpClientErrorException.create(HttpStatus.BAD_REQUEST, "bad", HttpHeaders.EMPTY, null, null))
                .given(notifications).transferPosted(any(), any());
        assertThatThrownBy(() -> notifier.transferPosted(TRANSFER_ID, RECEIPT)).isInstanceOf(HttpClientErrorException.class);
        then(notifications).should(times(1)).transferPosted(any(), any());
    }

    @Test
    void givesUpAfterMaxRetries() {
        willThrow(new ResourceAccessException("connection reset")).given(notifications).transferPosted(any(), any());
        assertThatThrownBy(() -> notifier.transferPosted(TRANSFER_ID, RECEIPT)).isInstanceOf(ResourceAccessException.class);
        then(notifications).should(times(1 + 2)).transferPosted(any(), any());      // 1 + maxRetries
    }
}
```

## Review checklist

- [ ] J-RETRY-02 `@Retryable` appears only on step methods, never on service use-case methods.
- [ ] J-RETRY-03/04 DB steps use `TransactionTemplate` inside the step. No `@Transactional` on the same method.
- [ ] J-RETRY-05 Every `@Retryable` has `predicate = RetryableFailure.class`.
- [ ] J-RETRY-06/07 Backoff values come from the policy table and fit the caller's deadline.
- [ ] J-RETRY-08 Non-idempotent steps take an idempotency key created outside the step.
- [ ] J-RETRY-09/10 No nested retries. Steps are in a separate bean.
- [ ] J-RETRY-11 Each step also has `@PublishOutcome`.
- [ ] J-RETRY-12 The three retry tests exist.
