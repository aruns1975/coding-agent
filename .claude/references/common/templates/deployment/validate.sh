#!/usr/bin/env bash
# packaging/deployment/validate.sh — renders every <cloud>/<env> combination with the fk-helm chart
# and fails if an __OVERRIDE_PER_ENV__ survives or a manifest is invalid (C-HELM-14).
# Usage: packaging/deployment/validate.sh        Requires: helm, kubeconform
set -euo pipefail
cd "$(dirname "$0")"

RELEASE="{{service-name}}"
CHART_VERSION="{{chart-version}}"            # keep equal to targetRevision in application/*.yaml
helm repo add fk https://raw.githubusercontent.com/cloudqwest/fk_deployment_templates/develop/docs >/dev/null 2>&1 || true
helm repo update fk >/dev/null

status=0
for env_file in azure/values-*.yaml aws/values-*.yaml; do
  [[ -e "$env_file" ]] || continue
  [[ "$env_file" == */values-default.yaml ]] && continue
  cloud="${env_file%%/*}"
  rendered="$(helm template "$RELEASE" fk/fk-helm --version "$CHART_VERSION" \
      -f values-default.yaml -f "$cloud/values-default.yaml" -f "$env_file")"
  if grep -n "__OVERRIDE_PER_ENV__" <<<"$rendered"; then
    echo "FAIL $env_file: values left at __OVERRIDE_PER_ENV__ (see lines above)"; status=1
  fi
  kubeconform -strict -ignore-missing-schemas -summary <<<"$rendered" || status=1
  echo "checked $env_file"
done
exit "$status"
