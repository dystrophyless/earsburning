FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
WORKDIR /app
COPY discover/ discover/
USER 65534:65534
ENTRYPOINT ["python","-B","-m","discover","--db","/tmp/dev.db","--auth","--secure-cookies","--port","8767"]
