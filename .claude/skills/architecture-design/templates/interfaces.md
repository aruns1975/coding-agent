# {{Service name}} — Interfaces

Every boundary the application crosses. Inbound = others call us; outbound = we call others.

## Overview

| ID | Interface | Direction | Protocol | Counterparty | Auth | Used by |
|---|---|---|---|---|---|---|
| IF-01 | {{Feature}} REST API | inbound | HTTPS/JSON | {{web portal, order-service}} | JWT (user/service) | UC-01, UC-02 |
| IF-02 | Database | outbound | JDBC/SQL | PostgreSQL | user/password (external secret) | UC-01 |
| IF-03 | {{Downstream}} API | outbound | HTTPS/JSON | {{system}} | client-credentials JWT | UC-02 |
| IF-04 | {{topic}} | outbound | Kafka | {{consumers}} | SASL/mTLS | UC-01 |
| IF-05 | Identity provider | outbound | HTTPS (JWKS) | {{IdP}} | — | all |

---

## IF-01 {{Feature}} REST API (inbound)

| | |
|---|---|
| Base path | `/api/v1/{{resources}}` |
| Auth | Bearer JWT; roles/scopes per operation (J-AUTH-05) |
| Context headers | `X-Request-Id`, `X-Source-System` (required), `X-Tenant-Id`, `X-Requested-By` (J-HDR) |
| Errors | RFC 9457 `ProblemDetail` with `code`, `retryable`, `requestId` (J-ERR-03) |
| Versioning | path (`/v1`); breaking change → `/v2` |

| Operation | Method + path | Request | Response | Errors | Idempotent | Serves |
|---|---|---|---|---|---|---|
| {{Create}} | `POST /api/v1/{{resources}}` | `{{Request}}` | 201 `{{Response}}` | 400, 403, 409, 422 | via `Idempotency-Key` | SC-01.1 |

```json
// {{Request}} example
{ "{{field}}": "{{value}}" }
```

## IF-03 {{Downstream}} API (outbound)

| | |
|---|---|
| Owner | {{team / system}} |
| Base URL | per env: `APP_{{DOWNSTREAM}}_BASE_URL` |
| Auth | {{client credentials, scope …}} |
| Timeouts | connect {{2s}}, read {{5s}} (J-HTTP-03) |
| Retry | {{retryable step, policy row "HTTP call on a request path"}} (J-RETRY-06) |
| Retryable failures | 404 (must-exist), 408, 429, 500/502/503/504, I/O (J-ERR-08) |
| Non-retryable | other 4xx → `DOWNSTREAM_REJECTED` |
| Idempotency | {{GET / Idempotency-Key header = …}} |
| Volume / SLA | {{calls per request, expected latency, rate limits}} |

| Operation | Method + path | Request | Response | Used by |
|---|---|---|---|---|
| {{…}} | `GET /…/{id}` | — | `{{Dto}}` | SC-02.1 |

## IF-04 {{topic}} (messages)

| | |
|---|---|
| Direction | produce / consume |
| Key | {{entityId}} (ordering per entity; dedupe key for consumers) |
| Headers | the four context headers (J-HDR-10) |
| Schema | {{record / JSON schema, version}} |
| Delivery | {{at-least-once; outbox if guaranteed (J-EVT-10)}} |

## Change log

| Date | Change | Caused by |
|---|---|---|
| {{YYYY-MM-DD}} | Initial | {{UC-…}} |
