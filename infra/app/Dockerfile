# Production earsburning app: the Discover server with the built React app.
# Build from the repository root: docker build -f infra/app/Dockerfile -t app .
FROM node:22-bookworm-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS web
WORKDIR /src
COPY design-system/package.json design-system/package-lock.json design-system/
RUN cd design-system && npm ci --ignore-scripts --no-audit --no-fund
COPY app/package.json app/package-lock.json app/
RUN cd app && npm ci --ignore-scripts --no-audit --no-fund
COPY design-system/ design-system/
COPY app/ app/
RUN cd app && npm run build

FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS deps
COPY discover/requirements-postgres.txt discover/requirements-sqs.txt /tmp/
RUN pip install --disable-pip-version-check --no-cache-dir --require-hashes -t /deps \
    -r /tmp/requirements-postgres.txt -r /tmp/requirements-sqs.txt

FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/deps
# Amazon RDS certificate authorities for eu-central-1, for sslmode=verify-full.
ADD --checksum=sha256:56a0cae044b6cc433971d964347401692a92ea0294e392753a3ebdaee54d8b84 \
    https://truststore.pki.rds.amazonaws.com/eu-central-1/eu-central-1-bundle.pem /etc/ssl/rds-ca.pem
RUN chmod 0444 /etc/ssl/rds-ca.pem && python -m pip uninstall -y pip
WORKDIR /srv
COPY --from=deps /deps /opt/deps
COPY discover/ discover/
COPY --from=web /src/app/dist app/dist
USER 65534:65534
ENTRYPOINT ["python", "-B", "-m", "discover", "--auth", "--secure-cookies", "--port", "8767", "--trust-proxy-client-ip"]
CMD ["--sources", "hn,stackexchange,lemmy"]
