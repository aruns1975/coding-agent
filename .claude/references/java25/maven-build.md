---
id: java25/maven-build
title: Maven Build
code: MVN
load_when: creating or editing pom.xml, adding dependencies or plugins, fixing build failures
related: [java25/project-structure, java25/testing]
---

# Maven Build

Maven is the only build tool. The pom is predictable: Spring Boot parent, properties sorted,
versions managed in one place, and quality gates (format, tests, coverage) that fail the build.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-MVN-01 | MUST | Use Maven (with the wrapper `mvnw`). No Gradle. |
| J-MVN-02 | MUST | Inherit `spring-boot-starter-parent` 4.x and set `<java.version>25</java.version>`. |
| J-MVN-03 | MUST | Do not hardcode versions of Boot-managed dependencies. Non-managed versions go in `<properties>` as `<{{artifact}}.version>`. |
| J-MVN-04 | MUST | Keep `<properties>` alphabetically ordered. |
| J-MVN-05 | MUST | Declare annotation processors (Lombok, configuration-processor) in `maven-compiler-plugin` `annotationProcessorPaths`. JDK 23+ no longer runs classpath processors implicitly. |
| J-MVN-06 | MUST | Run Spotless `check` in the `verify` phase. Formatting failures break the build. |
| J-MVN-07 | MUST | Enforce JaCoCo line coverage ≥ 90% (bundle) in `verify`. |
| J-MVN-08 | MUST | Unit tests run with Surefire (`*Test`), integration tests with Failsafe (`*IT`). |
| J-MVN-09 | MUST | Enforce Java 25 and Maven ≥ 3.9 via `maven-enforcer-plugin`, and ban duplicate/SNAPSHOT deps on release builds. |
| J-MVN-10 | MUST NOT | Add a dependency without a scope review. Test libraries are `<scope>test</scope>`, and Lombok is `<optional>true</optional>`. |
| J-MVN-11 | SHOULD | Run `mvn -q dependency:analyze` before merging dependency changes and remove unused declared deps. |
| J-MVN-12 | MUST | Use Boot 4 modular starters (`spring-boot-starter-webmvc`, not the deprecated `-web`) and pair each with its `*-test` starter. |

## Template — pom.xml

```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>{{spring-boot.version}}</version>   <!-- latest 4.x GA -->
        <relativePath/>
    </parent>

    <groupId>{{group.id}}</groupId>
    <artifactId>{{service-name}}</artifactId>
    <version>0.0.1-SNAPSHOT</version>

    <properties>
        <jacoco.version>{{jacoco.version}}</jacoco.version>
        <java.version>25</java.version>
        <spotless.version>{{spotless.version}}</spotless.version>
    </properties>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-webmvc</artifactId>
        </dependency>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-validation</artifactId>
        </dependency>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-actuator</artifactId>
        </dependency>
        <dependency>
            <groupId>org.projectlombok</groupId>
            <artifactId>lombok</artifactId>
            <optional>true</optional>
        </dependency>
        <!-- Boot 4: each starter has a matching *-test starter; add one per technology used -->
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-webmvc-test</artifactId>
            <scope>test</scope>
        </dependency>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-validation-test</artifactId>
            <scope>test</scope>
        </dependency>
    </dependencies>

    <build>
        <plugins>
            <plugin>
                <groupId>org.apache.maven.plugins</groupId>
                <artifactId>maven-compiler-plugin</artifactId>
                <configuration>
                    <annotationProcessorPaths>
                        <path>
                            <groupId>org.projectlombok</groupId>
                            <artifactId>lombok</artifactId>
                            <version>${lombok.version}</version>
                        </path>
                        <path>
                            <groupId>org.springframework.boot</groupId>
                            <artifactId>spring-boot-configuration-processor</artifactId>
                            <version>${project.parent.version}</version>
                        </path>
                    </annotationProcessorPaths>
                </configuration>
            </plugin>
            <plugin>
                <groupId>com.diffplug.spotless</groupId>
                <artifactId>spotless-maven-plugin</artifactId>
                <version>${spotless.version}</version>
                <configuration>
                    <java>
                        <palantirJavaFormat/>
                        <removeUnusedImports/>
                        <importOrder/>
                    </java>
                </configuration>
                <executions>
                    <execution><goals><goal>check</goal></goals><phase>verify</phase></execution>
                </executions>
            </plugin>
            <plugin>
                <groupId>org.jacoco</groupId>
                <artifactId>jacoco-maven-plugin</artifactId>
                <version>${jacoco.version}</version>
                <executions>
                    <execution><id>prepare</id><goals><goal>prepare-agent</goal></goals></execution>
                    <execution><id>report</id><phase>verify</phase><goals><goal>report</goal></goals></execution>
                    <execution>
                        <id>check</id><phase>verify</phase><goals><goal>check</goal></goals>
                        <configuration>
                            <rules>
                                <rule>
                                    <element>BUNDLE</element>
                                    <limits>
                                        <limit><counter>LINE</counter><value>COVEREDRATIO</value><minimum>0.90</minimum></limit>
                                    </limits>
                                </rule>
                            </rules>
                        </configuration>
                    </execution>
                </executions>
            </plugin>
            <plugin>
                <groupId>org.apache.maven.plugins</groupId>
                <artifactId>maven-failsafe-plugin</artifactId>
                <executions>
                    <execution><goals><goal>integration-test</goal><goal>verify</goal></goals></execution>
                </executions>
            </plugin>
            <plugin>
                <groupId>org.springframework.boot</groupId>
                <artifactId>spring-boot-maven-plugin</artifactId>
            </plugin>
        </plugins>
    </build>
</project>
```

## Common commands

| Goal | Command |
|---|---|
| Format code | `./mvnw spotless:apply` |
| Unit tests only | `./mvnw test` |
| Full gate (format + unit + IT + coverage) | `./mvnw clean verify` |
| Dependency tree | `./mvnw dependency:tree -Dincludes={{groupId}}` |

## Review checklist

- [ ] J-MVN-03 No literal versions for Boot-managed artifacts.
- [ ] J-MVN-04 Properties are alphabetical.
- [ ] J-MVN-05 Lombok is in `annotationProcessorPaths`.
- [ ] J-MVN-06/07 `./mvnw clean verify` passes locally.
- [ ] J-MVN-10 Test-only deps are `test` scope.
