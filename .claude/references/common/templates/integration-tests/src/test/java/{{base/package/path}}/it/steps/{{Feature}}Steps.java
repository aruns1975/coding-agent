package {{base.package}}.it.steps;

import static org.assertj.core.api.Assertions.assertThat;

import {{base.package}}.it.support.ApiClient;
import {{base.package}}.it.support.ScenarioContext;
import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Map;

/** Steps for UC-01 (IF-01 POST/GET /api/v1/shipments). One class per feature area (C-IT-03). */
public final class {{Feature}}Steps {

    private final ApiClient api;
    private final ScenarioContext context;

    public {{Feature}}Steps(ApiClient api, ScenarioContext context) {
        this.api = api;
        this.context = context;
    }

    @Given("a shipment with reference {string} already exists")
    public void aShipmentAlreadyExists(String reference) {
        iBookAShipment(reference, "Chennai", "Bangalore");
        assertThat(context.lastResponse().statusCode()).as("setup: shipment created").isEqualTo(201);
    }

    @When("I book a shipment with reference {string} from {string} to {string} for pickup tomorrow")
    public void iBookAShipment(String reference, String origin, String destination) {
        var body = Map.of(
                "reference", context.unique(reference),
                "origin", origin,
                "destination", destination,
                "pickupAt", Instant.now().plus(1, ChronoUnit.DAYS).toString());
        var response = api.remember(api.request().body(body).post("/api/v1/shipments"));
        if (response.statusCode() == 201) {
            context.put("shipmentId", response.jsonPath().getString("id"));
            context.put("reference", context.unique(reference));
        }
    }

    @Then("the shipment is created with status {string}")
    public void theShipmentIsCreated(String status) {
        var response = context.lastResponse();
        assertThat(response.statusCode()).isEqualTo(201);
        assertThat(response.header("Location")).endsWith("/api/v1/shipments/" + context.get("shipmentId", String.class));
        assertThat(response.jsonPath().getString("status")).isEqualTo(status);
    }

    @Then("I can retrieve it by its id")
    public void iCanRetrieveItByItsId() {
        var response = api.remember(api.request().get("/api/v1/shipments/{id}", context.get("shipmentId", String.class)));
        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.jsonPath().getString("reference")).isEqualTo(context.get("reference", String.class));
    }
}
