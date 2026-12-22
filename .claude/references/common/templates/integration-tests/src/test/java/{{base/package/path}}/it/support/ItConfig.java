package {{base.package}}.it.support;

import java.time.Duration;
import java.util.Locale;
import java.util.Optional;

/**
 * Target environment, from IT_* environment variables (C-IT-08). Read lazily, so a dry run needs none.
 * Local values: integration-tests/.env.it and .env.it_secret; CI: the pipeline's secret store.
 */
public final class ItConfig {

    public String baseUrl() {
        return required("IT_BASE_URL");
    }

    public String sourceSystem() {
        return optional("IT_SOURCE_SYSTEM").orElse("integration-tests");
    }

    /** Bearer token for a persona, e.g. "shipper" → IT_TOKEN_SHIPPER. */
    public String token(String persona) {
        return required("IT_TOKEN_" + persona.toUpperCase(Locale.ROOT).replace('-', '_'));
    }

    /** Only for service-token runs: users get their tenant from the token (PY/J-HDR-05). */
    public Optional<String> tenantId() {
        return optional("IT_TENANT_ID");
    }

    public String dbUrl() {
        return required("IT_DB_URL");
    }

    public String dbUsername() {
        return required("IT_DB_USERNAME");          // a member of read_only_role (C-IT-06)
    }

    public String dbPassword() {
        return required("IT_DB_PASSWORD");
    }

    public Duration asyncTimeout() {
        return Duration.ofSeconds(Long.parseLong(optional("IT_ASYNC_TIMEOUT_SECONDS").orElse("15")));
    }

    private static String required(String name) {
        return optional(name).orElseThrow(() ->
                new IllegalStateException(name + " is not set — see integration-tests/.env.it(.example)"));
    }

    private static Optional<String> optional(String name) {
        return Optional.ofNullable(System.getenv(name)).filter(value -> !value.isBlank());
    }
}
