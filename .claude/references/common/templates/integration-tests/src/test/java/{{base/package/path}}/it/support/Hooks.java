package {{base.package}}.it.support;

import io.cucumber.java.After;
import io.cucumber.java.Before;
import io.cucumber.java.Scenario;
import java.util.UUID;

public final class Hooks {

    private final ScenarioContext context;

    public Hooks(ScenarioContext context) {
        this.context = context;
    }

    /** One X-Request-Id per scenario: grep the service logs for it when a scenario fails (C-IT-09). */
    @Before
    public void assignRequestId() {
        context.requestId("it-" + UUID.randomUUID());
    }

    @After
    public void attachEvidence(Scenario scenario) {
        scenario.log("X-Request-Id: " + context.requestId());
        if (scenario.isFailed() && context.hasResponse()) {
            scenario.attach(context.lastResponse().asPrettyString(), "application/json", "last response");
        }
    }
}
