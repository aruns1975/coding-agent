---
id: common/helm-deployment
title: Deployment — Helm values and Argo CD applications
code: HELM / ARGO
load_when: creating or changing packaging/deployment (Helm value files, Argo CD Applications), adding an environment or cloud, changing replicas/resources/probes/env vars/secrets of a deployed service
related: [java25/container-image, python/container-image, java25/configuration, python/configuration]
---

# Deployment — Helm values and Argo CD applications

Services are deployed by Argo CD with the shared **fk-helm** chart (Argo Rollouts, blue-green). A
service owns only its **value files** and its **Argo CD Applications**. Both are created in
`packaging/deployment/` while the software is developed, next to `packaging/docker/`.

```
packaging/deployment/
├── values-default.yaml                    ← layer 1: every cloud, every env
├── azure/
│   ├── values-default.yaml                ← layer 2: every Azure env (cloud: azure, ACR, App Gateway)
│   └── values-{dev,qat,stg,prod}.yaml     ← layer 3: one Azure env
├── aws/
│   ├── values-default.yaml                ← layer 2: every AWS env (cloud: aws, ECR, ALB)
│   └── values-{dev,qat,stg,prod}.yaml     ← layer 3: one AWS env
├── application/
│   └── {service}-{env}-{cloud}.yaml       ← one Argo CD Application per env × cloud
└── validate.sh                            ← renders every combination (C-HELM-14)
```

Templates (copy, then fill `{{…}}`) are in `.claude/references/common/templates/deployment/`:
`values-default-java.yaml` or `values-default-python.yaml` → `values-default.yaml`,
`azure/…`, `aws/…`, `application/…`, `validate.sh`.

## Rules — Helm values

| ID | Level | Rule |
|---|---|---|
| C-HELM-01 | MUST | Use exactly the layout above. Only create the clouds and envs the service really deploys to. |
| C-HELM-02 | MUST | Precedence is `values-default.yaml` → `<cloud>/values-default.yaml` → `<cloud>/values-<env>.yaml`, with the last one winning. Argo CD lists the files in that order. |
| C-HELM-03 | MUST | Each layer holds only keys that differ from the layer below. Helm deep-merges **maps**, but **lists and strings replace** the lower value: to change one host, path or toleration, repeat the whole list. |
| C-HELM-04 | MUST | Secrets come only from `externalSecrets` (`ClusterSecretStore` → Key Vault / Secrets Manager). Never put them in `extraEnv`, `configmaps` or any committed file (J-CFG-03). |
| C-HELM-05 | MUST | `extraEnv` holds only variables the app reads (`${…}` placeholders in `application.yaml`, or Python `Settings` fields), plus the org-wide `FK_ENV` and `OTEL_*`. No toggles for features the standards make mandatory (`VIRTUAL_THREAD_ENABLED`, `APP_HEALTH_PROBES_ENABLED`, …). |
| C-HELM-06 | MUST | In layers 1 and 2, values that must differ per env are `__OVERRIDE_PER_ENV__`, never a realistic placeholder or another env's value. A render with a surviving sentinel fails. |
| C-HELM-07 | MUST | `podSecurityContext`/`securityContext` are exactly the template's: UID/GID 65532, `runAsNonRoot`, `readOnlyRootFilesystem`, drop ALL capabilities, no privilege escalation, `RuntimeDefault` seccomp, and an `emptyDir` at `/tmp`. Cloud and env files never loosen them. |
| C-HELM-08 | MUST | `image.tag` is an immutable release tag, set only in the env file (by the release pipeline). `pullPolicy: IfNotPresent`. Never `latest` or a re-pushed tag. |
| C-HELM-09 | MUST | Probes and scraping use the standard endpoints. Java: port 8081, `/actuator/health/liveness`, `/actuator/health/readiness`, `/actuator/prometheus`. Python: port 8080, `/health/live`, `/health/ready`, `/metrics`. |
| C-HELM-10 | MUST | stg and prod: `replicaCount ≥ 2`, `pdb.enabled: true` with `minAvailable: 1`, and autoscaling `minReplicas ≥ 2` when enabled. |
| C-HELM-11 | MUST | Memory request = memory limit. No CPU limit (it throttles the JVM and event loop). Java requests at least `1` CPU. |
| C-HELM-12 | MUST | Java `JAVA_TOOL_OPTIONS` **replaces** the image's value, so it repeats the image baseline (`MaxRAMPercentage`, `ExitOnOutOfMemoryError`, `java.io.tmpdir=/tmp`) and names the GC explicitly. No `-Xmx`, no `UseContainerSupport` (it's the default), and no ZGC-only flags without `-XX:+UseZGC`. |
| C-HELM-13 | MUST | Ingress paths are the API paths (`/api/v1/<resources>`, J-API-01), with no context-path prefix. Preview hosts are `<host>-preview`. |
| C-HELM-15 | MUST | Database changes (`packaging/sql/owner/changelog.yaml`, C-SQL-12) are applied by a Liquibase job **before** the new version rolls out, using the migration user's credentials from the secret store. The application's own credentials are `app_role` only and cannot run DDL. |
| C-HELM-14 | MUST | CI runs `packaging/deployment/validate.sh` on every change. It renders each cloud × env with the pinned chart and fails on a sentinel or an invalid manifest. |

## Rules — Argo CD Applications

| ID | Level | Rule |
|---|---|---|
| C-ARGO-01 | MUST | One Application per service × env × cloud, in `application/<service>-<env>-<cloud>.yaml`, with `metadata.name` equal to the file name. |
| C-ARGO-02 | MUST | Two sources: the `fk-helm` chart with a pinned `targetRevision` (never a range), and the service repo as `ref: values`. |
| C-ARGO-03 | MUST | `valueFiles` are `$values/<repo-path>/packaging/deployment/…` in the C-HELM-02 order: exactly three files. |
| C-ARGO-04 | MUST | Labels `application`, `environment`, `platform`, `project`, `deployment` (and `chronosphereEnvironment`) are set. The Application lives in namespace `argocd`. The destination namespace is the service name, with `CreateNamespace=true`. |
| C-ARGO-05 | SHOULD | dev reads values from `main`. qat/stg/prod read from a release tag or branch, so a merge to `main` can't change production. |
| C-ARGO-06 | MUST NOT | Enable `automated` sync with `prune` for prod. Production syncs are deliberate. Blue-green promotion stays manual (`autoPromotionEnabled: false`). |

## Example — overriding a list (C-HELM-03)

```yaml
# ❌ azure/values-prod.yaml — tries to change only the host; Helm replaces the whole hosts list,
#    so the paths are lost
ingress: { data: { svc-ingress: { hosts: [ { host: svc.ng.fourkites.com } ] } } }

# ✅ repeat the complete list entry
ingress:
  data:
    svc-ingress:
      hosts:
        - host: svc.ng.fourkites.com
          host_preview: svc-preview.ng.fourkites.com
          paths:
            - { path: /api/v1/shipments, pathType: ImplementationSpecific }
```

## Example — adding an environment

1. Copy `<cloud>/values-{{env}}.yaml` to `<cloud>/values-<env>.yaml`. Set `environment`, `FK_ENV`,
   `image.tag`, the identity annotation, hosts and every remaining `__OVERRIDE_PER_ENV__`.
2. Copy `application/{{service-name}}-{{env}}-{{cloud}}.yaml`. Set the name, labels, cluster
   `server`, Argo CD `project` and values `targetRevision` (C-ARGO-05).
3. Run `packaging/deployment/validate.sh`.

## Review checklist

- [ ] C-HELM-01/02 Layout and value-file order are correct. Argo CD lists exactly three files.
- [ ] C-HELM-03 Lower-layer keys aren't repeated. Overridden lists are complete.
- [ ] C-HELM-04 No secret value anywhere in `packaging/`. Secrets go through `externalSecrets`.
- [ ] C-HELM-05 Every `extraEnv` key is read by the app. No toggles for mandatory features.
- [ ] C-HELM-07 Security contexts are unchanged from the template.
- [ ] C-HELM-08 `image.tag` is immutable and set only in env files.
- [ ] C-HELM-10/11 Prod replicas, PDB and resources follow the rules.
- [ ] C-HELM-14 / C-ARGO-02 `validate.sh` passes. The chart version matches the Applications.
