package {{base.package}}.it.steps;

import static org.assertj.core.api.Assertions.assertThat;

import {{base.package}}.it.support.ScenarioContext;
import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;

/** Steps shared by every feature: personas and the standard error contract. */
public final class CommonSteps {

    private final ScenarioContext context;

    public CommonSteps(ScenarioContext context) {
        this.context = context;
    }

    @Given("I am signed in as {string}")
    public void iAmSignedInAs(String persona) {
        context.persona(persona);
    }

    @Given("I am not signed in")
    public void iAmNotSignedIn() {
        context.persona(null);
    }

    @Then("the request is rejected with status {int} and code {string}")
    public void theRequestIsRejected(int status, String code) {
        var response = context.lastResponse();
        assertThat(response.statusCode()).as("HTTP status").isEqualTo(status);
        assertThat(response.contentType()).as("content type").startsWith("application/problem+json");
        assertThat(response.jsonPath().getString("code")).as("problem code").isEqualTo(code);
        assertThat(response.jsonPath().getString("requestId")).as("requestId echoed").isEqualTo(context.requestId());
    }

    @Then("the request is rejected as unauthenticated")
    public void theRequestIsRejectedAsUnauthenticated() {
        assertThat(context.lastResponse().statusCode()).isEqualTo(401);
    }
}
