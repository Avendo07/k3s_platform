# Docker SOPS Secret encryption

This optional developer helper encrypts one Kubernetes `v1` Secret with the
cluster's **public** age recipient. It needs Docker, not local SOPS, age,
kubectl, cluster access, or a private identity. First have an administrator
complete [SOPS setup](../bootstrap/SOPS.md); this helper does not create
`bootstrap/sops-age.pub`. Verify that file is the intended cluster's public
recipient before use.

From the repository root, build with this exact Dockerfile and context:

```sh
docker build -f tools/Dockerfile -t k3s-secret-encrypt .
```

The Dockerfile-specific ignore file allowlists only the Dockerfile and helper;
no bootstrap files, identities, or other repository files enter the build
context. The build downloads SOPS 3.9.4 for Linux amd64 or arm64 and checks its
SHA-256 against the [upstream release checksums](https://github.com/getsops/sops/releases/download/v3.9.4/sops-v3.9.4.checksums.txt).
Updating SOPS requires independently verifying the new release and replacing
both hashes. The Python base image tag and PyYAML package are not digest/hash
pinned; the build also trusts the container registry, package repositories,
TLS, and Docker daemon. It requires network access during the build.

Provide a single plaintext YAML Secret on standard input, and mount **only** the
public recipient, read-only. For example, with a plaintext file kept outside the
checkout and protected by filesystem permissions:

```sh
docker run --rm -i --network none --read-only \
  --mount type=bind,src="$(pwd)/bootstrap/sops-age.pub",dst=/recipient/sops-age.pub,readonly \
  k3s-secret-encrypt < /secure/path/secret.yaml > /secure/path/secret.sops.yaml
```

Alternatively pipe a locally rendered Secret into the same command. The image
also accepts a file path as its argument if that file is separately mounted
read-only inside the container; stdin is preferable because it needs no input
mount. Do not mount the repository, home directory, kubeconfig, or private
identity. The container runs as an unprivileged user, so mounted files must be
readable by it. Docker must be able to resolve the bind mount on its host; with
remote Docker, paths refer to that host.

The command writes ciphertext YAML to stdout and errors to stderr, returning
nonzero on failure. Shell redirection creates or truncates the destination before
the command starts, even on failure; use a new temporary ciphertext destination,
check the exit status and review it before moving it into the app directory.
Never redirect stdout over the plaintext input. Add the resulting file to the
app's `kustomization.yaml` and follow the review and Flux steps in the existing
[developer workflow](../bootstrap/SOPS.md#developer-workflow).

## Scope and limitations

- Input must be exactly one YAML document with `apiVersion: v1`, `kind: Secret`,
  and nonempty `data` and/or `stringData` mappings with nonempty string values.
  Duplicate mapping keys and already-SOPS-encrypted documents are rejected.
  Kubernetes `data` values must already be base64 encoded; `stringData` values
  are plaintext strings. This helper does not validate the complete Kubernetes
  schema, base64 encoding, names, or namespace.
- SOPS encrypts values beneath keys named `data` or `stringData`; only those
  fields are intended to contain confidential values. Names, namespace, labels,
  annotations, Secret type, and all other fields remain visible. Do not put
  secrets there. Review the output: every secret value should start with `ENC[`;
  SOPS metadata must be present. SOPS authentication protects the document but
  does not conceal metadata. YAML formatting and comments are not preserved.
- Public-key encryption cannot decrypt or edit an existing encrypted Secret;
  supply all replacement values again. Existing Flux decryption configuration
  and the matching backed-up private identity are still required.
- Plaintext is held in process memory and sent over Docker stdin. A plaintext
  input file, shell pipeline, Docker daemon, host administrator, swap, crash
  dumps, and an untrusted image or host may expose it. Avoid command-line
  secret values, shell tracing, logs, and plaintext files in the checkout.
  `--network none` prevents container networking, not access by the host or
  daemon. No credentials or identity are included in the image.
