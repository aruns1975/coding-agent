---
id: python/container-image
title: Container Image — Dockerfile
code: IMG
load_when: creating or changing a Dockerfile, .dockerignore, base image, or the container's runtime user/startup command
related: [python/packaging-tooling, python/configuration, python/observability, python/security]
---

# Container Image — Dockerfile

Every service ships as one OCI image built by a **two-stage** Dockerfile. All deployment artifacts
are created and kept in the service's `packaging/docker/` folder while the software is developed
(Helm values and Argo CD applications live next to it in `packaging/deployment/`, see `common/helm-deployment.md`):

```
{{service-name}}/
└── packaging/
    └── docker/
        ├── Dockerfile                 ← the two stages below
        ├── Dockerfile.dockerignore    ← build-context filter (BuildKit reads it next to the Dockerfile)
        └── build-image.sh             ← the only supported way to build the image locally and in CI
```

The build **context** is still the repository root (it needs `pyproject.toml`, `uv.lock` and `src/`):
`docker build -f packaging/docker/Dockerfile .`. `build-image.sh` does this for you.

| Stage | Base | Does | Shipped? |
|---|---|---|---|
| `build` | `python:3.13-slim-trixie` + pinned `uv` | installs locked runtime deps and the app wheel into `/app/site-packages`, compiled to bytecode | no |
| `runtime` | `gcr.io/distroless/python3-debian13:nonroot` | copies `/app/site-packages` and runs uvicorn as UID 65532 | **yes** |

Distroless Python has only the interpreter and its libraries: no shell, no pip, no package manager.
`python3-debian13` ships **Python 3.13**. The build stage must use the same minor version and the
same Debian release (trixie), or compiled wheels will fail to load because the ABI differs.

Dependencies go into a plain directory (`--target`) instead of a virtualenv. A venv hard-codes the
build image's interpreter path (`/usr/local/bin/python`), which doesn't exist in distroless
(`/usr/bin/python`). A target directory plus `PYTHONPATH` has no such links.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-IMG-16 | MUST | Keep every image artifact in `packaging/docker/`: `Dockerfile`, `Dockerfile.dockerignore`, `build-image.sh`. Never put a `Dockerfile` or `.dockerignore` at the repository root. Create them when the service is scaffolded and update them with the code that needs them. |
| PY-IMG-01 | MUST | Use a multi-stage build. Only the `runtime` stage is shipped. uv, compilers, caches, tests and sources never reach it. |
| PY-IMG-02 | MUST | The runtime base is `gcr.io/distroless/python3-debian13:nonroot`. The build base is `python:3.13-slim-trixie` (same minor, same Debian). No `-debug`, alpine or full `python:` images in production. |
| PY-IMG-03 | MUST | Run as non-root: set `USER 65532:65532` explicitly. Never `USER root` in the runtime stage. |
| PY-IMG-04 | MUST | Pin every base image and the `uv` image by digest (`image:tag@sha256:…`). Renovate/Dependabot raises the updates. Never use `latest`. |
| PY-IMG-05 | MUST | Install from the lockfile only: `uv export --frozen --no-dev --no-emit-project`, then `uv pip install --target`. A dependency that isn't in `uv.lock` can't enter the image. |
| PY-IMG-06 | MUST | Install the app as a built wheel (`uv build --wheel`, `--no-deps`), not by copying `src/`. That matches `src/` layout testing (PY-PKG-01). |
| PY-IMG-07 | MUST | Install dependencies in their own layer, before copying `src/`, with a BuildKit cache mount for `~/.cache/uv`. Code changes then rebuild only the app layer. |
| PY-IMG-08 | MUST | Compile bytecode at build time (`UV_COMPILE_BYTECODE=1`) and set `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1` at runtime. The filesystem is read-only, and logs must not be buffered. |
| PY-IMG-09 | MUST | Keep distroless's `python` entrypoint and start uvicorn via exec-form `CMD ["-m", "uvicorn", …]`. Run one process per container: scale with replicas, not `--workers`. |
| PY-IMG-10 | MUST | No `HEALTHCHECK` (there's no shell). Kubernetes probes call the health endpoints (PY-OBS). |
| PY-IMG-11 | MUST NOT | Bake secrets, `.env` files or environment-specific settings into the image. `pydantic-settings` reads env vars at runtime (PY-CFG). |
| PY-IMG-12 | MUST | Commit `packaging/docker/Dockerfile.dockerignore` that excludes `.venv/`, caches, tests, `.git/` and env files. |
| PY-IMG-13 | MUST | Add the OCI labels `org.opencontainers.image.source`, `.revision` and `.version` from build args. |
| PY-IMG-14 | MUST | CI runs the quality gate (PY-TOOL-05) before the image build, and scans the image (Trivy/Grype), failing on fixable critical/high CVEs. |
| PY-IMG-15 | MUST | The project's `.python-version` and mypy `python_version` match the image's Python (3.13), so CI tests what ships. |

## Template — `packaging/docker/Dockerfile`

```dockerfile
# syntax=docker/dockerfile:1
ARG BUILD_IMAGE=python:3.13-slim-trixie@sha256:{{python-digest}}
ARG UV_IMAGE=ghcr.io/astral-sh/uv:{{uv-version}}@sha256:{{uv-digest}}
ARG RUNTIME_IMAGE=gcr.io/distroless/python3-debian13:nonroot@sha256:{{distroless-digest}}

FROM ${UV_IMAGE} AS uv

# ---------- build: locked deps + app wheel into /app/site-packages ----------
FROM ${BUILD_IMAGE} AS build
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_INSTALLER_METADATA=1
WORKDIR /workspace

# 1) third-party dependencies: rebuilt only when uv.lock / pyproject.toml change
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv export --frozen --no-dev --no-emit-project --no-editable -o /tmp/requirements.txt \
 && uv pip install --python /usr/local/bin/python3 --target /app/site-packages -r /tmp/requirements.txt

# 2) the application itself, as a wheel
COPY pyproject.toml uv.lock README.md ./
COPY src/ src/
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv build --wheel --out-dir /tmp/dist \
 && uv pip install --python /usr/local/bin/python3 --target /app/site-packages --no-deps /tmp/dist/*.whl

# ---------- runtime: distroless, non-root ----------
FROM ${RUNTIME_IMAGE} AS runtime
ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.source="{{repo-url}}" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"
COPY --from=build /app/site-packages /app/site-packages
ENV PYTHONPATH=/app/site-packages \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
USER 65532:65532
EXPOSE 8080
# distroless entrypoint is the python interpreter; CMD supplies the arguments
CMD ["-m", "uvicorn", "{{package}}.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--no-server-header"]
```

Drop `README.md` from the `COPY` if `pyproject.toml` doesn't reference it as the readme.

## Template — `packaging/docker/Dockerfile.dockerignore`

```
.venv/
.git/
.idea/
.vscode/
__pycache__/
*.py[cod]
.mypy_cache/
.ruff_cache/
.pytest_cache/
.coverage
htmlcov/
tests/
dist/
.env
.env.*
packaging/
docker-compose*.yml
```

## Template — `packaging/docker/build-image.sh`

```bash
#!/usr/bin/env bash
# Builds the image from the repository root. Usage: packaging/docker/build-image.sh [image-name]
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION="$(uv version --short)"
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

- [ ] PY-IMG-16 `Dockerfile`, `Dockerfile.dockerignore` and `build-image.sh` are in `packaging/docker/`. Nothing Docker-related is at the root.
- [ ] PY-IMG-01/02 Two stages. Runtime is `distroless/python3-debian13:nonroot`. Build is `python:3.13-slim-trixie`.
- [ ] PY-IMG-03 `USER 65532:65532` in the runtime stage.
- [ ] PY-IMG-04 Every image reference (including `uv`) is pinned by digest.
- [ ] PY-IMG-05/06 Deps come from `uv.lock`. The app is installed as a wheel with `--no-deps`.
- [ ] PY-IMG-09 Single uvicorn process, exec-form `CMD`.
- [ ] PY-IMG-11/12 No secrets in the image. `packaging/docker/Dockerfile.dockerignore` is present.
- [ ] PY-IMG-15 `.python-version` is 3.13.
