# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AITOS_DATA_DIR=/data \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# Copy source (var/, .git, tests, docs are excluded by .dockerignore)
COPY pyproject.toml README.md ./
COPY apps ./apps
COPY core ./core
COPY providers ./providers
COPY services ./services
COPY packages ./packages
COPY integrations ./integrations
COPY configs ./configs
COPY scripts ./scripts
COPY samples ./samples

RUN pip install -e ".[browser]" \
    && python -m playwright install chromium --with-deps \
    && useradd --create-home --uid 10001 aitos \
    && mkdir -p /data \
    && chown -R aitos:aitos /data /app /ms-playwright

USER aitos
EXPOSE 8123
VOLUME ["/data"]

ENTRYPOINT ["aitos"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8123"]
