FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# btp and bwssb.karnataka.gov.in send the wrong intermediate certificate. Windows fetches the right
# one by itself; Linux does not. This is GlobalSign's public one, from the address named in the
# sites' own certificates. The build stops unless it leads to a root this image already trusts.
COPY certs/*.crt /usr/local/share/ca-certificates/
RUN openssl verify /usr/local/share/ca-certificates/*.crt && update-ca-certificates

# Packages change less often than our code, so they get their own cached layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache

COPY alembic.ini ./
COPY migrations ./migrations
COPY civic_signal ./civic_signal

# The app never needs root. It writes only to /app/data.
RUN useradd --no-create-home --uid 10001 app && mkdir data && chown app data
USER app
VOLUME /app/data

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
EXPOSE 8000
# Cloud Run chooses the port through PORT. `exec` lets the server receive stop signals.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn civic_signal.api:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
