FROM node:22.22.0-bookworm-slim@sha256:dd9d21971ec4395903fa6143c2b9267d048ae01ca6d3ea96f16cb30df6187d94 AS node

# The full Bookworm base includes Git, GNU coreutils and libstdc++ for Node.
FROM python:3.12.12-bookworm@sha256:c0abd0758831ad99b7a29e0c1a875da9c4abb9a2e3f21e2eeb585dbcadfb6cd0
COPY --from=node /usr/local/bin/node /usr/local/bin/node
RUN python -m pip install --no-cache-dir --only-binary=:all: --no-deps ruff==0.14.14

ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 RUFF_NO_CACHE=true
WORKDIR /src
USER 65534:65534
RUN --network=none test -w /tmp && git --version && ruff --version \
    && timeout 10 python --version && timeout 10 node --version
