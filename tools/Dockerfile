FROM python:3.12-slim

ARG TARGETARCH
RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) sum=5488e32bc471de7982ad895dd054bbab3ab91c417a118426134551e9626e4e85 ;; \
      arm64) sum=16564c6b181d88505d9e0dfef62771894293d85cde5884d9b1a843859eee174b ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    apt-get update; apt-get install -y --no-install-recommends ca-certificates curl; \
    curl -fsSL "https://github.com/getsops/sops/releases/download/v3.9.4/sops-v3.9.4.linux.${TARGETARCH}" -o /usr/local/bin/sops; \
    echo "$sum  /usr/local/bin/sops" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/sops; \
    pip install --no-cache-dir PyYAML==6.0.2; \
    apt-get purge -y curl; apt-get autoremove -y; rm -rf /var/lib/apt/lists/*
COPY tools/encrypt.py /usr/local/bin/encrypt-secret
USER 65532:65532
ENTRYPOINT ["python", "/usr/local/bin/encrypt-secret"]
