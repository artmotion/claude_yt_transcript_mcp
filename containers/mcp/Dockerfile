# MCP-Server auf Debian trixie. Build-Kontext ist das Projektverzeichnis.
FROM docker.io/library/python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS build
COPY containers/mcp/uv.txt /tmp/uv.txt
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/uv.txt
ENV UV_PROJECT_ENVIRONMENT=/app/.venv UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 UV_LINK_MODE=copy
WORKDIR /build
COPY pyproject.toml uv.lock README.md ./
# Alle Pakete kommen mit Hash aus uv.lock und nur als fertige Wheels.
RUN uv sync --frozen --no-dev --no-install-project --no-build --compile-bytecode
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable --compile-bytecode

FROM docker.io/library/python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
# Debian-Sicherheitsupdates; pip wird zur Laufzeit nicht gebraucht.
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/* \
           /usr/local/lib/python3.13/site-packages/pip \
           /usr/local/lib/python3.13/site-packages/pip-*.dist-info \
           /usr/local/lib/python3.13/ensurepip /usr/local/bin/pip* \
 && useradd --system --uid 10001 --no-create-home app \
 && mkdir /data && chown app /data
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:/usr/local/bin:/usr/bin:/bin \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp XDG_CACHE_HOME=/tmp \
    LISTEN_HOST=0.0.0.0 LISTEN_PORT=8010 CACHE_PATH=/data/cache.sqlite
USER 10001
WORKDIR /tmp
EXPOSE 8010
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/health', timeout=4)"]
ENTRYPOINT ["yt-transcript-mcp"]
