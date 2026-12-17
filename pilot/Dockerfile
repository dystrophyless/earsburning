FROM python:3.13-alpine@sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56 AS build
WORKDIR /build
COPY requirements-pilot.txt .
RUN pip install --disable-pip-version-check --no-cache-dir --require-hashes -t /deps -r requirements-pilot.txt && \
    pip install --disable-pip-version-check --no-cache-dir -t /deps boto3==1.45.2 urllib3==2.8.1

FROM python:3.13-alpine@sha256:8451adc2cf05f2fb0c76ef80e3a9f9b6866b1d20137f6d39e9dc955c41cb7f56
# Include the Alpine 3.25 security fixes released after the pinned image.
RUN apk --no-cache upgrade busybox sqlite-libs
# No installer or embedded pip dependencies are needed at runtime.
RUN python -m pip uninstall -y pip && python -c "import ensurepip, pathlib, shutil; shutil.rmtree(pathlib.Path(ensurepip.__file__).parent)"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/deps
WORKDIR /app
COPY --from=build /deps /opt/deps
COPY index.html pilot.py public_app.py cloud.py ./
USER 65532:65532
EXPOSE 8766
CMD ["python", "cloud.py"]
