package {{base.package}}.it.support;

import io.restassured.RestAssured;
import io.restassured.http.ContentType;
import io.restassured.response.Response;
import io.restassured.specification.RequestSpecification;

/** Builds requests that carry the standard context headers and the persona's token (C-IT-04). */
public final class ApiClient {

    private final ItConfig config;
    private final ScenarioContext context;

    public ApiClient(ItConfig config, ScenarioContext context) {
        this.config = config;
        this.context = context;
    }

    public RequestSpecification request() {
        RequestSpecification spec = RestAssured.given()
                .baseUri(config.baseUrl())
                .contentType(ContentType.JSON)
                .accept(ContentType.JSON)
                .header("X-Request-Id", context.requestId())
                .header("X-Source-System", config.sourceSystem());
        if (context.persona() != null) {
            spec.auth().oauth2(config.token(context.persona()));
        }
        config.tenantId().ifPresent(tenant -> spec.header("X-Tenant-Id", tenant));
        return spec;
    }

    /** Stores the response for later Then steps and returns it. */
    public Response remember(Response response) {
        context.lastResponse(response);
        return response;
    }
}
