---
id: java25/container-image
title: Container Image — Dockerfile
code: IMG
load_when: creating or changing a Dockerfile, .dockerignore, base image, or the container's runtime user/JVM flags
related: [java25/maven-build, java25/configuration, java25/observability, java25/security]
---

# Container Image — Dockerfile

Every service ships as one OCI image built by a **three-stage** Dockerfile. All deployment artifacts
are created and kept in the service's `packaging/docker/` folder while the software is developed
(Helm values and Argo CD applications live next to it in `packaging/deployment/`, see `common/helm-deployment.md`):

```
{{service-name}}/
└── packaging/
    └── docker/
        ├── Dockerfile                 ← the three stages below
        ├── Dockerfile.dockerignore    ← build-context filter (BuildKit reads it next to the Dockerfile)
        └── build-image.sh             ← the only supported way to build the image locally and in CI
```

The build **context** is still the repository root (it needs `pom.xml`, `.mvn/` and `src/`):
`docker build -f packaging/docker/Dockerfile .`. `build-image.sh` does this for you.

| Stage | Base | Does | Shipped? |
|---|---|---|---|
| `build` | `eclipse-temurin:25-jdk` | `./mvnw package` → Spring Boot jar | no |
| `extract` | `eclipse-temurin:25-jdk` | `jarmode=tools extract --layers` → dependency / loader / snapshot / application layers | no |
| `runtime` | `gcr.io/distroless/java25-debian13:nonroot` | copies the extracted layers and runs them as UID 65532 | **yes** |

Google's distroless images contain only the Temurin JRE and its libraries: no shell, no package
manager, no `curl`. That removes most of the attack surface and most CVE noise. The `:nonroot`
variant runs as user `nonroot` (65532) by default.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-IMG-16 | MUST | Keep every image artifact in `packaging/docker/`: `Dockerfile`, `Dockerfile.dockerignore`, `build-image.sh`. Never put a `Dockerfile` or `.dockerignore` at the repository root. Create them when the service is scaffolded and update them with the code that needs them. |
| J-IMG-01 | MUST | Use a multi-stage build. Only the `runtime` stage is shipped. The JDK, Maven, sources and caches never reach it. |
| J-IMG-02 | MUST | The runtime base is `gcr.io/distroless/java25-debian13:nonroot`. No `-debug` tags, alpine, `-slim` JDK or JRE-with-shell images in production. |
| J-IMG-03 | MUST | Run as non-root: set `USER 65532:65532` explicitly (numeric, so Kubernetes `runAsNonRoot` can verify it). Never `USER root` in the runtime stage. |
| J-IMG-04 | MUST | Pin every base image by digest (`image:tag@sha256:…`) and let Renovate/Dependabot raise the update PRs. Never use `latest`. |
| J-IMG-05 | MUST | Build with the Maven wrapper (`./mvnw -B -ntp`) and a BuildKit cache mount for `~/.m2`. Copy `pom.xml` and `.mvn/` before `src/`, so dependency resolution is cached. |
| J-IMG-06 | MUST | Tests and the quality gate (`./mvnw verify`, J-MVN-06) run in CI **before** the image build. The Dockerfile only packages: `-DskipTests`. |
| J-IMG-07 | MUST | Extract the jar with `-Djarmode=tools extract --layers` and copy the layers in the order dependencies → loader → snapshot-dependencies → application. Code changes then rebuild only the last layer. |
| J-IMG-08 | MUST | Application files in the image are owned by root and read-only for the app user. The app writes only to `/tmp` (an `emptyDir` in Kubernetes, with `readOnlyRootFilesystem: true`). |
| J-IMG-09 | MUST | Set JVM flags with `JAVA_TOOL_OPTIONS` and keep distroless's own `java -jar` entrypoint. Size the heap as a percentage of the container limit (`-XX:MaxRAMPercentage=75`), never with a fixed `-Xmx`. |
| J-IMG-10 | MUST | Use exec-form `ENTRYPOINT`/`CMD` (distroless has no shell). No `HEALTHCHECK`: Kubernetes probes use the actuator on the management port (J-OBS-12). |
| J-IMG-11 | MUST NOT | Bake secrets, `.env` files or environment-specific config into the image. Config comes from env vars at runtime (J-CFG-02). |
| J-IMG-12 | MUST | Commit `packaging/docker/Dockerfile.dockerignore` that excludes `target/`, `.git/`, IDE files and local env files. |
| J-IMG-13 | MUST | Add the OCI labels `org.opencontainers.image.source`, `.revision` and `.version` from build args. |
| J-IMG-14 | MUST | CI scans the image (e.g. Trivy or Grype) and fails on fixable critical/high CVEs (J-SEC-11). |
| J-IMG-15 | SHOULD | Debug a running pod with `kubectl debug --image=busybox --target=<container>`, not by shipping a `:debug` image. |

## Template — `packaging/docker/Dockerfile`

```dockerfile
# syntax=docker/dockerfile:1
ARG JDK_IMAGE=eclipse-temurin:25-jdk@sha256:{{jdk-digest}}
ARG RUNTIME_IMAGE=gcr.io/distroless/java25-debian13:nonroot@sha256:{{distroless-digest}}

# ---------- build: compile and package the Spring Boot jar ----------
FROM ${JDK_IMAGE} AS build
WORKDIR /workspace
COPY .mvn/ .mvn/
COPY mvnw pom.xml ./
RUN --mount=type=cache,target=/root/.m2 ./mvnw -B -ntp dependency:go-offline
COPY src/ src/
RUN --mount=type=cache,target=/root/.m2 ./mvnw -B -ntp package -DskipTests \
 && cp target/*.jar application.jar

# ---------- extract: split the jar into cache-friendly layers ----------
FROM ${JDK_IMAGE} AS extract
WORKDIR /extract
COPY --from=build /workspace/application.jar application.jar
RUN java -Djarmode=tools -jar application.jar extract --layers --destination extracted

# ---------- runtime: distroless, non-root ----------
FROM ${RUNTIME_IMAGE} AS runtime
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.source="{{repo-url}}" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
WORKDIR /application
COPY --from=extract /extract/extracted/dependencies/ ./
COPY --from=extract /extract/extracted/spring-boot-loader/ ./
COPY --from=extract /extract/extracted/snapshot-dependencies/ ./
COPY --from=extract /extract/extracted/application/ ./
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75 -XX:+ExitOnOutOfMemoryError -Djava.io.tmpdir=/tmp"
USER 65532:65532
EXPOSE 8080 8081
# distroless java entrypoint is "java -jar"; CMD supplies the jar
CMD ["application.jar"]
```

`dependency:go-offline` doesn't resolve every plugin, so the `package` step may still download a
few. The cache mount keeps those downloads across builds anyway.

## Template — `packaging/docker/Dockerfile.dockerignore`

```
target/
.git/
.idea/
.vscode/
*.iml
.env
.env.*
**/*.log
packaging/
docker-compose*.yml
```

## Template — `packaging/docker/build-image.sh`

```bash
#!/usr/bin/env bash
# Builds the image from the repository root. Usage: packaging/docker/build-image.sh [image-name]
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION="$(./mvnw -q help:evaluate -Dexpression=project.version -DforceStdout)"
IMAGE="${1:-{{registry}}/{{service-name}}}:${VERSION}"
DOCKER_BUILDKIT=1 docker build \
  --file packaging/docker/Dockerfile \
  --build-arg VERSION="${VERSION}" \
  --build-arg REVISION="$(git rev-parse HEAD)" \
  --tag "${IMAGE}" \
  .
echo "Built ${IMAGE}"
```

## Reference — Kubernetes security context (lives with the deployment manifests, not in the image)

```yaml
securityContext:                     # container level
  runAsNonRoot: true
  runAsUser: 65532
  runAsGroup: 65532
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: { drop: ["ALL"] }
  seccompProfile: { type: RuntimeDefault }
volumeMounts:
  - { name: tmp, mountPath: /tmp }   # volumes: [{ name: tmp, emptyDir: {} }]
```

## Review checklist

- [ ] J-IMG-16 `Dockerfile`, `Dockerfile.dockerignore` and `build-image.sh` are in `packaging/docker/`. Nothing Docker-related is at the root.
- [ ] J-IMG-01/02 Three stages. Runtime is `distroless/java25-debian13:nonroot`.
- [ ] J-IMG-03 `USER 65532:65532` in the runtime stage, and nothing runs as root there.
- [ ] J-IMG-04 Every `FROM` is pinned by digest.
- [ ] J-IMG-06 No tests run in the Dockerfile. CI ran `./mvnw verify` first.
- [ ] J-IMG-07 Layers are copied in the stable-to-volatile order.
- [ ] J-IMG-09 Heap is set by `MaxRAMPercentage` in `JAVA_TOOL_OPTIONS`.
- [ ] J-IMG-11/12 No secrets in the image. `packaging/docker/Dockerfile.dockerignore` is present.
- [ ] J-IMG-14 The image scan passes.
