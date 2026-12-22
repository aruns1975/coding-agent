---
id: java25/testing
title: Testing
code: TEST
load_when: writing, fixing or reviewing tests
related: [java25/maven-build, java25/persistence-jpa, java25/rest-api]
---

# Testing

Test-first (red → green → refactor). Most tests are fast unit tests. Spring slices cover the web
and data layers, and a few `@SpringBootTest` integration tests run against real infrastructure via
Testcontainers.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-TEST-01 | MUST | JUnit 5 + AssertJ + Mockito. No JUnit 4, no Hamcrest in new tests. |
| J-TEST-02 | MUST | Unit tests are named `*Test`, integration tests `*IT` (Surefire vs Failsafe, J-MVN-08). |
| J-TEST-03 | MUST | Unit test services with `@ExtendWith(MockitoExtension.class)`, `@Mock` and `@InjectMocks`. No Spring context. |
| J-TEST-04 | MUST | Test controllers with `@WebMvcTest(XController.class)` + `MockMvcTester` + `@MockitoBean`. `@MockBean` is removed in Boot 4. |
| J-TEST-05 | MUST | Test repositories and integration paths against real Postgres via Testcontainers + `@ServiceConnection`. Never H2. |
| J-TEST-06 | MUST | Structure tests as Given / When / Then, with `@DisplayName` on each test and `@Nested` per behaviour group. |
| J-TEST-07 | MUST | Build test data with fixture factories (`ShipmentFixtures.aShipment()`), not raw constructors scattered across tests. |
| J-TEST-08 | MUST | Inject a `Clock` and use a fixed one in tests. Never `Instant.now()` in code under test. |
| J-TEST-09 | SHOULD | Keep each test ≤ 40 lines. Use `@ParameterizedTest` for input variations. |
| J-TEST-10 | MUST | Coverage gate ≥ 90% line (J-MVN-07). Every error path (`ErrorType`) has at least one test. |
| J-TEST-11 | MUST NOT | Use `Thread.sleep` for async assertions. Use Awaitility. |

## Template — service unit test

```java
@ExtendWith(MockitoExtension.class)
class {{Feature}}ServiceTest {

    @Mock {{Feature}}Repository repository;
    @InjectMocks {{Feature}}Service service;

    @Nested
    @DisplayName("get")
    class Get {

        @Test
        @DisplayName("returns the {{feature}} when it exists")
        void returnsExisting() {
            // given
            var entity = {{Feature}}Fixtures.a{{Feature}}();
            given(repository.findById(entity.getId())).willReturn(Optional.of(entity));

            // when
            var result = service.get(entity.getId());

            // then
            assertThat(result.id()).isEqualTo(entity.getId());
        }

        @Test
        @DisplayName("throws NOT_FOUND when missing")
        void throwsWhenMissing() {
            given(repository.findById(any())).willReturn(Optional.empty());

            assertThatThrownBy(() -> service.get(UUID.randomUUID()))
                    .isInstanceOfSatisfying(ApplicationException.class,
                            ex -> assertThat(ex.type()).isEqualTo(ErrorType.NOT_FOUND));
        }
    }
}
```

## Template — controller slice test

```java
@WebMvcTest({{Feature}}Controller.class)
class {{Feature}}ControllerTest {

    @Autowired MockMvcTester mvc;
    @MockitoBean {{Feature}}Service service;

    @Test
    @DisplayName("POST returns 201 with Location")
    void createReturns201() {
        given(service.create(any())).willReturn(new {{Feature}}Response("id-1", "REF-1"));

        assertThat(mvc.post().uri("/api/v1/{{resources}}")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"reference":"REF-1"}
                                """))
                .hasStatus(HttpStatus.CREATED)
                .hasHeader("Location", "/api/v1/{{resources}}/id-1");
    }

    @Test
    @DisplayName("POST with invalid body returns problem+json 400")
    void invalidBody() {
        assertThat(mvc.post().uri("/api/v1/{{resources}}")
                        .contentType(MediaType.APPLICATION_JSON).content("{}"))
                .hasStatus(HttpStatus.BAD_REQUEST)
                .bodyJson().extractingPath("$.code").isEqualTo("VALIDATION_FAILED");
    }
}
```

## Template — integration test with Testcontainers

```java
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Testcontainers
class {{Feature}}FlowIT {

    @Container
    @ServiceConnection
    static PostgreSQLContainer postgres = new PostgreSQLContainer("postgres:17-alpine");

    @DynamicPropertySource                                   // C-SQL-14: schema from packaging/sql
    static void liquibase(DynamicPropertyRegistry registry) {
        registry.add("spring.liquibase.change-log", () -> "file:packaging/sql/changelog-test.yaml");
        registry.add("spring.liquibase.parameters.migration_user", postgres::getUsername);
        registry.add("spring.liquibase.parameters.app_user", postgres::getUsername);
    }

    @Autowired {{Feature}}Repository repository;

    @Test
    @DisplayName("persists and reads back a {{feature}}")
    void roundTrip() {
        var saved = repository.save({{Feature}}Fixtures.a{{Feature}}());
        assertThat(repository.findById(saved.getId())).isPresent();
    }
}
```

Test deps: `spring-boot-starter-*-test` for each starter used, plus `spring-boot-testcontainers`,
`testcontainers-postgresql` (`org.testcontainers.postgresql.PostgreSQLContainer`, Testcontainers 2.x) and
`spring-boot-starter-liquibase` in **test scope only**, so Liquibase never runs at application startup (J-JPA-01).

## Review checklist

- [ ] J-TEST-03/04 Correct test type per layer. `@MockitoBean`, not `@MockBean`.
- [ ] J-TEST-05 No H2. DB tests use Testcontainers.
- [ ] J-TEST-06 Given/When/Then plus `@DisplayName`.
- [ ] J-TEST-08 Time is controlled via `Clock`.
- [ ] J-TEST-10 Error paths are covered.
- [ ] J-TEST-11 No `Thread.sleep`.
