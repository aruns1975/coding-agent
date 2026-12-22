package {{base.package}}.it.support;

import io.restassured.response.Response;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;

/** Per-scenario state, injected into every step class by PicoContainer (a new instance per scenario). */
public final class ScenarioContext {

    /** Unique per test run, so scenarios never collide with data from other runs (C-IT-05). */
    private static final String RUN_ID = Long.toString(System.currentTimeMillis(), 36);

    private final Map<String, String> aliases = new HashMap<>();
    private final Map<String, Object> values = new HashMap<>();
    private String requestId;
    private String persona;
    private Response lastResponse;

    /** Maps a readable name from the feature ("REF-1") to a run-unique value ("REF-1-mb3k2x-0"). Blank stays blank. */
    public String unique(String alias) {
        if (alias.isBlank()) {
            return alias;
        }
        return aliases.computeIfAbsent(alias, a -> a + "-" + RUN_ID + "-" + aliases.size());
    }

    public void put(String key, Object value) {
        values.put(key, value);
    }

    public <T> T get(String key, Class<T> type) {
        return type.cast(Objects.requireNonNull(values.get(key), () -> "nothing stored under " + key));
    }

    public String requestId() { return requestId; }
    public void requestId(String value) { requestId = value; }
    public String persona() { return persona; }
    public void persona(String value) { persona = value; }
    public Response lastResponse() { return Objects.requireNonNull(lastResponse, "no request sent yet"); }
    public boolean hasResponse() { return lastResponse != null; }
    public void lastResponse(Response value) { lastResponse = value; }
}
