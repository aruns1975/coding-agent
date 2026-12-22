---
id: java25/configuration
title: Configuration
code: CFG
load_when: adding/changing application.yaml, environment variables, or @ConfigurationProperties
related: [java25/security, java25/http-clients]
---

# Configuration

Twelve-factor: one `application.yaml`, every environment-specific value comes from an environment
variable, and the app binds config into **typed, validated records**. Spring's `@Value` is banned
everywhere. Every property is read through a `@ConfigurationProperties` record, with no exceptions.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-CFG-01 | MUST | Single `application.yaml`. No `application-{profile}.yaml` for environment values. Test overrides live in `src/test/resources`. |
| J-CFG-02 | MUST | In `application.yaml`, every value that can differ between environments is exactly `${ENV_VAR}`, with **no inline default**. Constants (`shutdown: graceful`, `open-in-view: false`) stay literal. Local values come from `.env`/`.env_secret` (C-LOCAL-02/03), deployed values from Helm. |
| J-CFG-03 | MUST | A missing variable fails startup, which is why there are no defaults. Secrets (passwords, tokens, keys) come from `.env_secret` locally and `externalSecrets` when deployed, never from a committed file. |
| J-CFG-04 | MUST | Bind app-specific config with `@ConfigurationProperties` on a **record**, annotated `@Validated`, discovered via `@ConfigurationPropertiesScan`. |
| J-CFG-05 | MUST NOT | Use Spring's `@Value` (`org.springframework.beans.factory.annotation.Value`) **anywhere**: fields, constructor/method parameters, `@Bean` methods, `@Configuration` classes, or tests. This covers both `${…}` placeholders and `#{…}` SpEL. No exceptions, including prototypes. |
| J-CFG-10 | MUST NOT | Read properties via `Environment#getProperty` / `PropertyResolver` in application code. It is the same loophole as `@Value`. Inject the properties record instead. |
| J-CFG-11 | MUST | Enforce J-CFG-05 and J-CFG-10 with the `ConfigurationRulesTest` ArchUnit test below, so a violation fails `mvn verify`. |
| J-CFG-12 | MUST | Tests set properties via `@SpringBootTest(properties = …)`, `@TestPropertySource` or `@DynamicPropertySource`, and read them through the same properties record. |
| J-CFG-13 | MUST | `src/test/resources/config/application.yaml` defines a test value for **every** environment variable `application.yaml` uses (key = variable name, e.g. `DB_SCHEMA: test`). Spring resolves `${VAR}` from it, so tests never depend on `.env` or the shell. No real secrets in it. |
| J-CFG-06 | MUST | Use `Duration` / `DataSize` types for timeouts and sizes (`5s`, `10MB`), never raw `long` millis. |
| J-CFG-07 | SHOULD | Group properties under one app prefix (`app.*`). Use Spring's own keys for Spring features. |
| J-CFG-08 | SHOULD | Env var names are the relaxed-binding form of the key (`app.carrier.base-url` → `APP_CARRIER_BASE_URL`). |
| J-CFG-09 | MUST | Enable virtual threads: `spring.threads.virtual.enabled: true`. |

## Examples

### J-CFG-04/05/06/10 — Typed properties

```java
// ❌ every one of these is forbidden
@Value("${carrier.timeout:5000}") private long timeoutMs;                       // field
CarrierService(@Value("${carrier.base-url}") String baseUrl) { … }             // constructor param
@Bean RestClient client(@Value("${carrier.base-url}") String url) { … }       // @Bean param
var timeout = environment.getProperty("carrier.timeout", Long.class);           // Environment lookup
```

```java
// ✅
@Validated
@ConfigurationProperties(prefix = "app.carrier")
public record CarrierProperties(
        @NotNull URI baseUrl,
        @NotNull Duration timeout,
        @Min(0) @Max(10) int maxRetries) {}
```

```java
@SpringBootApplication
@ConfigurationPropertiesScan
public class ShipmentApplication { … }
```

```java
// ✅ consumers inject the record — in services, @Bean methods, and tests alike
@Service
@RequiredArgsConstructor
class CarrierService {
    private final CarrierProperties properties;   // properties.timeout(), properties.baseUrl()
}

@Bean
RestClient carrierRestClient(RestClient.Builder builder, CarrierProperties properties) {
    return builder.baseUrl(properties.baseUrl().toString()).build();
}
```

## Template — enforcement test `src/test/java/{{base/package/path}}/ConfigurationRulesTest.java`

Test dependency: `com.tngtech.archunit:archunit-junit5` (`<scope>test</scope>`, version in `<properties>`).

```java
package {{base.package}};

import static com.tngtech.archunit.core.domain.JavaCall.Predicates.target;
import static com.tngtech.archunit.core.domain.JavaClass.Predicates.assignableTo;
import static com.tngtech.archunit.core.domain.properties.HasName.Predicates.nameStartingWith;
import static com.tngtech.archunit.core.domain.properties.HasOwner.Predicates.With.owner;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;
import org.springframework.core.env.PropertyResolver;

@AnalyzeClasses(packages = "{{base.package}}", importOptions = ImportOption.DoNotIncludeTests.class)
class ConfigurationRulesTest {

    // J-CFG-05: covers fields, methods, constructor/method parameters (annotation dependencies)
    @ArchTest
    static final ArchRule noValueAnnotation = noClasses()
            .should().dependOnClassesThat()
            .haveFullyQualifiedName("org.springframework.beans.factory.annotation.Value")
            .because("J-CFG-05: bind properties with @ConfigurationProperties records, never @Value");

    // J-CFG-10
    @ArchTest
    static final ArchRule noEnvironmentLookups = noClasses()
            .should().callMethodWhere(target(owner(assignableTo(PropertyResolver.class)))
                    .and(target(nameStartingWith("getProperty"))))
            .orShould().callMethodWhere(target(owner(assignableTo(PropertyResolver.class)))
                    .and(target(nameStartingWith("getRequiredProperty"))))
            .because("J-CFG-10: inject the @ConfigurationProperties record instead of reading Environment");
}
```

Run a second copy of the `noValueAnnotation` rule with `ImportOption.OnlyIncludeTests` to cover the
test sources as well (J-CFG-05 applies to tests too).

## Template — application.yaml

```yaml
server:
  port: ${SERVER_PORT}
  shutdown: graceful

spring:
  application:
    name: {{service-name}}
  threads:
    virtual:
      enabled: true
  lifecycle:
    timeout-per-shutdown-phase: ${SHUTDOWN_TIMEOUT}
  datasource:                      # remove if no DB
    url: ${DB_URL}}}
    username: ${DB_USERNAME}}}
    password: ${DB_PASSWORD}       # J-CFG-03: no default
  jpa:
    open-in-view: false
    hibernate:
      ddl-auto: validate           # schema comes from packaging/sql (C-SQL-13)
    properties:
      hibernate.default_schema: ${DB_SCHEMA}}}

management:
  server:
    port: ${MANAGEMENT_PORT}
  endpoints:
    web:
      exposure:
        include: health,info,prometheus
  endpoint:
    health:
      probes:
        enabled: true
      show-details: when-authorized

app:
  {{feature}}:
    base-url: ${APP_{{FEATURE}}_BASE_URL}
    timeout: ${APP_{{FEATURE}}_TIMEOUT}
```

## Template — `src/test/resources/config/application.yaml`

```yaml
# Test values for every ${VAR} in application.yaml. Testcontainers (@ServiceConnection) overrides the datasource.
SERVER_PORT: 0
MANAGEMENT_PORT: 0
SHUTDOWN_TIMEOUT: 1s
DB_URL: jdbc:postgresql://localhost:5432/test
DB_USERNAME: test
DB_PASSWORD: test
DB_SCHEMA: {{schema}}
APP_{{FEATURE}}_BASE_URL: http://localhost:9999
APP_{{FEATURE}}_TIMEOUT: 1s
```

## Template — properties record

```java
package {{base.package}}.config;

@Validated
@ConfigurationProperties(prefix = "app.{{feature}}")
public record {{Feature}}Properties(
        @NotNull URI baseUrl,
        @NotNull Duration timeout) {}
```

## Review checklist

- [ ] J-CFG-02/03 Environment values are `${VAR}` with no inline default. Secrets aren't in committed files.
- [ ] J-CFG-13 Every `${VAR}` has a test value in `src/test/resources/config/application.yaml`, a local value in `.env`/`.env_secret`, and a Helm entry (C-LOCAL-04).
- [ ] J-CFG-01/04 No profile-specific YAML. New config is a validated record.
- [ ] J-CFG-05 `grep -rn "annotation.Value\|@Value(" src/` returns nothing, in main or test.
- [ ] J-CFG-10 No `environment.getProperty(...)` in application code.
- [ ] J-CFG-11 `ConfigurationRulesTest` exists and passes.
- [ ] J-CFG-06 Timeouts are `Duration`.
- [ ] J-CFG-09 Virtual threads enabled.
