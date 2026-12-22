---
id: java25/authentication
title: Authentication & Security Context
code: AUTH
load_when: scaffolding a service, securing endpoints, authorising service methods, reading who the caller is
related: [java25/security, java25/request-context-headers, java25/context-propagation, java25/task-executor]
---

# Authentication & Security Context

Bearer JWTs are verified by Spring Security's own filter (`BearerTokenAuthenticationFilter`). Our
`CallerAuthenticationConverter` turns every verified token into a `CallerAuthentication`, whose
principal is a typed `Caller` record. Spring then stores it in the `SecurityContext`. We don't write
a token-parsing filter: signature, expiry, issuer and audience checks, plus the `WWW-Authenticate`
responses, are security-critical code that Spring already gets right.

```
request ─▶ RequestIdFilter                       X-Request-Id → MDC
        ─▶ Spring Security filter chain
             BearerTokenAuthenticationFilter
               ├─ JwtDecoder        signature (JWKS) · exp/nbf · issuer · audience
               └─ CallerAuthenticationConverter   Jwt → CallerAuthentication(Caller, authorities)
             → SecurityContextHolder now holds CallerAuthentication   (set by Spring)
             AuthorizationFilter   URL rules (authenticated / permitAll)
        ─▶ RequestContextFilter                  headers checked against Caller → RequestContext
        ─▶ controller ─▶ service                 @PreAuthorize on roles/scopes
worker threads: SecurityContextInterceptor (TaskInterceptor, @Order 20) carries the SecurityContext
```

## Rules

| ID | Level | Rule |
|---|---|---|
| J-AUTH-01 | MUST | Authenticate with Spring Security's OAuth2 resource server. MUST NOT hand-write a filter that parses tokens or calls `SecurityContextHolder.setContext`. The converter is the only place where token data becomes the security context. |
| J-AUTH-02 | MUST | Validate signature, expiry, issuer **and audience** (`issuer-uri` + `audiences`). |
| J-AUTH-03 | MUST | Convert every JWT into `CallerAuthentication` with a `Caller` principal (type, subject, client ID, tenant, roles). Claim names come from `JwtClaimsProperties`, never literals. |
| J-AUTH-04 | MUST | Scopes become `SCOPE_<scope>` and roles become `ROLE_<role>`. A caller is `SERVICE` when it has `SCOPE_<service-scope>`, otherwise `USER`. |
| J-AUTH-05 | MUST | Authorise business rules with `@PreAuthorize` on service methods (`@EnableMethodSecurity`). URL rules only decide authenticated vs public. |
| J-AUTH-06 | MUST NOT | Read `SecurityContextHolder`, `Authentication` or `Jwt` in feature code. Use `RequestContextHolder` for tenant/requested-by, and `@PreAuthorize` for permissions. Only the `security` and `context` packages touch them. |
| J-AUTH-07 | MUST | 401/403 responses are `ProblemDetail`. Set the chain's entry point and access-denied handler to the `handlerExceptionResolver`, and have `GlobalExceptionHandler` map `AccessDeniedException` → 403. |
| J-AUTH-08 | MUST | Carry the `SecurityContext` to worker threads only through `SecurityContextInterceptor`. Never use `DelegatingSecurityContext*` at call sites or `MODE_INHERITABLETHREADLOCAL`. |
| J-AUTH-09 | MUST NOT | Log tokens or raw claims. Only `requestedBy`/`tenantId` reach the logs, through the MDC. |
| J-AUTH-10 | MUST | Test the converter (user token, service token, missing claims) and each `@PreAuthorize` rule (allowed and denied). |

## Template — `security/` package

```java
public record Caller(Type type, String subject, String clientId, @Nullable String tenantId, Set<String> roles) {
    public enum Type { USER, SERVICE }
    public boolean isService() { return type == Type.SERVICE; }
}

public final class CallerAuthentication extends AbstractAuthenticationToken {
    private final Caller caller;
    private final Jwt token;
    public CallerAuthentication(Caller caller, Jwt token, Collection<? extends GrantedAuthority> authorities) {
        super(authorities);
        this.caller = caller;
        this.token = token;
        setAuthenticated(true);                        // only ever built from a verified token
    }
    @Override public Caller getPrincipal() { return caller; }
    @Override public Jwt getCredentials() { return token; }
    @Override public String getName() { return caller.subject(); }
}

@Validated
@ConfigurationProperties(prefix = "app.security.jwt")
public record JwtClaimsProperties(@NotBlank String tenantClaim, @NotBlank String rolesClaim,
                                  @NotBlank String clientIdClaim, @NotBlank String serviceScope) {}
```

```java
@Component
@RequiredArgsConstructor
class CallerAuthenticationConverter implements Converter<Jwt, AbstractAuthenticationToken> {
    private final JwtClaimsProperties claims;
    private final JwtGrantedAuthoritiesConverter scopes = new JwtGrantedAuthoritiesConverter();   // scope/scp → SCOPE_x

    @Override
    public AbstractAuthenticationToken convert(Jwt jwt) {
        List<String> roles = Objects.requireNonNullElse(jwt.getClaimAsStringList(claims.rolesClaim()), List.of());
        var authorities = new ArrayList<GrantedAuthority>(scopes.convert(jwt));
        roles.forEach(role -> authorities.add(new SimpleGrantedAuthority("ROLE_" + role)));
        boolean service = authorities.stream().anyMatch(a -> ("SCOPE_" + claims.serviceScope()).equals(a.getAuthority()));
        var caller = new Caller(service ? Caller.Type.SERVICE : Caller.Type.USER, jwt.getSubject(),
                Objects.requireNonNullElse(jwt.getClaimAsString(claims.clientIdClaim()), jwt.getSubject()),
                jwt.getClaimAsString(claims.tenantClaim()), Set.copyOf(roles));
        return new CallerAuthentication(caller, jwt, authorities);
    }
}
```

```java
@Configuration(proxyBeanMethods = false)
@EnableMethodSecurity
class SecurityConfig {
    @Bean
    SecurityFilterChain api(HttpSecurity http, CallerAuthenticationConverter callers,
                            @Qualifier("handlerExceptionResolver") HandlerExceptionResolver errors) throws Exception {
        http.csrf(AbstractHttpConfigurer::disable)                                    // J-SEC-10: stateless API
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .authorizeHttpRequests(auth -> auth
                    .requestMatchers("/v3/api-docs/**", "/swagger-ui/**").permitAll()
                    .anyRequest().authenticated())                                    // deny by default
            .oauth2ResourceServer(o -> o
                    .jwt(jwt -> jwt.jwtAuthenticationConverter(callers))              // J-AUTH-03
                    .authenticationEntryPoint((req, res, ex) -> errors.resolveException(req, res, null,
                            ApplicationException.of(ErrorType.UNAUTHORIZED, "Authentication required", ex)))
                    .accessDeniedHandler((req, res, ex) -> errors.resolveException(req, res, null,
                            ApplicationException.of(ErrorType.FORBIDDEN, "Access denied", ex))));
        return http.build();
    }
}
```

```java
/** J-AUTH-08: carries the submitter's SecurityContext to the worker thread. No-op when unauthenticated. */
@Component
@Order(20)
class SecurityContextInterceptor implements TaskInterceptor {
    @Override
    public Runnable intercept(Runnable task) {
        SecurityContext context = SecurityContextHolder.getContext();          // submitting thread
        if (context.getAuthentication() == null) return task;
        return new DelegatingSecurityContextRunnable(task, context);           // set on worker, restored after
    }
}
```

```yaml
spring:
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: ${JWT_ISSUER_URI}
          audiences: ${JWT_AUDIENCE}
app:
  security:
    jwt:
      tenant-claim: ${JWT_TENANT_CLAIM:tenant_id}
      roles-claim: ${JWT_ROLES_CLAIM:roles}
      client-id-claim: ${JWT_CLIENT_ID_CLAIM:azp}
      service-scope: ${JWT_SERVICE_SCOPE:internal-service}
```

## Example — authorise in the service (J-AUTH-05/06)

```java
// ❌ feature code digs into the security context
var jwt = (Jwt) SecurityContextHolder.getContext().getAuthentication().getCredentials();
if (!jwt.getClaimAsStringList("roles").contains("PAYMENTS_ADMIN")) throw new AccessDeniedException("no");

// ✅ declarative; identity data comes from RequestContext
@PreAuthorize("hasRole('PAYMENTS_ADMIN')")
public TransferReceipt transferFund(...) { var tenantId = RequestContextHolder.requireTenantId(); … }

@PreAuthorize("hasAuthority('SCOPE_internal-service')")                       // service-to-service only
public void reconcile(...) { … }
```

## Template — converter test (J-AUTH-10)

```java
class CallerAuthenticationConverterTest {
    private final CallerAuthenticationConverter converter =
            new CallerAuthenticationConverter(new JwtClaimsProperties("tenant_id", "roles", "azp", "internal-service"));

    @Test
    void userToken() {
        Jwt jwt = Jwt.withTokenValue("t").header("alg", "none").subject("u-1").claim("tenant_id", "acme")
                .claim("roles", List.of("PAYMENTS_ADMIN")).claim("scope", "payments.read").build();
        var auth = (CallerAuthentication) converter.convert(jwt);
        assertThat(auth.getPrincipal()).isEqualTo(new Caller(Caller.Type.USER, "u-1", "u-1", "acme", Set.of("PAYMENTS_ADMIN")));
        assertThat(auth.getAuthorities()).extracting(GrantedAuthority::getAuthority)
                .containsExactlyInAnyOrder("SCOPE_payments.read", "ROLE_PAYMENTS_ADMIN");
    }

    @Test void serviceToken() { /* scope "internal-service" + azp "order-service" → SERVICE, clientId "order-service" */ }
}
```

Controller tests authenticate with `.with(authentication(new CallerAuthentication(caller, jwt, authorities)))`,
so they exercise the same principal type as production.

## Review checklist

- [ ] J-AUTH-01 No custom token-parsing filter. No `SecurityContextHolder.setContext` outside Spring.
- [ ] J-AUTH-02 `issuer-uri` and `audiences` are set.
- [ ] J-AUTH-05/06 Permissions use `@PreAuthorize`. Feature code doesn't touch `SecurityContextHolder`/`Jwt`.
- [ ] J-AUTH-07 401/403 come back as `ProblemDetail` with `requestId`.
- [ ] J-AUTH-08 `SecurityContextInterceptor` is registered.
- [ ] J-AUTH-10 Converter and `@PreAuthorize` tests exist.
