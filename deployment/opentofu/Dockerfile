FROM ghcr.io/opentofu/opentofu:1-minimal AS tofu

FROM debian:12-slim

COPY --from=tofu /usr/local/bin/tofu /usr/local/bin/tofu

RUN apt-get update && \
    apt-get install -y git curl ca-certificates openssh-client && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

ENTRYPOINT ["tofu"]
