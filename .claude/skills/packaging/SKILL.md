---
name: packaging
description: Creates and maintains a service's deployment artifacts in packaging/ — packaging/docker (Dockerfile, Dockerfile.dockerignore, build-image.sh) and packaging/deployment (layered Helm values per cloud/env, Argo CD Applications, validate.sh). Use when a new application is created, when an environment or cloud is added or removed, and after application changes that affect deployment (new/removed config properties or secrets, new API paths, port or runtime version changes).
when_to_use: After scaffolding a new Java or Python service; when asked to add/remove an environment (dev, qat, stg, prod…) or a cloud (azure, aws); when application.yaml / Settings, controllers/routers, ports, or the Java/Python version changed and the deployment must follow.
argument-hint: "init | add-env <cloud> <env> | remove-env <cloud> <env> | add-cloud <cloud> | sync"
allowed-tools: Read Write Edit Glob Grep Bash
---

# Packaging — Docker image and deployment artifacts

Creates and keeps up to date everything under `packaging/` in the **service repository** (the repo
being worked on, not this standards repo). The standards are the source of truth. Never restate or
"improve" them here; read them and apply them:

| Artifact | Standard (rules + templates) |
|---|---|
| `packaging/docker/*` (Java) | `.claude/references/java25/container-image.md` |
| `packaging/docker/*` (Python) | `.claude/references/python/container-image.md` |
| `packaging/deployment/*` | `.claude/references/common/helm-deployment.md` + `.claude/references/common/templates/deployment/` |

If this skill runs in a different repository from the standards, look for `.claude/references` in
the service repo first, then in the user's workspace. If neither has it, stop and say so.

## Step 0 — Detect (every mode)

1. **Language.** `pom.xml` means `java25`; `pyproject.toml` means `python`. If both or neither exist, ask.
2. **Service facts.** Read them from the repo, never guess:

   | Fact | Java | Python |
   |---|---|---|
   | service name | `spring.application.name` in `application.yaml`, else `artifactId` | `[project].name` |
   | runtime version | `<java.version>` | `requires-python`, `.python-version` |
   | API base paths | `@RequestMapping("/api/v…/…")` on controllers | `APIRouter(prefix="/api/v…/…")` |
   | env vars read | `${VAR}` / `${VAR:default}` in `src/main/resources/application.yaml` | `Settings` fields (upper-case, nested with `__`) and `validation_alias` |
   | ports | `server.port`, `management.server.port` | uvicorn `--port` in the Dockerfile `CMD` |

3. **Current state.** List the files that already exist under `packaging/`. The **mode** comes from
   `$ARGUMENTS`. With no argument: use `init` if `packaging/` is missing, otherwise `sync`.
4. **Missing inputs.** Collect anything you can't read from the repo **in one question round**:
   business unit, project, image repository, clouds and envs, chart version, Argo CD project, cluster
   server URL, hosts, workload identity, issuer URI. Anything still unknown becomes
   `__OVERRIDE_PER_ENV__` (env-specific values) or a `TODO(packaging):` comment (other values), and
   goes in the final report. Never invent hosts, cluster URLs, account IDs or secret key names.

## Mode `init` — new application

1. **Docker.** Create `packaging/docker/Dockerfile`, `Dockerfile.dockerignore` and `build-image.sh`
   from the language's `container-image.md` templates. Fill `{{…}}` with the Step 0 facts, then
   `chmod +x build-image.sh`.
2. **Layer 1.** Copy `values-default-java.yaml` or `values-default-python.yaml` to
   `packaging/deployment/values-default.yaml`. Fill in the service facts.
   - Set `ingress…paths` to one entry per API base path.
   - Build `extraEnv` from the env vars the app reads (see **Env-var mapping** below).
3. **Layer 2.** For each cloud, copy `<cloud>/values-default.yaml`. Keep only the health-probe
   annotation lines for this language (Java: `/actuator/health/liveness` on 8081; Python:
   `/health/live` on 8080). Delete the other language's comments.
4. **Environments.** Run **add-env** for every requested cloud × env.
5. **Validator.** Copy `validate.sh` with the release name and chart version, then `chmod +x`.
6. **Finish** with **Verify** and **Report**.

## Mode `add-env <cloud> <env>`

1. If `packaging/deployment/<cloud>/` doesn't exist, run **add-cloud** first.
2. Create `<cloud>/values-<env>.yaml` from the template. Set `environment`, `FK_ENV`, `image.tag`,
   the identity annotation and the hosts, and resolve every `__OVERRIDE_PER_ENV__` coming from
   layers 1 and 2. The hosts list must be **complete**, with all paths, because lists replace
   (C-HELM-03).
3. For `stg` or `prod`, also set `replicaCount: 2`, `pdb.enabled: true`, `minAvailable: 1`, and
   autoscaling `minReplicas ≥ 2` if autoscaling is on (C-HELM-10).
4. Create `application/<service>-<env>-<cloud>.yaml` from the template.
   - Name, labels, server, project, chart version: use the same version as the other Applications
     and `validate.sh`.
   - `valueFiles` in C-HELM-02 order.
   - Values `targetRevision`: `main` for dev, a release ref otherwise (C-ARGO-05).
   - No automated prune sync for prod (C-ARGO-06).
5. Don't touch the other environments' files.

## Mode `remove-env <cloud> <env>`

Delete `<cloud>/values-<env>.yaml` and `application/<service>-<env>-<cloud>.yaml`, after showing
the user the two paths and getting confirmation. If it was the cloud's last env, ask whether to
remove the `<cloud>/` folder too.

## Mode `add-cloud <cloud>`

Create `<cloud>/values-default.yaml` from the template (`azure` or `aws`; any other cloud means
ask, don't improvise), with the language adjustment from init step 3. Then run **add-env** for
each env requested for that cloud.

## Mode `sync` — the application changed

Re-run Step 0, compare the result with what `packaging/` holds, and make the **smallest** edits that
bring it back in line. Report every edit.

| Application change | Packaging edit |
|---|---|
| New env var without a default (`${VAR}`, or a required `Settings` field) | Secret (see mapping): new `externalSecrets.es` entry. Otherwise: `extraEnv` key in layer 1 = `__OVERRIDE_PER_ENV__`, and set in **every** env file (ask for the values). |
| New env var with a default | Nothing, unless the user says an env needs a different value. Then add it only to that env file. |
| Env var removed from the app | Remove it from `extraEnv` / `externalSecrets` in **all** layers (C-HELM-05). |
| New or removed API base path | Update the ingress `paths` in layer 1 **and** in every env file that repeats `hosts` (C-HELM-03). |
| Port change | Update `container.port`, probes, `prometheus.io/port`, cloud health-probe annotations, `EXPOSE`/`CMD` in the Dockerfile. |
| Java or Python version change | Update the base images in the Dockerfile (both stages, same version; Python: build and runtime minor must match). Check the distroless tag exists. Re-pin digests (`TODO(packaging)` if unknown). |
| New source folder, build tool change, wheel/jar name change | Update the Dockerfile `COPY` lines and `Dockerfile.dockerignore`. |
| Service renamed | Update names in every file, rename the `application/*.yaml` files, and flag the Argo CD Application rename (it means delete + create). |

Never change security contexts, `pullPolicy`, image tags of existing envs, or the chart version
during `sync` unless the user asked for that change explicitly.

## Env-var mapping (init and sync)

- **Secret.** Treat a variable as a secret when its name contains `PASSWORD`, `SECRET`, `TOKEN`,
  `KEY` (but not `KEY_ID`), `CREDENTIAL` or `DSN`. Python `SecretStr` fields always count, including
  a DB URL that embeds credentials. Secrets go to `externalSecrets.es.<group>.data.<VAR>` with
  `key: <SERVICE>-<VAR-with-dashes>` and a `TODO(packaging): confirm key name in the secret store`.
  Never put them in `extraEnv`.
- **Mandatory feature toggle.** Virtual threads, probes, metrics and similar are never mapped.
  Flag them as a standards violation in the app instead (C-HELM-05).
- **Org-wide variables.** `FK_ENV` and `OTEL_*` are always present.
- **Key parity with local files (C-LOCAL-04).** `.env` keys (except infra-only ones like `DB_HOST`)
  match `extraEnv`. `.env_secret.example` keys (except `POSTGRES_PASSWORD`) match the
  `externalSecrets` data keys. Report any mismatch.

## Verify (every mode)

1. `grep -rn "{{" packaging/`. Any hit is an unfilled template placeholder: fill it or report it.
2. Run `packaging/deployment/validate.sh` if `helm` and `kubeconform` are installed. Otherwise say
   it wasn't run, and that `__OVERRIDE_PER_ENV__` values left in env files will fail CI.
3. Check the checklists of `container-image.md` and `helm-deployment.md` against the files.

## Report

Keep it to 10 lines or fewer:
- the mode,
- the files created, changed and deleted,
- the open items (`TODO(packaging)`, unresolved `__OVERRIDE_PER_ENV__`, unpinned digests),
- whether `validate.sh` ran and passed.
