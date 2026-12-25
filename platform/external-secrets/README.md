# External Secrets Operator: generated passwords

Flux installs ESO from the pinned upstream chart `3.0.0` in `platform`. The ESO
controller is scoped to that namespace and does not mint service-account tokens
or process SecretStores, cluster generators, or push secrets. The chart installs
its CRDs and runs the controller, validating webhook, and webhook certificate
controller. It does not need Vault, a SecretStore, or cert-manager to generate
passwords. Use [SOPS](../../bootstrap/SOPS.md) for credentials you already have,
such as an API token a third party issued.

## Install and verify

You need Kubernetes 1.30 or newer and the repo's existing Flux source, Helm and
Kustomize controllers. Check for an existing ESO installation before rolling
this out; don't install a second release over someone else's CRDs or webhooks.
On a new cluster, follow the [bootstrap checklist](../../README.md#bootstrap-a-new-cluster)
including the one-time SOPS key setup. On a running cluster, push the manifests
and reapply `bootstrap/platform-sync.yaml` once as an admin to register the
`platform-credentials` Kustomization. Flux installs ESO from `platform/`, then
reconciles `credentials/` after `platform` is ready. No manual Helm install or
per-credential `kubectl apply` is needed.

```bash
kubectl -n flux-system get kustomization platform
kubectl -n platform wait --for=condition=Ready helmrelease/external-secrets --timeout=5m
kubectl wait --for=condition=Established \
  crd/externalsecrets.external-secrets.io crd/passwords.generators.external-secrets.io \
  --timeout=2m
```

## Verify the Git-managed smoke test

The disposable test is included in [`credentials/kustomization.yaml`](../../credentials/kustomization.yaml).
After the new revision is pushed and the credentials path is registered once,
Flux applies the generator and ESO creates `eso-smoke-auth`. These commands
only check the result:

```bash
kubectl -n flux-system wait --for=condition=Ready kustomization/platform-credentials --timeout=5m
kubectl -n platform wait --for=condition=Ready externalsecret/eso-smoke --timeout=2m
kubectl -n platform get secret eso-smoke-auth
```

If it isn't ready, inspect `kubectl -n flux-system describe kustomization platform-credentials`
and `kubectl -n platform describe externalsecret eso-smoke` if the latter exists.
The generated Secret contains a `password` key. If an authorized operator needs
to log in, retrieve the value on a private terminal, not in chat, logs, or Git:

```bash
kubectl -n platform get secret eso-smoke-auth -o jsonpath='{.data.password}' | base64 --decode
```

To remove the disposable test, delete its `eso-smoke` entry from
`credentials/kustomization.yaml` and push. Flux prunes the generator and
ExternalSecret; Kubernetes garbage-collects the owned test Secret. If you had
already applied the old standalone `eso-smoke` Flux Kustomization, delete that
Kustomization before registering `platform-credentials` so they do not both
manage the test. Deleting the old one may delete and recreate the disposable
Secret.

## Use for an app

Copy the pattern in [`credentials/eso-smoke/password.yaml`](../../credentials/eso-smoke/password.yaml)
into a new entry under `credentials/`, add it to `credentials/kustomization.yaml`,
and push. Give the generator, ExternalSecret, and target unique names. Keep the
workload and generated Secret in `platform`; the controller does not manage
other namespaces. No change under `bootstrap/` is needed. Keep SOPS-encrypted
manifests on a SOPS-enabled reconciliation path; `platform-credentials` does
not inherit SOPS from `platform`.

Before migrating PostgreSQL or Headlamp to a credential generated here, plan
credential migration and first-install ordering. If a workload in `platform`
needs one of these generated Secrets to become Ready, `platform` can block
`platform-credentials` while waiting on that same Secret. Move that workload to
a downstream reconciliation, or separate ESO into an upstream infrastructure
reconciliation, before introducing the dependency. Headlamp's Kubernetes login
tokens are not generated passwords.

Reference `<target name>` through `secretKeyRef` with key `password`, or mount
the Secret as a file. Kubernetes waits for required Secrets before starting a
container. App pods need no Secret-writing RBAC and no generator init container.
`CreatedOnce` avoids scheduled regeneration, but does **not** make the Secret a
backup: ESO can regenerate a deleted or modified target, and deleting an owning
ExternalSecret can delete the target too. For a stateful app, back up its
credentials and coordinate rotation with the application. Never point a
Password generator at the existing `postgres-auth` Secret; the database was
initialized with its current values.
