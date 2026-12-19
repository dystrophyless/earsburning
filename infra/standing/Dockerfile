# Standing DEV: the Discover server with the built React app (#229).
# deploy.py stages tracked discover/, app/ and design-system/ files of the candidate revision.
# Only lockfile-pinned installs reach the network, without install scripts; candidate code builds offline.
FROM node:22-bookworm-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS web
WORKDIR /src
COPY design-system/package.json design-system/package-lock.json design-system/
RUN cd design-system && npm ci --ignore-scripts --no-audit --no-fund
COPY app/package.json app/package-lock.json app/
RUN cd app && npm ci --ignore-scripts --no-audit --no-fund
COPY design-system/ design-system/
COPY app/ app/
RUN --network=none cd app && npm run build

FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
WORKDIR /app
COPY discover/ discover/
COPY --from=web /src/app/dist app/dist
USER 65534:65534
ENTRYPOINT ["python","-B","-m","discover","--db","/tmp/dev.db","--auth","--secure-cookies","--port","8767","--trust-proxy-client-ip"]
