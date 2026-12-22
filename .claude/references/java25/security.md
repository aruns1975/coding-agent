---
id: java25/security
title: Security Basics
code: SEC
load_when: handling auth, user input, secrets, file/URL input, or adding dependencies
related: [java25/authentication, java25/configuration, java25/rest-api, java25/observability]
---

# Security Basics

Baseline secure-coding rules for every service. Auth is stateless (JWT bearer tokens validated
as an OAuth2 resource server). The filter chain, `Caller` principal and method security are in
`authentication.md`. Secrets come only from the environment or a secret manager.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-SEC-01 | MUST | Secrets come from env vars or a secret manager. Never commit them, never default them (J-CFG-03). |
| J-SEC-02 | MUST | Authenticate endpoints with Spring Security as an OAuth2 resource server (JWT), per `authentication.md`. Deny by default and open only what's needed. |
| J-SEC-03 | MUST | Authorise at the service/method level (`@PreAuthorize`) for domain rules such as tenant ownership. URL rules alone are not enough. |
| J-SEC-04 | MUST | Enforce tenant isolation: every query on tenant data filters by the tenant from the **verified** token/context (`requireTenantId()`, J-HDR-05/08). |
| J-SEC-05 | MUST | Validate all input (J-API-04). Allow-list enums and formats. Cap sizes of strings, lists and uploads. |
| J-SEC-06 | MUST NOT | Build SQL/JPQL, shell commands, file paths or URLs by concatenating user input. |
| J-SEC-07 | MUST | Protect outbound URLs that are user-influenced against SSRF: allow-list hosts and block private/link-local ranges. |
| J-SEC-08 | MUST NOT | Log or return secrets, tokens, passwords or PII (J-OBS-05). Error details stay generic (J-ERR-06). |
| J-SEC-09 | MUST | Keep the actuator on the management port, not exposed publicly. Expose only `health,info,prometheus`. |
| J-SEC-10 | MUST | Disable CSRF only for stateless token-authenticated APIs. Session-based apps keep it enabled. |
| J-SEC-11 | MUST | Run dependency vulnerability scanning in CI (e.g. OWASP dependency-check or the org's scanner) and fix critical/high findings before release. |
| J-SEC-12 | SHOULD | Use `SecureRandom`/`UUID.randomUUID()` for tokens and IDs, and `MessageDigest.isEqual` for constant-time comparisons. |

## Examples

### J-SEC-04 — Tenant isolation

```java
// ❌ trusts the path param
return repo.findById(id);
```

```java
// ✅ tenant from verified context
var tenant = RequestContextHolder.requireTenantId();      // J-HDR-08
return repo.findByIdAndTenantId(id, tenant)
        .orElseThrow(() -> ApplicationException.notFound("shipment", id.toString()));
```

### J-SEC-06 — Path traversal

```java
// ❌
Path file = baseDir.resolve(request.fileName());
```

```java
// ✅
Path file = baseDir.resolve(request.fileName()).normalize();
if (!file.startsWith(baseDir)) throw ApplicationException.of(ErrorType.VALIDATION_FAILED, "Invalid file name");
```

## Review checklist

- [ ] J-SEC-01 No secrets in code, YAML defaults or tests.
- [ ] J-SEC-02/03 New endpoints are authenticated and authorised.
- [ ] J-SEC-04 Tenant-scoped queries filter by the verified tenant.
- [ ] J-SEC-06 No concatenated queries, paths or commands.
- [ ] J-SEC-08 Logs and errors are free of secrets and PII.
