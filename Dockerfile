# One image for every service and tool (contract section 13); the compose command selects the role.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml constraints.txt ./
COPY src ./src
RUN pip install -c constraints.txt .

COPY docker/entrypoint.sh docker/stub_service.py /app/docker/
RUN chmod +x /app/docker/entrypoint.sh \
    && useradd --system --uid 10001 --home-dir /app tbp \
    && mkdir -p /app/artifacts && chown tbp /app/artifacts
USER tbp

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["stub", "8000"]
