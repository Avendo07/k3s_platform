# PostgreSQL

Flux deploys a single PostgreSQL instance in `platform` with a 5 GiB persistent
volume on the default StorageClass. Applications can connect inside Kubernetes
at `postgres.platform:5432`. The database has no Ingress or LAN-facing port.
This is a single-instance setup, not a backup or high-availability setup.

Before deployment, verify a default StorageClass with enough capacity using
`kubectl get storageclass`. Follow the [cluster bootstrap](../../README.md#bootstrap-a-new-cluster)
and run the commands below from the repository root using the intended kubeconfig.

## Create the database credentials once

On the first deployment only, run this in a shell with `openssl` and `kubectl`.
If `postgres-auth` already exists, stop and verify its ownership and compatibility
instead of replacing it. The passwords are not checked into Git.

```bash
kubectl apply -f platform/namespace.yaml
(
  set -eu
  umask 077
  secret_dir=$(mktemp -d)
  trap 'rm -rf -- "$secret_dir"' EXIT
  admin_password=$(openssl rand -hex 32)
  check_password=$(openssl rand -hex 32)
  printf '%s' "$admin_password" > "$secret_dir/admin-password"
  printf '%s' "$check_password" > "$secret_dir/check-password"
  kubectl -n platform create secret generic postgres-auth \
    --from-file=admin-password="$secret_dir/admin-password" \
    --from-file=check-password="$secret_dir/check-password"
)
```

Back up the credentials and the database volume. PostgreSQL applies the bundled
initialization SQL and admin password only on a new data directory. Changing the
Secret or SQL later does not rotate database passwords or migrate an existing
volume.

## Verify

```bash
kubectl -n platform rollout status statefulset/postgres
kubectl -n platform get pvc,svc
```

The [PostgreSQL smoke check](../postgres-check/README.md) verifies the actual
SQL connection as well as LAN DNS and ingress.
